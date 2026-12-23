"""Build a standalone target-GPU check. No access to pilot or evaluation rows."""

from pathlib import Path
from src.utils.compute_logger import check_planned_run

BOOTSTRAP = """
import subprocess
import sys
import tempfile
from pathlib import Path
import json

print("Installing D33 environment", flush=True)
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    script = work / "synthetic.py"
    script.write_text(SOURCE, encoding="utf8")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "unsloth==2026.12.14"],
                   check=True, timeout=420)
    results = []
    for stage in ("start","resume"):
        args = [sys.executable, "-u", str(script), stage, tmp]
        if results:
            args.extend(["--sha256", results[0]["checkpoint_sha256"]])
        subprocess.run(args, check=True, timeout=600)
        results.append(json.loads((work / (stage + ".json")).read_text()))
    print("PROBE_RESULT", json.dumps(results), flush=True)
"""


def build():
    check_planned_run("pilot", 2)
    source = Path(__file__).with_name("dry_run_d33.py").read_text(encoding="utf8")
    return "SOURCE = " + repr(source) + "\n" + BOOTSTRAP


if __name__ == "__main__":
    dest = Path("outputs/d335/colab_probe.py")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(build(), encoding="utf8")
