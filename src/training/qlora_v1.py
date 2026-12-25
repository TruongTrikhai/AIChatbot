"""QLoRA v1 trainer. Standalone so a single file can be uploaded to Colab.

`probe` runs 50 synthetic steps with the v1 settings. `train` refuses to start
without a Gate C decision bound to the exact config and dataset bytes.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
import math
import os
from pathlib import Path
import random
import time


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def file_sha(path):
    h = sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf8"))
    require(cfg["schema"] == "qlora-v1", "Unknown config")
    require(cfg["micro_batch"] > 0 and cfg["accumulation"] > 0, "Invalid batch")
    require(0 < cfg["probe_cut"] < cfg["probe_steps"], "Invalid probe")
    require(cfg["packing"] is False, "Packing is not implemented")
    return cfg


def authorize(gate_path, config_path, train, val):
    """Bind training to one recorded decision. Fail closed on any difference."""
    require(gate_path is not None and Path(gate_path).is_file(), "Gate C has not allowed training")
    gate = json.loads(Path(gate_path).read_text(encoding="utf8"))
    require(
        gate.get("gate_c") == "train_v1" and gate.get("training_allowed") is True,
        "Gate C has not allowed training",
    )
    require(gate.get("config_sha256") == file_sha(config_path), "Config differs from Gate C")
    require(
        gate.get("dataset_sha256") == dict(train=file_sha(train), val=file_sha(val)),
        "Dataset differs from Gate C",
    )
    return gate


def synthetic(index):
    """Fictional inventory. Lengths follow the Silver set, plus one batch near the limit."""
    lines = 72 if index < 4 else (18, 24, 28, 31, 35, 44)[index % 6]
    target = (index * 13 + 1) % lines

    def code(i):
        return f"BOX-{(i * 719 + index * 101 + 23) % 10000:04}"

    body = "\n".join(f"Item {i:03} has inventory label {code(i)}." for i in range(lines))
    reply = f"answer\nItem {target:03} has inventory label {code(target)}. It is listed once."
    return [
        dict(role="system", content="This is fictional inventory. Return the requested label."),
        dict(role="user", content=f"{body}\nWhat is the label of item {target:03}?"),
        dict(role="assistant", content=reply),
    ]


def encode(tok, rows, limit):
    """Only the assistant reply and its end token carry loss."""
    require([r["role"] for r in rows] == ["system", "user", "assistant"], "Unexpected roles")

    def render(turns, generate):
        text = tok.apply_chat_template(turns, tokenize=False, add_generation_prompt=generate)
        return text, tok.encode(text, add_special_tokens=False)

    prompt, prefix = render(rows[:-1], True)
    full, ids = render(rows, False)
    require(full == prompt + rows[-1]["content"] + "<|im_end|>\n", "Unexpected ChatML")
    require(ids[: len(prefix)] == prefix, "Prefix mismatch")
    require(len(ids) <= limit, "Example exceeds the token limit")
    eos = tok.convert_tokens_to_ids("<|im_end|>")
    require(ids[len(prefix) :].count(eos) == 1, "Invalid end token")
    stop = ids.index(eos, len(prefix)) + 1
    require(tok.decode(ids[len(prefix) : stop - 1]) == rows[-1]["content"], "Loss span mismatch")
    return ids, [-100] * len(prefix) + ids[len(prefix) : stop] + [-100] * (len(ids) - stop)


def collate(batch, pad):
    width = max(len(ids) for ids, _ in batch)
    return (
        [ids + [pad] * (width - len(ids)) for ids, _ in batch],
        [labels + [-100] * (width - len(labels)) for _, labels in batch],
        [[1] * len(ids) + [0] * (width - len(ids)) for ids, _ in batch],
    )


def schedule(step, total, warmup):
    """Linear warmup, then cosine decay to zero. Step counts from zero."""
    if step < warmup:
        return (step + 1) / warmup
    return 0.5 * (1 + math.cos(math.pi * (step - warmup) / max(1, total - warmup)))


def plan(count, cfg):
    """A fixed order of optimizer steps. Resuming slices this same list."""
    size = cfg["micro_batch"] * cfg["accumulation"]
    steps = []
    for epoch in range(cfg["epochs"]):
        order = list(range(count))
        random.Random(cfg["seed"] + epoch).shuffle(order)
        steps.extend(order[i : i + size] for i in range(0, count, size))
    return steps


def track(best, step, value):
    if value < best["loss"]:
        return dict(loss=value, step=step, stale=0)
    return best | dict(stale=best["stale"] + 1)


def finished(best, cfg, probe):
    return not probe and best["stale"] >= cfg["patience"]


def read_rows(path, split):
    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf8").splitlines()]
    require(rows and all(r["split"] == split for r in rows), "Wrong split")
    require(
        all(r["review_status"] == "ai_reviewed" and not r["failures"] for r in rows),
        "Unreviewed or quarantined example",
    )
    return rows


def save_checkpoint(path, state):
    import torch

    tmp = path.with_suffix(".tmp")
    torch.save(state, tmp)
    tmp.replace(path)
    digest = file_sha(path)
    path.with_suffix(".sha256").write_text(digest)
    return digest


def run(args):
    cfg = load_config(args.config)
    probe = args.mode == "probe"
    if not probe:
        authorize(args.gate, args.config, args.train, args.val)
    import unsloth
    import torch

    begun = datetime.now(timezone.utc).isoformat()
    wall = time.monotonic()
    torch.manual_seed(cfg["seed"])
    gpu = torch.cuda.get_device_name(0)
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    model, tok = unsloth.FastLanguageModel.from_pretrained(
        model_name=cfg["base"],
        revision=cfg["revision"],
        max_seq_length=cfg["max_tokens"],
        dtype=dtype,
        load_in_4bit=True,
    )
    require(any("Linear4bit" in type(m).__name__ for m in model.modules()), "Missing 4-bit layers")
    model = unsloth.FastLanguageModel.get_peft_model(
        model,
        r=cfg["rank"],
        target_modules=cfg["modules"],
        lora_alpha=cfg["alpha"],
        lora_dropout=cfg["dropout"],
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=cfg["seed"],
    )
    model.config.use_cache = False
    params = {n: p for n, p in model.named_parameters() if p.requires_grad}
    require(params and all("lora_" in n for n in params), "Non-adapter parameter enabled")
    if dtype == torch.float16:
        for p in params.values():
            p.data = p.data.float()

    size = cfg["micro_batch"] * cfg["accumulation"]
    if probe:
        texts = [synthetic(i) for i in range(cfg["probe_steps"] * size)]
        steps = [list(range(i, i + size)) for i in range(0, len(texts), size)]
        held = [synthetic(i) for i in range(1000, 1016)]
    else:
        texts = [r["messages"] for r in read_rows(args.train, "train")]
        held = [r["messages"] for r in read_rows(args.val, "val")]
        steps = plan(len(texts), cfg)
    data = [encode(tok, r, cfg["max_tokens"]) for r in texts]
    val = [encode(tok, r, cfg["max_tokens"]) for r in held]
    token = sha256(json.dumps([cfg, data, val, steps]).encode()).hexdigest()
    total = len(steps)
    warmup = max(1, round(cfg["warmup_ratio"] * total))
    optimizer = torch.optim.AdamW(
        list(params.values()), lr=cfg["learning_rate"], weight_decay=cfg["weight_decay"]
    )
    scaler = torch.amp.GradScaler("cuda", enabled=dtype == torch.float16, init_scale=128.0)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    first = 0
    best = dict(loss=math.inf, step=0, stale=0)
    best_params = {}
    if args.resume:
        require(file_sha(args.resume) == args.sha256, "Checkpoint digest mismatch")
        saved = torch.load(args.resume, map_location="cpu", weights_only=True)
        require(saved["token"] == token and list(saved["params"]) == list(params), "Different run")
        with torch.no_grad():
            for name, p in params.items():
                p.copy_(saved["params"][name])
                require(torch.equal(p.detach().cpu(), saved["params"][name]), "Adapter mismatch")
        optimizer.load_state_dict(saved["optimizer"])
        scaler.load_state_dict(saved["scaler"])
        torch.set_rng_state(saved["rng"])
        torch.cuda.set_rng_state(saved["cuda_rng"])
        first = saved["step"]
        best = saved["best"]
        best_params = saved["best_params"]
        require(
            all(int(x["step"]) == first for x in optimizer.state.values()), "Optimizer mismatch"
        )
        del saved
    else:
        require(not (out / "last.pt").exists(), "Use a fresh directory")

    def loss_of(batch, count):
        ids, labels, mask = (
            torch.tensor(v, device="cuda") for v in collate(batch, tok.pad_token_id)
        )
        with torch.autocast("cuda", dtype=dtype):
            logits = model(input_ids=ids, attention_mask=mask, use_cache=False).logits
        # Token-weighted, so short answers in a padded batch keep equal weight per token.
        return (
            torch.nn.functional.cross_entropy(
                logits[:, :-1].float().flatten(0, 1),
                labels[:, 1:].flatten(),
                ignore_index=-100,
                reduction="sum",
            )
            / count
        )

    def supervised(batch):
        return sum(v != -100 for _, labels in batch for v in labels)

    def evaluate():
        model.eval()
        with torch.no_grad():
            value = 0.0
            for i in range(0, len(val), cfg["micro_batch"]):
                value += loss_of(val[i : i + cfg["micro_batch"]], supervised(val)).item()
        model.train()
        return value

    def state(step):
        return dict(
            step=step,
            token=token,
            params={k: p.detach().cpu() for k, p in params.items()},
            optimizer=optimizer.state_dict(),
            scaler=scaler.state_dict(),
            rng=torch.get_rng_state(),
            cuda_rng=torch.cuda.get_rng_state(),
            best=best,
            best_params=best_params,
        )

    model.train()
    stop_at = min(total, args.stop_after or total)
    losses = []
    evals = []
    seconds = 0.0
    seen = 0
    digest = None
    reason = "completed"
    step = first
    require(not finished(best, cfg, probe), "This run already stopped early")
    load_peak = math.ceil(torch.cuda.max_memory_allocated() / 2**20)
    torch.cuda.reset_peak_memory_stats()
    setup = time.monotonic() - wall
    while step < stop_at:
        torch.cuda.synchronize()
        t = time.monotonic()
        for group in optimizer.param_groups:
            group["lr"] = cfg["learning_rate"] * schedule(step, total, warmup)
        batch = [data[i] for i in steps[step]]
        count = supervised(batch)
        optimizer.zero_grad(set_to_none=True)
        running = 0.0
        for i in range(0, len(batch), cfg["micro_batch"]):
            loss = loss_of(batch[i : i + cfg["micro_batch"]], count)
            require(math.isfinite(loss.item()), "Non-finite loss")
            scaler.scale(loss).backward()
            running += loss.item()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(
            list(params.values()), cfg["max_grad_norm"], error_if_nonfinite=True
        )
        scaler.step(optimizer)
        scaler.update()
        torch.cuda.synchronize()
        seconds += time.monotonic() - t
        seen += sum(len(ids) for ids, _ in batch)
        losses.append(running)
        step += 1
        if step % 5 == 0:
            print("STEP", step, total, round(running, 5), flush=True)
        if step % cfg["eval_every"] == 0 or step == stop_at:
            value = evaluate()
            evals.append([step, value])
            print("EVAL", step, round(value, 5), flush=True)
            # Evaluations forced by a session limit are reported but never steer the run.
            if step % cfg["eval_every"] == 0:
                improved = value < best["loss"]
                best = track(best, step, value)
                if improved:
                    best_params = {k: p.detach().cpu().clone() for k, p in params.items()}
        if step % cfg["save_every"] == 0 or step == stop_at:
            digest = save_checkpoint(out / "last.pt", state(step))
        if finished(best, cfg, probe):
            reason = "early_stop"
            break
        if time.monotonic() - wall > args.max_minutes * 60:
            reason = "time_limit"
            digest = save_checkpoint(out / "last.pt", state(step))
            break
    require(losses, "No steps ran")
    if not probe and best_params:
        # Written from the checkpointed copy, so a resumed run keeps the earlier best adapter.
        with torch.no_grad():
            for name, p in params.items():
                p.copy_(best_params[name])
        model.save_pretrained(out / "best")

    def installed(name):
        try:
            return version(name)
        except PackageNotFoundError:
            return None

    report = dict(
        mode=args.mode,
        synthetic=probe,
        config_sha256=file_sha(args.config),
        run_token=token,
        hardware=gpu,
        precision=str(dtype),
        trainable=sum(p.numel() for p in params.values()),
        first_step=first + 1,
        last_step=step,
        planned_steps=total,
        stopped=reason,
        losses=losses,
        evals=evals,
        best=best,
        step_seconds=seconds,
        setup_seconds=setup,
        wall_seconds=time.monotonic() - wall,
        tokens=seen,
        max_tokens=max(len(x) for x, _ in data),
        mask_checks=len(data) + len(val),
        load_peak_mib=load_peak,
        peak_vram_mib=math.ceil(torch.cuda.max_memory_allocated() / 2**20),
        reserved_mib=math.ceil(torch.cuda.max_memory_reserved() / 2**20),
        checkpoint_sha256=digest,
        checkpoint_bytes=(out / "last.pt").stat().st_size,
        started_at=begun,
        ended_at=datetime.now(timezone.utc).isoformat(),
        packages={
            k: installed(k) for k in ("unsloth", "torch", "transformers", "peft", "bitsandbytes")
        },
    )
    name = f"report-{first + 1}-{step}.json"
    (out / name).write_text(json.dumps(report, indent=2))
    print("QLORA_OK", name, digest, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("probe", "train"))
    cli.add_argument("--config", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--train", type=Path)
    cli.add_argument("--val", type=Path)
    cli.add_argument("--gate", type=Path)
    cli.add_argument("--resume", type=Path)
    cli.add_argument("--sha256")
    cli.add_argument("--stop-after", type=int)
    cli.add_argument("--max-minutes", type=float, default=60)
    os.environ["WANDB_DISABLED"] = "true"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    run(cli.parse_args())
