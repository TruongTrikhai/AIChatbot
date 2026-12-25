"""Pre-D34. Ask back only when a listed legal dependency is absent from the question.

`router_llm` reads scope, time and kind. A second short call picks what the user wants to
know from a closed list. Code owns the facts each item depends on and looks for them in the
question, so the model can no longer invent a missing fact.

Developed on Dev, router_fresh.tsv and router_confirm.tsv. router_confirm2.tsv was locked
before this module was written and is scored once, after `freeze`.
"""

import argparse
from datetime import date
from hashlib import sha256
import inspect
import json
from pathlib import Path
import re

from src.ingestion.manifest import load_legal_manifest
from src.rag.query_rewriter import normalize
from src.rag.query_router import QueryRouter
from src.training import dev_generate as gen, router_fresh as fresh, router_llm as base

ROOT = base.ROOT / "checklist"
CONFIRM = Path("configs/router_confirm2.tsv")
CONFIRM_LOCK = "29e34143b24681b44cfe6401c30ca83e74ca84f626dd7a0bdb2cea443877dc37"

MONEY = r"\d[\d.,]*\s*(?:đồng|đ\b|vnđ|nghìn|ngàn|k\b|triệu|tr\b)"
SPAN = r"(?:\d+|một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười)\s*(?:năm|tháng)"
# fact -> (words shown to the user, evidence that the question already states it)
FACTS = {
    "contract_type": (
        "loại hợp đồng và thời hạn hợp đồng",
        r"không xác định thời hạn|không thời hạn|thời vụ|dưới 12 tháng|thử việc|"
        rf"(?:hợp đồng|hđlđ|thời hạn)[^.?!]{{0,40}}?{SPAN}|"
        r"cưỡng bức|ngược đãi|đánh đập|quấy rối|nhục mạ|mang thai|"
        r"(?:chậm|nợ|không trả|không được trả|trả thiếu|trễ)[^.?!]{0,12} lương",
    ),
    "region": ("vùng hoặc địa bàn làm việc", r"\bvùng (?:i{1,3}|iv|[1-4])\b"),
    "job_level": (
        "vị trí và trình độ công việc yêu cầu",
        r"đại học|cao đẳng|trung cấp|kỹ thuật|quản lý|giám đốc|điều hành|"
        r"giản đơn|phổ thông|lao động chân tay|không cần bằng",
    ),
    "relation": (
        "quan hệ của bạn với người đó",
        r"\b(?:bố|mẹ|cha|ba|má|vợ|chồng|con|anh|chị|ông|bà|cụ)\b|em (?:ruột|gái|trai)|"
        r"\b(?:tôi|em|mình) (?:sắp |vừa |mới )?(?:kết hôn|cưới|lấy)",
    ),
    "birth_method": (
        "sinh thường hay phẫu thuật và số con",
        r"sinh thường|sinh mổ|\bmổ\b|phẫu thuật|sinh đôi|sinh ba|dưới 32 tuần",
    ),
    "birth_date": (
        "tháng năm sinh và giới tính",
        r"sinh (?:ngày|tháng|năm|\d)|\b\d{2} tuổi",
    ),
    "insurance_time": (
        "thời gian đã đóng bảo hiểm",
        rf"đóng[^.?!]{{0,60}}?{SPAN}|{SPAN}[^.?!]{{0,30}}? đóng",
    ),
    "insurance_wage": ("mức lương làm căn cứ đóng bảo hiểm", MONEY),
    "child_age": ("tuổi của con", r"\d+\s*(?:tháng )?tuổi|\d+\s*tháng"),
    "ground": (
        "lý do và hoàn cảnh cụ thể",
        r"\b(?:vì|do|lý do|bởi|khi|đang|trong lúc|trong thời gian|không họp|mà không|"
        r"tự ý|trộm|đánh|nghỉ thai sản|mang thai|nuôi con|ốm|tai nạn|phạt|trừ lương)\b",
    ),
    "transfer_days": ("lý do điều chuyển và số ngày đã điều chuyển trong năm", r"\d+\s*ngày"),
    "hourly_wage": ("tiền lương giờ", MONEY),
    "hours": ("số giờ làm thêm", r"\d+(?:[.,]\d+)?\s*(?:giờ|tiếng|h\b)"),
    "day_type": (
        "làm thêm vào ngày thường, ngày nghỉ hằng tuần hay ngày lễ",
        r"ngày thường|ngày làm việc bình thường|ngày bình thường|"
        r"nghỉ (?:hằng|hàng) tuần|nghỉ tuần|\blễ\b|\btết\b",
    ),
    "night": ("làm ban ngày hay ban đêm", r"ban ngày|ban đêm|ca đêm|làm đêm|\d+\s*giờ (?:đêm|sáng)"),
    "leave_months": (
        "số tháng làm việc trong năm",
        r"\d+\s*tháng|(?:đủ|trọn|cả) (?:cả )?(?:một )?năm",
    ),
    "leave_conditions": (
        "điều kiện công việc bình thường hay nặng nhọc, độc hại",
        r"bình thường|nặng nhọc|độc hại|văn phòng",
    ),
    "seniority": (
        "thâm niên tại công ty",
        r"thâm niên|liên tục|mới (?:vào|làm)|\d+\s*năm",
    ),
    "service_years": (
        "thời gian làm việc được tính trợ cấp",
        rf"{SPAN}|\d+\s*năm rưỡi",
    ),
    "average_wage": (
        "tiền lương bình quân 6 tháng cuối",
        rf"bình quân[^?!]*{MONEY}|{MONEY}[^?!]*bình quân",
    ),
}
# want -> (description for the model, facts the law depends on)
WANTS = {
    "bao_truoc": ("số ngày phải báo trước khi nghỉ việc hoặc khi chấm dứt hợp đồng", ("contract_type",)),
    "luong_toi_thieu": ("mức lương tối thiểu, hoặc lương đang nhận có đạt mức tối thiểu không", ("region",)),
    "thoi_gian_thu_viec": ("thời gian thử việc dài tối đa bao lâu hoặc có quá dài không", ("job_level",)),
    "nghi_hieu_hy": ("số ngày nghỉ khi có đám cưới hoặc tang", ("relation",)),
    "chong_nghi_vo_sinh": ("số ngày chồng được nghỉ khi vợ sinh", ("birth_method",)),
    "tuoi_nghi_huu": ("khi nào người hỏi đủ tuổi nghỉ hưu", ("birth_date",)),
    "so_ngay_nghi_om": ("số ngày tối đa bản thân nghỉ ốm hưởng bảo hiểm", ("insurance_time",)),
    "nghi_con_om": ("số ngày nghỉ chăm con ốm", ("child_age",)),
    "so_thang_that_nghiep": ("người hỏi được hưởng trợ cấp thất nghiệp mấy tháng", ("insurance_time",)),
    "tien_that_nghiep": ("số tiền trợ cấp thất nghiệp của người hỏi", ("insurance_wage",)),
    "tien_bao_hiem": (
        "số tiền lương hưu hoặc tiền rút bảo hiểm một lần của người hỏi",
        ("insurance_time", "insurance_wage"),
    ),
    "bi_cham_dut_dung_sai": ("việc bị cho nghỉ, sa thải hoặc kỷ luật có đúng luật không", ("ground",)),
    "dieu_chuyen": ("có phải đồng ý khi bị chuyển sang việc khác không", ("transfer_days",)),
    "tinh_lam_them": (
        "tính số tiền làm thêm giờ của người hỏi",
        ("hourly_wage", "hours", "day_type", "night"),
    ),
    "tinh_phep_nam": (
        "tính số ngày phép năm của người hỏi",
        ("leave_months", "leave_conditions", "seniority"),
    ),
    "tinh_thoi_viec": (
        "tính số tiền trợ cấp thôi việc của người hỏi",
        ("service_years", "average_wage"),
    ),
    "chung_cu": ("ai nói thật, chứng cứ nào đúng, ai thắng kiện", ()),
    "tai_lieu": ("nội dung ghi trong nội quy, thỏa ước, thông báo hoặc hợp đồng riêng", ()),
    "khac": ("mọi điều khác", ()),
}
ASKS_AMOUNT = r"bao nhiêu|\bmấy\b|\btính\b|\btổng\b"
# Words the question must contain before an item is believed. All patterns must match.
SIGNS = {
    "bao_truoc": (r"\btrước\b",),
    "luong_toi_thieu": (r"tối thiểu|\bsàn\b",),
    "thoi_gian_thu_viec": (r"thử việc",),
    "nghi_hieu_hy": (r"\bmất\b|qua đời|\btang\b|\bcưới\b|kết hôn|lấy (?:vợ|chồng)",),
    "chong_nghi_vo_sinh": (r"\bvợ\b", r"\b(?:sinh|đẻ)\b"),
    "tuoi_nghi_huu": (r"\bhưu\b",),
    "so_ngay_nghi_om": (r"\bốm\b|\bbệnh\b",),
    "nghi_con_om": (r"\bcon\b", r"\bốm\b|\bbệnh\b|\bsốt\b|nhập viện"),
    "so_thang_that_nghiep": (r"thất nghiệp", ASKS_AMOUNT),
    "tien_that_nghiep": (r"thất nghiệp", ASKS_AMOUNT),
    "tien_bao_hiem": (r"\bhưu\b|một lần", ASKS_AMOUNT),
    "bi_cham_dut_dung_sai": (r"\b(?:đúng|sai|trái|hợp pháp|hợp lệ|vi phạm)\b",),
    "dieu_chuyen": (r"\bchuyển\b|\bđiều\b",),
    "tinh_lam_them": (r"làm thêm|tăng ca|\bot\b", ASKS_AMOUNT),
    "tinh_phep_nam": (r"\bphép\b|nghỉ (?:hằng|hàng) năm", ASKS_AMOUNT),
    "tinh_thoi_viec": (r"trợ cấp", r"thôi việc|nghỉ", ASKS_AMOUNT),
}
# Rates, filing deadlines and entry conditions are general rules, not personal amounts.
GENERAL = re.compile(
    r"phần trăm|%|nộp (?:đủ )?hồ sơ|(?:đóng|tham gia) (?:ít nhất|tối thiểu)|mỗi năm (?:làm việc|tính)"
)
PERSONAL = re.compile(r"\b(?:tôi|mình|em|tui|tớ|cháu)\b|\btính (?:giúp|hộ|giùm)\b|^tính\b")
DOCUMENT_ABSENT = re.compile(
    r"\b(?:chưa|không|mất)\b[^.?!]{0,20}"
    r"(?:văn bản|thông báo|hợp đồng|thỏa ước|nội quy|quy chế|tài liệu|bảng lương|thỏa thuận)"
)
TOPIC = {
    "luong_toi_thieu": "wage_overtime",
    "tinh_lam_them": "wage_overtime",
    "so_thang_that_nghiep": "unemployment_insurance",
    "tien_that_nghiep": "unemployment_insurance",
    "chong_nghi_vo_sinh": "social_insurance",
    "so_ngay_nghi_om": "social_insurance",
    "nghi_con_om": "social_insurance",
    "tien_bao_hiem": "social_insurance",
}
SYSTEM = (
    "Bạn đọc một câu hỏi về lao động và bảo hiểm ở Việt Nam. Không trả lời câu hỏi. "
    "Chọn đúng một mã cho điều người hỏi muốn biết.\n"
    + "\n".join(f"{k}: {v[0]}" for k, v in WANTS.items())
    + "\nChọn khac khi hỏi quyền, nghĩa vụ, điều kiện, thủ tục, tỷ lệ phần trăm, hậu quả, "
    "hoặc khi mã gần nhất không đúng hẳn điều được hỏi. Người hỏi có thể kể hoàn cảnh dài, "
    "hãy dựa vào câu hỏi cuối cùng."
)
# Invented for this prompt. None comes from Dev or a question file.
SHOTS = (
    ("Tôi muốn thôi làm bảo vệ, cần nói với chủ trước mấy bữa?", "bao_truoc"),
    ("Công ty chấm dứt hợp đồng mà không báo trước thì phải đền tôi khoản gì?", "khac"),
    ("Xưởng may trả 21.000 đồng mỗi giờ thì có dưới sàn không?", "luong_toi_thieu"),
    ("Lương làm căn cứ đóng bảo hiểm có được thấp hơn lương tối thiểu không?", "khac"),
    ("Cậu tôi mất, tôi nghỉ được mấy hôm?", "nghi_hieu_hy"),
    ("Nghỉ cưới có bị trừ vào phép năm không?", "khac"),
    ("Tôi được bao nhiêu tiền làm thêm trong ca hôm kia?", "tinh_lam_them"),
    ("Làm thêm ngày thường được trả bao nhiêu phần trăm?", "khac"),
    ("Khi tính phép năm có tính thời gian thử việc không?", "khac"),
    ("Cho tôi hỏi tôi có mấy ngày phép?", "tinh_phep_nam"),
    ("Tôi bị khiển trách, vậy có đúng quy định không?", "bi_cham_dut_dung_sai"),
    ("Thủ kho khai một đằng, tôi khai một nẻo, ai đúng?", "chung_cu"),
    ("Nội quy xưởng tôi cho nghỉ trưa mấy phút?", "tai_lieu"),
    ("Hợp đồng lao động có cần ghi mức lương không?", "khac"),
)
GRAMMAR = "root ::= " + " | ".join(f'"{k}"' for k in WANTS)
# A past moment that the user refers to without giving a year.
VAGUE_PAST = re.compile(
    r"\b(?:hồi|lúc) (?:đó|ấy|trước|xưa)\b|\bngày (?:trước|xưa)\b|\btrước đây\b|\bnăm (?:đó|ấy)\b|"
    r"\b(?:luật|quy định) khi (?:đó|ấy)\b|\bmấy năm trước\b"
)


def render(record):
    messages = [dict(role="system", content=SYSTEM)]
    for question, want in SHOTS:
        messages += [dict(role="user", content=question), dict(role="assistant", content=want)]
    return messages + [dict(role="user", content=record["question"])]


def believed(want, question):
    """Fall back to a plain answer when the question lacks the item's own words."""
    text = normalize(question)
    if want in SIGNS and (
        not PERSONAL.search(text)
        or GENERAL.search(text)
        or not all(re.search(p, text) for p in SIGNS[want])
    ):
        return "khac"
    return want


def absent(want, question):
    """Facts the item depends on that the question does not state."""
    text = normalize(question)
    # "6 tháng" inside the average wage phrase is not the length of service.
    text = re.sub(r"(bình quân[^?!,.]{0,20}?)\b(?:6|sáu) tháng", r"\1", text)
    found = [f for f in WANTS[want][1] if not re.search(FACTS[f][1], text)]
    if (
        want == "tinh_lam_them"
        and not found
        and re.search(r"đêm", text)
        and re.search(r"ngày thường|bình thường", text)
        and not re.search(r"trước đó|đã làm thêm|không làm thêm|chưa làm thêm", text)
    ):
        found.append("prior_overtime")
    return tuple(found)


def route(slots, want, question, today, manifest, rule):
    """Return action, day and the missing facts. `want` is None outside labour law."""
    slots = base.grounded(slots, question)
    if slots["pham_vi"] == "khac":
        return "out_of_scope", None, ()
    text = normalize(question)
    personal = bool(PERSONAL.search(text))
    want = believed(want, question)
    if slots["loai"] == "phan_xu" and want in ("chung_cu", "khac"):
        return "escalate", None, ()
    private = (slots["loai"] == "tai_lieu_rieng", want == "tai_lieu")
    if all(private) or (any(private) and DOCUMENT_ABSENT.search(text)):
        return "abstain", None, ()
    # Time is still decided by the first reader; its missing-fact text is ignored.
    slots |= dict(loai="quy_dinh", thieu="khong", chu_de=TOPIC.get(want, slots["chu_de"]))
    action, day = base.decide(slots, today, manifest)
    if action == "abstain":
        return action, None, ()
    if action == "clarify" or (
        VAGUE_PAST.search(text) and not re.search(r"\b(?:19|20)\d\d\b", question)
    ):
        return "clarify", None, ("event_date",)
    if rule.action == "calculate":
        return "calculate", rule.applicable_date, ()
    missing = absent(want, question)
    if missing:
        return "clarify", day, missing
    if want.startswith("tinh_"):
        return "calculate", day, ()
    if personal and want in ("khac", "tai_lieu") and rule.action == "clarify" and rule.reason not in base.VAGUE:
        return "clarify", day, rule.missing_facts
    return "answer", day, ()


def ask(missing):
    """The question shown to the user when facts are absent."""
    from src.rag.conversation import clarification

    extra = {
        "event_date": "ngày, tháng, năm sự việc xảy ra",
        "prior_overtime": "trước đó trong ngày bạn có làm thêm ban ngày không",
    }
    known = [FACTS[m][0] if m in FACTS else extra.get(m) for m in missing]
    if not all(known):
        return clarification(missing)
    return "Để trả lời chính xác, tôi cần biết thêm: " + "; ".join(known) + "."


def fingerprint():
    parts = [base.fingerprint(), SYSTEM, repr(SHOTS), GRAMMAR, repr(FACTS), repr(WANTS), repr(SIGNS), repr(TOPIC)]
    parts += [p.pattern for p in (VAGUE_PAST, GENERAL, PERSONAL, DOCUMENT_ABSENT)]
    parts += [inspect.getsource(believed), inspect.getsource(absent), inspect.getsource(route)]
    return sha256("\n".join(parts).encode()).hexdigest()


def read_wants(questions, folder):
    config = gen.protocol(context=2048, batch=6, retrieval="router-wants") | dict(
        grammar=GRAMMAR,
        max_new_tokens=24,
        router=sha256((SYSTEM + repr(SHOTS)).encode()).hexdigest(),
    )
    models = Path("outputs/day11")
    files = [models / f"qwen2.5-7b-instruct-q4_k_m-0000{i}-of-00002.gguf" for i in (1, 2)]
    records = [dict(question=q) for q in questions]
    gen.run_local(records, folder, models, files, gen.HASHES, config, render)
    return [json.loads((folder / f"{i:03}.json").read_bytes())["text"] for i in range(len(records))]


def stored_slots():
    """First-reader outputs that already exist for the three development sets."""
    result = {}
    for folder, names in (("develop", ("fresh", "dev")), ("confirm", ("confirm",))):
        at = 0
        for name in names:
            rows = base.source(name)
            texts = [
                json.loads((base.ROOT / "v2" / folder / f"{at + i:03}.json").read_bytes())["text"]
                for i in range(len(rows))
            ]
            at += len(rows)
            slots = [dict(zip(base.KEYS, t.split("|"), strict=True)) for t in texts]
            result[name] = (rows, slots)
    return result


def evaluate(name, rows, slots, wants, show=True):
    manifest, router = load_legal_manifest(), QueryRouter()
    rules = [router.route(r["question"], date.fromisoformat(r["date"])) for r in rows]
    before = [
        base.combine(s, r["question"], r["date"], manifest, p)[0]
        for s, r, p in zip(slots, rows, rules, strict=True)
    ]
    after = [
        route(s, w, r["question"], r["date"], manifest, p)
        for s, w, r, p in zip(slots, wants, rows, rules, strict=True)
    ]
    result = dict(
        rules=fresh.score(rows, [p.action for p in rules]),
        slots=fresh.score(rows, before),
        checklist=fresh.score(rows, [a[0] for a in after]),
    )
    for arm, v in result.items():
        each = {a: f"{x['correct']}/{x['n']}" for a, x in v["by_action"].items()}
        print(name, arm, v["correct"], "/", v["n"], v["ci95"], each)
    if show:
        for r, a, w in zip(rows, after, wants, strict=True):
            if r["action"] != a[0]:
                print(" ", r["action"], "->", a[0], "|", w, *a[2], "|", r["question"][:140])
    return result


def develop(version):
    sets = stored_slots()
    todo = [r["question"] for rows, _ in sets.values() for r in rows]
    wants = read_wants(todo, ROOT / version / "develop")
    for name, (rows, slots) in sets.items():
        part, wants = wants[: len(rows)], wants[len(rows) :]
        evaluate(name, rows, slots, part)


def freeze(version):
    with (ROOT / "frozen.json").open("x") as f:
        json.dump(dict(router=fingerprint(), version=version), f)
    print(fingerprint())


def confirm(version):
    if json.loads((ROOT / "frozen.json").read_text()) != dict(router=fingerprint(), version=version):
        raise ValueError("Router changed after freeze")
    rows = [r | dict(date=str(fresh.AS_OF)) for r in fresh.load(CONFIRM, CONFIRM_LOCK)]
    folder = ROOT / version / "confirm"
    slots = base.read_slots(
        [dict(question=r["question"], date=r["date"]) for r in rows], folder / "slots"
    )
    wants = read_wants([r["question"] for r in rows], folder / "wants")
    result = evaluate("confirm2", rows, slots, wants)
    (folder / "score.json").write_text(json.dumps(result, indent=2), "utf8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("develop", "freeze", "confirm"))
    cli.add_argument("--version", default="w1")
    args = cli.parse_args()
    globals()[args.step](args.version)
