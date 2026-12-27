"""A notebook with everything `colab_worker` needs, for runs that the owner starts in the browser.

The browser can offer GPUs that the command line is refused. The notebook runs the first requests,
puts each reply into the later requests that contain `SLOT`, runs those, and downloads one zip.
"""

import base64
import json
import lzma
from pathlib import Path
import zipfile

SLOT = "\u27e6DRAFT\u27e7"
SETUP = '''#@title 1. Chuẩn bị (tự động)
import base64, json, lzma, pathlib, subprocess, time
W = pathlib.Path("/content")
gpu = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()
assert gpu, "Chưa có GPU: vào Runtime > Change runtime type, chọn A100, L4 hoặc T4"
print("GPU:", gpu)
DATA = json.loads(lzma.decompress(base64.b64decode(BLOB)))
(W / "colab_worker.py").write_text(DATA["worker"], "utf8")
started = time.time()

def run(jobs):
    (W / "jobs.json").write_text(json.dumps(DATA["spec"] | {"jobs": jobs}, ensure_ascii=False), "utf8")
    process = subprocess.Popen(["python3", "-u", str(W / "colab_worker.py")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in process.stdout:
        print(time.strftime("%H:%M:%S"), line.strip()[:300], flush=True)
    assert process.wait() == 0, "Lỗi, bấm chạy lại ô này. Phần đã xong được giữ lại."

def replies():
    path = W / "results.jsonl"
    return [json.loads(x) for x in path.read_text("utf8").splitlines()] if path.exists() else []
'''
FIRST = '''#@title 2. Viết câu trả lời
run(DATA["spec"]["jobs"])
print("Xong", sum(r["job"] == 0 for r in replies()), "câu")
'''
LATER = '''#@title 3. Đọc lại câu trả lời
drafts = {r["index"]: r["text"] for r in replies() if r["job"] == 0 and not r["truncated"]}
jobs = []
for job in DATA["later"]:
    text = drafts.get(job["index"])
    if text:
        messages = [m | {"content": m["content"].replace(DATA["slot"], text)} for m in job["messages"]]
        jobs.append(job | {"messages": messages})
run(jobs)
print("Xong", len(replies()), "lượt")
'''
SAVE = '''#@title 4. Tải kết quả về máy
import zipfile
from google.colab import files
(W / "meta.json").write_text(json.dumps({"gpu": gpu, "start": started, "end": time.time()}), "utf8")
with zipfile.ZipFile(W / "NAME.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for name in ("results.jsonl", "meta.json"):
        z.write(W / name, name)
files.download(str(W / "NAME.zip"))
print("Bản dự phòng, chỉ cần khi file không tải về được:")
print(base64.b64encode((W / "NAME.zip").read_bytes()).decode())
'''
# The browser gets the file only while no cell is busy, so waiting has to be a cell of its own.
STOP = '''#@title 5. Khi file đã về máy, chạy ô này để tắt GPU
from google.colab import runtime
runtime.unassign()
'''


def write(path, spec, later, worker, gpu="A100"):
    data = dict(spec=spec, later=later, worker=worker, slot=SLOT)
    blob = base64.b64encode(lzma.compress(json.dumps(data, ensure_ascii=False).encode())).decode()
    name = Path(path).stem

    def cell(source):
        return dict(cell_type="code", metadata={"cellView": "form"}, execution_count=None, outputs=[], source=source)

    intro = (
        "**Runtime > Change runtime type**: chọn A100 (hết thì L4, G4, T4). Bấm vào ô số 4, chọn **Runtime > Run before**, rồi chạy ô số 4. Để tab mở.\n\n"
        f"Khi xong, trình duyệt tải về `{name}.zip`. Có file rồi thì chạy ô số 5 để tắt GPU."
    )
    book = dict(
        nbformat=4, nbformat_minor=0,
        metadata=dict(accelerator="GPU", colab=dict(name=Path(path).name, gpuType=gpu), kernelspec=dict(name="python3", display_name="Python 3")),
        cells=[
            dict(cell_type="markdown", metadata={}, source=intro),
            cell("#@title 0. Dữ liệu\nBLOB = \"" + blob + "\""),
            cell(SETUP), cell(FIRST), cell(LATER), cell(SAVE.replace("NAME", name)), cell(STOP),
        ],
    )
    Path(path).write_text(json.dumps(book, ensure_ascii=False), "utf8")


def load(path):
    """The replies by (job, index), and the GPU and times of the run."""
    with zipfile.ZipFile(path) as z:
        rows = [json.loads(x) for x in z.read("results.jsonl").decode("utf8").splitlines()]
        return {(r["job"], r["index"]): r for r in rows}, json.loads(z.read("meta.json"))
