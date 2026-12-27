"""Day 42. Speed and memory of the service on the project PC, without the rented 14B writer.

Twenty Dev questions go through the pipeline exactly as the API opens it.
"""

from datetime import date
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time

import numpy as np

from api import engine
from src.training.eval_data import load_dev

OUT = Path("docs/benchmark_d42.json")


class Sampler(threading.Thread):
    """Highest GPU memory on the card and working memory of our processes, once a second."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop, self.vram, self.ram = threading.Event(), 0, {}

    def run(self):
        while not self.stop.wait(1):
            text = subprocess.run(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True
            ).stdout
            self.vram = max(self.vram, int(text.split()[0]))
            table = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace").stdout
            for name, size in re.findall(r'"([^"]+)","\d+","[^"]*","\d+","([\d.,]+) K"', table):
                if name.lower() in ("llama-server.exe", "python.exe"):
                    mib = int(re.sub(r"\D", "", size)) // 1024
                    self.ram[name] = max(self.ram.get(name, 0), mib)


def main(count=20):
    log = engine.LOGS / "models.log"
    offset = log.stat().st_size if log.exists() else 0
    rows = [r for r in load_dev() if r["expected_action"] == "answer"][::4][:count]
    rows += [r for r in load_dev() if r["expected_action"] == "clarify"][:2]
    sampler, times = Sampler(), {}
    sampler.start()
    start = time.perf_counter()
    with engine.pipeline() as pipeline:
        opened = time.perf_counter() - start
        for r in rows:
            begin = time.perf_counter()
            result = pipeline.run(r["query_text"], date.fromisoformat(r["query_date"]))
            times.setdefault(result.action, []).append(time.perf_counter() - begin)
            print(result.action, round(times[result.action][-1], 1), flush=True)
    sampler.stop.set()
    with log.open("rb") as f:
        f.seek(offset)
        text = f.read().decode("utf8", "replace")
    speeds = [float(x) for x in re.findall(r"(?<!prompt) eval time =.*?([\d.]+) tokens per second", text)]
    prompts = [float(x) for x in re.findall(r"prompt eval time =.*?([\d.]+) tokens per second", text)]
    values = [t for group in times.values() for t in group]
    report = dict(
        questions=len(values), cpu_count=os.cpu_count(), gpu_layers=engine.GPU_LAYERS,
        startup_s=round(opened, 1),
        all=dict(p50_s=round(float(np.percentile(values, 50)), 1), p95_s=round(float(np.percentile(values, 95)), 1)),
        by_action={k: dict(n=len(v), p50_s=round(float(np.median(v)), 1), max_s=round(max(v), 1)) for k, v in times.items()},
        output_tokens_per_s=round(float(np.median(speeds)), 1), prompt_tokens_per_s=round(float(np.median(prompts)), 1),
        vram_peak_mib=sampler.vram, largest_process_mib=sampler.ram,
    )
    OUT.write_text(json.dumps(report, indent=1) + "\n", "utf8", newline="\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
