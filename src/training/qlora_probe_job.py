"""Runs inside a fresh Colab kernel. Synthetic input only, no Drive or account access."""

from pathlib import Path
import shutil
import subprocess
import sys
import time

BASE = Path("/content")
OUT = BASE / "probe"


def call(*args):
    subprocess.run([str(a) for a in args], check=True)


def main():
    begun = time.monotonic()
    call(sys.executable, "-m", "pip", "install", "-q", "unsloth==2026.12.14")
    print("INSTALLED", round(time.monotonic() - begun), flush=True)
    script = [
        sys.executable,
        "-u",
        BASE / "qlora_v1.py",
        "probe",
        "--config",
        BASE / "qlora_v1.json",
    ]
    call(*script, "--out", OUT / "first", "--stop-after", 25, "--max-minutes", 7)
    # Resume in a new process from a separate copy, so nothing survives in memory.
    copy = OUT / "restored"
    copy.mkdir()
    shutil.copyfile(OUT / "first/last.pt", copy / "from.pt")
    sha = (OUT / "first/last.sha256").read_text()
    call(
        *script,
        "--out",
        OUT / "second",
        "--resume",
        copy / "from.pt",
        "--sha256",
        sha,
        "--max-minutes",
        7,
    )
    print("JOB_OK", round(time.monotonic() - begun), flush=True)


if __name__ == "__main__":
    main()
