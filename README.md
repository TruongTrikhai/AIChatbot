# Temporal and Evidence-Aware Legal RAG for Vietnamese Labor Law

[![CI](https://github.com/TruongTrikhai/AIChatbot/actions/workflows/ci.yml/badge.svg)](https://github.com/TruongTrikhai/AIChatbot/actions/workflows/ci.yml)

A research system that answers Vietnamese questions about labor law, social insurance and employment. It finds the law in force on the date in question, answers from that text and shows the clauses beside the answer. It calculates overtime pay, annual leave and severance pay with code. When a deciding fact is missing, it can ask for it.

**On 120 unseen questions, the released version gave a full and correct reply to 93 by one AI grader and 86 by the other.** The version from Day 30 of the project reached 57 and 52. The release missed three of the limits set beforehand for a demo, so **it must not be offered to other people**. Only the [research report](docs/research_report.md) and the code are released.

> **This is not legal advice.** AI wrote the questions, the labels and the marks. No legal professional has checked them. Check the original law and ask a qualified person before acting on any result.

**Tóm tắt tiếng Việt.** Dự án nghiên cứu hệ thống hỏi đáp luật lao động Việt Nam. Hệ thống tìm điều luật có hiệu lực đúng thời điểm, trả lời kèm nguyên văn điều luật, tính tiền làm thêm, phép năm và trợ cấp thôi việc bằng mã, và hỏi lại khi thiếu dữ kiện. Đây là bản nghiên cứu, không phải tư vấn pháp lý, và chưa có người làm luật kiểm tra.

[What it does](#features) · [Results](#evaluation) · [Quick start](#quickstart) · [How it works](#architecture) · [Data](#data) · [Research findings](#findings) · [Training](#sft) · [Reproduction](#replay) · [Compute](#compute) · [Status](#roadmap) · [Documentation](#docs)

<a id="features"></a>

## 1. What it does

| The user | The system |
|---|---|
| Asks what a rule says | Answers from the clauses it found and shows them word for word, with their dates and a link to the official source |
| Gives the figures for a sum | Calculates it, and lists the formula, the inputs it used and the legal basis |
| Leaves out a deciding fact | Asks for it. With the 14B model it can also show the result of each case |
| Asks about a past date | Uses the version of the law in force on that date, if the corpus covers it |
| Types without Vietnamese marks | Restores the marks before searching |
| Asks about a topic outside the project | Says so and does not answer |
| Asks for a verdict on a dispute | Refers the user to a person |

**A real calculation.** The question says that both sides agreed to end the contract after 5 years of work, with 31 months of unemployment insurance and an average wage of 9.5 million đồng over the last six months:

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

<a id="evaluation"></a>

## 2. Results

### Final test of the release

Code, data, models, prompts and limits were fixed by hash before these questions were opened. Each system answered once. Claude and Codex graded separately, without knowing which system wrote a reply.

| Questions never used before | Day 30 system | Release |
|---|---:|---:|
| Blind Test, full success of 120, Claude / Codex | 57 / 52 | **93 / 86** |
| Release Adversarial, full success of 30, Claude / Codex | 5 / 5 | **19 / 19** |
| Wrong or unsupported replies of 150, Claude / Codex | 17 / 24 | **10 / 18** |

"Full success" means the right action and a complete, correct reply. "Wrong or unsupported" also counts answers to questions that should have been asked back or declined.

- **Strong:** law of the right date in 89 of 92 answers, all 1,040 quotes exact, and all 6 questions outside the topic recognised.
- **Weak:** questions that lack a deciding fact, calculations, and questions about changes of law.
- **Serious errors remain.** A review of 21 suspected replies found 12 real errors. Eleven could cost the user money, a right or a deadline.

[Full results](docs/blind_d43.md) · [Review of serious errors](docs/evaluation_report.md#final-review)

### Improved after the release

Two weak points were then repaired. Each was measured once on new questions written by Codex and fixed by hash beforehand. **These numbers are not comparable with the final test**, and the whole system has not been tested again.

| Change | Before | After | Did it cost anything? |
|---|---:|---:|---|
| [Asking back](docs/ask_back_d45.md): right action, 160 questions | 110 | **117** | Answerable questions lost: 20 → 21 of 96 |
| Asked back when a fact was missing, 32 of these questions | 5 | **13** | One or two more requests to the 14B model |
| [Reading the figures of a sum](docs/calculation_d45.md): right result, 45 complete questions | 6 | **36** | Wrong sums: 1 → 1 of 89 questions |

The calculation change needed three rounds. The second one failed its rule with four wrong sums, and the report shows all three. More than half of the missing facts still go unnoticed.

<a id="quickstart"></a>

## 3. Quick start

### Without a GPU

You can run the rules and the tests with no GPU, API key or private data. [pyproject.toml](pyproject.toml) asks for Python 3.10 or later. [CI](.github/workflows/ci.yml) uses Ubuntu with Python 3.11, and the development PC uses Windows with Python 3.12.

```bash
git clone https://github.com/TruongTrikhai/AIChatbot.git
cd AIChatbot
```

**Windows PowerShell**

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-lock.txt
& $py -m ruff check configs src api app tests
& $py -X utf8 -m pytest -q -rs
```

**Linux or macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
ruff check configs src api app tests
python -m pytest -q -rs
```

**1,584 tests passed** on the development PC on December 27, 2026, with all private data present. Elsewhere the tests that need this data are skipped, and `-rs` shows why.

Save this example as `demo.py` in the repository root. Run it with `& $py -X utf8 demo.py` on Windows, or `python demo.py` elsewhere.

```python
from datetime import date

from src.rag.calc_inputs import read
from src.rag.query_router import QueryRouter

# "What is the minimum wage where I work?" The region is missing.
decision = QueryRouter().route("Lương tối thiểu chỗ tôi bao nhiêu?", date(2026, 12, 27))
print(decision.action, decision.missing_facts)

# "62,500 đồng an hour, overtime from 22:00 to 01:00 on my weekly day off. How much?"
question = "Lương giờ 62k5, tôi tăng ca từ 22h tới 1h sáng ngày nghỉ hằng tuần, được bao nhiêu?"
facts = read(question, "overtime").facts
print(facts.hourly_wage, facts.hours, facts.day_type, facts.night)

# "About 3 hours" is not exact, so the sum must not run.
print(read("Lương giờ 62k5, tôi tăng ca khoảng 3 tiếng ngày lễ, được bao nhiêu?", "overtime").doubt)
```

```text
clarify ('work_region',)
62500 3 weekly_rest True
hedged value
```

### The whole chatbot

This does not run from a fresh clone. The law texts, indexes and model files are not in Git, so they have to be built or downloaded first.

| Needed | Expected path | How to get it |
|---|---|---|
| Corpus and reference graph | `data/processed/` | [Collect the sources](#replay), then follow the [corpus guide](docs/corpus_d10.md) |
| BM25 files and Qdrant index | `data/processed/bm25/`, `data/qdrant_storage/` | [Index guide](docs/indexes_d12.md) |
| llama.cpp server and Qwen2.5-7B Q4_K_M | `outputs/day11/` | [Local model guide](docs/local_d11.md) |
| Python with CUDA, for BGE-M3 and the reranker | `outputs/day12/cuda/` | [Index guide](docs/indexes_d12.md) |
| NVIDIA GPU with 4 GB and 16 GB of RAM | | Measured on an RTX 3050 Laptop |

Start the service and the page in two PowerShell windows, then open `http://127.0.0.1:7860`.

```powershell
$env:PYTHONPATH = "outputs/day10/vendor;."
& $py -X utf8 -m api.main                    # quotes the governing law; nothing leaves the PC
& $py -X utf8 -m api.main --writer colab:L4  # or: Qwen3-14B writes the answer on a rented Colab GPU
```

```powershell
& $py -X utf8 -m app.gradio_app
```

| | Without `--writer` | With `--writer` |
|---|---|---|
| Answer | A quoted passage | Written by Qwen3-14B, with the law beside it |
| Calculations | Yes | Yes |
| Asking back after reading the law | No | Yes |
| Leaves the PC | Nothing | The question and the law passages go to your Colab session. Phone numbers, emails, ID numbers and similar identifiers are hidden first |
| Cost | None | Colab compute units |
| Time | About 20 seconds for a typical question | Longer, up to a few minutes |

`--writer` also accepts the https address of your own Qwen3-14B server, with its key in `WRITER_KEY`.

The [HTTP service](api/main.py) has five routes: `GET /health`, `POST /sessions`, `DELETE /sessions/{key}`, `POST /sessions/{key}/messages` and `POST /sessions/{key}/stream`. Both programs listen on this computer only. **Do not open the ports to the internet.** Read the [threat model](docs/threat_model.md) before showing the demo to anyone.

### Configuration and common problems

- **Settings.** Copy [.env.example](.env.example) to `.env` only if you use Hugging Face or a remote Qdrant. Defaults are in [settings.py](configs/settings.py). Never commit keys or tokens.
- **Other environments.** [requirements-d12.txt](requirements-d12.txt) adds Vietnamese word splitting for the search experiments. [requirements-gpu.txt](requirements-gpu.txt) lists the packages for Colab and Kaggle.
- **`FileNotFoundError` in tests on Windows.** A path may be too long. Clone into a shorter folder or use a short temporary folder:

```powershell
$env:PYTEST_DEBUG_TEMPROOT = (New-Item -ItemType Directory -Path "$env:TEMP\rag-pt" -Force).FullName
```

<a id="architecture"></a>

## 4. How it works

```mermaid
flowchart TD
    Q["Question and earlier turns"] --> X["Hide identifiers and restore Vietnamese marks"]
    X --> R["Qwen2.5-7B and rules choose the action and the date"]
    R -->|Outside scope, a dispute or a missing fact| S["Decline, refer or ask back"]
    R -->|A sum| N["Read the figures: fixed phrasings, then Qwen2.5-7B, checked by code"]
    N -->|Anything unclear| S
    N -->|All figures clear| T["Calculator"]
    R -->|A rule| H["Keep law in force on that date, then search"]
    H --> K["Join word and meaning search, then rerank"]
    K --> E["Add parent clauses and linked provisions"]
    E --> G["Qwen3-14B: does the result depend on a missing fact?"]
    G -->|Yes| S
    G -->|No| A["Qwen3-14B writes an answer and reads it again"]
    A -->|No fault found| O["Reply with the law beside it"]
    A -->|Fault found| B["Quote the governing passage"]
    E -->|No 14B model| B
    B -->|Sufficient| O
    B -->|Insufficient| S
    T --> O
```

[baseline.py](src/rag/baseline.py) joins these parts.

| Part | What it does |
|---|---|
| [Dates](src/rag/temporal.py) | Separates the date of the question, of the event and of the law that applies. A version applies when `valid_from ≤ applicable_date < valid_to` |
| [Routing](src/rag/model_router.py) | Qwen2.5-7B reads the question and [rules](src/rag/query_router.py) settle one of six actions: `answer`, `calculate`, `clarify`, `abstain`, `out_of_scope` or `escalate` |
| [Conversation](src/rag/conversation.py) | Joins a reply to the question it completes. Sessions stay in memory and end after 30 idle minutes |
| [Search](configs/best_retriever_d30.json) | BM25 and `BAAI/bge-m3` with the original and a rewritten query, joined by reciprocal rank fusion. `BAAI/bge-reranker-v2-m3` reorders 25 candidates |
| [Linked law](src/rag/expansion.py) | Up to 1,200 tokens of passages found, and 1,200 more of parent clauses and one step of references. An [article asked for by number](src/rag/exact.py) is looked up directly |
| [Asking back](src/rag/answer_gap.py) | Qwen3-14B lists the results that the law allows for this question. If they differ by a fact the user has not given, it asks for that fact. It never asks twice in a row |
| [Writing](src/rag/answer_writer.py) | Qwen3-14B answers from up to 3,600 tokens of whole clauses. A [second reading](src/rag/answer_check.py) stops answers that contradict the law |
| [Quoting](src/rag/verifier.py) | Used when there is no written answer. It checks the source, the exact words, the date, the support for the claim, and [linked conditions and exceptions](src/rag/l4.py) |
| [Figures of a sum](src/rag/calc_model.py) | The model only copies words from the question. Code turns them into numbers and asks back if any figure is unclear, unsupported or left over |
| [Calculator](src/rag/calculator.py) | Three versioned formulas with exact decimals: overtime, annual leave and severance. It does not support piece rates |

All models are used unchanged. Versions, licences and known errors are in the [model cards](docs/model_cards.md).

| Model | Role | Runs on |
|---|---|---|
| Qwen2.5-7B-Instruct, Q4_K_M | Routing, restoring marks, copying figures, choosing a quote | Project PC |
| Qwen3-14B, Q4_K_M | Asking back, writing and checking answers | Rented Colab GPU |
| BGE-M3 and bge-reranker-v2-m3 | Search and reranking | Project PC |

<a id="data"></a>

## 5. Data

### Law

The [source list](configs/legal_manifest.yaml) names 17 official documents. [Corpus v1](docs/corpus_d10.md) holds **7,584 passages from 7,540 provision versions in 14 of them**. One consolidated text, two laws available only through OCR and 13 uncertain OCR blocks are kept out of the search. All 36 source files still matched the official sites on December 27, 2026.

Every passage has a `provision_id`, a `version_id` and a `chunk_id`. It keeps the exact text for quoting (`verbatim_text`) apart from the text used for search (`embedding_text`). Dates are recorded per document, and later [amendments and transitional rules](docs/provision_review_d21.md) were reviewed separately.

| Topic | Coverage starts |
|---|---|
| Contracts, probation, working hours, leave, discipline and termination | January 1, 2021 |
| Wages, regional minimum wages and overtime | July 1, 2024 |
| Social insurance | July 1, 2025 |
| Employment and unemployment insurance | January 1, 2015. Before 2026, only questions that the statute itself answers |

Local practice, court decisions, company rules and collective agreements are not included.

### Questions

[Split manifest v1](configs/split_manifest.json) fixes every set by hash. Questions about the same scenario stay in one set. The [dataset cards](docs/data_cards.md) describe all sets and their limits.

| Set | Questions | Scenario groups | Use |
|---|---:|---:|---|
| Dev | 120 | 101 | Development |
| Dev Adversarial | 30 | 30 | Development, difficult cases |
| Blind Test | 120 | 91 | Final test, opened once on Day 43 |
| Release Adversarial | 30 | 30 | Same final test, difficult cases |

**The last two sets are used and cannot support a new claim.** The same holds for the sets behind the two later changes. Any new claim needs new questions.

<a id="findings"></a>

## 6. Research findings

| Question | Finding | Evidence |
|---|---|---|
| Does filtering by date help? | **For the passages, yes.** Passages valid on the right date rose from 815 to 930 of 930. Questions with all required provisions rose only from 55 to 56 of 93 | [Day 23](docs/ablation_d23.md) |
| Do legal boundaries and linked provisions help? | **Yes.** Pieces that follow articles and clauses: 45 → 56 of 93 questions with all provisions. Adding linked law: 51 → 69 of 93 | [Day 23](docs/ablation_d23.md) |
| Does reranking help? | **Yes.** 63 → 69 of 93 questions with all provisions, with 25 candidates | [Day 29](docs/reranker_gate_d29.md) |
| Does checking the answer reduce errors? | **A little.** On 90 new questions, wrong or unsupported replies fell from 3 to 2 by Claude's marks and from 10 to 9 by Codex's | [Day 36](docs/answer_check_d36.md) |
| Does code calculate better than the 14B model? | **Yes.** 23 → 27 of 28 sums right | [Day 39](docs/ablation_d39.md) |
| Does fine-tuning help within the budget? | **Not answered.** The conditions for training were not met | [Report](docs/research_report.md#rq3-does-fine-tuning-help-within-200-compute-units) |

Except for the check, these results come from Dev or from questions used before, so they are optimistic. On Dev the release reached 107 and 100 of 120, against 93 and 86 on the Blind Test. The [research report](docs/research_report.md) lists every experiment from E0 to E11, including those that were not run.

<a id="sft"></a>

## 7. Training

**No trained model is in use, and no training data is approved.**

| Planned training | Outcome |
|---|---|
| Search models (Gate B) | **Not run.** Training needs passages confirmed as wrong, and [none were confirmed by a person](docs/false_negative_audit.md) |
| Answer model (Gate C) | **Not run.** The plan needed 1,500 reviewed examples. The [current set](docs/silver_pre_d34.json) has 516, mostly exercises in choosing a clause, and [generation has stopped](docs/pre_d34.md) |
| Router adapter, after the release | **Trained and dropped.** It could not tell questions with a missing fact from complete ones. [Asking back after reading the law](docs/ask_back_d45.md#why-no-adapter-was-trained-for-this) worked better |

What was learned on the way:

- **Teacher.** Qwen3-14B with supporting rules scored [73 of 100](docs/teacher_14b.md). A two-stage Gemini workflow on other questions scored [89, then 97 after revisions](docs/teacher_staged.md). In its [confirmation on 100 new questions](docs/silver_release.md) it scored 94, then 100 after preset revisions.
- **Labels.** AI-reviewed examples are called Silver (`ai_reviewed`, `human_approved=false`). Gold would need a documented expert review, and there is none.
- **Pipeline.** A [50-step QLoRA trial](docs/dry_run_d33.md) on a Colab T4 used made-up data. It saved a checkpoint, restored it and verified its hash.

The counts in the [draft reports](docs/sft_readiness.md) overlap, so do not add them up. The [decision log](docs/gate_decisions.md) records every decision and the rule set before it.

<a id="replay"></a>

## 8. Reproduction and review

### Collect the sources

Read the [source inventory](docs/source_checks_d2.csv) first. The crawler makes a new folder under `data/raw/` with an `index.json`. The [Day 3 inventory](docs/source_checks_d3.csv) holds the hash of each file.

```powershell
& $py -X utf8 -m src.ingestion.crawler
& $py -X utf8 -m src.ingestion.crawler --verify "data/raw/<snapshot>/index.json"
```

Use only snapshots with `status=complete`. If a hash or the details of a document changed, compare it with the official source before accepting it. Rebuilding the corpus also needs Poppler's `pdftotext`, the OCR data and the review steps in the guides for the [parser](docs/parser_d5.md), [completeness checks](docs/parser_completeness_d6.md), [chunking](docs/chunker_d7.md), [references](docs/backlog_review_d8.md) and [corpus](docs/corpus_d10.md).

### Repeat the checks

These commands need the private data and the outputs of the matching experiment.

| Command, after `& $py -X utf8 -m` | What it checks |
|---|---|
| `src.utils.freeze_splits --before-training` | The question sets still match their hashes |
| `src.utils.release_gates` | The final test against the limits set before it |
| `src.utils.check_baseline --output outputs/check` | The real pipeline on six questions: two lookups, two sums, one missing fact and one question outside the topic |
| `src.utils.generator_gate_d30 replay`, then `final` | The [Day 30 comparison](docs/generator_gate_d30.md) |
| `src.training.sft_scenarios` | The [scenario drafts](docs/sft_scenarios.md) |

Set `$env:PYTHONPATH = "outputs/day10/vendor"` before the last three, but not for pytest. Write new measurements to a new folder, so that the frozen results stay unchanged.

### Review drafts by hand

The project PC has review pages for the draft examples. Open a file, check the question, conditions, exceptions, date and cited provisions, then download the marks as JSON.

<details>
<summary>Review queues and commands</summary>

| Review queue | HTML file relative to the repository root |
|---|---|
| `transfer` · 14 cases from the transfer check | `outputs/staged/transfer/short/priority.html` |
| `balanced` · 47 mixed drafts | `outputs/d335/balanced.html` |
| `validation_all` · All 40 locked validation items | `outputs/d335/validation_all.html` |
| `disagreements` · 17 cases flagged by the second model | `outputs/d335/disagreements.html` |
| `teacher` · Six proposals following the disagreement review | `outputs/sft_recovery/teacher.html` |
| `pilot` · 160 rechecked examples | `outputs/sft_recovery/pilot.html` |
| `strata` · 150 lookup examples sampled by stratum | `outputs/sft_recovery/strata.html` |
| `scenarios` · 39 scenarios, starting with the six that require two supporting provisions | `outputs/sft_scenarios/scenarios.html` |
| `scenario_holds` · 62 cases requiring follow-up | `outputs/sft_scenarios/scenario_holds.html` |

The first command shows the state of a queue. The second imports a finished review.

```powershell
& $py -X utf8 -m src.training.sft_receipts scenarios
& $py -X utf8 -m src.training.sft_receipts scenarios "$HOME\Downloads\scenarios_marks.json"
```

The [review ledger](src/training/sft_receipts.py) checks hashes and flags repeated, missing or conflicting marks. Importing a review does not approve training.

</details>

<a id="compute"></a>

## 9. Hardware and compute

| | |
|---|---|
| Project PC | Intel Core i5-12500H, 16 GB of RAM, RTX 3050 Laptop with 4 GB |
| Speed without the 14B model | Start 43 seconds; a quoted answer takes 20 seconds at the median, and 95% of 22 questions took 24 seconds or less ([Day 42](docs/benchmark_d42.md)) |
| Rented GPUs | Colab, mostly T4 with some L4, for Qwen3-14B and the training trials. One reranker check ran on Kaggle |

**About 30 of the 200 Colab compute units were used:** 21.6 up to the release and 8.1 after it. The calculation change ran on the project PC and used none.

| Budget stage | Limit | Used |
|---|---:|---:|
| Pilots | 10 | 1.24 |
| Training of the embedding model / reranker | 20 / 20 | 0 / 0 |
| QLoRA v1, later used for asking back | 45 | 7.95 |
| QLoRA v2, optional | 25 | 0 |
| Evaluation and export | 20 | 19.93 |
| Reserve | 60 | 0.52 |

[compute_logger.py](src/utils/compute_logger.py) checks a planned run against its limit and records it in the [ledger](logs/compute_budget.csv). It cannot stop a running session.

```powershell
& $py -X utf8 -c "from src.utils.compute_logger import summarize_cu_by_stage; print(summarize_cu_by_stage())"
```

<a id="roadmap"></a>

## 10. Status and next steps

The 45-day plan is finished. The release has the tag `v1.0.0-research`, and `main` also holds the two later changes.

| Release tier | Status |
|---|---|
| 1. Research report and code | **Released** |
| 2. Limited demo for others | **Not released.** By Codex's marks the final test missed three limits: full success 71.7% (75% needed), correct answers 76.3% (80% needed), and 15 wrong or unsupported replies (12 allowed) |
| 3. Public advice service | Outside this project. It would need review by legal professionals |

The [limits](configs/release_criteria.yaml) were set before the test and have not been changed.

**Known limits**

- Answers can be wrong and still look sure. The second reading finds only some of these.
- Most missing facts are still not noticed, and the system then assumes a case.
- Sums with piece rates or severance already paid in part are asked back.
- Some questions about changes of law or rules for disputes are declined although the law answers them.
- Written answers need a rented GPU. Without it, the system can only quote.
- No test used questions from real users.

**Next, in this order**

1. Have a labor-law professional review a sample. All scores rest on AI labels.
2. Stop declining questions about rules for disputes and changes of law.
3. Notice more of the missing facts.
4. Write new questions, fix them by hash and test the whole system again. Only then can a demo be reconsidered.

<a id="docs"></a>

## 11. Repository and documentation

| Path | Contents |
|---|---|
| [src/rag/](src/rag/) | Routing, conversation, search, writing, checking and calculation |
| [src/ingestion/](src/ingestion/) | Collecting and parsing the law, corpus, references and updates |
| [src/training/](src/training/) | Evaluation, draft examples, teacher trials and training trials |
| [src/utils/](src/utils/) | Integrity checks, experiments, reports and compute records |
| [api/](api/) · [app/](app/) | The [HTTP service](api/main.py) and the [chat page](app/gradio_app.py) |
| [configs/](configs/) | Sources, settings, question set hashes and release limits |
| [tests/](tests/) · [notebooks/](notebooks/) | Automated tests and the code that builds embeddings |
| [docs/](docs/) · [logs/](logs/) | Decisions, reports, results and costs |
| `data/` · `outputs/` · `checkpoints/` | Private data, results and model files, kept out of Git by [.gitignore](.gitignore) |

[CI](.github/workflows/ci.yml) installs the locked packages, runs Ruff and runs the tests on every push to `main`. A [weekly job](.github/workflows/weekly_source_check.yml) checks whether the official sources changed. A person still has to approve any new law.

**Start here:** [Research report](docs/research_report.md) · [Final test](docs/blind_d43.md) · [Decision log](docs/gate_decisions.md) · [Model cards](docs/model_cards.md) · [Dataset cards](docs/data_cards.md) · [Threat model](docs/threat_model.md)

### Reports by phase

Many of the earlier reports are in Vietnamese.

| Phase | Key documents |
|---|---|
| Days 1–6 · Sources and labels | [Source verification](docs/source_verification_d2.md) · [Annotation guidelines](docs/annotation_guideline.md) · [Annotation pilot](docs/annotation_pilot_d3.md) · [Parser](docs/parser_d4.md) · [OCR](docs/parser_d5.md) · [Reconstruction checks](docs/parser_completeness_d6.md) |
| Days 7–12 · Corpus and indexes | [Chunking](docs/chunker_d7.md) · [Reference graph](docs/reference_graph_d8.md) · [Backlog review](docs/backlog_review_d8.md) · [Updates](docs/update_d9.md) · [Corpus](docs/corpus_d10.md) · [GGUF](docs/local_d11.md) · [Indexes](docs/indexes_d12.md) |
| Days 13–18 · Retrieval and frozen splits | [Retrieval](docs/retrieval_d13.md) · [Reranker](docs/reranker_d14.md) · [Router](docs/router_d15.md) · [Citation verification](docs/verifier_d16.md) · [Split design](docs/splits_d17.md) · [Split freeze](docs/freeze_d18.md) |
| Days 19–23 · Baselines and comparisons | [E0 and Oracle](docs/evaluation_report.md) · [Temporal resolution](docs/temporal_d20.md) · [Cross-reference review](docs/reference_review_d20.md) · [Transitional rules](docs/provision_review_d21.md) · [Conversation](docs/conversation_d22.md) · [Ablations](docs/ablation_d23.md) |
| Days 24–25 · Verification and audits | [NLI and calculator](docs/verifier_d24.md) · [Gate A](docs/gate_decisions.md) · [Remediation round 1](docs/audit_remediation_d24_d25.md) · [Round 2](docs/audit_remediation_round2_d24_d25.md) · [Round 3](docs/remediation_d24_d25_round3.md) |
| Days 26–30 · Model selection | [Teacher](docs/teacher_selection.md) · [Negative examples](docs/false_negative_audit.md) · [Dense retrieval](docs/dense_gate_d28.md) · [Reranker](docs/reranker_gate_d29.md) · [E6-best and Oracle](docs/generator_gate_d30.md) |
| Days 31–33 and follow-up · SFT | [Pilot](docs/sft_pilot_d31.md) · [Data quality](docs/data_quality_d32.md) · [Qwen3-4B](docs/teacher_candidate_d32.md) · [QLoRA dry run](docs/dry_run_d33.md) · [Qwen3-14B](docs/teacher_14b.md) · [Two-stage teacher](docs/teacher_staged.md) · [Draft review](docs/sft_recovery.md) · [Evidence-backed scenarios](docs/sft_scenarios.md) |
| Days 34–45 · Final system | [Work before Day 34](docs/pre_d34.md) · [Router and live models](docs/router_d35.md) · [Checking answers](docs/answer_check_d36.md) · [Parts switched off](docs/ablation_d39.md) · [Speed](docs/benchmark_d42.md) · [Threat model](docs/threat_model.md) · [Final test](docs/blind_d43.md) · [Research report](docs/research_report.md) · [Model cards](docs/model_cards.md) · [Dataset cards](docs/data_cards.md) |
| After the release | [Asking back](docs/ask_back_d45.md) · [Reading the figures of a calculation](docs/calculation_d45.md) |

### License

The repository has no license file, so no permission to reuse the code is given. The models have [their own licences](docs/model_cards.md).
