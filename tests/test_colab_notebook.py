import json
import subprocess
import sys
from types import ModuleType, SimpleNamespace

from src.training import colab_notebook as book

WORKER = """import json, pathlib
W = pathlib.Path(__file__).parent
out = W / "results.jsonl"
done = {(r["job"], r["index"]) for r in map(json.loads, out.read_text("utf8").splitlines())} if out.exists() else set()
with out.open("a", encoding="utf8") as f:
    for j in json.loads((W / "jobs.json").read_text("utf8"))["jobs"]:
        if (j["job"], j["index"]) not in done:
            text = "Có " + str(j["index"]) if j["job"] == 0 else j["messages"][-1]["content"]
            row = dict(job=j["job"], index=j["index"], text=text, truncated=j["job"] == 0 and j["index"] == 2)
            f.write(json.dumps(row, ensure_ascii=False) + "\\n")
print("DONE")
"""


def test_notebook_runs_from_the_first_cell_to_the_zip(tmp_path, monkeypatch):
    def jobs(k, text):
        return [dict(job=k, index=i, messages=[dict(role="user", content=text)], max_tokens=5) for i in range(3)]

    path, content = tmp_path / "ngay.ipynb", tmp_path / "content"
    content.mkdir()
    book.write(path, dict(config={}, weights={}, jobs=jobs(0, "Hỏi")), jobs(1, f"Soát: {book.SLOT}."), WORKER)
    downloads, colab = [], ModuleType("google.colab")
    colab.files = SimpleNamespace(download=downloads.append)
    colab.runtime = SimpleNamespace(unassign=lambda: downloads.append("off"))
    monkeypatch.setitem(sys.modules, "google", ModuleType("google"))
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    monkeypatch.setattr("time.sleep", lambda _: None)
    monkeypatch.setattr(subprocess, "run", lambda *_, **__: SimpleNamespace(stdout="Tesla T4\n"))
    names = {}
    for cell in json.loads(path.read_text("utf8"))["cells"][1:]:
        source = cell["source"].replace('"/content"', repr(str(content))).replace('"python3"', repr(sys.executable))
        exec(compile(source, "cell", "exec"), names)
    assert downloads == [str(content / "ngay.zip"), "off"]
    replies, meta = book.load(content / "ngay.zip")
    assert meta["gpu"] == "Tesla T4"
    # The third draft was cut off, so nothing is asked about it.
    assert {k: r["text"] for k, r in replies.items() if k[0]} == {(1, 0): "Soát: Có 0.", (1, 1): "Soát: Có 1."}
