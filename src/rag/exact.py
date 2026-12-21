"""Resolve a single Vietnamese legal reference against dated corpus metadata."""

from dataclasses import dataclass
from datetime import date
import re
import unicodedata

from src.ingestion.amendments import (
    CHANGE,
    CONSOLIDATED,
    END,
    OCR_CHANGE,
    REPLACEMENTS,
    STARTS,
    VBHN,
    VBHN_URL,
    held,
)
from src.ingestion.chunker import provision_id
from src.ingestion.reference_reviews import through as review_through
from src.rag.bm25 import DOCUMENT, bounds, interval, normalize


@dataclass(frozen=True)
class Lookup:
    status: str
    chunks: tuple[dict, ...] = ()
    documents: tuple[str, ...] = ()
    reason: str = ""
    review_url: str = ""


_NAMES = {
    "bộ luật lao động": {"2019": "45/2019/QH14"},
    "luật bảo hiểm xã hội": {"2024": "41/2024/QH15"},
    "luật việc làm": {"2013": "38/2013/QH13", "2025": "74/2025/QH15"},
    "luật an toàn vệ sinh lao động": {"2015": "84/2015/QH13"},
}
_NAME = re.compile(r"\b(" + "|".join(_NAMES) + r")(?: (?:năm )?(\d{4}))?\b")
_LEVELS = {
    "Điều": r"\d+[a-zđ]?",
    "Khoản": r"\d+[a-zđ]?",
    "Điểm": r"[a-zđ]",
}


def validate_request(text, when):
    if not isinstance(text, str) or not text.strip() or type(when) is not date:
        raise ValueError("Non-empty query and applicable date required")


def _document_keys(text):
    numbers = {normalize(m[0]) for m in DOCUMENT.finditer(text)}
    if re.search(r"\b\d{1,4}\s*[/–-]\s*\d{4}\s*[/–-]\s*[a-zđ]", DOCUMENT.sub(" ", text)):
        raise ValueError("invalid_document")
    if len(numbers) > 1:
        raise ValueError("multiple_documents")
    names = _NAME.findall(normalize(text))
    for name, year in names:
        choices = {normalize(v) for y, v in _NAMES[name].items() if not year or year == y}
        if not choices:
            raise ValueError("unknown_edition")
        if numbers and not numbers.intersection(choices):
            raise ValueError("conflicting_documents")
        numbers = numbers.intersection(choices) if numbers else choices
    return numbers


def _path(text):
    text = re.sub(r"\bđ\.\s*(?=\d)", "điều ", text)
    text = re.sub(r"\bk\.\s*(?=\d)", "khoản ", text)
    text = re.sub(
        r"\bđiều\s*(\d+[a-zđ]?)\.(\d+[a-zđ]?)(?:\.([a-zđ]))?\b",
        lambda m: f"điều {m[1]} khoản {m[2]}" + (f" điểm {m[3]}" if m[3] else ""),
        text,
    )
    if re.search(r"\b(?:điều|khoản)\s*\d+[a-zđ]?\.\w", text):
        raise ValueError("invalid_level")
    labels = []
    for level, pattern in _LEVELS.items():
        found = re.findall(rf"\b{level}\s*({pattern})\b", text, re.I)
        if not found and re.search(rf"\b{level}\b", text, re.I):
            raise ValueError("invalid_level")
        if len(set(found)) > 1 or re.search(
            rf"\b{level}\s*{pattern}\b\s*(?:,|/|–|-|và|hoặc|đến)\s*{pattern}\b", text, re.I
        ):
            raise ValueError("multiple_provisions")
        if found:
            labels.append(f"{level} {found[0]}")
    if labels and not labels[0].startswith("Điều "):
        raise ValueError("missing_article")
    return labels


def lookup(rows, text: str, when: date, *, through=None) -> Lookup:
    """Return the entire matching subtree in source order, without a relevance cutoff."""
    validate_request(text, when)
    text = unicodedata.normalize("NFC", text).casefold()
    try:
        documents = _document_keys(text)
        labels = _path(DOCUMENT.sub(" ", text))
    except ValueError as error:
        return Lookup("clarify", reason=str(error))
    if not documents and not labels:
        return Lookup("clarify", reason="missing_reference")
    first, last = bounds(when, through)

    def consolidated():
        if last > review_through(VBHN).toordinal():
            return Lookup("review", reason="outside_review")
        return Lookup("review", reason="consolidated_only", review_url=VBHN_URL)

    # Keep the amending text under its true citation, including for subtree lookup.
    amended = last >= CHANGE.toordinal()
    replacement = {}
    matches = {}
    numbers = {}
    for row in rows:
        if amended and row.get("version_id") in REPLACEMENTS.values():
            replacement.setdefault(row["version_id"], []).append(row)
        number = row["doc_number"]
        if number not in numbers:
            numbers[number] = normalize(number)
        if documents and numbers[number] not in documents:
            continue
        start, stop = interval(row)
        if start <= first and last < stop:
            matches.setdefault(number, []).append(row)

    if not documents or len(matches) > 1:
        candidates = []
        for number, group in matches.items():
            if labels:
                article = provision_id(number, labels[:1])
                if not any(r["provision_id"] == article for r in group):
                    continue
            candidates.append(number)
        candidates = tuple(sorted(candidates))
        return Lookup("clarify", documents=candidates, reason="specify_document")
    if not matches:
        return Lookup("not_found", reason="unknown_or_inactive_document")
    number, group = next(iter(matches.items()))
    if labels:
        target = provision_id(number, labels)
        if target == "45-2019-QH14_D154_K8a" and when >= END:
            return consolidated()
        selected = [
            r
            for r in group
            if r["provision_id"] == target or r["provision_id"].startswith(target + "_")
        ]
        if not selected:
            if len(labels) == 2 and labels[-1].startswith("Điểm "):
                return Lookup("clarify", documents=(number,), reason="specify_clause")
            return Lookup("not_found", reason="missing_provision")
        group = selected
    group.sort(key=lambda r: (r["start"], r["chunk_id"]))
    result = []
    sources = [number]
    for row in group:
        vid = row.get("version_id", "")
        if last >= OCR_CHANGE.toordinal() and held(vid):
            return Lookup("review", reason="pending_ocr_amendment")
        if vid in STARTS and when < STARTS[vid]:
            if last >= STARTS[vid].toordinal():
                return Lookup("clarify", reason="split_amendment_interval")
            return Lookup("review", reason="delayed_or_mixed_effect")
        if vid in REPLACEMENTS and amended:
            if when < CHANGE:
                return Lookup("clarify", reason="split_amendment_interval")
            parts = replacement.get(REPLACEMENTS[vid], [])
            if len(parts) != 1 or not (
                interval(parts[0])[0] <= first <= last < interval(parts[0])[1]
            ):
                return Lookup("not_found", reason="missing_amendment")
            row = parts[0]
            if row["doc_number"] not in sources:
                sources.append(row["doc_number"])
        pid = row["provision_id"]
        if pid == "45-2019-QH14_D154":
            pid += "_K8a"
        if pid in CONSOLIDATED and last >= CONSOLIDATED[pid][0].toordinal():
            if when < CONSOLIDATED[pid][0]:
                return Lookup("clarify", reason="split_amendment_interval")
            return consolidated()
        result.append(row)
    return Lookup("found", tuple(result), tuple(sources), "amended_by" if len(sources) > 1 else "")
