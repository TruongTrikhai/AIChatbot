"""Source spans for the monthly/hourly tables and territorial annexes."""

from bisect import bisect_right
from hashlib import sha256
import re

from src.ingestion.legal_parser import Block, StructureError

ANNEX_COUNTS = {"nd_74_2024": 4, "nd_293_2025": 34, "nd_399_2026": 34}
REGIONS = ["I", "II", "III", "IV"]
ROW = re.compile(r"(?m)^[ \t]*Vùng\s+([IV]+)\s+(\d\.\d{3}\.\d{3})\s+(\d{2}\.\d{3})[ \t]*$")
AREA = re.compile(r"(?m)^[ \t]*(\d+)\.[ \t]+(.+)$")


def extract_tables(slug: str, blocks: list[Block], starts: list[int]) -> dict:
    def span(block, start, end):
        raw = block.verbatim_text[start:end]
        return {
            "start": block.start + start,
            "end": block.start + end,
            "first_page_index": bisect_right(starts, block.start + start) - 1,
            "last_page_index": bisect_right(starts, block.start + end - 1) - 1,
            "content_hash": sha256(raw.encode()).hexdigest(),
            "verbatim_text": raw,
        }

    clauses = [b for b in blocks if b.hierarchy_path == ("Điều 3", "Khoản 1")]
    annexes = [b for b in blocks if b.kind == "appendix"]
    if len(clauses) != 1 or len(annexes) != 1:
        raise StructureError(f"{slug}: ambiguous wage sources")
    clause, annex = clauses[0], annexes[0]
    if not re.search(r"đồng/tháng.*đồng/giờ", clause.verbatim_text, re.S):
        raise StructureError("Missing or reversed wage units")
    rows = [
        dict(
            span(clause, m.start(), m.end()),
            region=m[1],
            monthly_vnd=int(m[2].replace(".", "")),
            hourly_vnd=int(m[3].replace(".", "")),
        )
        for m in ROW.finditer(clause.verbatim_text)
    ]
    if [r["region"] for r in rows] != REGIONS or len(
        re.findall(r"(?m)^[ \t]*Vùng\s+[IV]", clause.verbatim_text)
    ) != 4:
        raise StructureError(f"{slug}: incomplete or duplicate wage rows")
    for key in ("monthly_vnd", "hourly_vnd"):
        values = [r[key] for r in rows]
        if min(values) <= 0 or values != sorted(set(values), reverse=True):
            raise StructureError(f"{slug}: review {key} order")
    headings = list(AREA.finditer(annex.verbatim_text))
    if [int(m[1]) for m in headings] != list(range(1, ANNEX_COUNTS[slug] + 1)):
        raise StructureError(f"{slug}: incomplete geographic annex")
    sections = []
    for i, match in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(annex.verbatim_text)
        sections.append(dict(span(annex, match.start(), end), number=i + 1, title=match[2].strip()))
    return {"rates": rows, "areas": sections}
