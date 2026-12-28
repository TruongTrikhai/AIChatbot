"""No network or local corpus required."""

import csv
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests
import yaml

from configs.settings import settings
from src.ingestion import crawler as c


URL = "https://vanban.chinhphu.vn/?pageid=27160&docid=1"
LINK = "https://datafiles.chinhphu.vn/public.pdf"
PDF = b"%PDF-1.7\nfixture\n%%EOF\n"


class Reply:
    def __init__(self, status=200, body=PDF, **headers):
        self.status_code = status
        self.headers = headers
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_content(self, size):
        yield self.body[:4]
        yield self.body[4:]


def test_rate_timeout_transient_retry_and_no_redirects(monkeypatch):
    client = Mock()
    client.get.side_effect = [
        requests.Timeout(),
        Reply(429, **{"Retry-After": "4"}),
        Reply(),
        Reply(),
    ]
    clock = Mock()
    clock.monotonic.return_value = 0.0
    clock.sleep.side_effect = lambda delay: setattr(
        clock.monotonic, "return_value", clock.monotonic.return_value + delay
    )
    monkeypatch.setattr(c, "time", clock)
    fetcher = c.Fetcher(client)
    assert fetcher.get(URL) == (PDF, 3)
    assert fetcher.get(URL) == (PDF, 1)
    assert [x.args[0] for x in clock.sleep.call_args_list] == [1, 4, 1]
    assert all(
        x.kwargs["timeout"] == (8, 45) and not x.kwargs["allow_redirects"]
        for x in client.get.call_args_list
    )


@pytest.mark.parametrize("code,tries", [(302, 1), (403, 1), (404, 1), (503, 3)])
def test_bounded_attempts(monkeypatch, code, tries):
    monkeypatch.setattr(c.time, "sleep", lambda _: None)
    client = Mock()
    client.get.return_value = Reply(code)
    with pytest.raises(c.Unavailable):
        c.Fetcher(client).get(URL)
    assert client.get.call_count == tries


@pytest.mark.parametrize(
    "url",
    [
        "http://vanban.chinhphu.vn/",
        "https://example.org/",
        "https://vanban.chinhphu.vn@example.org/",
    ],
)
def test_reject_unapproved_urls_before_request(url):
    client = Mock()
    with pytest.raises(c.SourceError):
        c.Fetcher(client).get(url)
    client.get.assert_not_called()


def test_body_limit_and_tls_are_not_transient(monkeypatch):
    monkeypatch.setattr(c, "MAX_BYTES", 8)
    client = Mock()
    client.get.side_effect = [
        Reply(),
        Reply(**{"Content-Length": "99"}),
        requests.exceptions.SSLError(),
    ]
    for _ in range(3):
        with pytest.raises(c.SourceError):
            c.Fetcher(client, interval=0).get(URL)
    assert client.get.call_count == 3


@pytest.fixture
def source(tmp_path):
    raw = yaml.safe_load(settings.paths.manifest_file.read_text(encoding="utf8"))
    doc = raw["documents"][0]
    raw["documents"] = [doc]
    doc.update(doc_slug="law", official_source_url=URL, official_pdf_urls=[LINK, LINK + "2.pdf"])
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf8")
    manual = tmp_path / "manual"
    folder = manual / "law"
    folder.mkdir(parents=True)
    html = folder / "vanban.html"
    html.write_text(
        f'<p>Số ký hiệu {doc["doc_number"]}</p><p>Ngày ban hành 20-11-2019 Ngày có hiệu lực 01-01-2021</p>'
        f'<a href="{LINK}">A</a><a href="{LINK}2.pdf">B</a>',
        encoding="utf8",
    )
    inventory = tmp_path / "pins.csv"
    with inventory.open("w", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["doc_slug", "source", "snapshot", "url_or_portal", "sha256"])
        for name, url, kind in [
            ("vanban-1.pdf", LINK, "vanban"),
            ("vanban-2.pdf", LINK + "2.pdf", "vanban"),
            ("congbao-1.pdf", doc["text_source_url"], "congbao"),
        ]:
            (folder / name).write_bytes(PDF)
            writer.writerow(["law", kind, "law/" + name, url, c.sha256(PDF)])
    kwargs = dict(manifest_path=manifest, inventory_path=inventory)
    return SimpleNamespace(
        run=lambda **opt: c.crawl(output_root=tmp_path / "raw", manual_dir=manual, **kwargs, **opt),
        check=lambda index: c.verify(index, **kwargs),
        inventory=inventory,
        folder=folder,
        manual=manual,
        html=html,
        manifest=manifest,
    )


def test_offline_multiple_parts_and_recheck(source, monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("unexpected network")

    monkeypatch.setattr(c.Fetcher, "get", refuse)
    a = source.run(offline=True, supplements=source.manual)
    b = source.run(offline=True)
    assert a.parent != b.parent
    assert source.check(a) == 4 and source.check(b) == 3
    path = a.parent / "law" / "vanban-2.pdf"
    path.write_bytes(PDF + b"changed")
    with pytest.raises(c.SourceError, match="integrity"):
        source.check(a)
    assert source.check(b) == 3


def test_unavailable_falls_back_and_records_provenance(source, monkeypatch):
    monkeypatch.setattr(c.Fetcher, "get", Mock(side_effect=c.Unavailable("HTTP 403")))
    index = source.run()
    assert source.check(index) == 3
    assets = json.loads(index.read_text("utf8"))["documents"][0]["assets"]
    assert all(
        a["method"] == "manual_fallback" and a["fallback_reason"] == "HTTP 403" for a in assets
    )


@pytest.mark.parametrize(
    "problem", ["number", "date", "missing_link", "missing_file", "html_as_pdf", "changed_pdf"]
)
def test_invalid_snapshot_blocks_completion(source, problem):
    edits = {
        "number": ("45/2019", "99/2019"),
        "date": ("01-01-2021", "01-01-2022"),
        "missing_link": (LINK + "2.pdf", LINK),
    }
    if problem in edits:
        source.html.write_text(
            source.html.read_text("utf8").replace(*edits[problem]), encoding="utf8"
        )
    else:
        part = source.folder / "vanban-2.pdf"
        if problem == "missing_file":
            part.unlink()
        else:
            part.write_bytes(
                b"<html>error</html>" if problem == "html_as_pdf" else b"%PDF-1.4\n%%EOF"
            )
    index = source.run(offline=True)
    report = json.loads(index.read_text("utf8"))
    assert report["complete"] == 0 and report["status"] == "needs_review" and report["errors"]
    with pytest.raises(c.SourceError):
        source.check(index)


def test_unapproved_manifest_and_slug_traversal(source):
    raw = yaml.safe_load(source.manifest.read_text("utf8"))
    for approved in (False, True):
        raw["approved_for_ingestion"] = approved
        raw["documents"][0]["doc_slug"] = "../outside"
        source.manifest.write_text(yaml.safe_dump(raw), encoding="utf8")
        with pytest.raises(c.SourceError):
            source.run(offline=True)


def test_verify_detects_missing_entry_even_if_counts_unchanged(source):
    index = source.run(offline=True)
    data = json.loads(index.read_text("utf8"))
    data["documents"][0]["assets"].pop()
    index.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(c.SourceError, match="count"):
        source.check(index)


def test_missing_pdf_pins_stop_before_any_fetch(source, monkeypatch):
    mock = Mock()
    monkeypatch.setattr(c.Fetcher, "get", mock)
    source.inventory.write_text("doc_slug,source,snapshot,url_or_portal,sha256\n", encoding="utf8")
    with pytest.raises(c.SourceError, match="inventory"):
        source.run()
    mock.assert_not_called()


def test_changed_online_pdf_is_preserved_and_never_masked_by_manual_copy(source, monkeypatch):
    changed = b"%PDF-1.7\nrevision\n%%EOF"
    results = [(source.html.read_bytes(), 1), (PDF, 1), (changed, 1)]
    monkeypatch.setattr(c.Fetcher, "get", Mock(side_effect=results))
    index = source.run()
    report = json.loads(index.read_text("utf8"))
    asset = report["documents"][0]["assets"][-1]
    assert asset["status"] == "hash_mismatch" and asset["method"] == "http"
    assert (index.parent / asset["path"]).read_bytes() == changed
    assert report["status"] == "needs_review"
    with pytest.raises(c.SourceError):
        source.check(index)
