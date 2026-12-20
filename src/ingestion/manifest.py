"""Loader & validator cho Legal Manifest và quy tắc phạm vi thời gian (D2 — F01, F02, V21-05, V21-08)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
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
    if isinstance(value, datetime):
        raise ValueError("Cần ngày YYYY-MM-DD, không kèm giờ.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError(f"Ngày không hợp lệ: {value!r}")
    return date.fromisoformat(value)


def _flag(value: object, name: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{name} phải là boolean YAML true/false.")
    return value


def _validate_url(value: str, hosts: frozenset[str], slug: str) -> None:
    url = urlparse(value)
    if url.scheme != "https" or url.netloc.lower() not in hosts or any(c.isspace() for c in value):
        raise ValueError(f"URL nguồn không hợp lệ cho {slug!r}.")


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
        # Coverage includes the last supported day. Document valid_to is exclusive.
        if self.supported_to is not None and applicable_date > self.supported_to:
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
    valid_from: date | None
    valid_to: date | None
    supersedes: str | None
    amended_by: tuple[str, ...]
    official_source_url: str | None
    official_pdf_urls: tuple[str, ...]
    verification_status: str
    last_verified_at: date | None
    text_source_url: str | None = None
    guides_doc: str | None = None
    consolidates_doc: str | None = None
    notes: str = ""

    def is_effective_on(self, applicable_date: date) -> bool:
        """Quy ước hiệu lực nửa mở (F02, V21-05): valid_from <= applicable_date < valid_to."""
        if (
            self.role == "consolidated"
            or self.valid_from is None
            or applicable_date < self.valid_from
        ):
            return False
        if self.valid_to is not None and applicable_date >= self.valid_to:
            return False
        return True

    def is_stale(self, as_of_date: date, stale_after_days: int) -> bool:
        """Kiểm tra chính sách Stale-Source (V21-08)."""
        if self.last_verified_at is None or self.last_verified_at > as_of_date:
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
        include_consolidated: bool = False,
    ) -> list[LegalDocumentSpec]:
        """Lọc trong phạm vi đã duyệt. Bản hợp nhất chỉ dùng để đối chiếu khi yêu cầu."""
        if not self.approved_for_ingestion:
            return []
        supported = {
            name
            for name, cfg in self.topics.items()
            if (topic is None or name == topic) and cfg.check_date(applicable_date)[0]
        }
        matched: list[LegalDocumentSpec] = []
        for doc in self.documents:
            if doc.verification_status != "verified" or supported.isdisjoint(doc.topics):
                continue
            if doc.role == "consolidated":
                if include_consolidated and doc.issued_date and doc.issued_date <= applicable_date:
                    matched.append(doc)
            elif doc.is_effective_on(applicable_date):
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
    approved = _flag(raw["approved_for_ingestion"], "approved_for_ingestion")
    verified_on = parse_iso_date(raw.get("verified_on"))
    if approved and verified_on is None:
        raise ValueError("Thiếu verified_on cho manifest đã duyệt.")
    if verified_on is not None and verified_on > date.today():
        raise ValueError("verified_on nằm trong tương lai.")
    if type(raw["stale_after_days"]) is not int or raw["stale_after_days"] < 0:
        raise ValueError("stale_after_days phải là số nguyên không âm.")

    topics: dict[str, TopicCoverage] = {}
    for topic_id, cfg in raw["topics"].items():
        sup_from = parse_iso_date(cfg["supported_from"])
        sup_to = parse_iso_date(cfg.get("supported_to"))
        if sup_from is None:
            raise ValueError(f"Topic '{topic_id}' thiếu supported_from.")
        if sup_to is not None and sup_to < sup_from:
            raise ValueError(f"Topic '{topic_id}' có supported_to < supported_from.")
        topics[topic_id] = TopicCoverage(
            topic_id=topic_id,
            label=str(cfg["label"]),
            priority=str(cfg["priority"]),
            enabled=_flag(cfg["enabled"], f"{topic_id}.enabled"),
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
        if not doc_topics:
            raise ValueError(f"Văn bản {slug!r} thiếu topics.")
        unknown_topics = [t for t in doc_topics if t not in topics]
        if unknown_topics:
            raise ValueError(f"Văn bản {slug!r} gắn chủ đề không tồn tại: {unknown_topics}")

        issued = parse_iso_date(item.get("issued_date"))
        valid_from = parse_iso_date(item["valid_from"])
        valid_to = parse_iso_date(item.get("valid_to"))
        if role == "consolidated":
            if valid_from or valid_to or not issued or not item.get("consolidates_doc"):
                raise ValueError(
                    f"Bản hợp nhất {slug!r} cần ngày ký, nguồn gốc và không gán hiệu lực."
                )
        elif valid_from is None:
            raise ValueError(f"Văn bản {slug!r} thiếu valid_from.")
        elif valid_to is not None and valid_to <= valid_from:
            raise ValueError(f"Văn bản {slug!r} có valid_to <= valid_from.")

        verified_at = parse_iso_date(item.get("last_verified_at"))
        source_url = item.get("official_source_url")
        text_source_url = item.get("text_source_url")
        if text_source_url is not None:
            _validate_url(str(text_source_url), frozenset({"congbao.chinhphu.vn"}), slug)
        attachments = item.get("official_pdf_urls", [])
        if not isinstance(attachments, list):
            raise ValueError(f"{slug!r} phải có danh sách official_pdf_urls.")
        pdf_urls = tuple(str(u) for u in attachments)
        if source_url:
            _validate_url(str(source_url), OFFICIAL_PORTAL_HOSTS, slug)
        for pdf_url in pdf_urls:
            _validate_url(pdf_url, OFFICIAL_ATTACHMENT_HOSTS, slug)

        if status == "verified":
            if verified_at is None:
                raise ValueError(f"Văn bản {slug!r} đã verified nhưng thiếu last_verified_at.")
            if not issued or not issued <= verified_at <= (verified_on or date.today()):
                raise ValueError(f"Ngày xác minh last_verified_at không hợp lệ cho {slug!r}.")
            if valid_from:
                if verified_at < valid_from:
                    expected_role = "upcoming"
                elif valid_to and verified_at >= valid_to:
                    expected_role = "historical"
                else:
                    expected_role = "current"
                if role != expected_role:
                    raise ValueError(
                        f"role của {slug!r} phải là {expected_role!r} tại ngày xác minh."
                    )
            if not source_url:
                raise ValueError(f"Văn bản {slug!r} đã verified nhưng thiếu official_source_url.")
            if not pdf_urls:
                raise ValueError(f"Văn bản {slug!r} thiếu official_pdf_urls.")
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
                required=_flag(item.get("required", True), f"{slug}.required"),
                topics=doc_topics,
                issued_date=issued,
                valid_from=valid_from,
                valid_to=valid_to,
                supersedes=item.get("supersedes"),
                amended_by=tuple(str(x) for x in item.get("amended_by", [])),
                official_source_url=str(source_url) if source_url else None,
                official_pdf_urls=pdf_urls,
                verification_status=status,
                last_verified_at=verified_at,
                text_source_url=text_source_url,
                guides_doc=item.get("guides_doc"),
                consolidates_doc=item.get("consolidates_doc"),
                notes=str(item.get("notes", "")),
            )
        )

    manifest = LegalManifest(
        manifest_version=str(raw["manifest_version"]),
        approved_for_ingestion=approved,
        verified_on=verified_on,
        stale_after_days=int(raw["stale_after_days"]),
        topics=topics,
        documents=tuple(docs),
    )

    if manifest.approved_for_ingestion:
        if not manifest.get_required_documents():
            raise ValueError("Manifest đã duyệt phải có văn bản bắt buộc.")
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
