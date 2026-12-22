"""Standalone Kaggle and Colab worker. The exporter appends public, unlabelled requests."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time


# Pin the exact revisions observed in the first Colab session for subsequent runs.
REVISIONS = {
    "Qwen/Qwen2.5-1.5B-Instruct": "989aa7980e4cf806f80c7fef2b1adb7bc71aa306",
    "Qwen/Qwen3-14B": "40c069824f4251a91eefaf281ebe4c544efd3e18",
    "Qwen/Qwen3-4B": "1cfa9a7208912126459214e8b04321603b3df60c",
}


def utc():
    return datetime.now(timezone.utc).isoformat()


def generate(spec, teacher, index):
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer

    cfg = spec["generation_config"]
    device = "cuda:0"
    torch.manual_seed(spec["seed"])
    torch.cuda.reset_peak_memory_stats()
    started = utc()
    revision = REVISIONS[teacher]
    print(teacher, revision, flush=True)
    tokenizer = AutoTokenizer.from_pretrained(teacher, revision=revision, padding_side="left")
    tokenizer.padding_side = "left"
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    options = {}
    if cfg["precision"] == "nf4":
        from transformers import BitsAndBytesConfig

        options["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )
    model = AutoModelForCausalLM.from_pretrained(
        teacher,
        revision=revision,
        torch_dtype=torch.bfloat16 if cfg["precision"] == "bf16" else torch.float16,
        **options,
        device_map={"": 0},
        use_safetensors=True,
    ).eval()
    if cfg["precision"] == "nf4" and not getattr(model, "is_loaded_in_4bit", False):
        raise ValueError("Expected NF4 model")
    examples = spec["requests"]
    results = []
    batch = cfg["batch_size"]
    t0 = time.monotonic()
    for i in range(0, len(examples), batch):
        rows = examples[i : i + batch]
        strings = [
            tokenizer.apply_chat_template(
                [
                    dict(role="system", content=spec["system"]),
                    dict(role="user", content=r["prompt"]),
                ],
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=cfg["enable_thinking"],
            )
            for r in rows
        ]
        data = tokenizer(strings, add_special_tokens=False, padding=True, return_tensors="pt").to(
            device
        )
        with torch.inference_mode():
            output = model.generate(
                **data,
                do_sample=cfg["do_sample"],
                max_new_tokens=cfg["max_new_tokens"],
                pad_token_id=tokenizer.pad_token_id,
            )[:, data.input_ids.shape[1] :].tolist()
        for r, tokens, length in zip(
            rows, output, data.attention_mask.sum(1).tolist(), strict=True
        ):
            stop = tokenizer.eos_token_id in tokens
            tokens = tokens[: tokens.index(tokenizer.eos_token_id) + 1] if stop else tokens
            results.append(
                dict(
                    id=r["id"],
                    raw=tokenizer.decode(tokens, skip_special_tokens=True).strip(),
                    prompt_tokens=length,
                    output_tokens=len(tokens),
                    truncated=not stop and len(tokens) == cfg["max_new_tokens"],
                )
            )
        print(index, len(results), flush=True)
    record = dict(
        pilot_sha256=spec["pilot_sha256"],
        model=teacher,
        teacher_model_revision=revision,
        generation_config=cfg,
        seed=spec["seed"],
        platform=spec["platform"],
        runtime=transformers.__version__,
        hardware=torch.cuda.get_device_name(),
        peak_vram_mb=torch.cuda.max_memory_allocated() // 2**20,
        started_at=started,
        ended_at=utc(),
        seconds=time.monotonic() - t0,
        outputs=results,
    )
    if spec.get("version") == "teacher14-v1":
        record["request_sha256"] = hashlib.sha256(
            json.dumps(spec, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
    Path(f"teacher_{index}.json").write_text(
        json.dumps(record, ensure_ascii=False), encoding="utf8"
    )

    if spec["platform"] == "colab" and spec.get("version") != "teacher14-v1":
        # Transfer the complete output before the short-lived VM is released.
        import base64
        import gzip

        data = json.dumps(record, ensure_ascii=False).encode()
        encoded = base64.b64encode(gzip.compress(data)).decode()
        for n in range(0, len(encoded), 600):
            print(f"D26|{index}|{n}|{encoded[n:n+600]}|END", flush=True)
        print(f"D26|{index}|SHA|{hashlib.sha256(data).hexdigest()}|END", flush=True)


def main(spec):
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
    os.environ["HF_HUB_DOWNLOAD_TIMEOUT"] = "90"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    import gc
    import traceback
    import torch

    if spec.get("version") == "teacher14-v1":
        if spec["revisions"] != {m: REVISIONS[m] for m in spec["teachers"]}:
            raise ValueError("Unexpected model revision")
        if any(Path(f"teacher_{i}.json").exists() for i in range(len(spec["teachers"]))):
            raise ValueError("Use a fresh directory")
    print("Pilot GPU", torch.cuda.get_device_name(), flush=True)
    for index, teacher in enumerate(spec["teachers"]):
        try:
            generate(spec, teacher, index)
        except Exception:
            traceback.print_exc()
        gc.collect()
        torch.cuda.empty_cache()
    if not all(Path(f"teacher_{i}.json").exists() for i in range(len(spec["teachers"]))):
        raise RuntimeError("Incomplete teacher pilot")


if __name__ == "__main__" and Path("requests.json").is_file():
    main(json.loads(Path("requests.json").read_text(encoding="utf8")))
