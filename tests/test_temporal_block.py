from datetime import date
from types import SimpleNamespace

import pytest

from src.utils.check_temporal import check_date, gaps


class Manifest:
    documents = [
        SimpleNamespace(
            role="upcoming",
            doc_number="123/2025/NĐ-CP",
            issued_date=date(2025, 12, 1),
            valid_from=date(2026, 1, 1),
            supersedes="old",
            topics=["leave"],
        )
    ]

    def check_topic_coverage(self, topic, when):
        return True, None

    def get_effective_documents(self, when, topic):
        return [SimpleNamespace(doc_number="old")]


@pytest.fixture
def sample():
    return dict(
        temporal_regime="upcoming_not_effective",
        query_text="123/2025/NĐ-CP",
        expected_action="answer",
        split="unassigned",
        required_missing_facts=[],
        notes="date checked",
        event_start=None,
        event_end=None,
        expected_calculation=None,
        abstain_reason_code=None,
        escalate_reason=None,
        out_of_scope_domain=None,
        applicable_date="2025-12-01",
        query_date="2025-12-01",
        event_date=None,
        topic="leave",
        secondary_topics=[],
        is_multi_topic=False,
        required_evidence_sets=[["v"]],
        supporting_version_ids=[],
    )


def test_future_effective_boundaries(sample):
    nodes = {"v": dict(doc_number="old")}
    check_date(sample, Manifest(), nodes, None)
    with pytest.raises(ValueError):
        check_date(dict(sample, query_text="1123/2025/NĐ-CP"), Manifest(), nodes, None)
    for day in ("2025-11-30", "2026-01-01"):
        with pytest.raises(ValueError):
            check_date(dict(sample, applicable_date=day, event_date=day), Manifest(), nodes, None)
    with pytest.raises(ValueError):
        check_date(sample, Manifest(), {"v": dict(doc_number="123/2025/NĐ-CP")}, None)


def test_every_alternative_requires_transition(sample):
    sample["temporal_regime"] = "transitional"
    nodes = {vid: dict(doc_number="old", provision_id=vid) for vid in ("v", "w")}
    graph = SimpleNamespace(nodes={"v": dict(transition=True), "w": dict(transition=False)})
    check_date(sample, Manifest(), nodes, graph)
    sample["required_evidence_sets"].append(["w"])
    with pytest.raises(ValueError):
        check_date(sample, Manifest(), nodes, graph)


def test_pool_floors_account_for_both_standard_splits():
    floor = {"topic": {"leave": 1, "termination": 2}}
    assert gaps([{"topic": "leave"}], floor, 2) == {"topic": {"leave": 1, "termination": 4}}
