"""Render fictional receipts. Split-specific merchants, catalogues and seeds are fixed."""

import argparse
import io
import json
import math
import os
import random
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

CATALOG = {
    "train": [
        "Gạo thơm",
        "Trà lài",
        "Cà phê rang",
        "Bột gạo",
        "Dầu đậu nành",
        "Đường phèn",
        "Sữa hạt",
        "Nấm hương",
        "Đậu đỏ",
        "Khăn bông",
        "Mì gạo",
        "Kem dừa",
        "Chanh tươi",
        "Bánh sữa",
        "Cốc giấy",
        "Xà phòng",
    ],
    "validation": [
        "Gạo lứt",
        "Trà vải",
        "Dầu mè",
        "Miến dong",
        "Bắp ngọt",
        "Bánh cốm",
        "Mứt gừng",
        "Bút chì",
    ],
    "test": [
        "Trà sen",
        "Hạt điều",
        "Bánh quế",
        "Bột nghệ",
        "Sữa chua",
        "Nước dừa",
        "Mật ong",
        "Cà chua",
        "Hạt chia",
        "Bánh gạo",
        "Bún khô",
        "Đậu xanh",
    ],
}
MERCHANT = {
    "train": ["Mây Nâu", "Lá Mới", "Đồi Chè"],
    "validation": ["Suối Vàng"],
    "test": ["Nắng Sớm", "Quầy Tre"],
}
CONDITIONS = ("clean", "skew", "dim", "blur", "crease")
SEEDS = {"train": 12000, "validation": 51000, "test": 98000}


def money(value):
    return f"{value:,}".replace(",", ".")


def font(size, bold=False):
    env = "PAPER_BOLD_FONT" if bold else "PAPER_FONT"
    paths = [
        os.environ.get(env),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans"
        + ("-Bold" if bold else "")
        + ".ttf",
        "C:/Windows/Fonts/arial" + ("bd" if bold else "") + ".ttf",
    ]
    for path in paths:
        if path and Path(path).is_file():
            return ImageFont.truetype(path, size)
    raise RuntimeError(
        "Set PAPER_FONT and PAPER_BOLD_FONT to Vietnamese-capable TrueType fonts."
    )


def make(split, index):
    rng = random.Random(SEEDS[split] + index)
    names = rng.sample(CATALOG[split], rng.randint(2, 5))
    items = []
    for name in names:
        qty, price = rng.randint(1, 8), rng.randint(3, 85) * 500
        items.append(
            {
                "name": name,
                "quantity": qty,
                "unit_price": price,
                "line_total": qty * price,
            }
        )
    total = sum(x["line_total"] for x in items)
    gt = {"currency": "VND", "items": items, "total": total}
    rows = []

    def row(role, *cells):
        rows.append({"role": role, "cells": list(cells)})

    row("X", rng.choice(MERCHANT[split]).upper())
    row("X", rng.choice(["PHIẾU THU", "HÓA ĐƠN BÁN LẺ", "PHIẾU TÍNH TIỀN"]))
    row("X", "Mã phiếu " + str(SEEDS[split] + index))
    row(
        "X",
        "Ngày "
        + (date(2025, 1, 1) + timedelta(days=rng.randrange(365))).strftime("%d/%m/%Y"),
    )
    row("X", "Tên hàng", "SL", "Đơn giá", "Thành tiền")
    for x in items:
        row(
            "I",
            x["name"],
            str(x["quantity"]),
            money(x["unit_price"]),
            money(x["line_total"]),
        )
    row("X", rng.choice(["Tạm tính", "Tiền hàng"]), money(total))
    row("T", rng.choice(["TỔNG CỘNG", "Phải thanh toán", "Tổng tiền"]), money(total))
    tender = math.ceil(total / 50000) * 50000
    row("X", "Khách đưa", money(tender))
    row("X", "Tiền thừa", money(tender - total))
    row("X", "Cảm ơn quý khách!")
    cond = CONDITIONS[index % len(CONDITIONS)]
    canvas = Image.new("RGB", (800, 65 + len(rows) * 46), (254, 253, 247))
    draw = ImageDraw.Draw(canvas)
    styles = [font(26), font(26, True)]
    for n, r in enumerate(rows):
        cells = r["cells"]
        y = 25 + n * 46
        face = styles[int(n == 0 or r["role"] == "T")]
        margin = 24 + (index % 3) * 7
        draw.text((margin, y), cells[0], font=face, fill="#222724")
        xs = [405, 560, 765] if len(cells) == 4 else [765]
        for text, right in zip(cells[1:], xs):
            draw.text(
                (right - margin // 3, y), text, font=face, fill="#222724", anchor="ra"
            )
        if n == 4:
            draw.line((margin, y + 34, 772, y + 34), fill="#aaa9a2", width=1)
    if cond == "skew":
        canvas = canvas.rotate(
            rng.choice([-2.0, 1.6, 2.3]),
            resample=Image.Resampling.BICUBIC,
            expand=True,
            fillcolor="#e8e5dc",
        )
    elif cond == "blur":
        canvas = canvas.resize(
            (440, round(canvas.height * 0.55)), Image.Resampling.BILINEAR
        ).filter(ImageFilter.GaussianBlur(0.55))
    elif cond == "dim":
        canvas = ImageEnhance.Contrast(
            ImageEnhance.Brightness(canvas).enhance(0.54)
        ).enhance(0.62)
    elif cond == "crease":
        overlay = Image.new("RGBA", canvas.size)
        painter = ImageDraw.Draw(overlay)
        x = rng.randint(120, 480)
        painter.polygon(
            [(x, 0), (x + 22, 0), (x + 128, canvas.height), (x + 85, canvas.height)],
            fill=(95, 78, 63, 64),
        )
        canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    out = io.BytesIO()
    canvas.save(out, format="JPEG", quality=75 if cond != "clean" else 94)
    return out.getvalue(), gt, rows, cond


def generate(root, counts=(64, 15, 30)):
    for split, count in zip(CATALOG, counts):
        dest = root / split
        dest.mkdir(parents=True, exist_ok=True)
        manifest = []
        for i in range(count):
            jpg, gt, rows, cond = make(split, i)
            name = f"{split}-{i:03d}.jpg"
            (dest / name).write_bytes(jpg)
            manifest.append(
                {"image": name, "condition": cond, "truth": gt, "rows": rows}
            )
        (dest / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("runs/data"))
    generate(parser.parse_args().out)
