# Vietnamese labor law assistant (temporal, evidence-aware RAG)

[![CI](https://github.com/TruongTrikhai/AIChatbot/actions/workflows/ci.yml/badge.svg)](https://github.com/TruongTrikhai/AIChatbot/actions/workflows/ci.yml)

Answers Vietnamese questions about labor law, social insurance and employment. It finds the law **in force on the date in question**, answers from that text and shows the clauses beside the answer. Overtime pay, annual leave and severance pay are **calculated by code**. When a deciding fact is missing, it can ask for it.

**Main result.** On 120 unseen questions, the release gave a full and correct reply to **93** by one AI grader and **86** by the other. The first complete version (Day 30) reached 57 and 52.

> **This is not legal advice.** AI wrote the questions, the labels and the marks, and no legal professional has checked them. The release missed three limits that were set before the test, so it is published as research and code only and must not be offered to other people.

> **Tiếng Việt.** Hệ thống hỏi đáp luật lao động Việt Nam: tìm điều luật có hiệu lực đúng thời điểm, trả lời kèm nguyên văn, tính tiền bằng mã và hỏi lại khi thiếu dữ kiện. Tài liệu giải thích từng phần từ đầu bằng tiếng Việt nằm ở [docs/guide/](docs/guide/README.md).

[Example](#example) · [Results](#results) · [How it works](#how-it-works) · [Quick start](#quick-start) · [Documentation](#documentation) · [Limitations](#limitations)

## Example

```text
Tôi thỏa thuận nghỉ, làm 5 năm mà BHTN mới có 31 tháng, bình quân lương 6 tháng cuối 9 triệu rưỡi.
Trợ cấp thôi việc nhận bao nhiêu?

Kết quả tính: 11.875.000 VND.
Công thức: 2 năm + 5 tháng lẻ → 2,5 năm tính trợ cấp; 2,5 × 50% × 9.500.000 VND = 11.875.000 VND.
Đầu vào: đủ điều kiện hưởng trợ cấp thôi việc; 29 tháng tính trợ cấp; lương bình quân 6 tháng 9.500.000 VND.
Quy tắc áp dụng từ 01/02/2021.
Căn cứ: Bộ luật Lao động 2019, Điều 46, Điều 36; Nghị định 145/2020/NĐ-CP, Điều 8.
Chỉ áp dụng trợ cấp thôi việc (Điều 46), không phải trợ cấp mất việc làm (Điều 47).
```

The user asks about severance pay after five years of work, of which 31 months were covered by unemployment insurance. The system works out the 29 months that count and shows the formula and its legal basis.

## Results

### Final test

Code, data, models, prompts and limits were fixed by hash before the questions were opened. Each system answered once. Claude and Codex graded separately, without knowing which system wrote a reply.

| Questions never used before | Day 30 system | Release |
| --- | ---: | ---: |
| Blind Test, full success of 120, Claude / Codex | 57 / 52 | **93 / 86** |
| Harder questions, full success of 30, Claude / Codex | 5 / 5 | **19 / 19** |
| Wrong or unsupported replies of 150, Claude / Codex | 17 / 24 | **10 / 18** |

"Full success" means the right action and a complete, correct reply.

- **Strong:** law of the right date in 89 of 92 answers, all 1,040 quotes exact, all 6 questions outside the topic recognised.
- **Weak:** missing facts, calculations and questions about changes of law.
- **Serious errors remain.** A review of 21 suspected replies found 12 real errors. Eleven could cost the user money, a right or a deadline.

[Full results](docs/blind_d43.md) · [Review of serious errors](docs/evaluation_report.md#final-review)

### What each part adds

| Question | Finding | Evidence |
| --- | --- | --- |
| Does filtering by date help? | Passages valid on the right date: 815 → 930 of 930. Questions with all required provisions: only 55 → 56 of 93 | [Day 23](docs/ablation_d23.md) |
| Do pieces that follow articles and clauses help? | 45 → 56 of 93 questions with all provisions | [Day 23](docs/ablation_d23.md) |
| Does adding linked law help? | 51 → 69 of 93 | [Day 23](docs/ablation_d23.md) |
| Does reranking help? | 63 → 69 of 93 | [Day 29](docs/reranker_gate_d29.md) |
| Does code calculate better than the 14B model? | 23 → 27 of 28 sums right | [Day 39](docs/ablation_d39.md) |
| Does a second reading reduce errors? | A little: 3 → 2 and 10 → 9 wrong or unsupported replies of 90 | [Day 36](docs/answer_check_d36.md) |
| Does fine-tuning help? | Not answered. The conditions for training were not met | [Report](docs/research_report.md#rq3-does-fine-tuning-help-within-200-compute-units) |

Except for the second reading, these rows come from questions that were used during development, so they are optimistic.

### Repairs after the release

Each repair was measured once on new questions. The whole system has not been tested again, so **these numbers cannot be compared with the final test**.

| Repair | Before | After |
| --- | ---: | ---: |
| [Asking back](docs/ask_back_d45.md): right action, 160 questions | 110 | **117** |
| Asked back when a fact was missing, 32 of these questions | 5 | **13** |
| [Reading the figures of a sum](docs/calculation_d45.md): right result, 45 complete questions | 6 | **36** |

More than half of the missing facts still go unnoticed.

## How it works

```mermaid
flowchart TD
    Q["Question"] --> X["Hide identifiers, restore Vietnamese marks"]
    X --> R["Router: choose the action and the date"]
    R -->|"Outside scope, dispute, missing fact"| S["Decline, refer or ask back"]
    R -->|"A sum"| T["Read the figures, then calculate by code"]
    R -->|"A rule"| H["Keep law in force on that date"]
    H --> K["Word search + meaning search, then rerank"]
    K --> E["Add parent clauses and linked provisions"]
    E --> G["Does the result depend on a missing fact?"]
    G -->|Yes| S
    G -->|No| A["Write an answer and read it again"]
    A --> O["Reply with the law beside it"]
    A -->|Fault found| B["Quote the governing passage"]
    B --> O
    T --> O
```

| Part | What it does | Code |
| --- | --- | --- |
| Dates | Separates the date of the question, of the event and of the law that applies | [temporal.py](src/rag/temporal.py) |
| Router | Qwen2.5-7B and rules settle one of six actions: answer, calculate, clarify, abstain, out of scope, escalate | [model_router.py](src/rag/model_router.py) |
| Search | BM25 and BGE-M3 joined by reciprocal rank fusion, then a cross-encoder reorders 25 candidates | [vector_store.py](src/rag/vector_store.py), [reranker.py](src/rag/reranker.py) |
| Linked law | Adds parent clauses and one step of references | [expansion.py](src/rag/expansion.py) |
| Asking back | Checks whether the law splits by a fact the user has not given | [answer_gap.py](src/rag/answer_gap.py) |
| Writing | Qwen3-14B answers from whole clauses, then reads its answer again | [answer_writer.py](src/rag/answer_writer.py), [answer_check.py](src/rag/answer_check.py) |
| Quoting | Used when there is no written answer. Checks source, exact words, date and conditions | [verifier.py](src/rag/verifier.py), [l4.py](src/rag/l4.py) |
| Calculator | Three dated formulas with exact decimals | [calculator.py](src/rag/calculator.py) |

[baseline.py](src/rag/baseline.py) joins these parts. All models are used unchanged: versions and licences are in the [model cards](docs/model_cards.md).

### Data

- **Law.** 17 official documents are listed in the [manifest](configs/legal_manifest.yaml). The [search corpus](docs/corpus_d10.md) holds 7,584 passages from 14 of them, each with its own validity dates.
- **Coverage.** Contracts, working hours, leave and termination from January 1, 2021. Wages and overtime from July 1, 2024. Social insurance from July 1, 2025. Employment and unemployment insurance from January 1, 2015, with limits before 2026.
- **Questions.** 300 questions in four sets, [fixed by hash](configs/split_manifest.json). Questions about the same scenario stay in one set. The two test sets have been used and cannot support a new claim.

## Quick start

### Rules and tests, no GPU

This works from a fresh clone, with Python 3.10 or later.

```sh
git clone https://github.com/TruongTrikhai/AIChatbot.git
cd AIChatbot
python -m venv .venv
.venv\Scripts\activate        # Linux or macOS: source .venv/bin/activate
python -m pip install -r requirements-lock.txt
ruff check configs src api app tests
python -X utf8 -m pytest -q
```

Tests that need the private corpus are skipped. Try the router and the figure reader with this file, saved as `demo.py` in the repository root:

```python
from datetime import date

from src.rag.calc_inputs import read
from src.rag.query_router import QueryRouter

# "What is the minimum wage where I work?" The region is missing.
decision = QueryRouter().route("Lương tối thiểu chỗ tôi bao nhiêu?", date(2026, 12, 27))
print(decision.action, decision.missing_facts)  # clarify ('work_region',)

# "62,500 đồng an hour, overtime from 22:00 to 01:00 on my weekly day off. How much?"
question = "Lương giờ 62k5, tôi tăng ca từ 22h tới 1h sáng ngày nghỉ hằng tuần, được bao nhiêu?"
facts = read(question, "overtime").facts
print(facts.hourly_wage, facts.hours, facts.day_type, facts.night)  # 62500 3 weekly_rest True
```

### The whole chatbot

This does **not** run from a fresh clone. The law texts, indexes and model files are not in Git, so they have to be built or downloaded first.

| Needed | How to get it |
| --- | --- |
| Corpus and reference graph | [Corpus guide](docs/corpus_d10.md) |
| BM25 and Qdrant indexes | [Index guide](docs/indexes_d12.md) |
| llama.cpp server and Qwen2.5-7B Q4_K_M | [Local model guide](docs/local_d11.md) |
| NVIDIA GPU with 4 GB and 16 GB of RAM | Measured on an RTX 3050 Laptop |

Start the service and the page in two PowerShell windows, then open `http://127.0.0.1:7860`.

```powershell
$env:PYTHONPATH = "outputs/day10/vendor;."
python -X utf8 -m api.main                    # quotes the law, nothing leaves the PC
python -X utf8 -m api.main --writer colab:L4  # or: Qwen3-14B writes on a rented Colab GPU
```

```powershell
python -X utf8 -m app.gradio_app
```

With `--writer`, the question and the law passages go to your Colab session after phone numbers, emails and similar identifiers are hidden. Without it, a typical answer takes about 20 seconds. Both programs listen on this computer only. **Do not open the ports to the internet.** Read the [threat model](docs/threat_model.md) first.

## Repository layout

```text
api/            HTTP service (FastAPI)
app/            Chat page (Gradio)
src/rag/        The question-answering pipeline
src/ingestion/  Collect, parse, version and link the law texts
src/training/   Research runs: teacher models, draft training data, evaluation
src/utils/      Research checks and decision records
configs/        Law manifest, question sets and locked settings
docs/guide/     Learning guide in Vietnamese
docs/           Research report and the record of each step
tests/          Unit and regression tests
```

Some research files keep names such as `check_verifier_d24.py`. The suffix is the step of the plan. Many saved results store the hash of the code that produced them, so these files are not renamed or edited. The [code map](docs/guide/10-ban-do-code.md) explains what each group does.

## Documentation

| Read this | For |
| --- | --- |
| [docs/guide/](docs/guide/README.md) | A guide in Vietnamese that explains every part from zero |
| [Research report](docs/research_report.md) | Questions, experiments E0 to E11, cost and limits |
| [Record index](docs/README.md) | Every research record, grouped by topic |
| [Data cards](docs/data_cards.md) · [Model cards](docs/model_cards.md) | Sources, licences and known errors |
| [Threat model](docs/threat_model.md) | Privacy and security of the demo |

## Limitations

- **No expert review.** All scores rest on questions, labels and marks written by AI. They compare versions of the system and do not show that it is safe for real cases.
- **It can be wrong and sound sure.** By the stricter count, 15 of 120 Blind Test replies were wrong or unsupported. The limit was 12.
- **Missing facts.** The system often answers with an assumption instead of asking.
- **Scope.** Local practice, court decisions, company rules and collective agreements are not included. Law passed after December 27, 2026 is unknown.
- **Hard to run.** The full system needs private data, a GPU and, for written answers, a rented one.

## License

The code is released under the [MIT License](LICENSE). Law texts, models and other third-party material keep their own terms.
