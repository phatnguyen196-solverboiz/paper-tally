import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/paper-tally/scripts"


def cli(script, *args, stdin=None):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        input=stdin,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout=10,
    )


class ReceiptCliTests(unittest.TestCase):
    def test_discount_tax_fee_and_currency_suffix_preserve_the_payable(self):
        lines = [
            "Trà sen 2 25.000 50.000 ₫",
            "Trà sen 1 25.000 25.000đ",
            "Tạm tính 75.000",
            "Giảm giá -3.000₫",
            "Thuế VAT 5.000 VND",
            "Phí dịch vụ 1.000",
            "Tổng cộng 78.000",
            "Khách đưa 100.000",
            "Tiền trả lại 22.000",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "receipt.txt"
            for suffix in ("", " VND", " ₫", "đ"):
                with self.subTest(suffix=suffix):
                    transcript = "\n".join(lines).replace(
                        "Tổng cộng 78.000", "Tổng cộng 78.000" + suffix
                    )
                    file.write_text(transcript, encoding="utf-8-sig")
                    run = cli("receipt.py", "--text", str(file))
                    self.assertEqual(run.returncode, 0, run.stderr)
                    data = json.loads(run.stdout)
                    self.assertEqual(data["receipt"]["total"], 78000)
                    self.assertEqual(
                        [r["quantity"] for r in data["receipt"]["items"]], [2, 1]
                    )
                    self.assertEqual(
                        data["review_flags"],
                        [
                            "Printed discount: 3000 VND",
                            "Printed tax: 5000 VND",
                            "Printed fee: 1000 VND",
                        ],
                    )

    def test_unreadable_amount_or_different_currency_stays_unresolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "receipt.txt"
            for printed in ("?.000 VND", "15 USD"):
                with self.subTest(printed=printed):
                    file.write_text("Tổng cộng " + printed, encoding="utf-8")
                    run = cli("receipt.py", "--text", str(file))
                    self.assertEqual(run.returncode, 0, run.stderr)
                    result = json.loads(run.stdout)
                    self.assertIsNone(result["receipt"]["total"])
                    self.assertIn("Missing or ambiguous total", result["review_flags"])

    def test_validator_round_trips_the_obscured_unit_price_from_stdin(self):
        expected = json.loads(
            (ROOT / "examples/counter-expected.json").read_text(encoding="utf-8")
        )
        run = cli("validate.py", stdin=json.dumps(expected, ensure_ascii=False))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), expected)
        self.assertIsNone(json.loads(run.stdout)["receipt"]["items"][2]["unit_price"])

    def test_bad_input_reports_an_error_without_partial_json(self):
        for text in ("{", '{"receipt": {"total": 0}, "review_flags": []}'):
            with self.subTest(text=text):
                run = cli("validate.py", stdin=text)
                self.assertEqual(run.returncode, 2)
                self.assertEqual(run.stdout, "")
                self.assertIn("Invalid receipt", run.stderr)
