"""E5b/E5c: independent parent and dated reference traversal for E4 hits."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re

from configs.settings import settings
from src.ingestion.corpus import CORPUS, GRAPH_HASH, TOKENIZERS, checked
from src.ingestion.reference_graph import ReferenceGraph

PRIORITY = {
    "exception": 0,
    "condition": 0,
    "transitional": 1,
    "definition": 2,
    "implementing_guideline": 3,
    "internal_clause": 4,
    "cross_document": 4,
    "parent": 5,
}
CONDITION = re.compile(r"\b(?:điều kiện|chỉ khi|nếu|trừ trường hợp)\b", re.I)


def qwen_counter():
    from tokenizers import Tokenizer

    raw = checked(Path("outputs/day10/qwen/tokenizer.json"), TOKENIZERS["qwen"][2])
    tokenizer = Tokenizer.from_buffer(raw)
    tokenizer.no_padding()
    tokenizer.no_truncation()
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids)


@dataclass(frozen=True)
class Addition:
    source: str
    target: str
    relation: str
    depth: int
    when: date
    rule: str | None = None


@dataclass(frozen=True)
class Expansion:
    additions: tuple[Addition, ...]
    chunks: tuple[dict, ...]
    context: str
    tokens: int
    skipped: tuple[tuple[str, str], ...]
    deferred: tuple[Addition, ...] = ()


@dataclass(frozen=True)
class EvidencePage:
    addition: Addition
    chunks: tuple[dict, ...]
    context: str
    tokens: int
    first_piece: int
    total_pieces: int

    @property
    def complete(self):
        return len(self.chunks) == self.total_pieces


def render(item, parts, suffix=""):
    header = f"[{item.target} | {item.when.isoformat()}"
    if item.rule:
        header += f" | {item.rule}"
    return header + suffix + "]\n" + "".join(p["verbatim_text"] for p in parts)


class Expander:
    """Count the complete additional context, including headers and separators."""

    @classmethod
    def local(cls, store):
        path = CORPUS.parent / "backlog/reference_graph.json"
        checked(path, GRAPH_HASH)
        return cls(ReferenceGraph.load(path), store.chunks.values(), qwen_counter())

    def __init__(self, graph, rows, count):
        self.graph = graph
        self.count = count
        self.parts = defaultdict(list)
        self.chunks = {}
        for row in rows:
            vid, cid = row["version_id"], row["chunk_id"]
            node = graph.nodes[vid]
            if cid in self.chunks or any(
                row[field] != node[field]
                for field in ("provision_id", "valid_from", "valid_to", "parent_provision_id")
            ):
                raise ValueError("Graph and corpus mismatch")
            self.chunks[cid] = row
            self.parts[vid].append(row)
        if self.parts.keys() != graph.nodes.keys():
            raise ValueError("Incomplete graph coverage")
        for parts in self.parts.values():
            parts.sort(key=lambda r: r["start"])

    def _neighbors(self, source, when, depth, parents, references, transitions, skipped):
        if parents:
            pid = self.graph.nodes[source]["parent_provision_id"]
            if pid:
                active = [
                    v for v in self.graph.versions.get(pid, ()) if self.graph.effective(v, when)
                ]
                if len(active) == 1:
                    yield Addition(source, active[0], "parent", depth, when)
                else:
                    skipped.append((source, "missing_or_ambiguous_parent"))
        if not references:
            return
        edges = self.graph.resolve(source, when, transitions=transitions)
        text = " ".join("".join(p["verbatim_text"] for p in self.parts[source]).split())
        for edge in edges:
            if edge["resolve_status"] != "resolved":
                skipped.append((source, edge["reason"] or edge["resolve_status"]))
                continue
            kind = edge["reference_type"]
            if kind in {"internal_clause", "cross_document", "implementing_guideline"}:
                end = edge.get("normalized_start", 0)
                if CONDITION.search(re.split(r"[.;:]", text[max(0, end - 100) : end])[-1]):
                    kind = "condition"
            yield Addition(
                source,
                edge["target_version_id"],
                kind,
                depth,
                date.fromisoformat(edge["target_date"]),
                edge["transition_rule_id"],
            )

    def _cost(self, context):
        cost = self.count(context)
        if type(cost) is not int or cost <= 0:
            raise ValueError("Invalid token count")
        return cost

    def followups(self, result, *, budget=settings.retrieval.expansion_token_budget):
        """Yield separate review pages. Never append them to the original context."""
        if type(budget) is not int or budget <= 0:
            raise ValueError("Expected positive follow-up budget")
        for item in result.deferred:
            if item.target not in self.parts or not self.graph.effective(item.target, item.when):
                raise ValueError("Unknown or inactive continuation")
            parts = self.parts[item.target]
            total = len(parts)
            text = render(item, parts)
            cost = self._cost(text)
            if cost <= budget:
                yield EvidencePage(item, tuple(parts), text, cost, 1, total)
                continue
            # Split only between immutable corpus chunks. Build the full plan before yielding.
            pages = []
            start = 0
            while start < total:
                page = None
                for end in range(start + 1, total + 1):
                    subset = tuple(parts[start:end])
                    text = render(item, subset, f" | partial {start+1}-{end}/{total}")
                    cost = self._cost(text)
                    if cost > budget:
                        break
                    page = EvidencePage(item, subset, text, cost, start + 1, total)
                if page is None:
                    raise ValueError("Budget cannot hold one source chunk with its header")
                pages.append(page)
                start += len(page.chunks)
            yield from pages

    def expand(
        self,
        hits,
        when: date,
        *,
        parents=True,
        references=True,
        transitions=(),
        budget=settings.retrieval.expansion_token_budget,
        max_hops=settings.retrieval.expansion_max_hops,
    ):
        """Breadth first, then legal priority, then E4 order. Never cut a target version."""
        if type(when) is not date or any(type(n) is not int or n < 0 for n in (budget, max_hops)):
            raise ValueError("Expected date and nonnegative integer limits")
        transitions = tuple(transitions)
        visited = set()
        frontier = []
        for hit in hits:
            row = hit.chunk
            vid = row["version_id"]
            if self.chunks.get(row["chunk_id"]) != row or not self.graph.effective(vid, when):
                raise ValueError("Unknown or inactive seed")
            if vid not in visited:
                visited.add(vid)
                frontier.append((vid, when))

        additions, chunks, skipped, deferred = [], [], [], []
        context, used = "", 0
        for depth in range(1, max_hops + 1):
            if not frontier or used >= budget:
                break
            pending = [
                item
                for vid, day in frontier
                for item in self._neighbors(
                    vid, day, depth, parents, references, transitions, skipped
                )
            ]
            frontier = []
            for item in sorted(pending, key=lambda item: PRIORITY[item.relation]):
                if item.target in visited:
                    continue
                visited.add(item.target)
                parts = self.parts[item.target]
                block = render(item, parts)
                proposed = context + ("\n\n" if context else "") + block
                cost = self._cost(proposed)
                if cost > budget:
                    deferred.append(item)
                    skipped.append((item.target, "over_budget"))
                    continue
                context, used = proposed, cost
                additions.append(item)
                chunks.extend(parts)
                frontier.append((item.target, item.when))
        return Expansion(
            tuple(additions), tuple(chunks), context, used, tuple(skipped), tuple(deferred)
        )
