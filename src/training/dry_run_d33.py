"""Standalone D33 Unsloth smoke test. No dataset input or adapter publishing."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import time

BASE = "unsloth/Qwen2.5-7B-Instruct-bnb-4bit"
SEED = 20261222
STEPS = 50
CUT = 25
LIMIT = 1536
RANK = 8
MODULES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fingerprint(path):
    with path.open("rb") as f:
        h = sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def messages(index):
    require(type(index) is int and 0 <= index < STEPS, "Invalid synthetic index")
    # Fictional inventory codes. Include a long context every ten steps.
    n = 62 if index % 10 == 0 else 4 + index % 9
    target = (index * 13 + 1) % n

    def code(i):
        return f"BOX-{(i*719+index*101+23)%10000:04}"

    inventory = "\n".join(f"Item {i:03} has inventory label {code(i)}." for i in range(n))
    return [
        dict(
            role="system", content="This is fictional inventory. Return just the requested label."
        ),
        dict(role="user", content=inventory + f"\nWhat is the label of item {target:03}?"),
        dict(role="assistant", content=code(target)),
    ]


def encode(tok, index):
    rows = messages(index)

    def render(turns, generate):
        text = tok.apply_chat_template(turns, tokenize=False, add_generation_prompt=generate)
        return text, tok.encode(text, add_special_tokens=False)

    prompt, prefix = render(rows[:-1], True)
    full, ids = render(rows, False)
    require(prompt.endswith("<|im_start|>assistant\n"), "Wrong ChatML assistant prefix")
    require(full == prompt + rows[-1]["content"] + "<|im_end|>\n", "Unexpected ChatML suffix")
    require(ids[: len(prefix)] == prefix and len(ids) <= LIMIT, "Prefix mismatch or truncation")
    eos = tok.convert_tokens_to_ids("<|im_end|>")
    require(eos == tok.eos_token_id and ids[len(prefix) :].count(eos) == 1, "Invalid EOS")
    stop = ids.index(eos, len(prefix)) + 1
    require(tok.decode(ids[len(prefix) : stop - 1]) == rows[-1]["content"], "Loss span mismatch")
    labels = [-100] * len(prefix) + ids[len(prefix) : stop] + [-100] * (len(ids) - stop)
    require(len(labels) == len(ids) and stop > len(prefix) + 1, "No answer tokens")
    return ids, labels


def now():
    return datetime.now(timezone.utc).isoformat()


def run(mode, folder, expected):
    import unsloth
    import torch
    from huggingface_hub import model_info

    start = now()
    gpu = torch.cuda.get_device_name(0)
    require(any(name in gpu for name in ("L4", "T4", "A100")), "Unexpected GPU")
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    path = folder / "step25.pt"
    if mode == "resume":
        require(expected and fingerprint(path) == expected, "Checkpoint digest mismatch")
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        require(checkpoint["step"] == CUT and checkpoint["base"] == BASE, "Unexpected checkpoint")
        revision = checkpoint["revision"]
    else:
        require(not path.exists(), "Use a fresh directory")
        revision = model_info(BASE).sha
    folder.mkdir(parents=True, exist_ok=True)
    print("D33", gpu, mode, revision, flush=True)
    model, tok = unsloth.FastLanguageModel.from_pretrained(
        model_name=BASE,
        revision=revision,
        max_seq_length=LIMIT,
        dtype=dtype,
        load_in_4bit=True,
    )
    require(any("Linear4bit" in type(m).__name__ for m in model.modules()), "Missing 4-bit layers")
    model = unsloth.FastLanguageModel.get_peft_model(
        model,
        r=RANK,
        target_modules=MODULES,
        lora_alpha=16,
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=SEED,
    )
    model.config.use_cache = False
    model.train()
    params = {name: p for name, p in model.named_parameters() if p.requires_grad}
    require(params and all("lora_" in name for name in params), "Non-adapter parameter enabled")
    if dtype == torch.float16:
        for p in params.values():
            p.data = p.data.float()
    scaler = torch.amp.GradScaler("cuda", enabled=dtype == torch.float16, init_scale=128.0)
    optimizer = torch.optim.AdamW(list(params.values()), lr=2e-5, weight_decay=0.01)
    examples = [encode(tok, i) for i in range(STEPS)]
    data_hash = sha256(json.dumps(examples).encode()).hexdigest()
    if mode == "resume":
        require(
            checkpoint["data"] == data_hash and list(checkpoint["params"]) == list(params),
            "Checkpoint context mismatch",
        )
        with torch.no_grad():
            for name, p in params.items():
                p.copy_(checkpoint["params"][name])
                require(
                    torch.equal(p.detach().cpu(), checkpoint["params"][name]), "Adapter mismatch"
                )
        optimizer.load_state_dict(checkpoint["optimizer"])
        scaler.load_state_dict(checkpoint["scaler"])
        require(
            len(optimizer.state) == len(params)
            and all(int(x["step"]) == CUT for x in optimizer.state.values()),
            "Optimizer mismatch",
        )
        torch.set_rng_state(checkpoint["rng"])
        torch.cuda.set_rng_state(checkpoint["cuda_rng"])
        del checkpoint
    first = 0 if mode == "start" else CUT
    last = CUT if mode == "start" else STEPS
    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()
    t = time.monotonic()
    losses = []
    inputs = outputs = 0
    sample = next(p for name, p in params.items() if "lora_B" in name)
    before = sample.detach().clone()
    for index in range(first, last):
        ids, labels = examples[index]
        supervised = sum(v != -100 for v in labels)
        inputs += len(ids) - supervised
        outputs += supervised
        optimizer.zero_grad(set_to_none=True)
        x = torch.tensor([ids], device="cuda")
        y = torch.tensor([labels], device="cuda")
        with torch.autocast("cuda", dtype=dtype):
            loss = model(
                input_ids=x, attention_mask=torch.ones_like(x), labels=y, use_cache=False
            ).loss
        require(math.isfinite(loss.item()), "Non-finite loss")
        losses.append(loss.item())
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(list(params.values()), 1.0, error_if_nonfinite=True)
        scaler.step(optimizer)
        scaler.update()
        if index % 5 == 0 or index + 1 == last:
            print("D33 step", index + 1, "loss", round(losses[-1], 5), flush=True)
    torch.cuda.synchronize()
    elapsed = time.monotonic() - t
    require(not torch.equal(before, sample.detach()), "No adapter update")
    require(all(int(x["step"]) == last for x in optimizer.state.values()), "Step count mismatch")
    if mode == "start":
        with path.open("xb") as f:
            torch.save(
                dict(
                    step=CUT,
                    base=BASE,
                    revision=revision,
                    data=data_hash,
                    params={k: p.detach().cpu() for k, p in params.items()},
                    optimizer=optimizer.state_dict(),
                    scaler=scaler.state_dict(),
                    rng=torch.get_rng_state(),
                    cuda_rng=torch.cuda.get_rng_state(),
                ),
                f,
            )
    report = dict(
        mode=mode,
        base=BASE,
        revision=revision,
        hardware=gpu,
        precision=str(dtype),
        seed=SEED,
        rank=RANK,
        trainable=sum(p.numel() for p in params.values()),
        first_step=first + 1,
        last_step=last,
        losses=losses,
        seconds=elapsed,
        input_tokens=inputs,
        output_tokens=outputs,
        peak_vram_mb=math.ceil(torch.cuda.max_memory_allocated() / 2**20),
        reserved_mb=math.ceil(torch.cuda.max_memory_reserved() / 2**20),
        max_tokens=max(len(x) for x, _ in examples),
        mask_checks=len(examples),
        data_sha256=data_hash,
        checkpoint_sha256=fingerprint(path),
        checkpoint_bytes=path.stat().st_size,
        started_at=start,
        ended_at=now(),
        cuda=torch.version.cuda,
        packages={
            k: version(k)
            for k in [
                "unsloth",
                "unsloth_zoo",
                "torch",
                "transformers",
                "peft",
                "bitsandbytes",
                "triton",
            ]
        },
    )
    with (folder / f"{mode}.json").open("x") as f:
        json.dump(report, f, indent=2)
    print("D33_OK", mode, report["checkpoint_sha256"], round(elapsed, 2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("start", "resume"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    os.environ["WANDB_DISABLED"] = "true"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    run(args.mode, args.folder, args.sha256)
