"""Synthetic dates for the D9 employment insurance block."""

import pytest

from src.ingestion.legal_parser import StructureError
from src.ingestion.unemployment_history import amendment_targets, articles
from src.utils.check_contract_block import check, validate


def block(number, article, point=False):
    return dict(
        kind="point" if point else "clause",
        doc_number=number,
        needs_review=False,
        hierarchy_path=[f"Điều {article}", "Khoản 1"] + (["Điểm a"] if point else []),
    )


OLD = "38-2013-QH13_D50_K1_v1"
NEW = "74-2025-QH15_D38_K1_v1"
POINT = "74-2025-QH15_D38_K1_da_v1"


def evaluate(when, regime, ids):
    row = dict(
        sample_id="X",
        scenario_group_id="G",
        paraphrase_family_id="F",
        split="unassigned",
        annotator="fixture",
        review_status="draft",
        pilot_only=False,
        topic="unemployment_insurance",
        query_text="Tình huống giả lập",
        reference_answer="Mẫu",
        query_date="2026-12-20",
        event_date=when,
        applicable_date=when,
        temporal_regime=regime,
        difficulty="easy",
        evidence_cardinality="multi" if len(ids) > 1 else "single" if ids else "none",
        expected_action="answer" if ids else "abstain",
        required_missing_facts=[],
        required_evidence_sets=[ids] if ids else [],
        abstain_reason_code=None if ids else "out_of_temporal_coverage",
    )
    blocks = [block("38/2013/QH13", 50), block("74/2025/QH15", 38), block("74/2025/QH15", 38, True)]
    return validate([row], [], blocks, topic="unemployment_insurance")


def test_unemployment_date_boundaries():
    assert evaluate("2014-12-31", "out_of_coverage", [])["expected_action"] == {"abstain": 1}
    for day in ("2015-01-01", "2025-12-31"):
        assert evaluate(day, "historical", [OLD])["unique_evidence_ids"] == 1
    assert evaluate("2026-01-01", "current", [NEW, POINT])["unique_evidence_ids"] == 2


@pytest.mark.parametrize(
    "when,regime,refs",
    [
        ("2026-01-01", "current", [OLD]),
        ("2025-12-31", "historical", [NEW]),
        ("2025-12-31", "current", [OLD]),
        ("2014-12-31", "historical", [OLD]),
        ("2026-12-20", "current", [NEW, POINT.replace("da_", "db_")]),
    ],
)
def test_invalid_edition_or_point(when, regime, refs):
    with pytest.raises(ValueError):
        evaluate(when, regime, refs)


def test_requires_all_preceding_blocks():
    with pytest.raises(ValueError, match="D9"):
        check(None, None, None, unemployment_insurance="sixth")


def test_history_index_excludes_form_numbering():
    text = (
        "Điều 1. Mở đầu\nĐiều 2. Nội dung\nĐiều 3. 15 tháng 7 năm 2020\n"
        "Điều 4. Kết thúc\nTM. CHÍNH PHỦ\nPhụ lục\nĐiều 1. Nội dung biểu mẫu"
    )
    indexed = list(articles("61-2020-ND-CP", text))
    assert len(indexed) == 4 and all(not r["retrieval_eligible"] for r in indexed)
    assert text[indexed[-1]["start"] : indexed[-1]["end"]] == "Điều 4. Kết thúc"
    with pytest.raises(StructureError):
        list(articles("61-2020-ND-CP", text.replace("Điều 2.", "Điều 1.")))
    with pytest.raises(StructureError):
        list(amendment_targets(text))
