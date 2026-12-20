"""Kaggle private GPU script. It takes no questions or labels from the evaluation suite."""

from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import time

os.environ["HF_HUB_DISABLE_XET"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

import numpy as np
import torch
import transformers
from transformers import AutoModel, AutoTokenizer

REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
MODEL = "BAAI/bge-m3"
INPUT_SHA = "ff96b2a13d37a5f95dfb4955383748c801b297eb8554af8bc2b2fe36d0caca4e"
PROBES = ["Thời gian thử việc", "Tiền lương làm thêm giờ", "Nghỉ hằng năm"]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@torch.inference_mode()
def run(local=False):
    root = Path("outputs/day12") if local else Path("/kaggle")
    source = root / ("dataset" if local else "input")
    destination = root / ("local" if local else "working")
    destination.mkdir(parents=True, exist_ok=True)
    model_id = str(root / "bge") if local else MODEL
    batch_size = 12 if local else 32
    if local and digest(root / "bge/pytorch_model.bin") != (
        "b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38"
    ):
        raise ValueError("Wrong model weights")
    start = datetime.now(timezone.utc)
    assert torch.cuda.is_available(), "GPU required"
    gpu = torch.cuda.get_device_name(0)
    print(gpu, torch.__version__, transformers.__version__, flush=True)
    (path,) = source.rglob("bge_inputs_v1.jsonl*")
    data = path.read_bytes()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    if hashlib.sha256(data).hexdigest() != INPUT_SHA:
        raise ValueError("Wrong input snapshot")
    rows = [json.loads(line) for line in data.splitlines()]
    ids = [row["qdrant_point_id"] for row in rows]
    assert len(set(ids)) == len(rows) == 7584
    texts = [row["embedding_text"] for row in rows] + PROBES
    tokenizer = AutoTokenizer.from_pretrained(model_id, revision=REVISION, trust_remote_code=False)
    model = (
        AutoModel.from_pretrained(
            model_id,
            revision=REVISION,
            trust_remote_code=False,
            torch_dtype=torch.float16,
            weights_only=True,
        )
        .to("cuda:0")
        .eval()
    )
    assert next(model.parameters()).dtype == torch.float16
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    result = np.empty((len(texts), 1024), dtype=np.float32)
    tokens = 0
    begin = time.perf_counter()
    for offset in range(0, len(order), batch_size):
        indices = order[offset : offset + batch_size]
        if offset % (batch_size * 50) == 0:
            print(offset, "of", len(order), flush=True)
        batch = tokenizer(
            [texts[i] for i in indices], padding=True, truncation=False, return_tensors="pt"
        )
        if batch.input_ids.shape[1] > 512:
            raise ValueError("Input too long")
        tokens += int(batch.attention_mask.sum())
        cls = model(**batch.to("cuda:0")).last_hidden_state[:, 0].float()
        result[indices] = torch.nn.functional.normalize(cls, dim=-1).cpu().numpy()
    elapsed = time.perf_counter() - begin
    if not np.allclose(np.linalg.norm(result, axis=1), 1, atol=1e-5):
        raise ValueError("Invalid vectors")
    path = destination / "bge_v1.npz"
    np.savez(
        path,
        ids=np.array(ids),
        dense=result[: len(ids)],
        probes=result[len(ids) :],
        questions=np.array(PROBES),
    )
    metadata = dict(
        model=MODEL,
        revision=REVISION,
        dtype="float16",
        pooling="cls_l2",
        torch=torch.__version__,
        transformers=transformers.__version__,
        gpu=gpu,
        visible_gpus=torch.cuda.device_count(),
        input_sha256=INPUT_SHA,
        output_sha256=digest(path),
        rows=len(rows),
        dimension=1024,
        tokens=tokens,
        peak_mib=torch.cuda.max_memory_allocated() / 2**20,
        encoding_seconds=elapsed,
        started_at=start.isoformat(),
        ended_at=datetime.now(timezone.utc).isoformat(),
    )
    path.with_suffix(".json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
    print(metadata, flush=True)


if __name__ == "__main__":
    run(local=os.environ.get("D12_LOCAL") == "1")
