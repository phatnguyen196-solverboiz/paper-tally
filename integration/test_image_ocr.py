"""Exercise the packaged CLI with Tesseract and its Vietnamese and English packs."""

import json
import subprocess
import sys
import unicodedata
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def plain_name(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", text.casefold())
        if not unicodedata.combining(c)
    )


class ImageOcrTests(unittest.TestCase):
    def test_printed_amounts_and_aligned_items_from_the_sample_jpeg(self):
        expected = json.loads(
            (ROOT / "examples/expected.json").read_text(encoding="utf-8")
        )["receipt"]
        run = subprocess.run(
            [
                sys.executable,
                str(ROOT / "skills/paper-tally/scripts/receipt.py"),
                str(ROOT / "examples/workshop-receipt.jpg"),
                "--rules",
            ],
            capture_output=True,
            check=True,
            encoding="utf-8",
            timeout=60,
        )
        actual = json.loads(run.stdout)["receipt"]
        self.assertEqual(actual["currency"], expected["currency"])
        self.assertEqual(actual["total"], expected["total"])
        self.assertEqual(len(actual["items"]), len(expected["items"]))
        for row, printed in zip(actual["items"], expected["items"]):
            with self.subTest(item=printed["name"]):
                self.assertEqual(plain_name(row["name"]), plain_name(printed["name"]))
                for field in ("quantity", "unit_price", "line_total"):
                    self.assertEqual(row[field], printed[field])
