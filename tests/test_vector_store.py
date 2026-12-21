from datetime import date, datetime
import unicodedata

import numpy as np
import pytest

from src.rag import bm25, dense
from src.rag.vector_store import VectorStore, rank

DAY = date(2026, 1, 1)
LAW = "45/2019/QH14"
UNIT = np.ones(1024, dtype=np.float32) / 32


def row(cid, suffix, pos=0, doc=LAW, start="2021-01-01", stop=None):
    return dict(
        doc_number=doc,
        chunk_id=cid,
        version_id=cid + "_v1",
        provision_id=doc.replace("/", "-").replace("Đ", "D") + "_" + suffix,
        start=pos,
        valid_from=start,
        valid_to=stop,
    )


@pytest.fixture
def store():
    rows = [
        row("a", "D35"),
        row("b", "D35_K1", 1),
        row("c2", "D35_K1_db", 3),
        row("c", "D35_K1_db", 2),
        row("d", "D35_K1_dd", 4),
        row("đ", "D35_K1_ddd", 5),
        row("e", "D35_K10", 6),
        row("f", "D350", 7),
        row("g", "D12a_da", 8),
        row("old", "D35", doc="38/2013/QH13", stop=DAY.isoformat()),
        row("new", "D35", doc="74/2025/QH15", start=DAY.isoformat()),
        row("decree", "D35", doc="145/2020/NĐ-CP"),
        row("old_clause", "D35_K1_db", 2, stop=DAY.isoformat()),
    ]
    rows[3]["valid_from"] = rows[2]["valid_from"] = DAY.isoformat()
    rows[3]["version_id"] = rows[2]["version_id"]
    return VectorStore(rows=rows, encoder=lambda _: UNIT, client=object())


@pytest.mark.parametrize(
    "citation",
    [
        "điểm b khoản 1 Điều 35 BLLĐ 2019",
        "45-2019-QH14 Điều 35, khoản 1, điểm b",
        "ĐIỂM B K.1 Đ.35 Bộ luật Lao động",
        "Điều 35.1.b số 45 / 2019 / QH14",
        unicodedata.normalize("NFD", "Điều 35 khoản 1 điểm b BLLĐ2019"),
    ],
)
def test_exact_all_pieces(store, citation):
    result = store.lookup(citation, DAY)
    assert result.status == "found"
    assert [c["chunk_id"] for c in result.chunks] == ["c", "c2"]
    old = store.lookup(citation, date(2025, 12, 31))
    assert [c["chunk_id"] for c in old.chunks] == ["old_clause"]


def test_subtrees_and_component_boundaries(store):
    def ids(ref):
        return [c["chunk_id"] for c in store.lookup(ref, DAY).chunks]

    assert ids("BLLĐ Điều 35") == ["a", "b", "c", "c2", "d", "đ", "e"]
    assert ids("BLLĐ Điều 35 khoản 1") == ["b", "c", "c2", "d", "đ"]
    assert ids("BLLĐ Điều 35 khoản 1 điểm d") == ["d"]
    assert ids("BLLĐ Điều 35 khoản 1 điểm đ") == ["đ"]
    assert ids("Điểm a Điều 12a BLLĐ") == ["g"]
    assert ids("145–2020–ND-CP") == ["decree"]
    assert ids("Luật Việc làm Điều 35") == ["new"]


@pytest.mark.parametrize(
    "citation",
    [
        "khoản 1 BLLĐ",
        "điểm b Điều 35 BLLĐ",
        "Điều 35 và 36 BLLĐ",
        "Điều 35, 36 BLLĐ",
        "Điều 35 BLLĐ 2012",
        "Điều 35 khoản 1 và khoản 10 BLLĐ",
        "Điều 35 45/2019/QH14 74/2025/QH15",
        "Điều 35 BLLĐ 74/2025/QH15",
        "Điều 35 BLLĐ 45/2019/XYZ",
        "khoản x Điều 35 BLLĐ",
        "tăng ca",
    ],
)
def test_ambiguous_no_guess(store, citation):
    result = store.lookup(citation, DAY)
    assert result.status == "clarify" and not result.chunks


def test_candidates_and_boundaries(store):
    result = store.lookup("Điều 35", DAY)
    assert result.status == "clarify"
    assert set(result.documents) == {LAW, "74/2025/QH15", "145/2020/NĐ-CP"}
    for text in ["Điều 35 Luật Việc làm 2013", "999/2025/NĐ-CP", "Điều 36 BLLĐ"]:
        assert store.lookup(text, DAY).status == "not_found"


def test_rrf_first_vote_scale_and_stable_ties():
    lists = {
        "b": [("a", "a1", 1000), ("a", "a1", 800), ("c", "c1", 0.1)],
        "d": [("b", "b1", 0.99), ("c", "c1", 0.8)],
    }
    items = rank(lists, hybrid=True)
    assert [item[0] for item in items] == ["c", "a", "b"]
    assert items[0][2] == pytest.approx(2 / 62)
    assert items[1][2] == pytest.approx(1 / 61)
    assert items[1][4] == {"b": 1000}
    assert rank(dict(reversed(lists.items())), hybrid=True) == items
    assert rank({"a": []}, hybrid=True) == []


def test_modes_and_rewrite(store, monkeypatch):
    calls = []

    def lexical(query, when, variant, limit):
        calls.append(("b", query, when, variant, limit))
        return [("a", "a_v1", 9), ("b", "b_v1", 3)]

    def semantic(client, name, vector, when, limit):
        assert client is store.client and name == store.config.collection_name
        assert np.array_equal(vector, UNIT)
        calls.append(("d", when, limit))
        return [("b", "b_v1", 0.7)]

    monkeypatch.setattr(bm25, "search", lexical)
    monkeypatch.setattr(dense, "search", semantic)
    assert store.search("q", DAY, "E1", limit=1)[0].score == 9
    assert store.search("q", DAY, "E2", limit=1)[0].score == 0.7
    assert calls == [("b", "q", DAY, "whitespace", 1), ("d", DAY, 1)]
    hits = store.search("q", DAY, limit=1, rewritten="r")
    assert len(hits) == 1 and hits[0].chunk["chunk_id"] == "b"
    assert len(hits[0].ranks) == 4
    assert calls[2:] == [
        ("b", "q", DAY, "whitespace", 40),
        ("d", DAY, 40),
        ("b", "r", DAY, "whitespace", 40),
        ("d", DAY, 40),
    ]
    assert len(store.search("q", DAY, rewritten="q")[0].ranks) == 2


@pytest.mark.parametrize("pair", [("old", "old_v1"), ("x", "x_v1"), ("a", "a_v2")])
def test_stale_index_fails_closed(store, monkeypatch, pair):
    monkeypatch.setattr(bm25, "search", lambda *args: [(*pair, 1)])
    with pytest.raises(ValueError):
        store.search("q", DAY, "E1")


@pytest.mark.parametrize("vector", [np.zeros(1024), np.ones(512), np.full(1024, np.nan)])
def test_invalid_vector(store, vector):
    store.encoder = lambda _: vector
    with pytest.raises(ValueError):
        store.search("q", DAY, "E2")


def test_input_checks(store):
    for text, when in [(" ", DAY), ("q", None), ("q", datetime(2026, 1, 1))]:
        with pytest.raises(ValueError):
            store.search(text, when)
        with pytest.raises(ValueError):
            store.lookup(text, when)
    for kwargs in [{"mode": "E4"}, {"limit": 0}, {"limit": True}]:
        with pytest.raises(ValueError):
            store.search("q", DAY, **kwargs)
