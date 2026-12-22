"""D16. Verify citations against the pinned corpus, independently of model output."""

from collections import defaultdict
from datetime import date
from hashlib import sha256
import re
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.ingestion.chunker import provision_id
from src.ingestion.amendments import corrected_interval
from src.rag.bm25 import interval
from src.rag.query_router import Facts

Verdict = Literal["supported", "contradicted", "insufficient"]
Identifier = Annotated[str, Field(min_length=1, max_length=160, pattern=r"^\S+$")]
Text = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Citation(StrictModel):
    chunk_id: Identifier
    doc_number: Identifier
    quote: Text


class Claim(StrictModel):
    claim_id: Identifier
    claim_text: Text
    evidence_version_ids: tuple[Identifier, ...] = Field(min_length=1, max_length=32)
    citations: tuple[Citation, ...] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def paired(self):
        if len(self.evidence_version_ids) != len(self.citations) or len(
            {c.chunk_id for c in self.citations}
        ) != len(self.citations):
            raise ValueError("Each distinct chunk needs a corresponding version ID")
        return self


class CheckedClaim(Claim):
    verdict: Verdict
    reason_code: Identifier
    level: Literal["L1", "L2", "L3", "L4"]


class Judge(Protocol):
    """D24 adapter. Assess the entire claim against all cited source passages."""

    def __call__(
        self, claim: Claim, question: str, facts: Facts, passages: tuple[str, ...]
    ) -> Verdict: ...


def extractive(claim, question, facts, passages) -> Verdict:
    # Grant support for transcription only. Never infer support for a paraphrase.
    if len(passages) == 1 and passages[0].strip() == claim.claim_text == claim.citations[0].quote:
        return "supported"
    return "insufficient"


class Verifier:
    def __init__(self, corpus):
        self.corpus = corpus
        self.versions = defaultdict(lambda: defaultdict(set))
        self.parts = defaultdict(set)
        self.children = defaultdict(set)
        self.child_provisions = defaultdict(lambda: defaultdict(set))
        self.provision_rows = defaultdict(list)
        self.parent_rows = defaultdict(list)
        for cid, row in corpus.items():
            vid = row["version_id"]
            span = corrected_interval(row, interval(row))
            self.versions[row["provision_id"]][vid].add(span)
            self.parts[vid].add(cid)
            self.provision_rows[row["provision_id"]].append(row)
            if parent := row.get("parent_provision_id"):
                self.children[parent].add(span)
                self.child_provisions[parent][row["provision_id"]].add(span)
                self.parent_rows[parent].append(row)

    def _source(self, vid, cite, retrieved):
        row = self.corpus.get(cite.chunk_id)
        if row is None or cite.chunk_id not in retrieved:
            return "not_retrieved"
        if row != retrieved[cite.chunk_id] or row["doc_number"] != cite.doc_number:
            return "source_mismatch"
        pid = provision_id(cite.doc_number, row["hierarchy_path"])
        if (
            row["provision_id"] != pid
            or row["version_id"] != vid
            or not re.fullmatch(re.escape(pid) + r"_v[1-9]\d*", vid)
            or not re.fullmatch(re.escape(vid) + r"_c\d{2,}", cite.chunk_id)
            or row["chunk_id"] != cite.chunk_id
        ):
            return "version_mismatch"
        raw = row["verbatim_text"]
        if not row["source_url"] or sha256(raw.encode()).hexdigest() != row["content_hash"]:
            return "source_mismatch"
        if cite.quote not in raw:
            return "quote_mismatch"

    def _temporal(self, row, when):
        versions = self.versions[row["provision_id"]]
        if any(len(intervals) != 1 for intervals in versions.values()):
            return "inconsistent_interval"
        active = {
            vid
            for vid, spans in versions.items()
            for start, stop in spans
            if start <= when.toordinal() < stop
        }
        if row["version_id"] not in active:
            return "inactive_version"
        if len(active) != 1:
            return "ambiguous_version"
        if row["transitional_rules"]:
            return "transition_requires_review"

    def transition_quote(self, row, when, index):
        """Only a transcription of a complete, registered transition. Never a case judgment."""
        from src.rag.transitions import registry

        vid, cid = row["version_id"], row["chunk_id"]
        rec = registry().get(vid)
        cite = Citation(
            chunk_id=cid, doc_number=row["doc_number"], quote=row["verbatim_text"].strip()
        )
        if (
            not rec
            or rec["topic"] == "heading"
            or rec["sha256"] != row["content_hash"]
            or rec["valid_from"] != row["valid_from"]
            or rec["valid_to"] != (row["valid_to"] or "")
            or self._source(vid, cite, {cid: row})
            or self._temporal(row, when) != "transition_requires_review"
            or self.parts[vid] != {cid}
            or self.children.get(row["provision_id"])
        ):
            return None
        return CheckedClaim(
            claim_id=f"t{index}",
            claim_text=cite.quote,
            evidence_version_ids=(vid,),
            citations=(cite,),
            verdict="supported",
            reason_code="verified_transition_text",
            level="L4",
        )

    def check(
        self,
        claim: Claim,
        retrieved: dict,
        when: date,
        *,
        question="",
        facts=Facts(),
        judge: Judge = extractive,
        required=(),
        missing_exception=False,
        completeness_versions=None,
    ) -> CheckedClaim:
        """Required versions and exception flags come from the application, never the LLM."""

        def result(level, reason, verdict="insufficient"):
            return CheckedClaim(
                **claim.model_dump(), level=level, reason_code=reason, verdict=verdict
            )

        rows = []
        for vid, cite in zip(claim.evidence_version_ids, claim.citations, strict=True):
            reason = self._source(vid, cite, retrieved)
            if reason:
                return result("L1", reason)
            rows.append(self.corpus[cite.chunk_id])
        if type(when) is not date or facts.applicable_date not in (None, when):
            return result("L2", "unresolved_date")
        for row in rows:
            reason = self._temporal(row, when)
            if reason:
                return result("L2", reason)

        passages = tuple(row["verbatim_text"] for row in rows)
        verdict = judge(claim, question, facts, passages)
        if verdict == "contradicted":
            return result("L3", "contradiction", verdict)
        if verdict != "supported":
            return result("L3", "unproven_claim")
        if missing_exception or not set(required).issubset(claim.evidence_version_ids):
            return result("L4", "missing_exception_basis")
        cited = {c.chunk_id for c in claim.citations}
        cited_pids = {
            self.corpus[cite.chunk_id]["provision_id"]
            for cite in claim.citations
            if cite.chunk_id in self.corpus
        }
        complete_versions = (
            set(claim.evidence_version_ids)
            if completeness_versions is None
            else set(completeness_versions)
        )
        incomplete_children = any(
            start <= when.toordinal() < stop
            for row in rows
            if row["version_id"] in complete_versions
            for child_pid, spans in self.child_provisions.get(
                row["provision_id"], {}
            ).items()
            if child_pid not in cited_pids
            for start, stop in spans
        )
        if any(self.parts[vid] - cited for vid in complete_versions) or incomplete_children:
            return result("L4", "incomplete_provision")
        return result(
            "L4", "verified_extract" if judge is extractive else "judge_supported", verdict
        )
