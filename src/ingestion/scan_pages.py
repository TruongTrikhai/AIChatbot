"""Offline OCR for the reviewed image-only PDFs and sideways forms."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from src.ingestion.legal_parser import StructureError

VIE_HASH = "b6b49293d95d0b6dbd8780174627e82c75be957b6f4ed9862155540d6b00bb45"
# Main article starts, by one-based PDF page. Quoted replacements stay inside them.
ARTICLE_PAGES = {
    "luat_52_2026": [1, 4, 6, 8, 8, 9],
    "luat_57_2026": [1, 9],
}
PDF_HASHES = {
    "luat_52_2026": "99a737766c2d05dc481130b5e8f66087b902e7f53d1efcc9ef0f5b9c9fd522ea",
    "luat_57_2026": "7c641be25e99f59864d3f8f00d8241f8b63301ae643cbddd28943e485b65403f",
    "nd_145_2020": "38de13854df47d0e27ee497b86272f874742cea7e68f1be26d81587ff95f170b",
}


def recognize(pdf: Path, model_dir: Path, *, forms: bool) -> dict[int, str]:
    if sha256((model_dir / "vie.traineddata").read_bytes()).hexdigest() != VIE_HASH:
        raise StructureError("Unexpected Vietnamese OCR model")
    with TemporaryDirectory() as temp:

        def page(n):
            stem = Path(temp) / str(n)
            subprocess.run(
                [
                    "pdftoppm",
                    "-gray",
                    "-r",
                    "260",
                    "-singlefile",
                    "-f",
                    str(n),
                    "-l",
                    str(n),
                    str(pdf),
                    str(stem),
                ],
                check=True,
                timeout=90,
            )
            image = stem.with_suffix(".pgm")
            if forms:
                from PIL import Image

                with Image.open(image) as im:
                    image = stem.with_suffix(".png")
                    im.transpose(Image.Transpose.ROTATE_270).save(image)
            raw = subprocess.run(
                [
                    "tesseract",
                    str(image),
                    "stdout",
                    "--tessdata-dir",
                    str(model_dir.resolve()),
                    "-l",
                    "vie",
                    "--psm",
                    "11" if forms else "6",
                ],
                check=True,
                capture_output=True,
                timeout=120,
                env=dict(os.environ, OMP_THREAD_LIMIT="1"),
            ).stdout.decode("utf8")
            if len(raw.strip()) < 100 or "\f" in raw:
                raise StructureError(f"Failed OCR on {pdf.name} page {n}")
            return n, raw

        with ThreadPoolExecutor(max_workers=4) as pool:
            return dict(pool.map(page, (16, 17) if forms else range(1, 10)))
