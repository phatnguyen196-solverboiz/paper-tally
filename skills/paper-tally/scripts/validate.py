"""Validate a receipt envelope and append deterministic reconciliation flags. Standard library only."""

import argparse
import json
import math
import re
import sys
from decimal import Decimal


class InvalidReceipt(ValueError):
    pass


def fields(obj, keys, path):
    if not isinstance(obj, dict) or set(obj) != set(keys):
        raise InvalidReceipt(f"{path} must contain exactly {', '.join(keys)}")


def amount(value, path):
    if value is not None and (type(value) is not int or value < 0):
        raise InvalidReceipt(f"{path} must be null or a nonnegative whole VND amount")


def printed_adjustment(flag):
    """Read the explicitly transcribed adjustment convention from the contract."""
    match = re.fullmatch(
        r"Printed (discount|tax|fee): (\d+|\d{1,3}(?:,\d{3})+) VND", flag, re.IGNORECASE
    )
    if match is None:
        return 0
    value = int(match[2].replace(",", ""))
    return -value if match[1].lower() == "discount" else value


def checked(document):
    fields(document, ("receipt", "review_flags"), "output")
    r = document["receipt"]
    fields(r, ("currency", "items", "total"), "receipt")
    if r["currency"] not in ("VND", None):
        raise InvalidReceipt("currency must be VND or null")
    if not isinstance(r["items"], list):
        raise InvalidReceipt("receipt.items must be an array")
    flags = document["review_flags"]
    if not isinstance(flags, list) or any(
        not isinstance(s, str) or not s.strip() for s in flags
    ):
        raise InvalidReceipt("review_flags must be an array of nonempty strings")
    flags = list(dict.fromkeys(flags))

    def flag(s):
        if s not in flags:
            flags.append(s)

    if r["currency"] is None:
        flag("Currency is unconfirmed")
    amount(r["total"], "total")
    if r["total"] is None:
        flag("Missing or ambiguous total")
    if not r["items"]:
        flag("No readable line items")
    summed = 0
    complete = bool(r["items"])
    for i, item in enumerate(r["items"], 1):
        fields(item, ("name", "quantity", "unit_price", "line_total"), f"item {i}")
        name = item["name"]
        if name is not None and (not isinstance(name, str) or not name.strip()):
            raise InvalidReceipt(f"item {i} name must be a nonempty string or null")
        q = item["quantity"]
        if q is not None and (
            type(q) not in (int, float)
            or q <= 0
            or (type(q) is float and not math.isfinite(q))
        ):
            raise InvalidReceipt(f"item {i} quantity must be positive or null")
        for key in ("unit_price", "line_total"):
            amount(item[key], f"item {i}.{key}")
        for key, value in item.items():
            if value is None:
                flag(f"Item {i}: unreadable {key}")
        p, a = item["unit_price"], item["line_total"]
        if a is None:
            complete = False
        else:
            summed += a
        if None not in (q, p, a) and Decimal(str(q)) * Decimal(p) != Decimal(a):
            flag(f"Item {i}: quantity × unit price differs from printed line total")
    if complete and r["total"] is not None:
        adjustments = sum(printed_adjustment(s) for s in flags)
        if summed + adjustments != r["total"]:
            flag("Line sum and recorded adjustments differ from the printed total")
    return {"receipt": r, "review_flags": flags}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "json_file", nargs="?", help="JSON document; omit to read stdin"
    )
    a = parser.parse_args()
    try:
        if a.json_file:
            with open(a.json_file, encoding="utf-8-sig") as f:
                document = json.load(f)
        else:
            document = json.load(sys.stdin)
        result = checked(document)
    except (OSError, ValueError, UnicodeError) as e:
        parser.exit(2, f"Invalid receipt: {e}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
