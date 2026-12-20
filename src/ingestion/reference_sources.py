"""Rebuild the reference-only texts from pinned PDF, HTML and legacy RTF files."""

import argparse
import re
import subprocess
import time
import unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

from src.ingestion.review_references import digest, table

# Legacy government RTFs use TCVN3 with upper-case glyphs in separate fonts.
# Use this transcription for locating anchors only.
TCVN3 = str.maketrans(
    "µ¸¶·¹¨»¾¼½Æ©ÇÊÈÉË®ÌÐÎÏÑªÒÕÓÔÖ×ÝØÜÞßãáâä«åèæçé¬êíëìîïóñòô­õøö÷ùúýûüþ¡¢§£¤¥¦",
    "àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵĂÂĐÊÔƠƯ",
)

HOSTS = {"datafiles.chinhphu.vn", "g7.cdnchinhphu.vn", "vanban.chinhphu.vn"}


def extract(path):
    if path.suffix == ".html":
        soup = BeautifulSoup(path.read_text("utf8"), "lxml")
        return "\n".join(p.get_text() for p in soup.select(".document-detail p"))
    if path.suffix == ".rtf":
        cmd = ["pandoc", "-f", "rtf", "-t", "plain", "--wrap=none", str(path)]
        return subprocess.check_output(cmd, timeout=90).decode().translate(TCVN3)
    cmd = ["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"]
    return subprocess.check_output(cmd, timeout=90).decode()


def normalize(text):
    text = unicodedata.normalize("NFC", text.replace("\r", "").replace("\xa0", " "))
    return "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip()) + "\n"


def gazette_link(portal, position, cache, download):
    origin = urlsplit(portal)
    if origin.scheme != "https" or origin.netloc != "congbao.chinhphu.vn" or position < 1:
        raise ValueError("Invalid gazette reference")
    path = cache / (digest(portal.encode()) + ".html")
    if not path.exists() and download:
        time.sleep(0.5)
        response = requests.get(
            portal,
            allow_redirects=False,
            timeout=40,
            headers={"User-Agent": "LegalSourceAudit/1.0"},
        )
        if response.status_code != 200:
            raise ValueError("Gazette page unavailable")
        path.write_bytes(response.content)
    soup = BeautifulSoup(path.read_text("utf8"), "lxml")
    links = list(
        dict.fromkeys(
            a["href"] for a in soup.select("a[href]") if a["href"].lower().endswith(".pdf")
        )
    )
    if position > len(links):
        raise ValueError("Missing PDF")
    return links[position - 1]


def materialize(row, cache, download):
    url = row["source"]
    if url.startswith("pdf-"):
        url = gazette_link(row["portal"], int(url[4:]), cache, download)
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in HOSTS:
        raise ValueError("Unexpected origin")
    ext = ".pdf" if url.lower().endswith(".pdf") else Path(parsed.path).suffix.lower()
    if ext not in {".pdf", ".rtf"}:
        ext = ".html"
    path = cache / (digest(url.encode()) + ext)
    if not path.exists() and download:
        time.sleep(0.5)
        response = requests.get(
            url, allow_redirects=False, timeout=40, headers={"User-Agent": "LegalSourceAudit/1.0"}
        )
        if response.status_code != 200:
            raise ValueError(f"Download failed: {response.status_code}")
        if digest(response.content) != row["file_sha256"]:
            raise ValueError(f"Upstream file changed: {url}")
        path.write_bytes(response.content)
    if digest(path.read_bytes()) != row["file_sha256"]:
        raise ValueError(f"Unexpected file: {path}")
    return extract(path)


def prepare(cache, output, download=False):
    cache.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    groups = defaultdict(list)
    for row in table("sources"):
        groups[row["document"]].append(row)
    for key, rows in groups.items():
        if not re.fullmatch("[A-Za-z0-9-]+", key):
            raise ValueError("Unexpected document ID")
        data = normalize("\n".join(materialize(r, cache, download) for r in rows)).encode()
        if {r["text_sha256"] for r in rows} != {digest(data)}:
            raise ValueError(f"Different text extraction: {key}")
        (output / f"{key}.txt").write_bytes(data)
    return len(groups)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cache", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--download", action="store_true")
    args = cli.parse_args()
    print(prepare(args.cache, args.output, args.download))
