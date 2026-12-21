"""Append-only dated reviews. Source identity and file freshness alone cannot extend coverage."""

import argparse
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

REGISTER = Path("configs/reference_reviews.json")
BASELINE = date(2026, 12, 21)
CATALOGUES = {
    "docs/reference_sources_d8.csv",
    "docs/reference_sources_d20.csv",
    "docs/reference_anchors_d8.csv",
    "docs/transition_rules_d21.csv",
}


def today():
    return datetime.now(timezone(timedelta(hours=7))).date()


def validate(record, day):
    if (
        record["baseline"] != BASELINE.isoformat()
        or set(record["catalogues"]) != CATALOGUES
        or len(set(record["editions"])) != len(record["editions"])
        or not record["editions"]
    ):
        raise ValueError("Invalid reference register")
    for path, expected in record["catalogues"].items():
        data = Path(path).read_bytes().replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"Changed review input {path}")
    dates = dict.fromkeys(record["editions"], BASELINE)
    for receipt in record["reviews"]:
        edition = receipt["edition"]
        when = date.fromisoformat(receipt["reviewed_on"])
        source = urlsplit(receipt["source"])
        if (
            edition not in dates
            or not dates[edition] < when <= day
            or receipt["previous"] != dates[edition].isoformat()
            or receipt["outcome"] != "unchanged_after_provision_review"
            or not receipt["reviewer"].strip()
            or not receipt["basis"].strip()
            or source.scheme != "https"
            or not (source.hostname or "").endswith(".chinhphu.vn")
            or source.username
            or source.password
            or not source.path
        ):
            raise ValueError("Invalid, future or out-of-order review")
        dates[edition] = when
    return dates


@lru_cache(maxsize=1)
def reviewed_dates():
    return validate(json.loads(REGISTER.read_bytes()), today())


def through(edition):
    return reviewed_dates().get(edition, date.min)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--record", type=Path, help="Append completed review receipts from a JSON list"
    )
    parser.add_argument(
        "--warn", action="store_true", help="Report overdue editions to GitHub Actions"
    )
    args = parser.parse_args()
    day = today()
    raw = REGISTER.read_bytes()
    data = json.loads(raw)
    validate(data, day)
    if args.record:
        receipts = json.loads(args.record.read_bytes())
        if not isinstance(receipts, list) or not receipts:
            raise ValueError("Expected a non-empty list")
        data["reviews"].extend(receipts)
        validate(data, day)
        if REGISTER.read_bytes() != raw:
            raise ValueError("Concurrent register change")
        tmp = REGISTER.with_suffix(".json.tmp")
        with tmp.open("x", encoding="utf8", newline="\n") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        tmp.replace(REGISTER)
        reviewed_dates.cache_clear()
    due = [k for k, v in reviewed_dates().items() if v < day]
    print(json.dumps(dict(as_of=day.isoformat(), editions=len(reviewed_dates()), overdue=due)))
    if args.warn and due:
        print("::warning::Supplement review overdue for " + ", ".join(due))


if __name__ == "__main__":
    main()
