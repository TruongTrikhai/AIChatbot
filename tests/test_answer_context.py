from datetime import date

import pytest

from src.rag.answer_context import Library
from src.training import answer_content, answer_refine, calc_fresh

DAY = date(2026, 12, 26)


def row(pid, start, text, doc="45/2019/QH14", version=1, valid_to=None):
    return dict(
        chunk_id=f"{pid}_v{version}_c01", provision_id=pid, start=start, verbatim_text=text,
        doc_number=doc, doc_title="Bộ luật Lao động 2019 (gốc)", valid_from="2021-01-01",
        valid_to=valid_to, hierarchy_path=["Chương I", "Điều 113", "Khoản 1"],
    )


ROWS = [
    row("L_D113", 0, "Điều 113. Nghỉ hằng năm"),
    row("L_D113_K1", 10, "1. Được nghỉ như sau:"),
    row("L_D113_K1_da", 20, "a) 12 ngày"),
    row("L_D113_K1_db", 30, "b) 14 ngày"),
    row("L_D113_K2", 40, "2. Làm chưa đủ 12 tháng"),
    row("L_D113_K1_dc", 35, "c) cũ", valid_to="2024-01-01"),
    row("P_D9_K1", 0, "1. Phạt tiền", doc="283/2026/NĐ-CP"),
]
CHUNKS = {r["chunk_id"]: r for r in ROWS}


def words(text):
    return len(text.split())


def test_point_brings_its_clause_but_not_other_clauses():
    library = Library(CHUNKS)
    ids = library.select(["L_D113_K1_db_v1_c01"], "Tôi có mấy ngày?", DAY, words, 100)
    assert library.render(ids) == (
        "[Bộ luật Lao động 2019, Điều 113]\nĐiều 113. Nghỉ hằng năm\n"
        "1. Được nghỉ như sau:\na) 12 ngày\nb) 14 ngày"
    )


def test_short_article_is_whole_and_budget_is_kept():
    library = Library(CHUNKS)
    assert len(library.select(["L_D113_K1_db_v1_c01"], "Mấy ngày?", DAY, words, 100, 50)) == 5
    assert library.select(["L_D113_K1_db_v1_c01"], "Mấy ngày?", DAY, words, 3) == ["L_D113_K1_db_v1_c01"]
    assert library.select(["L_D113_K1_db_v1_c01"], "Mấy ngày?", DAY, words, 2) == []


@pytest.mark.parametrize("question,shown", [("Công ty bị phạt bao nhiêu?", 1), ("Có đúng không?", 0)])
def test_penalty_decree_needs_a_question_about_fines(question, shown):
    assert len(Library(CHUNKS).select(["P_D9_K1_v1_c01"], question, DAY, words, 100)) == shown


def test_split_hides_the_quoted_basis():
    assert answer_content.split("Căn cứ: Điều 1.\nTrả lời: Có.") == ("Có.", "Điều 1.")
    assert answer_content.split("Có.") == ("Có.", "")


def test_expected_amounts():
    assert calc_fresh.expected("12*7/12") == 7
    assert calc_fresh.expected("14+2") == 16


class NoCalculator:
    def calculate(self, *_, **__):
        raise AssertionError("must not run")


@pytest.mark.parametrize(
    "want,action,missing,expected",
    [
        ("khac", "answer", (), "answer"),
        ("tinh_lam_them", "clarify", ("event_date",), "clarify"),
        ("tinh_lam_them", "calculate", (), "clarify"),
    ],
)
def test_settle_never_calculates_without_inputs(want, action, missing, expected):
    from src.rag import calc_routing
    from src.rag.query_router import QueryRouter

    q = "Tính giúp tôi tiền làm thêm 3 giờ."
    got, _ = calc_routing.settle(q, want, action, DAY, DAY, QueryRouter().route(q, DAY), NoCalculator(), missing)
    assert got == expected


def test_locked_files_are_unchanged():
    assert len(calc_fresh.load()) == 50
    assert len(answer_content.load()) == 42
    assert len(answer_content.load(answer_content.FINAL, answer_content.FINAL_LOCK)) == 58
    assert len(answer_refine.load()) == 83


def test_new_prompts_replace_only_the_line_on_exceptions():
    for text in answer_refine.PROMPTS.values():
        assert answer_refine.OLD in answer_content.DIRECT and answer_refine.OLD not in text
        assert answer_refine.PLAIN in text
        assert text.endswith(answer_content.DIRECT.split(answer_refine.OLD)[1])


def test_production_uses_the_adopted_prompt_and_length():
    from src.rag import answer_writer

    assert answer_writer.DIRECT == answer_refine.PROMPTS["check"]
    assert (answer_writer.BUDGET, answer_writer.WHOLE) == answer_refine.SIZES["wide"]
    assert answer_writer.BUDGET + answer_writer.MAX_NEW < answer_writer.CONTEXT - 1000
