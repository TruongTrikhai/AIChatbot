"""Build the two D9 historical comparison texts outside the approved retrieval manifest."""

import argparse
import csv
import json
import re
from pathlib import Path

from src.ingestion.completeness import require
from src.ingestion.reference_sources import materialize, normalize
from src.ingestion.review_references import digest

# Document boundaries are independent of the start dates of individual benefits.
DOCUMENTS = {
    "28-2015-ND-CP": (42, "2015-05-01", "01 tháng 5 năm 2015"),
    "61-2020-ND-CP": (4, "2020-07-15", "15 tháng 7 năm 2020"),
}


def articles(key, text):
    """Index the body only. Annex templates restart numbering at article 1."""
    count, valid_from, printed_date = DOCUMENTS[key]
    body, signature, _ = text.partition("\nTM. CHÍNH PHỦ")
    require(signature, "Missing signature boundary")
    matches = list(re.finditer(r"(?m)^Điều (\d+)\.", body))
    require(
        [int(m[1]) for m in matches] == list(range(1, count + 1)),
        "Incomplete historical article list",
    )
    require(
        printed_date in " ".join(body[matches[-2].start() : matches[-1].start()].split()),
        "Unexpected effective date",
    )
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        span = text[match.start() : end]
        yield dict(
            provision_id=f"{key}_D{i+1}",
            start=match.start(),
            end=end,
            content_hash=digest(span.encode()),
            document_from=valid_from,
            document_to="2026-01-01",
            retrieval_eligible=False,
            source=key + ".txt",
        )


def amendment_targets(text):
    """Locations within Decree 28 touched by Articles 1 and 2 of Decree 61."""
    body, sep, rest = text.partition("\nĐiều 2. Bãi bỏ")
    require(sep, "Missing repeal provision")
    amendments = re.findall(r"(?m)^(\d+)\. (?:Sửa đổi, bổ sung|Bổ sung) [^\n]*Điều (\d+):", body)
    require([int(i) for i, _ in amendments] == list(range(1, 17)), "Unexpected amendment list")
    for i, article in amendments:
        yield dict(
            source=f"61-2020-ND-CP_D1_K{i}", target=f"28-2015-ND-CP_D{article}", action="amend"
        )
    repeal = " ".join(rest.partition("\nĐiều 3.")[0].split())
    expected = "Bãi bỏ khoản 3, khoản 4 Điều 10; bãi bỏ khoản 4 Điều 18; khoản 3, khoản 5, khoản 6 Điều 22 và khoản 11 Điều 30."
    require(repeal.endswith(expected), "Unexpected repeal list")
    for article, clauses in [(10, [3, 4]), (18, [4]), (22, [3, 5, 6]), (30, [11])]:
        for clause in clauses:
            yield dict(
                source="61-2020-ND-CP_D2",
                target=f"28-2015-ND-CP_D{article}_K{clause}",
                action="repeal",
            )


def build(cache, output, download=False):
    with Path("docs/unemployment_sources_d9.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    require(
        sorted(r["document"] for r in rows) == sorted(DOCUMENTS), "Unexpected historical inventory"
    )
    cache.mkdir(parents=True, exist_ok=True)
    sources = {}
    indexed = {}
    for row in rows:
        key = row["document"]
        text = normalize(materialize(row, cache, download))
        require(digest(text.encode()) == row["text_sha256"], "Historical text hash mismatch")
        sources[key] = text
        for article in articles(key, text):
            indexed[article["provision_id"]] = article
    edges = list(amendment_targets(sources["61-2020-ND-CP"]))
    for edge in edges:
        article, _, clause = edge["target"].partition("_K")
        target = indexed[article]
        if clause:
            span = sources["28-2015-ND-CP"][target["start"] : target["end"]]
            require(re.search(rf"(?m)^{clause}\. ", span), "Missing repeal target")
    output.mkdir(parents=True, exist_ok=True)
    for key, text in sources.items():
        (output / f"{key}.txt").write_bytes(text.encode())
    report = dict(
        articles=list(indexed.values()),
        links=edges,
        retrieval_eligible=False,
        expiry_references=[
            "374-2025-ND-CP_D45_K1",
            "374-2025-ND-CP_D45_K2_da",
            "374-2025-ND-CP_D45_K2_db",
        ],
    )
    (output / "index.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    return {"articles": len(indexed), "links": len(edges)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--cache", type=Path, default=Path("outputs/day9"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/day9/history"))
    args = parser.parse_args()
    print(build(args.cache, args.output, args.download))
