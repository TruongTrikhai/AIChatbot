"""Collect reviewed legal sources. Each run owns a new directory and never publishes it."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

from bs4 import BeautifulSoup
import requests

from configs.settings import settings
from src.ingestion.manifest import (
    OFFICIAL_ATTACHMENT_HOSTS,
    OFFICIAL_PORTAL_HOSTS,
    LegalDocumentSpec,
    load_legal_manifest,
)

MAX_BYTES = 64 * 1024 * 1024
RETRYABLE = {408, 429, 500, 502, 503, 504}
INVENTORY = settings.paths.docs / "source_checks_d2.csv"


class SourceError(ValueError):
    """A source needs review. Do not silently substitute older content."""


class Unavailable(Exception):
    """A fetch failed. An explicitly supplied manual copy may be used."""


@dataclass(frozen=True)
class Asset:
    slug: str
    name: str
    url: str
    expected_hash: str | None
    supplement: bool = False

    @property
    def relative_path(self) -> str:
        return f"{self.slug}/{self.name}"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _check_origin(url: str, hosts: frozenset[str]) -> None:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc.lower() not in hosts or "\\" in url:
        raise SourceError("unapproved origin")


def _assets(doc: LegalDocumentSpec, inventory: list[dict[str, str]], extra: bool) -> list[Asset]:
    slug = doc.doc_slug
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", slug):
        raise SourceError("invalid document slug")
    portal = doc.official_source_url or ""
    _check_origin(portal, OFFICIAL_PORTAL_HOSTS)
    items = [Asset(slug, "vanban.html", portal, None)]
    known = [r for r in inventory if r["doc_slug"] == slug]
    primary = [r for r in known if r["source"] == "vanban" and r["snapshot"].endswith(".pdf")]
    pins = {r["url_or_portal"]: r["sha256"] for r in primary}
    if len(pins) != len(primary) or set(pins) != set(doc.official_pdf_urls):
        raise SourceError(f"{slug}: source URLs differ from audited inventory")
    if not doc.official_pdf_urls or len(set(doc.official_pdf_urls)) != len(doc.official_pdf_urls):
        raise SourceError(f"{slug}: missing or duplicate attachments")
    if any(
        not re.fullmatch("[0-9a-f]{64}", r["sha256"])
        for r in known
        if r["snapshot"].endswith(".pdf")
    ):
        raise SourceError(f"{slug}: invalid baseline digest")
    for n, url in enumerate(doc.official_pdf_urls, 1):
        _check_origin(url, OFFICIAL_ATTACHMENT_HOSTS)
        items.append(Asset(slug, f"vanban-{n}.pdf", url, pins[url]))
    if extra and doc.text_source_url:
        _check_origin(doc.text_source_url, frozenset({"congbao.chinhphu.vn"}))
        parts = [r for r in known if r["source"] == "congbao"]
        if not parts:
            raise SourceError(f"{slug}: no audited supplementary files")
        for i, part in enumerate(parts, 1):
            name = f"congbao-{i}.pdf"
            if part["snapshot"] != f"{slug}/{name}" or part["url_or_portal"] != doc.text_source_url:
                raise SourceError(f"{slug}: gazette entry does not match inventory")
            items.append(Asset(slug, name, doc.text_source_url, part["sha256"], True))
    return items


class Fetcher:
    """Sequential, paced HTTP GETs. Redirects are never followed."""

    def __init__(self, session, *, interval=1.0, timeout=(8, 45), retries=2):
        if retries < 0 or interval < 0:
            raise ValueError("retries and interval must be non-negative")
        self.session = session
        self.interval = interval
        self.timeout = timeout
        self.retries = retries
        self.next_at = 0.0

    def get(self, url: str) -> tuple[bytes, int]:
        _check_origin(url, OFFICIAL_PORTAL_HOSTS | OFFICIAL_ATTACHMENT_HOSTS)
        for attempt in range(self.retries + 1):
            delay = self.next_at - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self.next_at = time.monotonic() + self.interval
            backoff = 2**attempt
            try:
                with self.session.get(
                    url,
                    stream=True,
                    allow_redirects=False,
                    timeout=self.timeout,
                    headers={
                        "User-Agent": "VNLaborResearch/0.3 (public legal source verification)"
                    },
                ) as response:
                    status = response.status_code
                    if status == 200:
                        size = int(response.headers.get("Content-Length", "0"))
                        if not 0 <= size <= MAX_BYTES:
                            raise SourceError("invalid content length")
                        buf = bytearray()
                        for block in response.iter_content(65536):
                            if len(buf) + len(block) > MAX_BYTES:
                                raise SourceError("body too large")
                            buf.extend(block)
                        if (
                            size
                            and not response.headers.get("Content-Encoding")
                            and len(buf) != size
                        ):
                            raise requests.exceptions.ChunkedEncodingError("short body")
                        return bytes(buf), attempt + 1
                    reason = f"HTTP {status}"
                    if status not in RETRYABLE:
                        raise Unavailable(reason)
                    wait = response.headers.get("Retry-After", "")
                    if wait:
                        if not wait.isdigit() or int(wait) > 60:
                            raise Unavailable(reason + " (retry deferred)")
                        backoff = max(backoff, int(wait))
            except requests.exceptions.SSLError as exc:
                raise SourceError("TLS verification failed") from exc
            except requests.RequestException as exc:
                reason = type(exc).__name__
            if attempt == self.retries:
                raise Unavailable(f"{reason} after {attempt+1} attempts")
            self.next_at = max(self.next_at, time.monotonic() + backoff)


def validate_asset(doc: LegalDocumentSpec, asset: Asset, body: bytes) -> None:
    if not body or len(body) > MAX_BYTES:
        raise SourceError("empty or oversized body")
    if asset.name.endswith(".pdf"):
        if not body.startswith(b"%PDF-") or b"%%EOF" not in body[-2048:]:
            raise SourceError("invalid PDF header or trailer")
        return

    page = BeautifulSoup(body.decode("utf-8-sig"), "html.parser")
    text = " ".join(page.stripped_strings)
    if not re.search(r"Số ký hiệu\s*:?\s*" + re.escape(doc.doc_number) + r"(?=\s|$)", text):
        raise SourceError("wrong document number")
    if urlsplit(asset.url).hostname == "vanban.chinhphu.vn":
        for label, value in [
            ("Ngày ban hành", doc.issued_date),
            ("Ngày có hiệu lực", doc.valid_from),
        ]:
            if value and not re.search(
                label + r"\s*:?\s*" + value.strftime("%d-%m-%Y") + r"(?=\s|$)", text
            ):
                raise SourceError(f"metadata differs: {label}")
        links = {
            urljoin(asset.url, a["href"])
            for a in page.select("a[href]")
            if urlsplit(a["href"]).path.lower().endswith(".pdf")
        }
        if links != set(doc.official_pdf_urls):
            raise SourceError("PDF list differs from manifest")


def _manual(root: Path, asset: Asset) -> bytes:
    path = (root / asset.relative_path).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise SourceError("missing or unsafe manual file")
    if path.stat().st_size > MAX_BYTES:
        raise SourceError("manual file too large")
    if asset.name.endswith(".pdf") and not asset.expected_hash:
        raise SourceError("manual PDF needs an audited hash")
    return path.read_bytes()


def _collect(doc, asset, fetcher, output, manual_dir, offline, supplements):
    method = "http"
    attempts = 0
    failure = None
    if asset.supplement:
        method = "audited_supplement"
        body = _manual(supplements, asset)
    elif offline:
        method = "manual"
        body = _manual(manual_dir, asset)
    else:
        try:
            body, attempts = fetcher.get(asset.url)
        except Unavailable as exc:
            if manual_dir is None:
                raise
            failure = str(exc)
            method = "manual_fallback"
            body = _manual(manual_dir, asset)

    validate_asset(doc, asset, body)
    digest = sha256(body)
    status = "ok"
    if asset.expected_hash and asset.expected_hash != digest:
        # Preserve new evidence but block the run until a human has reviewed the change.
        status = "hash_mismatch"
    dest = output / asset.relative_path
    dest.parent.mkdir(exist_ok=True)
    with dest.open("xb") as f:
        f.write(body)
    return {
        "path": asset.relative_path,
        "source_url": asset.url,
        "method": method,
        "recorded_at": now(),
        "bytes": len(body),
        "content_hash": digest,
        "expected_hash": asset.expected_hash,
        "status": status,
        "attempts": attempts if failure is None else None,
        "fallback_reason": failure,
    }


def crawl(
    manifest_path: Path = settings.paths.manifest_file,
    output_root: Path = settings.paths.data_raw,
    *,
    manual_dir: Path | None = None,
    offline: bool = False,
    supplements: Path | None = None,
    inventory_path: Path = INVENTORY,
) -> Path:
    """Collect a snapshot and return its report, including any failures for manual review."""
    if offline and manual_dir is None:
        raise ValueError("offline requires manual_dir")
    manifest_hash = sha256(manifest_path.read_bytes())
    manifest = load_legal_manifest(manifest_path)
    if not manifest.approved_for_ingestion or sha256(manifest_path.read_bytes()) != manifest_hash:
        raise SourceError("unapproved or changing manifest")
    with inventory_path.open(encoding="utf-8-sig", newline="") as f:
        inventory = list(csv.DictReader(f))
    docs = manifest.get_required_documents()
    plan = [(d, _assets(d, inventory, supplements is not None)) for d in docs]
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:10]
    output = output_root / run_id
    output.mkdir(parents=True, exist_ok=False)
    report = {
        "run_id": run_id,
        "started_at": now(),
        "manifest_version": manifest.manifest_version,
        "manifest_sha256": manifest_hash,
        "hash_algorithm": "sha256",
        "required": len(docs),
        "include_supplements": supplements is not None,
        "complete": 0,
        "documents": [],
        "errors": [],
    }
    with requests.Session() as session:
        session.trust_env = False
        fetcher = Fetcher(session)
        for doc, assets in plan:
            records = []
            for asset in assets:
                try:
                    row = _collect(doc, asset, fetcher, output, manual_dir, offline, supplements)
                    records.append(row)
                    if row["status"] != "ok":
                        raise SourceError(row["status"])
                except (OSError, ValueError, Unavailable) as exc:
                    reason = (
                        str(exc)
                        if isinstance(exc, (SourceError, Unavailable))
                        else type(exc).__name__
                    )
                    report["errors"].append({"path": asset.relative_path, "reason": reason})
            complete = len(records) == len(assets) and all(r["status"] == "ok" for r in records)
            report["documents"].append(
                {
                    "doc_slug": doc.doc_slug,
                    "doc_number": doc.doc_number,
                    "complete": complete,
                    "last_verified_at": doc.last_verified_at.isoformat(),
                    "assets": records,
                }
            )
            report["complete"] += int(complete)
            print(
                f"{doc.doc_slug}: {'OK' if complete else 'REVIEW'} ({len(records)}/{len(assets)})",
                flush=True,
            )
    report["finished_at"] = now()
    report["status"] = "complete" if not report["errors"] else "needs_review"
    tmp = output / "index.json.tmp"
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return tmp.replace(output / "index.json")


def verify(
    index: Path,
    manifest_path: Path = settings.paths.manifest_file,
    inventory_path: Path = INVENTORY,
) -> int:
    """Check the manifest, exact expected paths and file hashes, independent of run counters."""
    data = json.loads(index.read_text(encoding="utf-8"))
    manifest = load_legal_manifest(manifest_path)
    if (
        not manifest.approved_for_ingestion
        or data["manifest_sha256"] != sha256(manifest_path.read_bytes())
        or data["status"] != "complete"
        or data["errors"]
        or data["hash_algorithm"] != "sha256"
    ):
        raise SourceError("incomplete run or mismatched manifest")
    docs = manifest.get_required_documents()
    if (
        len(data["documents"]) != len(docs)
        or data["complete"] != len(docs)
        or data["required"] != len(docs)
    ):
        raise SourceError("document count differs")
    with inventory_path.open(encoding="utf-8-sig", newline="") as f:
        inventory = list(csv.DictReader(f))
    total = 0
    for doc, info in zip(docs, data["documents"]):
        if (
            not info["complete"]
            or info["doc_slug"] != doc.doc_slug
            or info["doc_number"] != doc.doc_number
        ):
            raise SourceError("document differs")
        expected = _assets(doc, inventory, data["include_supplements"])
        if len(expected) != len(info["assets"]):
            raise SourceError(f"asset count differs: {doc.doc_slug}")
        for asset, row in zip(expected, info["assets"]):
            file = index.parent / asset.relative_path
            if (
                not file.resolve().is_relative_to(index.parent.resolve())
                or file.stat().st_size > MAX_BYTES
            ):
                raise SourceError("unsafe file")
            body = file.read_bytes()
            digest = sha256(body)
            if (
                row["path"] != asset.relative_path
                or row["content_hash"] != digest
                or row["bytes"] != len(body)
                or row["status"] != "ok"
                or row["source_url"] != asset.url
                or row["expected_hash"] != asset.expected_hash
                or row["method"]
                not in (
                    {"audited_supplement"}
                    if asset.supplement
                    else {"http", "manual", "manual_fallback"}
                )
                or (asset.expected_hash and asset.expected_hash != digest)
            ):
                raise SourceError(f"integrity failure: {asset.relative_path}")
            validate_asset(doc, asset, body)
            total += 1
    return total


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=settings.paths.manifest_file)
    parser.add_argument("--output-root", type=Path, default=settings.paths.data_raw)
    parser.add_argument(
        "--manual-dir", type=Path, help="Fallback directory for unavailable origins"
    )
    parser.add_argument("--offline", action="store_true", help="Only read from --manual-dir")
    parser.add_argument(
        "--supplements", type=Path, help="Local directory of audited Công báo copies"
    )
    parser.add_argument(
        "--verify", type=Path, metavar="INDEX", help="Verify existing snapshot offline"
    )
    args = parser.parse_args()
    try:
        index = args.verify or crawl(
            args.manifest,
            args.output_root,
            manual_dir=args.manual_dir,
            offline=args.offline,
            supplements=args.supplements,
        )
        print(f"Report: {index}")
        print(f"Verified {verify(index,args.manifest)} files")
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Review required: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
