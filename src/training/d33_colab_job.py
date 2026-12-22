"""Run in a fresh Colab kernel after uploading dry_run_d33.py and mounting Drive."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import uuid


def launch(script, mode, folder, expected=None):
    cmd = [sys.executable, "-u", str(script), mode, str(folder)]
    if expected:
        cmd.extend(["--sha256", expected])
    subprocess.run(cmd, check=True)


def drive_copy(source, mydrive, receipt):
    """Copy only this job's checkpoint to Drive and then back to a separate folder."""
    if not mydrive.is_dir():
        raise FileNotFoundError("Drive is not mounted")
    before = json.loads((source / "start.json").read_text())
    if before["last_step"] != 25 or before["mode"] != "start":
        raise ValueError("Incomplete first half")
    receipt.mkdir(exist_ok=False)
    remote = mydrive / ("AIChatbot-D33-synthetic-" + uuid.uuid4().hex[:12])
    remote.mkdir(exist_ok=False)
    expected = before["checkpoint_sha256"]
    for origin, dest in [(source, remote), (remote, receipt)]:
        with (origin / "step25.pt").open("rb") as src, (dest / "step25.pt").open("xb") as dst:
            shutil.copyfileobj(src, dst)
        with (dest / "step25.pt").open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError("Damaged checkpoint")
    proof = dict(
        folder=remote.name,
        checkpoint_sha256=expected,
        checkpoint_bytes=(receipt / "step25.pt").stat().st_size,
    )
    (receipt / "receipt.json").write_text(json.dumps(proof))
    print("D33_COPY", proof, flush=True)
    return expected


def main():
    script = Path("/content/dry_run_d33.py")
    work = Path("/content/d33")
    restored = Path("/content/d33-restored")
    launch(script, "start", work)
    expected = drive_copy(work, Path("/content/drive/MyDrive"), restored)
    launch(script, "resume", restored, expected)


if __name__ == "__main__":
    main()
