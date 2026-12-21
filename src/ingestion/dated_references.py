"""Date-aware reading links over the pinned D8 graph. Links are never evidence IDs."""

import csv
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path

from src.ingestion.amendments import (
    CHANGE,
    END,
    POINT,
    CONSOLIDATED,
    REPLACEMENTS,
    STARTS,
    STOPS,
    OCR_CHANGE,
    held,
    VBHN,
    VBHN_URL,
)
from src.ingestion.reference_graph import ReferenceGraph
from src.ingestion.reference_reviews import BASELINE, through
from src.ingestion.review_references import table, unique

REVIEWED_THROUGH = BASELINE
BH_END = "2025-07-01"
# Character offsets in the selected edition, never carried over from an older PDF.
EDITION_OFFSETS = {
    ("20-VBHN-2022", "D6_K1"): 13215,
    ("20-VBHN-2022", "D62"): 126733,
    ("20-VBHN-2022", "D62_K3"): 128614,
    ("20-VBHN-2022", "D66"): 138384,
    ("20-VBHN-2022", "D68"): 141001,
    ("171-VBHN-2026", "D6_K1"): 16906,
    ("171-VBHN-2026", "D62"): 85386,
    ("171-VBHN-2026", "D62_K3"): 87362,
    ("08-BNV-2026", "D20"): 35659,
    ("08-BNV-2026", "D20_K2_db"): 38684,
    ("45-2019-QH14_D219_K1_db_v1", "D55"): 46,
}
REPEALS = {
    "84-2015-QH13_D92_K2_v1",
    "158-2025-ND-CP_D44_K2_dc_v1",
    "158-2025-ND-CP_D44_K2_dd_v1",
    "158-2025-ND-CP_D43_K2_db_v1",
    "45-2019-QH14_D219_K2_db_v1",
    "293-2025-ND-CP_D5_K3_v1",
    "41-2024-QH15_D139_K3_v1",
}


@dataclass(frozen=True)
class ReadingLink:
    source: str
    target: str
    position: int
    when: date
    role: str
    status: str
    edition: str
    url: str
    start: date | None
    stop: date | None
    basis: str
    offset: int | None
    related_urls: tuple[str, ...] = ()


@dataclass(frozen=True)
class Window:
    edition: str
    basis: str
    start: str = ""
    stop: str = ""
    role: str = "reference"


def windows(edge):
    """Use the occurrence as well as the target. A repeal and a citation can share a PID."""
    src, pid = edge["source_version_id"], edge["target_provision_id"]
    doc, section = pid.split("_", 1)
    anchor = edge["locator"]["source"]
    if src in REPEALS:
        return (Window(anchor, src, role="repeal"),)
    if src.startswith("158-2025-ND-CP_D34_"):
        return (Window(anchor, src, role="exclusion"),)
    if edge["review_decision"] == "historical_title":
        return (Window(anchor, src, role="title"),)
    if src.startswith(("158-2025-ND-CP_D39_", "158-2025-ND-CP_D31_K2_")):
        return (Window(anchor, src, role="history"),)
    if edge["review_decision"] == "amendment_target" or doc == "212-2025-ND-CP":
        # This is an operation on another text, not an instruction to read its old wording.
        return (Window(src, src, role="amendment"),)
    if doc == "58-2014-QH13":
        basis = "58/2014 Đ124 + 41/2024 Đ140"
        if section == "D55" or section.startswith("D54_"):
            edition = "45-2019-QH14_D219_K1_db_v1" if section == "D55" else anchor
            return (Window(edition, basis + " + 45/2019 Đ219-220", "2021-01-01", BH_END),)
        start = "2018-01-01" if section == "D2_K1_db" else "2016-01-01"
        return (Window(anchor, basis, start, BH_END),)
    if doc == "15-2012-QH13":
        if section in {"D6_K1", "D62", "D62_K3"}:
            return (
                Window("20-VBHN-2022", "67/2020 Đ1 + 88/2025 Đ1", "2022-01-01", BH_END),
                Window("171-VBHN-2026", "88/2025 Đ1 (khoản 1, 12, 28)", BH_END),
            )
        if section in {"D66", "D68"}:
            return (Window("20-VBHN-2022", "67/2020 Đ1 (khoản 34, 72)", "2022-01-01"),)
        if section == "D18a":
            return (Window(anchor, "88/2025 Đ1", BH_END),)
        return (Window(anchor, "171-VBHN-2026", "2013-07-01"),)
    if doc == "112-2021-ND-CP":
        return (
            Window(anchor, "112/2021 + 372/2025 Đ1 K12", "2021-12-10", "2026-01-01"),
            Window("08-BNV-2026", "372/2025 Đ1 K12", "2026-01-01"),
        )
    if doc == "105-2020-ND-CP" and section == "D8":
        return (
            Window(anchor, "105/2020 + 104/2022 Đ4", "2020-11-01", "2023-01-01"),
            Window("104-2022-ND-CP", "105/2020 Đ8 + 104/2022 Đ4 K2", "2023-01-01", BH_END),
            Window("142-2025-ND-CP", "105/2020 Đ8 + 104/2022 Đ4 K2 + 142/2025 Đ7 K2", BH_END),
        )
    if doc == "105-2020-ND-CP" and section == "D10":
        return (
            Window(anchor, "105/2020 Đ10", "2020-11-01", BH_END),
            Window("142-2025-ND-CP", "105/2020 Đ10 + 142/2025 Đ7 K3", BH_END),
        )
    rules = {
        "69-2020-QH14": ("2022-01-01", "", "14-VBHN-2023 + 145-VBHN-2026"),
        "50-2024-QH15": (BH_END, "", "90-VBHN-2025 + 97/2025 Đ2"),
        "233-2025-ND-CP": ("2025-08-26", "", "233/2025 (áp dụng từ 01/07/2025)"),
        "219-2025-ND-CP": ("2025-08-07", "2026-12-05", "393/2026 Đ35-36"),
        "58-2010-QH12": ("2012-01-01", "2026-07-01", "129/2025 Đ43"),
        "105-2020-ND-CP": ("2020-11-01", "", "105/2020 + 104/2022 + 443/2026"),
        "118-2021-ND-CP": ("2022-01-01", "", "1651-BTP-2025 + 190/2025"),
        "51-2024-QH15": (BH_END, "", "51/2024 Đ1 K27 + Đ3"),
        "25-2008-QH12": (BH_END, "", "51/2024 Đ1 K27 + Đ3"),
        "52-2014-QH13": ("2015-01-01", "", "121-VBHN-2025 Đ96"),
        "43-2019-QH14": ("2020-07-01", "", "43/2019 + 123/2025"),
        "101-2015-QH13": ("2018-01-01", "", "172-VBHN-2026 Đ328 K5"),
        "58-2020-ND-CP": ("2020-07-15", "", "58/2020 Đ5 + 158/2025 Đ43 K2"),
    }
    start, stop, basis = rules[doc]
    return (Window(anchor, basis, start, stop),)


def portals(rows):
    for day, expected in (
        (8, "8b56f64e2b09b77387f903e4a54feeff7c072254d31abb30341e807bb9456ede"),
        (20, "5eb2f7e3883856d3ab088475a43ba53d49e01957dd746c7ab577db2add933b49"),
    ):
        data = Path(f"docs/reference_sources_d{day}.csv").read_bytes()
        if sha256(data.replace(b"\r\n", b"\n")).hexdigest() != expected:
            raise ValueError("Changed reference source catalogue")
    with Path("docs/reference_sources_d20.csv").open(encoding="utf8", newline="") as stream:
        sources = unique(list(csv.DictReader(stream)), "document")
    urls = {key: row["portal"] for key, row in sources.items()}
    for row in table("sources"):
        if urls.setdefault(row["document"], row["portal"]) != row["portal"]:
            raise ValueError("Conflicting source URLs")
    urls.update({row["version_id"]: row["source_url"] for row in rows})
    return urls


def related_editions(edition, pid):
    if edition not in {"104-2022-ND-CP", "142-2025-ND-CP"}:
        return ()
    if edition == "142-2025-ND-CP" and pid.endswith("_D8"):
        return ("105-2020-ND-CP", "104-2022-ND-CP")
    return ("105-2020-ND-CP",)


def cutoff(edition, pid):
    return min(through(key) for key in (edition, *related_editions(edition, pid)))


def reading(edge, when, urls):
    """A gap, expired link or unreviewed future must not select the nearest edition."""
    src, pid = edge["source_version_id"], edge["target_provision_id"]
    if pid in CONSOLIDATED and when >= CONSOLIDATED[pid][0] and "locator" not in edge:
        start, offset, basis = CONSOLIDATED[pid]
        selected = when <= through(VBHN)
        return ReadingLink(
            src,
            pid,
            edge["normalized_start"],
            when,
            "reference",
            "dated" if selected else "outside_review",
            VBHN if selected else "",
            VBHN_URL if selected else "",
            start,
            None,
            basis,
            offset if selected else None,
        )
    if REPLACEMENTS.get(pid + "_v1") == src:
        choices = (
            Window(
                src,
                "41/2024 Đ139-140 + 74/2025 Đ54-55" if pid == POINT else "41/2024 Đ139 K1 + Đ140",
                CHANGE.isoformat(),
                END.isoformat() if pid == POINT else "",
                "amendment",
            ),
        )
    else:
        choices = windows(edge)
    key = when.isoformat()
    hits = [w for w in choices if w.start <= key and (not w.stop or key < w.stop)]
    if len(hits) > 1:
        raise ValueError("Overlapping reference windows")
    if hits:
        w = hits[0]
        status = "dated" if w.role == "reference" else w.role
        if w.role == "reference" and when > cutoff(w.edition, pid):
            status = "outside_review"
    elif key < choices[0].start:
        w, status = choices[0], "not_yet_effective"
    elif choices[-1].stop and key >= choices[-1].stop:
        w, status = choices[-1], "expired"
    else:
        raise ValueError("Missing reference window")
    locator = edge.get("locator", {})
    selected = status not in {"expired", "not_yet_effective", "outside_review"}
    edition = w.edition if selected else ""
    related = [urls[k] for k in related_editions(edition, pid)]
    return ReadingLink(
        src,
        pid,
        edge["normalized_start"],
        when,
        w.role,
        status,
        edition,
        urls[edition] if edition else "",
        date.fromisoformat(w.start) if w.start else None,
        date.fromisoformat(w.stop) if w.stop else None,
        w.basis,
        int(locator["offset"])
        if edition and edition == locator.get("source")
        else EDITION_OFFSETS.get((edition, pid.split("_", 1)[1])),
        tuple(related),
    )


class DatedGraph(ReferenceGraph):
    """Preserve the v1 node set and keep reading links separate from verified citations."""

    def __init__(self, nodes, edges):
        super().__init__(nodes, edges)
        self.urls = {}

    def effective(self, vid, when):
        if vid in STARTS and when < STARTS[vid]:
            return False
        if vid in STOPS and when >= STOPS[vid]:
            return False
        if when >= OCR_CHANGE and held(vid):
            return False
        return super().effective(vid, when)

    def resolve(self, source_version_id, applicable_date, *, transitions=()):
        transitions = tuple(transitions)
        result = super().resolve(source_version_id, applicable_date, transitions=transitions)
        for edge in result:
            pid = edge["target_provision_id"]
            old = pid + "_v1"
            if edge["reason"] == "no_effective_version":
                if old in STARTS and applicable_date < STARTS[old]:
                    edge.update(resolve_status="withheld", reason="delayed_or_mixed_effect")
                    continue
                if applicable_date >= OCR_CHANGE and held(old):
                    edge.update(resolve_status="withheld", reason="pending_ocr_amendment")
                    continue
            special = REPLACEMENTS.get(old) == source_version_id or (
                pid in CONSOLIDATED
                and applicable_date >= CONSOLIDATED[pid][0]
                and edge["reason"] == "no_effective_version"
            )
            if not special and edge["resolve_status"] != "located":
                continue
            if edge["reason"] == "source_outside_interval":
                continue
            if any(
                rule.source_version_id == source_version_id
                and rule.target_provision_id == edge["target_provision_id"]
                for rule in transitions
            ):
                edge.update(
                    resolve_status="unresolved",
                    reason="external_transition_requires_review",
                    target_version_id=None,
                )
                continue
            link = reading(edge, applicable_date, self.urls)
            edge.update(
                resolve_status="review_only",
                reason=link.status,
                target_version_id=None,
                reading_link=link,
            )
        return result
