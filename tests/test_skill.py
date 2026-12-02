import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/paper-tally/scripts"
sys.path.insert(0, str(SCRIPTS))
from receipt import assemble, rule
from validate import InvalidReceipt, checked


class ReceiptTests(unittest.TestCase):
    def test_installed_entrypoint_from_unrelated_directory(self):
        with tempfile.TemporaryDirectory() as cwd:
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "receipt.py"),
                    "--text",
                    str(ROOT / "examples/transcript.txt"),
                ],
                cwd=cwd,
                check=True,
                capture_output=True,
                encoding="utf-8",
                env={**__import__("os").environ, "PYTHONUTF8": "1"},
            )
        self.assertEqual(
            json.loads(result.stdout),
            json.loads((ROOT / "examples/expected.json").read_text(encoding="utf-8")),
        )

    def test_tender_and_change_do_not_replace_payable(self):
        lines = [
            "Trà sen 2 25.000 50.000",
            "Trà sen 1 25.000 25.000",
            "Tạm tính 75.000",
            "Tổng cộng 72.000",
            "Khách đưa 100.000",
            "Tiền thừa 28.000",
        ]
        r, flags = assemble(lines, [rule(x) for x in lines])
        self.assertEqual(r["total"], 72000)
        self.assertEqual([x["name"] for x in r["items"]], ["Trà sen", "Trà sen"])
        self.assertTrue(flags)

    def test_missing_or_ambiguous_total_stays_null(self):
        for rows in [[], ["Tổng tiền 5.000", "Tổng cộng 6.000"]]:
            r, _ = assemble(rows, [rule(s) for s in rows])
            self.assertIsNone(r["total"])

    def test_printed_discount_reconciles_the_final_total(self):
        rows = ["Trà sen 2 25.000 50.000", "Giảm giá -3.000", "Phải thanh toán 47.000"]
        r, flags = assemble(rows, [rule(s) for s in rows])
        self.assertEqual(r["total"], 47000)
        self.assertEqual(flags, ["Printed discount: 3000 VND"])

    def test_nullable_fields_decimal_quantities_and_idempotence(self):
        r = {
            "receipt": {
                "currency": "VND",
                "items": [
                    {
                        "name": "Gạo",
                        "quantity": 0.5,
                        "unit_price": None,
                        "line_total": 15000,
                    }
                ],
                "total": 15000,
            },
            "review_flags": [],
        }
        doc = checked(r)
        self.assertIn("Item 1: unreadable unit_price", doc["review_flags"])
        self.assertIsNone(doc["receipt"]["items"][0]["unit_price"])
        self.assertEqual(doc, checked(doc))

    def test_rejects_boolean_money_and_malformed_output(self):
        for obj in [
            {},
            {
                "receipt": {"currency": "VND", "items": [], "total": True},
                "review_flags": [],
            },
        ]:
            with self.assertRaises(InvalidReceipt):
                checked(obj)

    def test_compares_printed_values_without_overwriting(self):
        r = {
            "receipt": {
                "currency": None,
                "items": [
                    {
                        "name": "Trà",
                        "quantity": 2,
                        "unit_price": 1000,
                        "line_total": 2500,
                    }
                ],
                "total": 2300,
            },
            "review_flags": ["Printed discount: 200 VND"],
        }
        doc = checked(r)
        self.assertEqual(doc["receipt"], r["receipt"])
        self.assertIn("Currency is unconfirmed", doc["review_flags"])
        self.assertIn(
            "Item 1: quantity × unit price differs from printed line total",
            doc["review_flags"],
        )
        self.assertFalse(any("Line sum" in f for f in doc["review_flags"]))
        r["review_flags"] = ["Printed discount: 100 VND"]
        self.assertTrue(any("Line sum" in f for f in checked(r)["review_flags"]))
