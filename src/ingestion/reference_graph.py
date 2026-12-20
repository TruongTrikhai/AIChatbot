"""Offline Vietnamese citation extraction and date-dependent adjacency lookup."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import unicodedata
from uuid import uuid4

from configs.settings import make_qdrant_point_id, settings
from src.ingestion.chunker import provision_id
from src.ingestion.crawler import sha256
from src.ingestion.manifest import load_legal_manifest
from src.ingestion.wage_tables import ANNEX_COUNTS

NUM = r"\d+[a-zđ]?\b"
POINT = r"[a-zđ]\b"
SEP = r"(?:\s*,\s*(?:và\s+)?|\s+(?:và|hoặc)\s+)"


# Repeated explicit markers are parsed separately so that e.g. 'điểm a khoản 1
# và khoản 2 Điều 4' does not assign point a to clause 2.
def numbers(pattern):
    return rf"(?:này\b|{pattern}(?:{SEP}{pattern})*)"


P = rf"(?:các )?điểm (?P<point>{numbers(POINT)})"
K = rf"(?:các )?khoản (?P<clause>{numbers(NUM)})"
D = rf"(?:các )?điều (?P<article>{numbers(NUM)})"
REF = re.compile(
    rf"\b(?=các |điểm |khoản |điều )(?:{P}(?: (?:của )?(?=khoản |điều ))?)?(?:{K}(?: (?:của )?(?=điều ))?)?(?:{D})?",
    re.I,
)
DOC_NUMBER = re.compile(r"\b(\d+/\d{4}/\s*(?:QH\d+|NĐ-CP|TT-[A-ZĐ]+|NQ-[A-ZĐ]+))\b", re.I)
DOC_START = re.compile(
    r"^(?:của )?(Bộ luật|Luật|Nghị định|Thông tư|Nghị quyết|Pháp lệnh|Quyết định|Điều lệ|Quy chế)\b",
    re.I,
)
ALIASES = {
    "bộ luật lao động": "45/2019/QH14",
    "luật bảo hiểm xã hội": "41/2024/QH15",
    "luật an toàn, vệ sinh lao động": "84/2015/QH13",
    "luật việc làm": "74/2025/QH15",
}
SCOPED = {"nd_145_2020", "nd_159_2025", "nd_374_2025"}


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def authority(tail, doc, article):
    """Return a named document, a diagnostic, and the matched suffix length."""
    annex = re.match(r"và Phụ lục [IV]+ kèm theo (?=của )", tail, re.I)
    if annex:
        doc_id, reason, length = authority(tail[annex.end() :], doc, article)
        return doc_id, reason, length + annex.end()
    if tail.startswith(") của "):
        doc_id, reason, length = authority(tail[2:], doc, article)
        return doc_id, reason, length + 2
    start = DOC_START.match(tail)
    if not start:
        if (
            article in {"8", "41", "89"}
            and doc.doc_slug == "nd_145_2020"
            and "của Bộ luật Lao động" in tail.split(".")[0]
        ):
            return doc.guides_doc, None, 0
        if doc.doc_slug == "luat_atvsld_2015" and article == "43":
            return None, "ambiguous_edition", 0
        if article == "1" and doc.doc_slug in SCOPED:
            return doc.guides_doc, None, 0
        return doc.doc_number, None, 0
    rest = tail[start.end() :]
    if re.match(r" này\b", rest, re.I):
        return doc.doc_number, None, start.end() + 4
    prefix = tail.lower().removeprefix("của ")
    for name, number in ALIASES.items():
        if not re.match(re.escape(name) + r"\b", prefix):
            continue
        end = len(tail) - len(prefix) + len(name)
        suffix = tail[end:]
        code = re.match(r" (?:số )?" + DOC_NUMBER.pattern, suffix, re.I)
        if code:
            return code[1].replace(" ", "").upper(), None, end + code.end()
        year = re.match(r" (?:năm )?(\d{4})\b", suffix)
        if year and year[1] != number.split("/")[1]:
            if name == "luật việc làm" and year[1] == "2013":
                return "38/2013/QH13", None, end + year.end()
            return None, "external_edition", end + year.end()
        if name == "luật việc làm" and not year and doc.guides_doc != number:
            return None, "ambiguous_edition", end
        if not year and doc.valid_from and doc.valid_from.year < int(number.split("/")[1]):
            return None, "ambiguous_edition", end
        return number, None, end + (year.end() if year else 0)
    code = re.match(r" (?:số )?" + DOC_NUMBER.pattern, rest, re.I)
    if code:
        return code[1].replace(" ", "").upper(), None, start.end() + code.end()
    return None, "external_document", len(re.split(r"[;.:]", tail, 1)[0][:85])


def classify(text, start, doc, target, transition):
    context = re.split(r"[.;:]", text[:start])[-1][-100:].lower()
    if transition:
        return "transitional"
    if re.search(r"\b(?:trừ|ngoại trừ|loại trừ)\b", context):
        return "exception"
    if re.search(r"giải thích từ ngữ|được hiểu|định nghĩa", context):
        return "definition"
    if target and target == doc.guides_doc:
        return "implementing_guideline"
    return "internal_clause" if doc.doc_number == target else "cross_document"


def extract(row, text, doc):
    """Offsets refer to the NFC, whitespace-normalized reconstructed provision."""
    text = normalize(text)
    labels = dict(k.split(" ", 1) for k in row["hierarchy_path"] if " " in k)
    own = labels.get("Điều")
    if not own:
        return
    matches = [m for m in REF.finditer(text) if m.end() > m.start() and any(m.groups())]
    result = []
    next_match = None
    for m in reversed(matches):
        if row["kind"] == "article" and m.start() == 0 and m["article"] == own:
            continue
        stop = m.end()
        p, k, d = (s.lower() if s else None for s in m.groups())
        tail = text[stop:].lstrip()
        annex = re.match(r"(?:của )?Phụ lục\b", tail, re.I)
        if annex:
            # These are numbered geographic sections, not clauses in this article.
            explicit = re.match(r"(?:của )?Phụ lục kèm theo Nghị định này\b", tail, re.I)
            known = (
                explicit
                and doc.doc_slug in ANNEX_COUNTS
                and k
                and k.isdecimal()
                and not p
                and not d
            )
            result.append(
                dict(
                    source_version_id=row["version_id"],
                    target_provision_id=provision_id(doc.doc_number, [f"Địa bàn {k}"])
                    if known
                    else None,
                    reference_type="internal_clause",
                    mention=text[m.start() : stop + 1 + (explicit or annex).end()],
                    normalized_start=m.start(),
                    reason=None if known else "ambiguous_annex",
                )
            )
            next_match = None
            continue
        doc_id, error, extra = authority(tail, doc, own)
        if (not d or d == "này") and not extra:
            doc_id, error = doc.doc_number, None
        end = stop + len(text[stop:]) - len(tail) + extra if extra else stop
        if (
            next_match
            and d != "này"
            and k != "này"
            and not extra
            and re.fullmatch(r"(?:; |" + SEP + r")", text[stop : next_match[0]], re.I)
        ):
            _, next_k, next_d, doc_id, error, group_end = next_match
            if not d or doc_id != doc.doc_number:
                end = group_end
            if not d:
                d = next_d
                if p and not k:
                    k = next_k
        next_match = (m.start(), k, d, doc_id, error, end)
        # Replacements quoted inside amendment articles use a different legal
        # context. Avoid falsely binding "Luật này" to the amending instrument.
        if (doc.doc_slug, own) in {
            ("blld_2019", "219"),
            ("luat_bhxh_2024", "139"),
            ("nd_158_2025", "43"),
            ("nd_374_2025", "43"),
        } and doc_id == doc.doc_number:
            error = "ambiguous_amendment"
        if doc.doc_slug == "nd_145_2020" and own == "114" and doc_id == doc.guides_doc:
            error = "ambiguous_edition"
        if not d and not k and not p:
            continue
        if d == "này" and not (k or p):
            continue
        if not d and not p and k == "này":
            continue
        if not d and not k and p == "này":
            if m[0].lower().startswith("các "):
                error = "ambiguous_list"
            else:
                continue
        # Do not assume a parent in a different document.
        if not d and doc_id != doc.doc_number:
            error = error or "missing_article"
        if d is None or d == "này":
            d = own
        if k == "này" or (p and not k and d == own and doc_id == doc.doc_number):
            k = labels.get("Khoản")
            if not k and not p:
                error = "missing_clause"
        if p == "này" and not error:
            p = labels.get("Điểm")
            if not p:
                error = "missing_point"

        def values(value):
            return re.split(SEP, value) if value else [None]

        # Avoid inventing a Cartesian product across plural levels.
        groups = [values(s) for s in (d, k, p)]
        if sum(len(g) > 1 for g in groups) > 1:
            error = "ambiguous_list"
        targets = []
        if error:
            targets.append(None)
        else:
            for art in groups[0]:
                for clause in groups[1]:
                    for point in groups[2]:
                        path = [f"Điều {art}"]
                        if clause:
                            path.append(f"Khoản {clause}")
                        if point:
                            path.append(f"Điểm {point}")
                        targets.append(provision_id(doc_id, path))
        for target in targets:
            result.append(
                dict(
                    source_version_id=row["version_id"],
                    target_provision_id=target,
                    reference_type=classify(
                        text, m.start(), doc, doc_id, row["transitional_rules"]
                    ),
                    mention=text[m.start() : end],
                    normalized_start=m.start(),
                    reason=error,
                )
            )
    yield from sorted(result, key=lambda edge: edge["normalized_start"])


@dataclass(frozen=True)
class Transition:
    """A caller-confirmed saving rule. Consult the target at an earlier event date."""

    source_version_id: str
    target_provision_id: str
    rule_version_id: str
    event_date: date


class ReferenceGraph:
    def __init__(self, nodes, edges):
        self.nodes = nodes
        self.versions = defaultdict(list)
        self.outgoing = defaultdict(list)
        for vid, node in nodes.items():
            start = date.fromisoformat(node["valid_from"])
            end = date.fromisoformat(node["valid_to"]) if node["valid_to"] is not None else None
            if start.isoformat() != node["valid_from"] or (
                end and (end <= start or end.isoformat() != node["valid_to"])
            ):
                raise ValueError("Invalid node interval")
            self.versions[node["provision_id"]].append(vid)
        for edge in edges:
            src = edge["source_version_id"]
            if src not in nodes:
                raise ValueError("Orphan source version")
            self.outgoing[src].append(edge)

    def effective(self, vid, when):
        row = self.nodes[vid]
        key = when.isoformat()
        return row["valid_from"] <= key and (row["valid_to"] is None or key < row["valid_to"])

    def resolve(self, source_version_id, applicable_date: date, *, transitions=()):
        """Look up one hop. Never substitute the latest version for a missing one."""
        if source_version_id not in self.nodes:
            raise KeyError(source_version_id)
        if type(applicable_date) is not date:
            raise TypeError("applicable_date must be a date")
        result = []
        transitions = tuple(transitions)
        for edge in self.outgoing.get(source_version_id, ()):
            pid = edge["target_provision_id"]
            status = edge["resolve_status"]
            reason = edge["reason"]
            vid = None
            selected = applicable_date
            rules = [
                r
                for r in transitions
                if r.source_version_id == source_version_id and r.target_provision_id == pid
            ]
            if not self.effective(source_version_id, applicable_date):
                status, reason = "unresolved", "source_outside_interval"
            elif status == "resolved":
                if len(rules) > 1:
                    status, reason = "ambiguous", "conflicting_transition_rules"
                elif rules:
                    rule = rules[0]
                    if (
                        not self.nodes.get(rule.rule_version_id, {}).get("transition")
                        or not self.effective(rule.rule_version_id, applicable_date)
                        or type(rule.event_date) is not date
                        or rule.event_date > applicable_date
                    ):
                        status, reason = "unresolved", "invalid_transition_rule"
                    else:
                        selected = rule.event_date
                if status == "resolved":
                    hits = [v for v in self.versions.get(pid, ()) if self.effective(v, selected)]
                    if not hits:
                        status, reason = "unresolved", "no_effective_version"
                    elif len(hits) > 1:
                        status, reason = "ambiguous", "overlapping_versions"
                    else:
                        vid = hits[0]
            result.append(
                dict(
                    edge,
                    resolve_status=status,
                    reason=reason,
                    target_version_id=vid,
                    applicable_date=applicable_date.isoformat(),
                    target_date=selected.isoformat(),
                    transition_rule_id=rules[0].rule_version_id if len(rules) == 1 else None,
                )
            )
        return result

    def save(self, path):
        data = {"nodes": self.nodes, "adjacency": dict(self.outgoing)}
        path.write_text(
            json.dumps(data, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf8",
            newline="\n",
        )

    @classmethod
    def load(cls, path):
        data = json.loads(path.read_bytes())
        edges = []
        for source, group in data["adjacency"].items():
            if any(e["source_version_id"] != source or "target_version_id" in e for e in group):
                raise ValueError("Invalid adjacency")
            edges.extend(group)
        return cls(data["nodes"], edges)


def assemble(rows, docs):
    groups = defaultdict(list)
    points = set()
    for c in rows:
        vid = c["version_id"]
        point = c["qdrant_point_id"]
        if point in points or point != make_qdrant_point_id(vid, c["chunk_id"]):
            raise ValueError("Duplicate or invalid chunk ID")
        points.add(point)
        groups[vid].append(c)
    nodes = {}
    edges = []
    definitions = set()
    for vid, parts in sorted(groups.items()):
        parts.sort(key=lambda c: c["start"])
        head = parts[0]
        doc = docs[head["doc_slug"]]
        pid = provision_id(doc.doc_number, head["hierarchy_path"])
        if head["provision_id"] != pid or not re.fullmatch(re.escape(pid) + r"_v[1-9]\d*", vid):
            raise ValueError("Inconsistent provision identity")
        if head["doc_number"] != doc.doc_number or doc.role == "consolidated":
            raise ValueError("Inconsistent source document")
        start = date.fromisoformat(head["valid_from"])
        if head["valid_to"] is not None and date.fromisoformat(head["valid_to"]) <= start:
            raise ValueError("Empty interval")
        offset = head["start"]
        for i, c in enumerate(parts, 1):
            if (
                c["start"] != offset
                or c["end"] - offset != len(c["verbatim_text"])
                or c["chunk_id"] != f"{vid}_c{i:02d}"
                or sha256(c["verbatim_text"].encode()) != c["content_hash"]
                or any(
                    c[k] != head[k]
                    for k in (
                        "doc_slug",
                        "doc_number",
                        "parent_provision_id",
                        "provision_id",
                        "provision_hash",
                        "valid_from",
                        "valid_to",
                        "hierarchy_path",
                        "kind",
                        "transitional_rules",
                    )
                )
            ):
                raise ValueError(f"Inconsistent chunk set: {vid}")
            offset = c["end"]
        text = "".join(c["verbatim_text"] for c in parts)
        if sha256(text.encode()) != head["provision_hash"]:
            raise ValueError(f"Incomplete provision: {vid}")
        nodes[vid] = {
            k: head[k]
            for k in ("provision_id", "doc_slug", "valid_from", "valid_to", "parent_provision_id")
        }
        nodes[vid]["transition"] = bool(head["transitional_rules"])
        if head["kind"] == "article" and "giải thích từ ngữ" in normalize(text).lower():
            definitions.add(pid)
        edges.extend(extract(head, text, doc))
    known = {row["provision_id"] for row in nodes.values()}
    for edge in edges:
        if edge["reason"]:
            edge["resolve_status"] = (
                "ambiguous" if edge["reason"].startswith("ambiguous") else "unresolved"
            )
        elif edge["target_provision_id"] not in known:
            edge.update(resolve_status="unresolved", reason="orphan_target")
        else:
            edge["resolve_status"] = "resolved"
            if edge["target_provision_id"].split("_K")[0] in definitions and edge[
                "reference_type"
            ] in {"internal_clause", "cross_document"}:
                edge["reference_type"] = "definition"
    return ReferenceGraph(nodes, edges)


def build(report: Path, output_root: Path):
    started = datetime.now(timezone.utc)
    info = json.loads(report.read_bytes())
    raw = (report.parent / "chunks.jsonl").read_bytes()
    if (
        sha256(raw) != info["chunks_sha256"]
        or sha256(settings.paths.manifest_file.read_bytes()) != info["manifest_sha256"]
    ):
        raise ValueError("Mismatch with chunk file or active manifest")
    docs = {d.doc_slug: d for d in load_legal_manifest().get_required_documents()}
    graph = assemble((json.loads(line) for line in raw.splitlines()), docs)
    nodes = graph.nodes
    if (
        len(nodes) != info["totals"]["provisions"]
        or len(raw.splitlines()) != info["totals"]["chunks"]
    ):
        raise ValueError("Incorrect version or chunk count")
    run_id = started.strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:10]
    folder = output_root / run_id
    folder.mkdir(exist_ok=False, parents=True)
    path = folder / "reference_graph.json"
    graph.save(path)
    edges = [e for group in graph.outgoing.values() for e in group]
    issues = [e for e in edges if e["resolve_status"] != "resolved"]
    with (folder / "unresolved.jsonl").open("x", encoding="utf8", newline="\n") as f:
        for e in issues:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    parents = [
        vid
        for vid, n in nodes.items()
        if n["parent_provision_id"] and n["parent_provision_id"] not in graph.versions
    ]
    per_doc = defaultdict(Counter)
    for vid, node in nodes.items():
        counts = per_doc[node["doc_slug"]]
        counts["versions"] += 1
        for edge in graph.outgoing.get(vid, ()):
            counts["edges"] += 1
            counts[edge["resolve_status"]] += 1
            if edge["reason"] == "orphan_target":
                counts["orphan_mentions"] += 1
    report_data = dict(
        by_document=dict(per_doc),
        run_id=run_id,
        chunk_run=info["run_id"],
        chunks_sha256=info["chunks_sha256"],
        graph_sha256=sha256(path.read_bytes()),
        started_at=started.isoformat(),
        finished_at=datetime.now(timezone.utc).isoformat(),
        versions=len(nodes),
        edges=len(edges),
        sources=len(graph.outgoing),
        orphan_parents=parents,
        orphan_targets=sorted(
            {e["target_provision_id"] for e in issues if e["reason"] == "orphan_target"}
        ),
        statuses=Counter(e["resolve_status"] for e in edges),
        types=Counter(e["reference_type"] for e in edges),
        issues=Counter(e["reason"] for e in issues),
    )
    tmp = folder / "report.tmp"
    tmp.write_text(json.dumps(report_data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    return tmp.replace(folder / "report.json")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    cli.add_argument("--output-root", type=Path, default=settings.paths.data_processed / "day8")
    args = cli.parse_args()
    print(build(args.report, args.output_root))
