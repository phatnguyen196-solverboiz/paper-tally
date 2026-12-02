"""CPU reference implementation. Blockwise NF4 rounding with a dense compute cache."""

import argparse
import json
import random
import time
from pathlib import Path

import torch
from torch import nn
from transformers import AutoModelForCausalLM, AutoTokenizer

from .common import LABELS, prompt

BASE = "HuggingFaceTB/SmolLM2-135M-Instruct"
REVISION = "12fd25f77366fa6b3b4b768ec3050bf629380bac"
NF4 = [
    -1.0,
    -0.6961928,
    -0.52507305,
    -0.3949175,
    -0.28444138,
    -0.18477343,
    -0.09105004,
    0.0,
    0.0795803,
    0.1609302,
    0.2461123,
    0.3379152,
    0.4407098,
    0.562617,
    0.7229568,
    1.0,
]


@torch.no_grad()
def round_nf4(weight):
    flat = weight.flatten()
    pad = (-flat.numel()) % 64
    blocks = nn.functional.pad(flat, (0, pad)).view(-1, 64)
    scales = blocks.abs().amax(dim=1, keepdim=True).clamp_min(1e-12)
    levels = torch.tensor(NF4, dtype=blocks.dtype)
    # Use index pairs per byte, then reconstruct the frozen CPU working weight.
    ids = torch.bucketize(blocks / scales, (levels[:-1] + levels[1:]) / 2).to(
        torch.uint8
    )
    packed = ids[:, ::2] | (ids[:, 1::2] << 4)
    decoded = torch.stack((packed & 15, packed >> 4), dim=-1).reshape_as(ids)
    weight.copy_(
        (levels[decoded.long()] * scales).flatten()[: flat.numel()].reshape_as(weight)
    )


class LowRank(nn.Module):
    def __init__(self, linear, rank=8):
        super().__init__()
        self.base = linear
        self.a = nn.Linear(linear.in_features, rank, bias=False)
        self.b = nn.Linear(rank, linear.out_features, bias=False)
        nn.init.zeros_(self.b.weight)
        self.scale = 2.0

    def forward(self, x):
        return self.base(x) + self.scale * self.b(self.a(x))


def labeled_rows(manifest):
    docs = json.loads(Path(manifest).read_text(encoding="utf-8"))
    return [
        (prompt(" ".join(row["cells"])), LABELS.index(row["role"]))
        for doc in docs
        for row in doc["rows"]
    ]


def run(root, steps):
    torch.manual_seed(13)
    torch.set_num_threads(3)
    rng = random.Random(13)
    root.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    tok = AutoTokenizer.from_pretrained(BASE, revision=REVISION)
    tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        BASE, revision=REVISION, attn_implementation="eager"
    ).float()
    model.requires_grad_(False)
    for layer in model.model.layers:
        for module in layer.modules():
            if isinstance(module, nn.Linear):
                round_nf4(module.weight)
    adapters = []
    for layer in model.model.layers[-6:]:
        for name in ("q_proj", "v_proj"):
            a = LowRank(getattr(layer.self_attn, name))
            setattr(layer.self_attn, name, a)
            adapters.append((layer.self_attn, name, a))
    tokens = [tok.encode(l, add_special_tokens=False) for l in LABELS]
    assert all(len(t) == 1 for t in tokens)
    head = model.lm_head.weight[[t[0] for t in tokens]].detach()

    def logits(lines):
        batch = tok(lines, padding=True, return_tensors="pt", add_special_tokens=False)
        h = model.model(**batch, use_cache=False).last_hidden_state
        rep = h[torch.arange(len(lines)), batch.attention_mask.sum(1) - 1]
        return rep @ head.T

    train = labeled_rows(root / "data/train/manifest.json")
    validation = labeled_rows(root / "data/validation/manifest.json")
    buckets = [[x for x in train if x[1] == i] for i in range(len(LABELS))]
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(params, lr=0.0015)
    history = []
    best = -1
    best_weights = None
    model.eval()
    for step in range(steps + 1):
        if step % 12 == 0 or step == steps:
            with torch.no_grad():
                good = 0
                losses = []
                for start in range(0, len(validation), 24):
                    batch = validation[start : start + 24]
                    values = logits([x for x, _ in batch])
                    y = torch.tensor([y for _, y in batch])
                    good += int((values.argmax(1) == y).sum())
                    losses.append(
                        float(nn.functional.cross_entropy(values, y)) * len(batch)
                    )
                score = -sum(losses) / len(validation)
                history.append(
                    {
                        "step": step,
                        "line_accuracy": good / len(validation),
                        "cross_entropy": -score,
                    }
                )
                if best_weights is None or score > best:
                    best = score
                    best_weights = [p.detach().clone() for p in params]
                    best_step = step
            print(history[-1], flush=True)
        if step == steps:
            break
        batch = [rng.choice(buckets[i % 3]) for i in range(12)]
        loss = nn.functional.cross_entropy(
            logits([x for x, _ in batch]), torch.tensor([y for _, y in batch])
        )
        optimizer.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(params, 1.0)
        optimizer.step()
    with torch.no_grad():
        for p, v in zip(params, best_weights):
            p.copy_(v)
        if best_step == 0:
            raise RuntimeError("Validation did not favor a trained checkpoint")
        adapter = {
            name: p.detach().contiguous()
            for name, p in model.named_parameters()
            if p.requires_grad
        }
        from safetensors.torch import save_file

        save_file(adapter, str(root / "adapter.safetensors"))
        for owner, name, a in adapters:
            a.base.weight.add_(a.b.weight @ a.a.weight, alpha=a.scale)
            setattr(owner, name, a.base)
    model.half().save_pretrained(root / "merged")
    tok.save_pretrained(root / "merged")
    # Export the original base for a paired comparison using identical deployment settings.
    base = AutoModelForCausalLM.from_pretrained(
        BASE, revision=REVISION, torch_dtype=torch.float16
    )
    base.save_pretrained(root / "base")
    tok.save_pretrained(root / "base")
    report = {
        "base": BASE,
        "revision": REVISION,
        "steps": steps,
        "best_step": best_step,
        "rank": 8,
        "alpha": 16,
        "trainable_parameters": sum(p.numel() for p in params),
        "seed": 13,
        "train_rows": len(train),
        "validation_rows": len(validation),
        "history": history,
        "elapsed_seconds": round(time.monotonic() - started, 2),
    }
    (root / "training.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path("runs"))
    p.add_argument("--steps", type=int, default=48)
    a = p.parse_args()
    run(a.root, a.steps)
