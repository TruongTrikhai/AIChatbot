"""E4 cross-encoder. Only the scoring worker needs PyTorch and CUDA."""

from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import time

MODEL = "BAAI/bge-reranker-v2-m3"
REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
PINS = {
    "config.json": "13dcd6c31d9fec9d1d8e158702072f62d7fa7d312a64b9fe057bec9a08cfe41a",
    "model.safetensors": "d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286",
    "tokenizer.json": "69564b696052886ed0ac63fa393e928384e0f8caada38c1f4864a9bfbf379c15",
}


def verify(root):
    for name, digest in PINS.items():
        sha = hashlib.sha256()
        with (root / name).open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                sha.update(block)
        if sha.hexdigest() != digest:
            raise ValueError(f"Unexpected reranker file {name}")


def rerank(query, hits, scorer, limit=5):
    """Replace E3 scores by logits, retain retrieval evidence and break ties by E3 order."""
    if not query.strip() or type(limit) is not int or limit < 1:
        raise ValueError("Expected query and positive result count")
    if not hits:
        return []
    pairs = [(query, hit.chunk["embedding_text"]) for hit in hits]
    scores = scorer(pairs)
    ranked = []
    for pos, (hit, score) in enumerate(zip(hits, scores, strict=True), 1):
        if not math.isfinite(score):
            raise ValueError("Invalid reranker logit")
        ranked.append(
            replace(
                hit,
                score=float(score),
                ranks={**hit.ranks, "E3": pos},
                scores={**hit.scores, "E3": hit.score},
            )
        )
    return sorted(ranked, key=lambda hit: -hit.score)[:limit]


class BGEReranker:
    def __init__(self, root=Path("outputs/day14/reranker"), batch_size=4, max_length=1024):
        import torch
        from tokenizers import Tokenizer
        from transformers import AutoModelForSequenceClassification

        if type(batch_size) is not int or batch_size < 1 or not 5 <= max_length <= 8192:
            raise ValueError("Invalid batch size or sequence limit")
        root = Path(root)
        verify(root)
        self.batch_size = batch_size
        self.max_length = max_length
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        self.model = (
            AutoModelForSequenceClassification.from_pretrained(
                str(root),
                local_files_only=True,
                use_safetensors=True,
                trust_remote_code=False,
                torch_dtype=torch.float16,
            )
            .to("cuda:0")
            .eval()
        )
        if (
            next(self.model.parameters()).dtype != torch.float16
            or self.model.config.num_labels != 1
        ):
            raise ValueError("Expected FP16 single-logit model")
        self.tokens = 0

    def __call__(self, pairs):
        import torch

        if any(not q.strip() or not passage.strip() for q, passage in pairs):
            raise ValueError("Empty query or passage")
        sequences = [s.ids for s in self.tokenizer.encode_batch(pairs)]
        if any(len(s) > self.max_length for s in sequences):
            raise ValueError("Reranker pair too long. No silent truncation.")
        order = sorted(range(len(pairs)), key=lambda i: len(sequences[i]))
        result = [0.0] * len(pairs)
        with torch.inference_mode():
            for offset in range(0, len(order), self.batch_size):
                indexes = order[offset : offset + self.batch_size]
                width = len(sequences[indexes[-1]])
                padded = [sequences[i] + [1] * (width - len(sequences[i])) for i in indexes]
                ids = torch.tensor(padded, device="cuda:0")
                mask = (
                    torch.arange(width, device=ids.device)[None, :]
                    < torch.tensor([len(sequences[i]) for i in indexes], device=ids.device)[:, None]
                )
                logits = self.model(input_ids=ids, attention_mask=mask.long()).logits
                for i, value in zip(indexes, logits[:, 0].float().tolist(), strict=True):
                    if not math.isfinite(value):
                        raise ValueError("Non-finite logit")
                    result[i] = value
        self.tokens += sum(map(len, sequences))
        return result


def benchmark(root, pairs):
    import torch
    import transformers

    start = datetime.now(timezone.utc)
    torch.cuda.reset_peak_memory_stats()
    scorer = BGEReranker(root)
    begin = time.perf_counter()
    logits = scorer(pairs)
    elapsed = time.perf_counter() - begin
    return dict(
        model=MODEL,
        revision=REVISION,
        gpu=torch.cuda.get_device_name(0),
        torch=torch.__version__,
        transformers=transformers.__version__,
        start=start.isoformat(),
        end=datetime.now(timezone.utc).isoformat(),
        tokens=scorer.tokens,
        elapsed=elapsed,
        batch=scorer.batch_size,
        peak_mib=torch.cuda.max_memory_allocated() // (1024 * 1024),
        reserved_mib=torch.cuda.max_memory_reserved() // (1024 * 1024),
        input_sha256=hashlib.sha256(json.dumps(pairs).encode()).hexdigest(),
        logits=logits,
    )


if __name__ == "__main__":
    pairs = [tuple(p) for p in json.load(sys.stdin.buffer)]
    print(json.dumps(benchmark(Path("outputs/day14/reranker"), pairs)))
