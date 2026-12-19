"""Loader & validator cho Legal Manifest và quy tắc phạm vi thời gian (D2 — F01, F02, V21-05, V21-08)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse
import yaml

from configs.settings import PROJECT_ROOT


OFFICIAL_PORTAL_HOSTS = frozenset({"vanban.chinhphu.vn", "vbpl.vn", "www.vbpl.vn"})
OFFICIAL_ATTACHMENT_HOSTS = frozenset({"datafiles.chinhphu.vn", "vanban.chinhphu.vn", "vbpl.vn"})
VALID_DOC_ROLES = frozenset({"current", "historical", "upcoming", "consolidated"})
VALID_VERIFICATION_STATUSES = frozenset({"pending_d2_verification", "verified", "needs_review"})


def parse_iso_date(value: str | date | None) -> date | None:
    """Chuyển chuỗi YYYY-MM-DD sang datetime.date rõ ràng."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


@dataclass(frozen=True)
class TopicCoverage:
    topic_id: str
    label: str
    priority: str
    enabled: bool
    supported_from: date
    supported_to: date | None = None
    notes: str = ""

    def check_date(self, applicable_date: date) -> tuple[bool, str]:
        """Kiểm tra một mốc ngày có nằm trong phạm vi hỗ trợ của chủ đề hay không (V21-05)."""
        if not self.enabled:
            return False, "topic_disabled"
        if applicable_date < self.supported_from:
            return False, "out_of_temporal_coverage"
        if self.supported_to is not None and applicable_date >= self.supported_to:
            return False, "out_of_temporal_coverage"
        return True, "supported"


@dataclass(frozen=True)
class LegalDocumentSpec:
    doc_slug: str
    doc_number: str
    doc_title: str
    doc_type: str
    role: str
    required: bool
    topics: tuple[str, ...]
    issued_date: date | None
    valid_from: date
    valid_to: date | None
    supersedes: str | None
    amended_by: tuple[str, ...]
    official_source_url: str | None
    official_pdf_urls: tuple[str, ...]
    verification_status: str
    last_verified_at: date | None
    guides_doc: str | None = None
    consolidates_doc: str | None = None
    notes: str = ""

    def is_effective_on(self, applicable_date: date) -> bool:
        """Quy ước hiệu lực nửa mở (F02, V21-05): valid_from <= applicable_date < valid_to."""
        if applicable_date < self.valid_from:
            return False
        if self.valid_to is not None and applicable_date >= self.valid_to:
            return False
        return True

    def is_stale(self, as_of_date: date, stale_after_days: int) -> bool:
        """Kiểm tra chính sách Stale-Source (V21-08)."""
        if self.last_verified_at is None:
            return True
        return (as_of_date - self.last_verified_at) > timedelta(days=stale_after_days)


@dataclass(frozen=True)
class LegalManifest:
    manifest_version: str
    approved_for_ingestion: bool
    verified_on: date | None
    stale_after_days: int
    topics: dict[str, TopicCoverage] = field(default_factory=dict)
    documents: tuple[LegalDocumentSpec, ...] = ()

    def get_required_documents(self) -> list[LegalDocumentSpec]:
        return [doc for doc in self.documents if doc.required]

    def get_effective_documents(
        self,
        applicable_date: date,
        topic: str | None = None,
        include_consolidated: bool = True,
    ) -> list[LegalDocumentSpec]:
        matched: list[LegalDocumentSpec] = []
        for doc in self.documents:
            if not include_consolidated and doc.role == "consolidated":
                continue
            if topic is not None and topic not in doc.topics:
                continue
            if doc.is_effective_on(applicable_date):
                matched.append(doc)
        return matched

    def check_topic_coverage(self, topic: str, applicable_date: date) -> tuple[bool, str]:
        if topic not in self.topics:
            return False, "unknown_topic"
        return self.topics[topic].check_date(applicable_date)


def load_legal_manifest(manifest_path: Path | None = None) -> LegalManifest:
    """Đọc và kiểm chứng tính toàn vẹn schema của configs/legal_manifest.yaml."""
    path = manifest_path or (PROJECT_ROOT / "configs" / "legal_manifest.yaml")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))

    topics: dict[str, TopicCoverage] = {}
    for topic_id, cfg in raw["topics"].items():
        sup_from = parse_iso_date(cfg["supported_from"])
        sup_to = parse_iso_date(cfg.get("supported_to"))
        if sup_from is None:
            raise ValueError(f"Topic '{topic_id}' thiếu supported_from.")
        if sup_to is not None and sup_to <= sup_from:
            raise ValueError(f"Topic '{topic_id}' có supported_to <= supported_from.")
        topics[topic_id] = TopicCoverage(
            topic_id=topic_id,
            label=str(cfg["label"]),
            priority=str(cfg["priority"]),
            enabled=bool(cfg["enabled"]),
            supported_from=sup_from,
            supported_to=sup_to,
            notes=str(cfg.get("notes", "")),
        )

    docs: list[LegalDocumentSpec] = []
    seen_slugs: set[str] = set()
    for item in raw["documents"]:
        slug = str(item["doc_slug"])
        if slug in seen_slugs:
            raise ValueError(f"Trùng doc_slug trong manifest: {slug!r}")
        seen_slugs.add(slug)

        role = str(item["role"])
        if role not in VALID_DOC_ROLES:
            raise ValueError(f"Vai trò văn bản không hợp lệ cho {slug!r}: {role!r}")

        status = str(item["verification_status"])
        if status not in VALID_VERIFICATION_STATUSES:
            raise ValueError(f"Trạng thái xác minh không hợp lệ cho {slug!r}: {status!r}")

        doc_topics = tuple(str(t) for t in item["topics"])
        unknown_topics = [t for t in doc_topics if t not in topics]
        if unknown_topics:
            raise ValueError(f"Văn bản {slug!r} gắn chủ đề không tồn tại: {unknown_topics}")

        valid_from = parse_iso_date(item["valid_from"])
        valid_to = parse_iso_date(item.get("valid_to"))
        if valid_from is None:
            raise ValueError(f"Văn bản {slug!r} thiếu valid_from.")
        if valid_to is not None and valid_to <= valid_from:
            raise ValueError(f"Văn bản {slug!r} có valid_to <= valid_from.")

        verified_at = parse_iso_date(item.get("last_verified_at"))
        source_url = item.get("official_source_url")
        pdf_urls = tuple(str(u) for u in item.get("official_pdf_urls", []))

        if status == "verified":
            if verified_at is None:
                raise ValueError(f"Văn bản {slug!r} đã verified nhưng thiếu last_verified_at.")
            if not source_url:
                raise ValueError(f"Văn bản {slug!r} đã verified nhưng thiếu official_source_url.")
            host = (urlparse(str(source_url)).hostname or "").lower()
            if host not in OFFICIAL_PORTAL_HOSTS:
                raise ValueError(
                    f"URL nguồn của {slug!r} không thuộc cổng chính thống ({OFFICIAL_PORTAL_HOSTS}): {source_url}"
                )
            for pdf_url in pdf_urls:
                pdf_host = (urlparse(pdf_url).hostname or "").lower()
                if pdf_host not in OFFICIAL_ATTACHMENT_HOSTS:
                    raise ValueError(
                        f"URL tệp đính kèm của {slug!r} không thuộc máy chủ chính thống: {pdf_url}"
                    )
        else:
            if verified_at is not None:
                raise ValueError(
                    f"Văn bản {slug!r} chưa verified nhưng đã có last_verified_at={verified_at}."
                )

        docs.append(
            LegalDocumentSpec(
                doc_slug=slug,
                doc_number=str(item["doc_number"]),
                doc_title=str(item["doc_title"]),
                doc_type=str(item["doc_type"]),
                role=role,
                required=bool(item.get("required", True)),
                topics=doc_topics,
                issued_date=parse_iso_date(item.get("issued_date")),
                valid_from=valid_from,
                valid_to=valid_to,
                supersedes=item.get("supersedes"),
                amended_by=tuple(str(x) for x in item.get("amended_by", [])),
                official_source_url=str(source_url) if source_url else None,
                official_pdf_urls=pdf_urls,
                verification_status=status,
                last_verified_at=verified_at,
                guides_doc=item.get("guides_doc"),
                consolidates_doc=item.get("consolidates_doc"),
                notes=str(item.get("notes", "")),
            )
        )

    manifest = LegalManifest(
        manifest_version=str(raw["manifest_version"]),
        approved_for_ingestion=bool(raw["approved_for_ingestion"]),
        verified_on=parse_iso_date(raw.get("verified_on")),
        stale_after_days=int(raw["stale_after_days"]),
        topics=topics,
        documents=tuple(docs),
    )

    if manifest.approved_for_ingestion:
        unverified_req = [
            d.doc_slug
            for d in manifest.get_required_documents()
            if d.verification_status != "verified"
        ]
        if unverified_req:
            raise ValueError(
                f"Manifest đã approved_for_ingestion nhưng còn văn bản bắt buộc chưa verified: {unverified_req}"
            )

    return manifest
