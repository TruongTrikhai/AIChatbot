"""Validate local image review coverage. This never publishes or enables OCR content."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from src.ingestion.review_references import digest, unique
from src.utils.check_contract_block import _read


def check_payload(row):
    if row["retrieval_eligible"] is not False or row["human_approved"] is not False:
        raise ValueError("OCR review cannot confer approval")
    payload = row["payload"]
    kind = row["kind"]
    if not payload or row["review_status"] != "ai_image_checked":
        raise ValueError("Incomplete review")
    if kind == "article":
        if row["mode"] != "future_article" or not payload.startswith(f"Điều {row['number']}."):
            raise ValueError("Unexpected article")
        if row["number"] == "1":
            count = {"luat_52_2026": 16, "luat_57_2026": 24}[row["doc_slug"]]
            nums = re.findall(r"(?m)^(\d+)\. (?:Sửa|Bổ|Thay|Bãi)", payload)
            if list(map(int, nums)) != list(range(1, count + 1)):
                raise ValueError("Missing amendment")
        if payload.startswith(f"Điều {row['number']}. Điều khoản thi hành"):
            if "ngày 01 tháng 3 năm 2027" not in payload:
                raise ValueError("Effective date differs from image")
    elif kind == "appendix":
        if row["mode"] != "forms" or len(payload) != 2:
            raise ValueError("Missing form")
        for form, (code, count) in zip(payload, [("01/PLI", 27), ("02/PLI", 14)]):
            if form["id"] != code or len(form["columns"]) != count or not all(form["columns"]):
                raise ValueError("Incorrect form schema")
    elif kind not in {"preamble", "signature"} or row["mode"] != "metadata":
        raise ValueError("Unexpected metadata")


def validate(parsed, raw, reviewed):
    originals = {}
    for doc in json.loads((parsed / "report.json").read_bytes())["documents"]:
        folder = parsed / doc["doc_slug"]
        data = (folder / "blocks.jsonl").read_bytes()
        if digest(data) != doc["blocks_sha256"]:
            raise ValueError("Changed parse")
        pages = json.loads((folder / "pages.json").read_bytes())
        for item in map(json.loads, data.splitlines()):
            if item["ocr"]:
                parts = pages[item["first_page_index"] : item["last_page_index"] + 1]
                originals[item["content_hash"]] = (item, parts)
    reviews = unique(_read(reviewed), "original_hash")
    if not originals or originals.keys() != reviews.keys():
        raise ValueError("Incomplete OCR coverage")
    for key, row in reviews.items():
        item, parts = originals[key]
        if any(item[k] != row[k] for k in ("doc_slug", "kind", "number")):
            raise ValueError("Different source block")
        if row["pages"] != [p["page"] for p in parts]:
            raise ValueError("Incorrect page range")
        paths = {p["file"] for p in parts}
        if len(paths) != 1 or digest((raw / paths.pop()).read_bytes()) != row["pdf_sha256"]:
            raise ValueError("PDF mismatch")
        check_payload(row)
    return Counter(r["mode"] for r in reviews.values())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("parsed", "raw", "reviewed"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(validate(args.parsed, args.raw, args.reviewed)))
