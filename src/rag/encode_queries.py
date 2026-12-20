"""Offline BGE-M3 query encoder. May run in the separate D12 CUDA environment."""

import hashlib
import json
import os
from pathlib import Path
import sys


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


class BGEEncoder:
    def __init__(self, root=Path("outputs/day12/bge")):
        import torch
        from tokenizers import Tokenizer
        from transformers import AutoModel

        pins = {
            "tokenizer.json": "21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08",
            "pytorch_model.bin": "b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38",
        }
        for name, expected in pins.items():
            if digest(root / name) != expected:
                raise ValueError(f"Unexpected BGE-M3 file: {name}")
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        self.model = (
            AutoModel.from_pretrained(
                str(root),
                torch_dtype=torch.float16,
                local_files_only=True,
                trust_remote_code=False,
                use_safetensors=False,
                weights_only=True,
            )
            .to("cuda:0")
            .eval()
        )
        self.tokens = 0

    def __call__(self, text):
        import torch

        ids = self.tokenizer.encode(text).ids
        if len(ids) > 8192:
            raise ValueError("Query exceeds BGE-M3 context")
        self.tokens += len(ids)
        with torch.inference_mode():
            inputs = torch.tensor([ids], device="cuda:0")
            result = self.model(input_ids=inputs, attention_mask=torch.ones_like(inputs))
            cls = result.last_hidden_state[:, 0].float()
            return torch.nn.functional.normalize(cls, dim=1)[0].cpu().numpy()


if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch

    queries = json.load(sys.stdin.buffer)
    encoder = BGEEncoder()
    vectors = [encoder(q).tolist() for q in queries]
    print(
        json.dumps(
            dict(
                vectors=vectors,
                tokens=encoder.tokens,
                peak_mib=torch.cuda.max_memory_allocated() // (1024 * 1024),
            )
        )
    )
