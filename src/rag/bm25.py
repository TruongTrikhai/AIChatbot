"""Versioned Vietnamese BM25 indexes. Use the same analyzer on documents and queries."""

from collections import Counter
from contextlib import closing
from datetime import date
from hashlib import sha256
import json
import math
from functools import lru_cache
import re
import sqlite3
import unicodedata

from src.ingestion.amendments import OCR_CHANGE, excluded_versions, held
from src.ingestion.corpus import CORPUS, checked
from src.ingestion.publish_corpus import DIGEST

ROOT = CORPUS.parent / "bm25"
VARIANTS = ("whitespace", "word", "ngrams")
DOCUMENT = re.compile(r"\b(\d{1,4})\s*[/–-]\s*(\d{4})\s*[/–-]\s*(n[đd]\s*[-–]?\s*cp|qh\s*\d+)\b")
ALIASES = {
    "bllđ": "bộ luật lao động",
    "bllđ2019": "bộ luật lao động 2019",
    "hđlđ": "hợp đồng lao động",
    "bhxh": "bảo hiểm xã hội",
    "bhtn": "bảo hiểm thất nghiệp",
    "nlđ": "người lao động",
    "nsdlđ": "người sử dụng lao động",
}
CITATION = re.compile(r"\bvb\d+_\d{4}_(?:ndcp|qh\d+)\b")
K1, B = 1.2, 0.75


def normalize(text):
    def number(match):
        suffix = re.sub(r"[\s–-]", "", match[3]).replace("đ", "d")
        return f"vb{match[1]}_{match[2]}_{suffix}"

    text = unicodedata.normalize("NFC", text).casefold()
    text = DOCUMENT.sub(number, text)
    return " ".join(ALIASES.get(w, w) for w in re.findall(r"\w+", text))


@lru_cache(maxsize=1)
def segmenter():
    from importlib.metadata import version
    from underthesea import word_tokenize

    if version("underthesea") != "8.3.0" or version("underthesea-core") != "1.0.5":
        raise ValueError("Unexpected Vietnamese tokenizer version")
    return word_tokenize


def tokenize(text, variant):
    cleaned = normalize(text)
    words = cleaned.split()
    if variant == "whitespace":
        return words
    if variant == "word":
        word_tokenize = segmenter()
        tokens = []
        for part in re.split(f"({CITATION.pattern})", cleaned):
            if CITATION.fullmatch(part):
                tokens.append(part)
            elif part.strip():
                tokens.extend(word_tokenize(part.strip(), format="text").split())
        return tokens
    if variant == "ngrams":
        grams = words + [f"w:{a}_{b}" for a, b in zip(words, words[1:])]
        for word in words:
            if not CITATION.fullmatch(word):
                padded = "^" + word + "$"
                grams.extend("c:" + padded[i : i + 3] for i in range(len(padded) - 2))
        return grams
    raise ValueError("Unknown BM25 variant")


def configuration(variant, digest):
    if variant not in VARIANTS:
        raise ValueError("Unknown BM25 variant")
    config = dict(
        corpus_sha256=digest,
        input="embedding_text",
        variant=variant,
        normalization="nfc_casefold_legal_v1",
        aliases=ALIASES,
        k1=K1,
        b=B,
        idf="log1p",
        schema=1,
    )
    if variant == "word":
        config.update(segmenter="underthesea==8.3.0", core="1.0.5")
    if variant == "ngrams":
        config.update(word_lengths=[1, 2], char_length=3, boundaries="^$")
    return json.dumps(config, ensure_ascii=False, sort_keys=True)


def index_path(variant, digest=DIGEST, root=ROOT):
    key = sha256(configuration(variant, digest).encode()).hexdigest()[:16]
    return root / f"v1_{variant}_{key}.sqlite"


def build(rows, variant, digest=DIGEST, root=ROOT):
    config = configuration(variant, digest)
    path = index_path(variant, digest, root)
    root.mkdir(parents=True, exist_ok=True)
    if path.exists():
        with closing(sqlite3.connect(path)) as db:
            if db.execute("SELECT config,n FROM meta").fetchone() != (config, len(rows)):
                raise ValueError("Index metadata mismatch")
        return path
    pending = path.with_suffix(".building")
    if pending.exists():
        raise FileExistsError(pending)
    with closing(sqlite3.connect(pending)) as db:
        db.executescript("""
            CREATE TABLE docs(id INTEGER PRIMARY KEY, chunk TEXT UNIQUE, version TEXT,
                              start INTEGER, stop INTEGER, length INTEGER);
            CREATE TABLE postings(term TEXT, doc INTEGER, tf INTEGER);
            CREATE TABLE meta(config TEXT,n INTEGER,avgdl REAL);
        """)
        for i, row in enumerate(rows):
            terms = tokenize(row["embedding_text"], variant)
            if not terms:
                raise ValueError("Empty analyzed text")
            start, stop = interval(row)
            db.execute(
                "INSERT INTO docs VALUES (?,?,?,?,?,?)",
                (i, row["chunk_id"], row["version_id"], start, stop, len(terms)),
            )
            db.executemany(
                "INSERT INTO postings VALUES (?,?,?)",
                ((term, i, count) for term, count in Counter(terms).items()),
            )
        db.executescript("""
            CREATE INDEX terms ON postings(term);
            CREATE TABLE frequencies(term TEXT PRIMARY KEY, df INTEGER);
            INSERT INTO frequencies SELECT term,count(*) FROM postings GROUP BY term;
            ANALYZE;
        """)
        db.execute("INSERT INTO meta SELECT ?,count(*),avg(length) FROM docs", (config,))
        db.commit()
    pending.rename(path)
    return path


def bounds(when, through=None):
    """Inclusive candidate window, expressed as ordinals for both indexes."""
    if type(when) is not date or (through is not None and type(through) is not date):
        raise ValueError("Expected calendar dates")
    if through and through < when:
        raise ValueError("Reversed candidate window")
    return when.toordinal(), (through or when).toordinal()


def interval(row):
    start = date.fromisoformat(row["valid_from"]).toordinal()
    stop = (
        date.fromisoformat(row["valid_to"]).toordinal()
        if row["valid_to"]
        else date.max.toordinal() + 1
    )
    if start >= stop:
        raise ValueError("Empty validity interval")
    return start, stop


def search(
    text, when: date, variant, limit=10, digest=DIGEST, root=ROOT, *, through=None, eligible=None
):
    """Global BM25 statistics. Only eligible postings are scored before ranking."""
    if limit < 1:
        raise ValueError("Positive limit required")
    first, last = bounds(when, through)
    excluded = excluded_versions(last, first)
    future = last >= OCR_CHANGE.toordinal()
    terms = set(tokenize(text, variant))
    path = index_path(variant, digest, root)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        config, n, avg = db.execute("SELECT * FROM meta").fetchone()
        if config != configuration(variant, digest):
            raise ValueError("Incompatible index")
        scores = Counter()
        for term in sorted(terms):
            freq = db.execute("SELECT df FROM frequencies WHERE term=?", (term,)).fetchone()
            if not freq:
                continue
            idf = math.log1p((n - freq[0] + 0.5) / (freq[0] + 0.5))
            for chunk, version, dl, tf in db.execute(
                """
                SELECT d.chunk,d.version,d.length,p.tf FROM postings p JOIN docs d ON p.doc=d.id
                WHERE p.term=? AND d.start<=? AND d.stop>?
            """,
                (term, first, last),
            ):
                if (
                    version in excluded
                    or (future and held(version))
                    or (eligible is not None and chunk not in eligible)
                ):
                    continue
                scores[chunk, version] += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * dl / avg))
    return [(chunk, version, score) for (chunk, version), score in scores.most_common(limit)]


if __name__ == "__main__":
    records = [json.loads(line) for line in checked(CORPUS, DIGEST).splitlines()]
    for name in VARIANTS:
        file = build(records, name)
        print(name, file, file.stat().st_size, flush=True)
