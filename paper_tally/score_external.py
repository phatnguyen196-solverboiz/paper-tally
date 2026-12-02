"""Score saved third-party predictions on the released receipt images; standard library only."""

import argparse
import json
import math
from pathlib import Path

from .common import ROOT, checked
from .evaluate import summarize


def metric(value, field):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{field} must be a finite nonnegative number")
    return value


def score(targets, predictions):
    truths = {row["image"]: row for row in targets}
    records = []
    seen = set()
    costs = []
    for row in predictions:
        image = row["image"]
        if image not in truths or image in seen:
            raise ValueError(f"Unknown or repeated image: {image}")
        seen.add(image)
        doc = checked(row["output"])
        records.append(
            {
                "truth": truths[image]["truth"],
                "prediction": doc["receipt"],
                "flags": doc["review_flags"],
                "seconds": metric(row["seconds"], "seconds"),
            }
        )
        if row.get("cost_usd") is not None:
            costs.append(metric(row["cost_usd"], "cost_usd"))
    missing = sorted(truths.keys() - seen)
    if missing or not records:
        raise ValueError(
            f"Provide exactly one prediction per benchmark image. Missing: {missing}"
        )
    report = summarize(records)
    report["estimated_usd_per_10000"] = (
        round(10000 * sum(costs) / len(records), 4)
        if len(costs) == len(records)
        else None
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "predictions", type=Path, help="UTF-8 JSONL file with one row per test image"
    )
    parser.add_argument(
        "--targets", type=Path, default=ROOT / "benchmark" / "targets.json"
    )
    args = parser.parse_args()
    try:
        targets = json.loads(args.targets.read_text(encoding="utf-8-sig"))
        rows = [
            json.loads(s)
            for s in args.predictions.read_text(encoding="utf-8-sig").splitlines()
            if s.strip()
        ]
        report = score(targets, rows)
    except (KeyError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"Scoring failed: {error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
