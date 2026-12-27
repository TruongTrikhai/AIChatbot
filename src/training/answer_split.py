"""D35. Make the 14B answer step say when the answer depends on a fact the user left out.

The router asks back only for facts on its list. On 25 questions by another author that lack some
other fact, it passes 23 on, and the answer step then picks one case without saying so.
`develop` tries prompts on those 23 and on 24 used questions that need no further fact and were
answered completely before. `check` runs a separate check on finished answers. Nothing worked well
enough to adopt, so no locked questions were spent.
"""

import argparse
import random

from src.rag import answer_cases
from src.training import answer_refine as refine, colab_run, router_refine as router
from src.training.teacher_pilot import read

ROOT = router.ROOT / "split"
PLACE = "- Câu hỏi có nhiều ý"
PROMPTS = {
    "cases": """- Nếu trích đoạn chia nhiều mức hoặc nhiều trường hợp theo một điều mà câu hỏi chưa nói, không tự chọn một trường hợp. Nêu ngắn gọn từng trường hợp theo điều đó, rồi hỏi lại đúng điều còn thiếu. Nếu câu hỏi đã nói điều đó, hoặc trường hợp nào cũng cho cùng một câu trả lời, thì trả lời thẳng và không hỏi lại.
""",
}
# A rule alone was ignored: 1 of 17 answers named the cases. Here the model must first write down
# what the clause depends on and whether the user said it, and code keeps the last line.
FORM = """Bạn trả lời câu hỏi về pháp luật lao động, bảo hiểm xã hội và việc làm Việt Nam. Chỉ dùng các trích đoạn luật được cung cấp, chúng đang có hiệu lực vào thời điểm được hỏi. Người hỏi thường quên nói một điều mà luật dựa vào. Không được đoán điều đó.

Viết đúng bốn dòng:
KHOAN: khoản, điểm quyết định câu trả lời. Bỏ qua trích đoạn nói về đối tượng hoặc việc khác.
CHIA THEO: các điều làm câu trả lời của khoản đó thay đổi đối với người hỏi, ví dụ loại ngày, số năm đóng, giới tính, số con, lý do, số lao động. Ghi "không" nếu chỉ có một câu trả lời.
DA NOI: với từng điều ở dòng trên, chép lời của câu hỏi cho biết điều đó, hoặc ghi "chưa nói". Điều suy ra chắc chắn từ câu hỏi thì tính là đã nói.
TRA LOI: câu trả lời cho người hỏi, tối đa 90 từ, theo cách sau.
- Nếu không có điều nào "chưa nói": trả lời thẳng có hay không, bao nhiêu, ai, bao lâu. Không hỏi lại, không nêu trường hợp khác.
- Nếu có điều "chưa nói": mở đầu bằng "Tùy ...", nêu ngắn câu trả lời cho từng trường hợp, rồi kết thúc bằng một câu hỏi về đúng điều còn thiếu.
- Câu hỏi có nhiều ý thì trả lời đủ từng ý. Giữ đúng con số, tỷ lệ, thời hạn và chữ "ít nhất", "tối đa", "không quá". Không thêm điều trích đoạn không nói. Ý nào không có căn cứ thì nói rõ là chưa có căn cứ."""


def prompt(name):
    if name == "form":
        return FORM
    base = refine.PROMPTS["check"]
    if base.count(PLACE) != 1:
        raise ValueError("The base prompt changed")
    return base.replace(PLACE, PROMPTS[name] + PLACE)


def trial(good=24, seed=20261227):
    """Records with a missing fact, then records that are complete as asked."""
    lacking = {r["question"] for r in router.load(router.NEW) if r["action"] == "clarify"}
    first = [r for r in read(router.ROOT / "cases" / "records.json") if r["cau_hoi"] in lacking]
    marks = read(refine.ROOT / "fresh" / "marks.json")["marks"]["new"]
    records = read(refine.ROOT / "fresh" / "records_wide.json")
    kept = random.Random(seed).sample([i for i in range(len(records)) if marks[f"q{i}"] == "A"], good)
    return first + [records[i] for i in sorted(kept)]


def drafts():
    """Finished answers with the passages shown for them: 23 that lack a fact, 60 that do not."""
    lacking = {r["question"] for r in router.load(router.NEW) if r["action"] == "clarify"}
    result = []
    for records, replies in (
        (router.ROOT / "cases" / "records.json", router.ROOT / "cases" / "replies"),
        (refine.ROOT / "fresh" / "records_wide.json", refine.ROOT / "fresh" / "new"),
    ):
        for i, r in enumerate(read(records)):
            if records.name == "records.json" and r["cau_hoi"] not in lacking:
                continue
            text = read(replies / f"{i:03}.json")["text"].strip()
            result.append(dict(can_cu=r["can_cu"], cau_hoi=r["cau_hoi"], nhap=text or "(chưa có)"))
    return result


def check(name, gpu):
    """The separate gap check on finished answers."""
    request = colab_run.request(
        drafts(), ROOT / name, render=answer_cases.render, system=answer_cases.SYSTEM, max_new=700,
        grammar=answer_cases.GRAMMAR, retrieval="whole-clauses", larger="qwen3-14b", context=8192,
        parallel=4, thinking=False, gpu=gpu,
    )
    colab_run.run([request], ROOT / ("colab_" + name), minutes=45)


def develop(name, gpu):
    sets = [refine.request(trial(), prompt(name), ROOT / name, gpu)]
    if name == "form":  # the form is itself a chain of steps, so thinking may not be needed
        sets.insert(0, refine.request(trial(), prompt(name), ROOT / "form_direct", gpu, thinking=False))
    colab_run.run(sets, ROOT / ("colab_" + name), minutes=90)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("develop", "check"))
    cli.add_argument("--prompt", default="form", help="for `check`, the output folder")
    cli.add_argument("--gpu", choices=("T4", "L4", "G4", "A100"))
    args = cli.parse_args()
    dict(develop=develop, check=check)[args.step](args.prompt, args.gpu)
