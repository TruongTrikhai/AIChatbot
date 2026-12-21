"""Local, source-bound previews for review only. No automatic quotation or indexing."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re

from src.ingestion.amendments import VBHN
from src.ingestion.corpus import CORPUS, checked
from src.ingestion.review_references import table, verify_anchor

EDITIONS = {
    "142-2025-ND-CP": (
        "n142cb",
        "932167c0d23c4d45b318b00daeaf4f70a80f04a71048d3045ef1554fc9e32e04",
    ),
    "104-2022-ND-CP": (
        "n104cb",
        "6232ab243d398befd8de2c758930a8bea64ccba8702fd5bdeaaec0357ac5009c",
    ),
    "20-VBHN-2022": (
        "l15c",
        "08e8479d0bf16c7537cc6826df0433bafc84aca5614604f43210d417db2968c8",
    ),
    "171-VBHN-2026": (
        "l15",
        "c938f21c7d0f92f4b3264560c6c3f45508675623115c138cdaf0f98c6feda168",
    ),
    "08-BNV-2026": ("n112", "b43fe664821121037d31fcbef9ed74d20020be11ef50926ae135fc1fcd065420"),
}

CONSOLIDATED_TEXT = Path(
    "data/processed/day5/20261220T112146Z-d27032bfb0/blld_vbhn_18_2026/prepared.txt"
)
CONSOLIDATED_HASH = "8c9c7e65f1707d54cde351a32152d1f59ece40047f4f65785da3b3b7b8a4ee92"


@dataclass(frozen=True)
class Preview:
    edition: str
    target: str
    offset: int
    text: str
    source_sha256: str
    urls: tuple[str, ...]


class Reader:
    """Show a bounded locator preview. It can end inside the provision."""

    def __init__(self, parts, folder=Path("outputs/ref20")):
        self.parts = parts
        self.folder = folder
        self.cache = {}
        self.sources = {s["document"]: s["text_sha256"] for s in table("sources")}

    def _text(self, edition):
        if edition not in self.cache:
            if edition in self.sources:
                text = checked(
                    CORPUS.parent / "backlog" / "sources" / (edition + ".txt"),
                    self.sources[edition],
                ).decode()
            elif edition in self.parts:
                text = "".join(r["verbatim_text"] for r in self.parts[edition])
            else:
                if edition == VBHN:
                    path, digest = CONSOLIDATED_TEXT, CONSOLIDATED_HASH
                else:
                    stem, digest = EDITIONS[edition]
                    path = self.folder / (stem + ".txt")
                text = path.read_text("utf8")
                if sha256(text.encode()).hexdigest() != digest:
                    raise ValueError("Consolidated text changed")
            self.cache[edition] = (text, sha256(text.encode()).hexdigest())
        return self.cache[edition]

    def previews(self, link):
        if link.status != "dated" or not link.url:
            return ()
        urls = (link.url, *link.related_urls)
        if link.edition in {"142-2025-ND-CP", "104-2022-ND-CP"}:
            original = next(r for r in table("anchors") if r["target"] == link.target)
            positions = [(original["source"], link.target, int(original["offset"]))]
            if link.target.endswith("_D8"):
                positions.append(("104-2022-ND-CP", "104-2022-ND-CP_D4_K2", 7522))
            if link.edition == "142-2025-ND-CP":
                if link.target.endswith("_D8"):
                    positions.append((link.edition, "142-2025-ND-CP_D7_K2", 7369))
                else:
                    positions.append((link.edition, "142-2025-ND-CP_D7_K3", 7649))
        elif link.offset is not None:
            positions = [(link.edition, link.target, link.offset)]
        else:
            raise ValueError("Missing preview anchor")
        return tuple(self._excerpt(*position, urls) for position in positions)

    def _excerpt(self, edition, target, offset, urls):
        text, digest = self._text(edition)
        anchor = dict(target=target, source=edition, kind="supplement", offset=offset)
        verify_anchor(anchor, {}, {edition: text})
        excerpt = text[offset : offset + 500].lstrip()
        boundary = re.search(
            r"(?m)^\s*(?:Điều \d+|\d+[a-z]?\.|[a-zđ]\)|\d*\s*CÔNG BÁO)", excerpt[1:]
        )
        if boundary:
            excerpt = excerpt[: 1 + boundary.start()]
        return Preview(edition, target, offset, excerpt.rstrip(), digest, urls)
