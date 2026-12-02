"""OCR lines, constrained row labels, and typed receipt assembly."""

import argparse
import csv
import io
import json
import re
import subprocess
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

from validate import checked

LABELS = ("I", "T", "X")
GRAMMAR = 'root ::= "I" | "T" | "X"'


def prompt(line):
    return (
        "Receipt row: I=item, T=final payable total, X=other.\n"
        + line.strip()
        + "\nLabel:"
    )


def ocr(path):
    result = subprocess.run(
        ["tesseract", str(path), "stdout", "-l", "vie+eng", "--psm", "6", "tsv"],
        capture_output=True,
        check=True,
        timeout=45,
    )
    lines = {}
    for r in csv.DictReader(
        io.StringIO(result.stdout.decode("utf-8")),
        delimiter="\t",
        quoting=csv.QUOTE_NONE,
    ):
        if r["level"] != "5" or not r["text"].strip():
            continue
        key = tuple(r[k] for k in ("block_num", "par_num", "line_num"))
        lines.setdefault(key, []).append(r["text"].strip())
    return [" ".join(words) for words in lines.values()]


def parse_money(s):
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+|\d+", s):
        return int(s.replace(".", "").replace(",", ""))
    return None


def without_vnd_suffix(line):
    return re.sub(r"(?<=\d)\s*(?:VN[ĐD]|đồng|đ|₫)\s*$", "", line, flags=re.IGNORECASE)


def unpack(line):
    words = without_vnd_suffix(line).split()
    if len(words) < 4:
        return None
    qty, price, amount = map(parse_money, words[-3:])
    if qty is None or not 1 <= qty <= 999 or price is None or amount is None:
        return None
    name = " ".join(words[:-3]).strip(" |")
    if not name:
        return None
    return {"name": name, "quantity": qty, "unit_price": price, "line_total": amount}


def fold(s):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
        if not unicodedata.combining(c)
    )


def rule(line):
    if unpack(line):
        return "I"
    if re.search(r"\b(tong cong|tong tien|phai thanh toan)\b", fold(line)):
        return "T"
    return "X"


def printed_adjustments(lines):
    """Read standalone, explicitly labeled receipt-level adjustments."""
    labels = {
        "giam gia": "discount",
        "chiet khau": "discount",
        "thue vat": "tax",
        "phi dich vu": "fee",
    }
    amounts = {}
    for line in lines:
        match = re.fullmatch(
            r"(giam gia|chiet khau|thue vat|phi dich vu)\s*:?\s+[-−]?([\d,.]+)(?:\s*(?:vnd|d))?",
            fold(without_vnd_suffix(line.strip())),
        )
        if match:
            value = parse_money(match[2])
            if value is not None:
                kind = labels[match[1]]
                amounts[kind] = amounts.get(kind, 0) + value
    return [f"Printed {kind}: {value} VND" for kind, value in amounts.items()]


def local_role(line, server):
    parsed = urllib.parse.urlparse(server)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Use a local HTTP llama.cpp endpoint")

    payload = {
        "prompt": prompt(line),
        "n_predict": 1,
        "temperature": 0,
        "grammar": GRAMMAR,
        "cache_prompt": True,
    }
    req = urllib.request.Request(
        server.rstrip("/") + "/completion",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        label = json.load(response)["content"].strip()
    if label not in LABELS:
        raise ValueError(f"Invalid constrained label: {label!r}")
    return label


def assemble(lines, labels):
    if len(lines) != len(labels):
        raise ValueError("Every OCR row needs a role")
    items = []
    totals = []
    flags = printed_adjustments(lines)
    for i, (line, tag) in enumerate(zip(lines, labels)):
        if tag not in LABELS:
            raise ValueError("Invalid row role")
        if tag == "I":
            item = unpack(line)
            if item is None:
                flags.append(f"Unreadable item on OCR row {i + 1}")
                continue
            items.append(item)
        elif tag == "T":
            tokens = without_vnd_suffix(line).split()
            amount = parse_money(tokens[-1]) if tokens else None
            totals.append(amount)
    total = totals[0] if len(totals) == 1 else None
    result = checked(
        {
            "receipt": {"currency": "VND", "items": items, "total": total},
            "review_flags": flags,
        }
    )
    return result["receipt"], result["review_flags"]


def main():
    p = argparse.ArgumentParser(
        description="Extract a draft from a Vietnamese VND retail receipt."
    )
    p.add_argument("image", type=Path, nargs="?")
    p.add_argument("--text", type=Path, help="UTF-8 OCR transcript, one row per line")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--rules", action="store_true", help="Use the built-in rules (default)"
    )
    mode.add_argument(
        "--server", help="Local llama.cpp URL for learned row classification"
    )
    a = p.parse_args()
    if bool(a.image) == bool(a.text):
        p.error("Provide one image or --text FILE")
    try:
        lines = (
            [
                s.strip()
                for s in a.text.read_text(encoding="utf-8-sig").splitlines()
                if s.strip()
            ]
            if a.text
            else ocr(a.image)
        )
        labels = [local_role(s, a.server) if a.server else rule(s) for s in lines]
        result, flags = assemble(lines, labels)
        doc = {"receipt": result, "review_flags": flags}
    except FileNotFoundError as err:
        message = (
            "Install Tesseract with vie and eng, or pass --text FILE."
            if err.filename == "tesseract"
            else str(err)
        )
        p.exit(2, message + "\n")
    except (ValueError, OSError, subprocess.SubprocessError) as err:
        p.exit(2, f"Extraction failed: {err}\n")
    print(json.dumps(doc, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
