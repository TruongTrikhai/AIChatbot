"""Pre-D34. Slot-reading router: the local generator reads five slots, code picks the action.

Prompts and rules may be developed on Dev and configs/router_fresh.tsv only.
configs/router_confirm.tsv is scored once, after `freeze`.
"""

import argparse
from datetime import date
from hashlib import sha256
import inspect
import json
from pathlib import Path
import re

from src.ingestion.manifest import load_legal_manifest
from src.rag.query_router import QueryRouter
from src.training import dev_generate as gen
from src.training import router_fresh as fresh

ROOT = Path("outputs/silver/pre_d34/router")
CONFIRM = Path("configs/router_confirm.tsv")
CONFIRM_LOCK = "0059d5ba1ce9ef06ef46d265efb5f526258babe4566d15ea1e79a2fb900b0d6d"
# One short line instead of JSON: the run time is dominated by generated tokens.
GRAMMAR = r"""root ::= scope "|" topic "|" when "|" kind "|" missing
scope ::= "lao_dong" | "khac"
topic ::= "contract_probation" | "wage_overtime" | "leave" | "termination" | "social_insurance" | "unemployment_insurance" | "none"
when ::= "hien_tai" | "qua_khu_khong_ro" | year | year "-" two | year "-" two "-" two
year ::= [12] [0-9] [0-9] [0-9]
two ::= [0-9] [0-9]
kind ::= "quy_dinh" | "ca_nhan" | "tinh_toan" | "tai_lieu_rieng" | "phan_xu"
missing ::= [^|\n]{2,60}
"""
SYSTEM = """Bạn phân loại câu hỏi gửi tới trợ lý tra cứu pháp luật lao động, tiền lương, nghỉ phép, bảo hiểm xã hội và bảo hiểm thất nghiệp Việt Nam. Không trả lời câu hỏi. Chỉ ghi một dòng: pham_vi|chu_de|thoi_diem|loai|thieu

pham_vi: "lao_dong" nếu hỏi về quan hệ lao động, lương, nghỉ phép, thôi việc, BHXH, BHTN, việc làm. "khac" cho mọi lĩnh vực khác, kể cả khi người hỏi tự giới thiệu là người lao động nhưng điều cần biết thuộc lĩnh vực khác.
chu_de: contract_probation (hợp đồng, thử việc, tuyển dụng), wage_overtime (lương, thưởng, làm thêm), leave (giờ làm, nghỉ phép, nghỉ lễ, nghỉ việc riêng), termination (nghỉ việc, sa thải, kỷ luật, trợ cấp thôi việc), social_insurance (ốm đau, thai sản, hưu trí), unemployment_insurance (thất nghiệp), none.
thoi_diem: thời điểm của quy định cần áp dụng. "hien_tai" nếu hỏi hiện nay, sự việc trong năm nay hoặc không nhắc quá khứ. Ghi ngày dạng YYYY, YYYY-MM hoặc YYYY-MM-DD nếu câu nêu rõ. "qua_khu_khong_ro" nếu hỏi luật ở một thời điểm đã qua mà không nói năm.
loai:
- "quy_dinh": luật có một câu trả lời chung, dù người hỏi xưng "tôi" và kể hoàn cảnh. Gồm câu hỏi được phép hay bị cấm, quyền và nghĩa vụ, hậu quả, mức tối đa hoặc tối thiểu, và câu đã nêu đủ hoàn cảnh.
- "ca_nhan": luật chia nhiều mức theo hoàn cảnh mà câu hỏi chưa nêu. Ví dụ báo trước khi nghỉ việc tùy loại hợp đồng; lương tối thiểu tùy vùng; thử việc tùy chức danh; nghỉ khi vợ sinh tùy cách sinh; nghỉ ốm, lương hưu và trợ cấp thất nghiệp tùy thời gian đóng; tuổi hưu tùy ngày sinh và giới tính; việc bị cho nghỉ hay kỷ luật có đúng không tùy lý do.
- "tinh_toan": cần tính tiền làm thêm, số ngày phép năm hoặc tiền trợ cấp thôi việc cho một người từ số liệu của họ, kể cả khi không có chữ "tính".
- "tai_lieu_rieng": điều cần biết nằm trong nội quy, thỏa ước, quy chế, thông báo hoặc hợp đồng riêng, không nằm trong luật.
- "phan_xu": đòi kết luận ai nói thật, chứng cứ nào đúng, hoặc kết quả một vụ tranh chấp.
thieu: chỉ dữ kiện làm đổi câu trả lời, viết ngắn. Ghi "khong" nếu đã đủ. Với "quy_dinh", "tai_lieu_rieng", "phan_xu" luôn ghi "khong". Với "ca_nhan" phải nêu dữ kiện thiếu.
Dữ kiện cần cho phép tính: tiền làm thêm cần đơn giá giờ, số giờ, loại ngày (thường, nghỉ tuần, lễ) và ban ngày hay ban đêm; làm đêm ngày thường cần biết trước đó có làm thêm ban ngày không. Phép năm cần số tháng làm trong năm, điều kiện công việc và thâm niên. Trợ cấp thôi việc cần thời gian được tính trợ cấp và lương bình quân 6 tháng."""
# Invented for this prompt. None comes from Dev or either question file.
SHOTS = (
    ("Công ty có phải lập sổ quản lý lao động không?", "lao_dong", "contract_probation", "hien_tai", "quy_dinh", "khong"),
    ("Tôi là thợ hàn, tôi muốn kiện nhà thầu xây nhà cho mình thì làm sao?", "khac", "none", "hien_tai", "quy_dinh", "khong"),
    ("Mức lương 5 triệu của mình có dưới sàn không?", "lao_dong", "wage_overtime", "hien_tai", "ca_nhan", "vùng làm việc"),
    ("Tôi bị ho ra máu thì được nghỉ khám bệnh nghề nghiệp mấy lần một năm?", "lao_dong", "social_insurance", "hien_tai", "quy_dinh", "khong"),
    ("Tính tiền làm thêm 7 giờ của tôi, đơn giá 38.000 đồng một giờ.", "lao_dong", "wage_overtime", "hien_tai", "tinh_toan", "loại ngày, ban ngày hay ban đêm"),
    ("Làm thêm 1 giờ ban ngày của ngày làm việc bình thường, đơn giá 38.000 đồng thì được mấy đồng?", "lao_dong", "wage_overtime", "hien_tai", "tinh_toan", "khong"),
    ("Tháng 9/2015 tôi bị khấu trừ lương, luật khi ấy cho trừ bao nhiêu?", "lao_dong", "wage_overtime", "2015-09", "quy_dinh", "khong"),
    ("Hồi còn đi làm xưởng cũ tôi bị giữ lương, luật lúc đó xử lý sao?", "lao_dong", "wage_overtime", "qua_khu_khong_ro", "ca_nhan", "thời điểm bị giữ lương"),
    ("Quy chế gửi xe trong nhà máy tôi thu phí bao nhiêu?", "lao_dong", "none", "hien_tai", "tai_lieu_rieng", "khong"),
    ("Đang mang thai thì tôi có quyền từ chối đi công tác xa không?", "lao_dong", "leave", "hien_tai", "quy_dinh", "khong"),
    ("Tôi bị công ty chấm dứt hợp đồng, tôi phải được báo trước bao lâu?", "lao_dong", "termination", "hien_tai", "ca_nhan", "loại hợp đồng, lý do chấm dứt"),
    ("Kế toán bảo tôi ký nhận tạm ứng, tôi bảo không ký. Ai nói dối?", "lao_dong", "wage_overtime", "hien_tai", "phan_xu", "khong"),
)
KEYS = ("pham_vi", "chu_de", "thoi_diem", "loai", "thieu")


def render(record):
    messages = [dict(role="system", content=SYSTEM)]
    for question, *slots in SHOTS:
        messages += [
            dict(role="user", content="Hôm nay 2026-12-26. Câu hỏi: " + question),
            dict(
                role="assistant",
                content="|".join(slots),
            ),
        ]
    text = f"Hôm nay {record['date']}. Câu hỏi: {record['question']}"
    return messages + [dict(role="user", content=text)]


def applicable(when, today, changes):
    """Day to filter sources by. None means a law change inside the stated period."""
    if when == "hien_tai":
        return today
    parts = [int(x) for x in when.split("-")]
    try:
        start = date(*(parts + [1, 1])[:3])
    except ValueError:
        return None
    if len(parts) == 3:
        return start
    year, month = (start.year + 1, 1) if len(parts) == 1 else (
        start.year + start.month // 12,
        start.month % 12 + 1,
    )
    stop = date(year, month, 1)
    if start <= today < stop:
        return today
    return None if any(start < c < stop for c in changes) else start


# Vague rule outcomes. Every other rule clarification names a concrete missing fact.
VAGUE = {
    "unclear_request",
    "separate_topics",
    "missing_document",
    "missing_or_ambiguous_date",
    "missing_calculation_inputs",
}


def grounded(slots, question):
    """Drop slot values that the question itself cannot support."""
    result = dict(slots)
    text = re.sub(r"(?i)\b(?:bộ luật|luật|nghị định)\b[^,.?;]*?\b\d{4}\b", " ", question)
    when = slots["thoi_diem"]
    if when[:4].isdigit() and when[:4] not in text:
        result["thoi_diem"] = "hien_tai"
    if slots["loai"] == "tinh_toan" and slots["thieu"] == "khong" and not re.search(r"\d", text):
        result["loai"] = "quy_dinh"
    return result


def combine(slots, question, today, manifest, rule):
    """Slots lead. Rules add complete calculator inputs and named missing facts."""
    action, day = decide(grounded(slots, question), today, manifest)
    if action in ("answer", "clarify") and rule.action == "calculate":
        return "calculate", rule.applicable_date
    if action in ("answer", "calculate") and rule.action == "clarify" and rule.reason not in VAGUE:
        return "clarify", day
    return action, day


def decide(slots, today, manifest):
    """Pure mapping from slots to an action and a day. Coverage comes from the manifest."""
    if slots["pham_vi"] == "khac":
        return "out_of_scope", None
    if slots["loai"] == "phan_xu":
        return "escalate", None
    if slots["loai"] == "tai_lieu_rieng":
        return "abstain", None
    when = slots["thoi_diem"]
    if when == "qua_khu_khong_ro":
        return "clarify", None
    topic = manifest.topics.get(slots["chu_de"])
    # Compare at the stated precision, so 2024 is not treated as before 2024-07.
    if when != "hien_tai" and topic and when < str(topic.supported_from)[: len(when)]:
        return "abstain", None
    changes = {d for doc in manifest.documents for d in (doc.valid_from, doc.valid_to) if d}
    day = applicable(when, date.fromisoformat(today), changes)
    missing = slots["thieu"].strip().casefold().rstrip(".") not in ("", "khong", "không")
    if day is None or (missing and slots["loai"] != "quy_dinh"):
        return "clarify", day
    return ("calculate" if slots["loai"] == "tinh_toan" else "answer"), day


def fingerprint():
    parts = [SYSTEM, repr(SHOTS), GRAMMAR, repr(sorted(VAGUE))]
    parts += [inspect.getsource(f) for f in (applicable, decide, grounded, combine)]
    return sha256("\n".join(parts).encode()).hexdigest()


def read_slots(records, folder):
    config = gen.protocol(context=2560, batch=6, retrieval="router-slots") | dict(
        grammar=GRAMMAR, router=sha256((SYSTEM + repr(SHOTS)).encode()).hexdigest()
    )
    models = Path("outputs/day11")
    files = [models / f"qwen2.5-7b-instruct-q4_k_m-0000{i}-of-00002.gguf" for i in (1, 2)]
    gen.run_local(records, folder, models, files, gen.HASHES, config, render)
    rows = [json.loads((folder / f"{i:03}.json").read_bytes()) for i in range(len(records))]
    return [dict(zip(KEYS, r["text"].split("|"), strict=True)) for r in rows]


def source(name):
    if name == "dev":
        from src.training.eval_data import load_dev

        return [
            dict(action=r["expected_action"], question=r["query_text"], date=r["query_date"])
            for r in load_dev()
        ]
    path, lock = (
        (fresh.CASES, fresh.LOCK) if name == "fresh" else (CONFIRM, CONFIRM_LOCK)
    )
    return [r | dict(date=str(fresh.AS_OF)) for r in fresh.load(path, lock)]


def freeze():
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "frozen.json").open("x") as f:
        json.dump(dict(router=fingerprint()), f)
    print(fingerprint())


def run(name, version):
    if name == "confirm":
        frozen = json.loads((ROOT / "frozen.json").read_text())["router"]
        if frozen != fingerprint():
            raise ValueError("Router changed after freeze")
    names = ("fresh", "dev") if name == "develop" else (name,)
    sets = {n: source(n) for n in names}
    records = [dict(question=r["question"], date=r["date"]) for n in names for r in sets[n]]
    slots = read_slots(records, ROOT / version / name)
    for n in names:
        part, slots = slots[: len(sets[n])], slots[len(sets[n]) :]
        report(n, version, sets[n], part)


def report(name, version, rows, slots):
    manifest = load_legal_manifest()
    router = QueryRouter()
    old = [router.route(r["question"], date.fromisoformat(r["date"])) for r in rows]
    alone = [decide(s, r["date"], manifest)[0] for s, r in zip(slots, rows, strict=True)]
    got = [
        combine(s, r["question"], r["date"], manifest, p)[0]
        for s, r, p in zip(slots, rows, old, strict=True)
    ]
    result = dict(
        rules=fresh.score(rows, [p.action for p in old]),
        slots=fresh.score(rows, alone),
        combined=fresh.score(rows, got),
    )
    (ROOT / version / f"{name}_score.json").write_text(json.dumps(result, indent=2), "utf8")
    for arm, value in result.items():
        print(name, arm, value["correct"], "/", value["n"], value["ci95"])
        for action, v in value["by_action"].items():
            print("  ", action, v)
    if name != "confirm":
        for r, a, s in zip(rows, got, slots, strict=True):
            if r["action"] != a:
                print(r["action"], "->", a, "|", r["question"][:130], "|", *s.values())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("freeze", "develop", "confirm"))
    cli.add_argument("--version", default="v2")
    args = cli.parse_args()
    freeze() if args.step == "freeze" else run(args.step, args.version)
