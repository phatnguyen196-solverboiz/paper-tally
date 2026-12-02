import math
import unittest

from paper_tally.score_external import score


def item(name, price):
    return {"name": name, "quantity": 1, "unit_price": price, "line_total": price}


def receipt(items):
    return {
        "currency": "VND",
        "items": items,
        "total": sum(i["line_total"] for i in items),
    }


def prediction(image, doc, seconds=1, **extra):
    return {
        "image": image,
        "output": {"receipt": doc, "review_flags": []},
        "seconds": seconds,
        **extra,
    }


class BenchmarkContractTests(unittest.TestCase):
    def setUp(self):
        self.tea = item("Trà sen", 20000)
        self.cake = item("Bánh quế", 10000)
        self.doc = receipt([self.tea, self.cake, self.tea])
        self.targets = [{"image": "a.jpg", "truth": self.doc}]

    def test_duplicate_purchase_and_field_assignment_are_scored_separately(self):
        missing = receipt([self.tea, self.cake])
        report = score(self.targets, [prediction("a.jpg", missing)])
        self.assertEqual(
            report["field_f1"],
            dict.fromkeys(("name", "quantity", "unit_price", "line_total"), 0.8),
        )
        self.assertEqual(report["total_exact"], 0)
        swapped = receipt([item("Trà sen", 10000), item("Bánh quế", 20000), self.tea])
        report = score(self.targets, [prediction("a.jpg", swapped)])
        self.assertEqual(report["field_f1"]["name"], 1)
        self.assertEqual(report["field_f1"]["unit_price"], 0.3333)
        self.assertEqual(report["field_f1"]["line_total"], 0.3333)
        self.assertEqual(report["total_exact"], 1)
        self.assertEqual(report["document_exact"], 0)

    def test_reordering_distinct_rows_preserves_field_scores_but_breaks_document_match(
        self,
    ):
        shuffled = receipt([self.tea, self.tea, self.cake])
        result = score(self.targets, [prediction("a.jpg", shuffled)])
        self.assertTrue(all(f1 == 1 for f1 in result["field_f1"].values()))
        self.assertEqual(result["total_exact"], 1)
        self.assertEqual(result["document_exact"], 0)

    def test_each_image_must_be_scored_exactly_once(self):
        a = prediction("a.jpg", self.doc)
        b = prediction("b.jpg", self.doc)
        for rows in ([], [b], [a, a]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                score(self.targets, rows)

    def test_p95_and_cost_use_all_images_independent_of_input_order(self):
        targets = [{"image": str(i), "truth": self.doc} for i in range(1, 21)]
        rows = [
            prediction(str(i), self.doc, seconds=i, cost_usd=0.002)
            for i in range(20, 0, -1)
        ]
        report = score(targets, rows)
        self.assertEqual(report["p95_seconds"], 19)
        self.assertEqual(report["mean_seconds"], 10.5)
        self.assertEqual(report["estimated_usd_per_10000"], 20)
        del rows[0]["cost_usd"]
        self.assertIsNone(score(targets, rows)["estimated_usd_per_10000"])

    def test_invalid_cost_or_latency_is_rejected(self):
        for key in ("seconds", "cost_usd"):
            for value in (math.nan, math.inf, -1, True):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    score(self.targets, [prediction("a.jpg", self.doc, **{key: value})])
