"""Paired end-to-end evaluation on the exact same image IDs, with duplicate-aware scores."""

import argparse
import json
import math
import platform
import statistics
import time
from collections import Counter
from pathlib import Path

from .common import assemble, local_role, ocr, rule

FIELDS = ("name", "quantity", "unit_price", "line_total")


def field_values(doc, field):
    """Key numeric fields by printed item name and count duplicate occurrences."""
    return Counter(
        (x["name"], x[field]) if field != "name" else x[field] for x in doc["items"]
    )


def counts(truth, pred):
    scores = {}
    for field in FIELDS:
        a, b = field_values(truth, field), field_values(pred, field)
        scores[field] = [sum((a & b).values()), sum(b.values()), sum(a.values())]
    return scores


def summarize(records):
    totals = {k: [0, 0, 0] for k in FIELDS}
    for r in records:
        for k, v in counts(r["truth"], r["prediction"]).items():
            totals[k] = [a + b for a, b in zip(totals[k], v)]
    n = len(records)
    timing = sorted(r["seconds"] for r in records)
    return {
        "images": n,
        "field_f1": {
            k: round(2 * tp / (pred + actual), 4) if pred + actual else 1.0
            for k, (tp, pred, actual) in totals.items()
        },
        "total_exact": sum(
            r["truth"]["total"] == r["prediction"]["total"] for r in records
        )
        / n,
        "document_exact": sum(r["truth"] == r["prediction"] for r in records) / n,
        "p95_seconds": round(timing[math.ceil(0.95 * n) - 1], 4),
        "mean_seconds": round(statistics.mean(timing), 4),
        "flagged_images": sum(bool(r["flags"]) for r in records),
    }


def run(root, variant, server):
    directory = root / "data/test"
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    records = []
    for entry in manifest:
        start = time.perf_counter()
        lines = ocr(directory / entry["image"])
        roles = [
            rule(x) if variant == "rules" else local_role(x, server) for x in lines
        ]
        pred, flags = assemble(lines, roles)
        seconds = time.perf_counter() - start
        records.append(
            {
                "image": entry["image"],
                "condition": entry["condition"],
                "truth": entry["truth"],
                "prediction": pred,
                "flags": flags,
                "seconds": round(seconds, 6),
                "ocr": lines,
                "roles": roles,
            }
        )
    summary = summarize(records)
    result = {
        "variant": variant,
        "summary": summary,
        "conditions": {
            c: summarize([r for r in records if r["condition"] == c])
            for c in sorted({r["condition"] for r in records})
        },
        "python": platform.python_version(),
        "observations": records,
    }
    (root / (variant + ".json")).write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(variant, summary, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("variant", choices=["rules", "base", "tuned"])
    p.add_argument("--root", type=Path, default=Path("runs"))
    p.add_argument("--server", default="http://127.0.0.1:8080")
    a = p.parse_args()
    run(a.root, a.variant, a.server)
