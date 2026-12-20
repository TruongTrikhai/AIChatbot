"""Split a prepared UTF-8 legal text into losslessly reassemblable, ordered spans.

Each record owns only the text before its first child. Its descendants share
the same path prefix, so a complete clause can be read without duplicating text.
Only a document-level effective interval is available at this stage.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import re
import unicodedata


LEVELS = ("part", "chapter", "section", "article", "clause", "point")
LABELS = ("Phần", "Chương", "Mục", "Điều", "Khoản", "Điểm")
_NUMBER = r"\d+[a-zđ]?"
_ROMAN = r"[IVXLCDM]+"
_PART = rf"(?:{_ROMAN}|{_NUMBER}|thứ\s+(?:nhất|hai|ba|tư|năm|sáu|bảy|tám|chín|mười(?:\s+(?:một|hai|ba|bốn|lăm|sáu|bảy|tám|chín))?))"
# Headings can have an inline title after punctuation. A wrapped reference
# such as "Chương IV của Nghị định này" is not a heading.
HEADINGS = [
    re.compile(rf"{word}\s+({num})(?:[.:\-–]\s*.*|\s+[A-ZÀ-ỸĐ0-9 ]+)?", re.I)
    for word, num in zip(LABELS[:3], (_PART, rf"{_ROMAN}|\d+", _NUMBER))
]
ARTICLE = re.compile(rf"Điều\s+({_NUMBER})(?:[.:](?!\d).*|\s+[-–]\s+.*|$)", re.I)
CLAUSE = re.compile(rf"(?:Khoản\s+)?(?:\(({_NUMBER})\)|({_NUMBER})[.)])(?=\s|$)", re.I)
POINT = re.compile(r"(?:Điểm\s+)?(?:\(([a-zđ])\)|([a-zđ])[.)])(?=\s|$)", re.I)
APPENDIX = re.compile(r"(?:Phụ lục|Phụ biểu)(?:\s+(?:[IVXLCDM]+|\d+))?(?:[.:]\s*.+)?", re.I)
SIGNATURE = re.compile(
    r"(?:Nơi nhận:|TM\.\s*CHÍNH PHỦ|CHỦ TỊCH QUỐC HỘI|VĂN PHÒNG QUỐC HỘI\s+XÁC THỰC"
    r"|(?:Bộ luật|Luật) này (?:đã )?được Quốc hội nước Cộng hòa)"
)


CONSOLIDATED_FOOTNOTES = {
    "Điều 59": "a)22",
    "Điều 61": "3.33",
    "Điều 139": "1.44",
    "Điều 154": "8a.55",
}


class StructureError(ValueError):
    """Unexpected numbering must be reviewed before the output can be used."""


@dataclass(frozen=True)
class Block:
    kind: str
    number: str | None
    hierarchy_path: tuple[str, ...]
    start: int
    end: int
    verbatim_text: str
    embedding_text: str | None


def _marker(line: str, in_article: bool) -> tuple[int, str] | None:
    for level, pattern in enumerate(HEADINGS):
        if match := pattern.fullmatch(line):
            num = match[1]
            tail = line[match.end(1) :]
            if tail.startswith(" ") and not tail.isupper():
                continue
            return level, num.upper() if num.isalpha() else num.lower()
    if match := ARTICLE.fullmatch(line):
        return 3, match[1].lower()
    if in_article:
        for level, pattern in ((4, CLAUSE), (5, POINT)):
            if match := pattern.match(line):
                return level, (match[1] or match[2]).lower()
    return None


def parse_legal_text(
    text: str,
    *,
    doc_number: str,
    valid_from: str | None = None,
    valid_to: str | None = None,
    reference_only: bool = False,
    article_only: bool = False,
) -> list[Block]:
    """Return nonoverlapping slices of text. Offsets count Unicode code points."""
    if not text.strip() or not doc_number.strip():
        raise StructureError("Missing source text or document number")
    path: dict[int, str] = {}
    markers = [(0, "preamble", None, ())]
    offset = 0
    quote_depth = 0
    straight_quote = False
    in_tail = False
    has_article = False
    for raw in text.splitlines(keepends=True):
        line = unicodedata.normalize("NFC", raw.strip())
        start = offset
        offset += len(raw)
        if not line:
            continue
        if quote_depth:
            quote_depth += line.count("“") - line.count("”")
            if quote_depth < 0:
                raise StructureError("Unbalanced amendment quotation")
            continue
        if straight_quote:
            straight_quote = line.count('"') % 2 == 0
            continue
        if line.startswith(("“", '"')) and _marker(line[1:].lstrip(), not article_only):
            if line.startswith("“"):
                quote_depth = line.count("“") - line.count("”")
            else:
                straight_quote = line.count('"') % 2 != 0
            continue
        if article_only:
            if has_article and line.startswith("Luật này được Quốc hội"):
                markers.append((start, "signature", None, ()))
                break
            if match := ARTICLE.fullmatch(line):
                num = match[1]
                markers.append((start, "article", num, (f"Điều {num}",)))
                has_article = True
            continue
        if has_article and APPENDIX.fullmatch(line):
            markers.append((start, "appendix", None, (line,)))
            in_tail = True
            continue
        if in_tail:
            continue
        if has_article and SIGNATURE.match(line):
            markers.append((start, "signature", None, ()))
            in_tail = True
            continue
        # The consolidated PDF's superscripts are doubled by Poppler, e.g.
        # "3.33" and "a)22Thành". Only normalize audited anchors for recognition.
        if reference_only and doc_number == "18/VBHN-VPQH":
            anchor = CONSOLIDATED_FOOTNOTES.get(path.get(3))
            if anchor and line.startswith(anchor):
                line = anchor[:-2] + " " + line[len(anchor) :]
        # Article 7 in the gazette has no space between the marker and text.
        if doc_number == "84/2015/QH13" and path.get(3) == "Điều 7" and line.startswith("1.Người "):
            line = "1. " + line[2:]
        marker = _marker(line, 3 in path)
        if marker is None:
            continue
        level, num = marker
        path = {k: v for k, v in path.items() if k < level}
        path[level] = f"{LABELS[level]} {num}"
        has_article |= level == 3
        markers.append((start, LEVELS[level], num, tuple(path.values())))
    if not has_article:
        raise StructureError("No articles")
    if (quote_depth or straight_quote) and not in_tail:
        raise StructureError("Unclosed quoted amendment")
    blocks = []
    headings = {}
    interval = f"Hiệu lực văn bản [{valid_from or '?'}, {valid_to or '…'})"
    for i, (start, kind, num, labels) in enumerate(markers):
        end = markers[i + 1][0] if i + 1 < len(markers) else len(text)
        if start == end:
            continue
        fragment = text[start:end]
        if kind in {"part", "chapter", "section"}:
            heading = " ".join(fragment.split())
            if headings.get(labels) == heading:
                kind = "continuation"
            headings[labels] = heading
        embed = None
        if not (reference_only or article_only) and kind in {"article", "clause", "point"}:
            header = " | ".join((doc_number, *labels, interval))
            embed = f"[{header}]\n{fragment}"
        blocks.append(Block(kind, num, labels, start, end, fragment, embed))
    return blocks


def validate_structure(
    blocks: list[Block], text: str, *, expected_articles: int | None = None
) -> dict[str, int]:
    """Reject gaps in the source, duplicates, or non-sequential main articles."""
    offset = 0
    last = 0
    suffix = ""
    counts = Counter()
    seen = set()
    active = {}
    headings = {}
    for block in blocks:
        if (
            block.start != offset
            or block.end <= offset
            or text[offset : block.end] != block.verbatim_text
        ):
            raise StructureError(f"Broken source span at {offset}")
        offset = block.end
        counts[block.kind] += 1
        # Rebuild the active parent chain independently of the stored paths.
        # A point may directly follow an article in an anomalous source.
        if block.kind in LEVELS or block.kind == "continuation":
            path = block.hierarchy_path
            if not path or not block.number:
                raise StructureError(f"Missing hierarchy at {block.start}")
            kind = block.kind
            if kind == "continuation":
                if headings.get(path) != " ".join(block.verbatim_text.split()):
                    raise StructureError(f"Unknown continuation: {path}")
                kind = LEVELS[LABELS.index(path[-1].split()[0])]
            level = LEVELS.index(kind)
            active = {k: v for k, v in active.items() if k < level}
            if level > 3 and 3 not in active:
                raise StructureError(f"Missing parent article at {block.start}")
            active[level] = f"{LABELS[level]} {block.number}"
            if tuple(active.values()) != path:
                raise StructureError(f"Incorrect hierarchy at {block.start}: {path}")
            if level < 3:
                headings[path] = " ".join(block.verbatim_text.split())
        elif block.kind in {"preamble", "appendix", "signature"}:
            active.clear()
        else:
            raise StructureError(f"Unexpected block type: {block.kind}")
        if block.kind in {"article", "clause", "point"}:
            if block.hierarchy_path in seen:
                raise StructureError(f"Duplicate path: {block.hierarchy_path}")
            seen.add(block.hierarchy_path)
        if block.kind == "article":
            match = re.fullmatch(r"(\d+)([a-zđ]?)", block.number or "")
            if not match:
                raise StructureError("Bad article marker")
            n, extra = int(match[1]), match[2]
            if (extra and (not last or n != last or extra <= suffix)) or (
                not extra and n != last + 1
            ):
                raise StructureError(f"Unexpected article {block.number} after {last}{suffix}")
            last, suffix = n, extra
    if not last or offset != len(text):
        raise StructureError("Incomplete document")
    if expected_articles is not None and counts["article"] != expected_articles:
        raise StructureError(f"Expected {expected_articles} articles, got {counts['article']}")
    return dict(counts)


def numbering_warnings(blocks: list[Block]) -> dict[tuple[str, ...], str]:
    """Report irregular subordinate numbering without inventing missing text."""
    groups = defaultdict(list)
    for b in blocks:
        if b.kind in {"clause", "point"}:
            groups[(b.kind, b.hierarchy_path[:-1])].append(b.number)
    warnings = {}
    headings = set()
    for b in blocks:
        if b.kind in {"part", "chapter", "section"}:
            if b.hierarchy_path in headings:
                warnings[b.hierarchy_path] = "Conflicting heading"
            headings.add(b.hierarchy_path)
    for (kind, path), labels in groups.items():
        if kind == "clause":
            last = 0
            ok = True
            for label in labels:
                if label.isdecimal():
                    ok &= int(label) == last + 1
                    last = int(label)
                else:
                    ok &= int(label[:-1]) == last and last > 0
        else:
            ok = "".join(labels) == "abcdđeghiklmnopqrstuvxy"[: len(labels)]
        if not ok:
            warnings[path] = f"Unexpected {kind} sequence: {', '.join(labels)}"
    return warnings
