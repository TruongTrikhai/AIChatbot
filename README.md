# Temporal and Evidence-Aware Legal RAG for Vietnamese Labor Law

This research project explores how to answer Vietnamese-language questions about labor law, social insurance, and employment in Vietnam. It uses retrieval-augmented generation (RAG) to find the legal provisions that apply on a given date and check the evidence for each claim. If key facts or sources are missing, the system can ask a follow-up question or withhold a conclusion.

**Project status · December 25, 2026 · After Day 33 of 45**

The [Silver research review](docs/silver_release.md) produced **446 supervised fine-tuning (SFT) examples** across 295 training and 151 validation items. The [teacher confirmation](docs/teacher_confirm.json) passed all nine thresholds after the preset retries. **Gate C permits pilots only.** The collection needs at least 1,500. A [pre-Day 34 review](docs/pre_d34.md) accepted 70 more, bringing the [research snapshot](docs/silver_pre_d34.json) to 516, and projects at most about 1,040 from the remaining sources. An A100 test passed within budget. Day 34 QLoRA v1 is skipped.

> This is a research prototype. The reported scores rely on AI-generated labels and AI grading. Independent legal review is pending. Check the original legal texts and consult a qualified professional before applying any result to a real case. The FastAPI service and Gradio interface are still planned.

[Quick start](#quickstart) · [Architecture](#architecture) · [Data](#data) · [Dev results](#evaluation) · [Teacher and SFT](#sft) · [Reproduction](#replay) · [Compute](#compute) · [Roadmap](#roadmap) · [Documentation](#docs)

<a id="quickstart"></a>

## 1. Quick start on CPU

The repository includes source code, configuration, tests, and aggregate reports. You can try the query router and run the test suite without a GPU, API keys, a running Qdrant server, or private evaluation data. To reproduce results on the full corpus, see [Reproduction and review](#replay).

### Installation

[pyproject.toml](pyproject.toml) specifies Python 3.10 or later. [CI](.github/workflows/ci.yml) runs on Ubuntu with Python 3.11. The development machine runs Windows with Python 3.12.10. Run the commands below from the repository root after cloning.

```bash
git clone https://github.com/TruongTrikhai/AIChatbot.git
cd AIChatbot
```

**Windows PowerShell**

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-lock.txt
& $py -m pip check
.\.venv\Scripts\ruff.exe check configs src api app tests
& $py -X utf8 -m pytest -q -rs
```

**Linux or macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip check
ruff check configs src api app tests
python -m pytest -q -rs
```

[requirements-lock.txt](requirements-lock.txt) pins the CPU environment. [requirements-d12.txt](requirements-d12.txt) adds Vietnamese tokenization for the BM25 experiments. [requirements-gpu.txt](requirements-gpu.txt) lists GPU dependencies. The individual experiment reports document the CUDA, PyTorch, and Unsloth environments used for each run.

### Try a question with missing information

The Vietnamese question below means “What is the minimum wage where I work?” Save the example as `demo_router.py` in the repository root. Run `& $py -X utf8 demo_router.py` in PowerShell or `python demo_router.py` in the activated virtual environment on Linux or macOS.

```python
from datetime import date

from src.rag.query_router import QueryRouter

decision = QueryRouter().route(
    "Lương tối thiểu chỗ tôi bao nhiêu?",
    date(2026, 12, 22),
)
print(decision.action)
print(decision.reason)
print(decision.missing_facts)
```

Expected output

```text
clarify
unknown_wage_region
('work_region',)
```

The router asks for the work region before looking up the wage. This example exercises routing only. See the [router tests](tests/test_query_router.py) and [multi-turn conversation design](docs/conversation_d22.md) for more examples.

### Configuration and troubleshooting

- Create `.env` only when configuring services. Copy [.env.example](.env.example) if you do not already have a local configuration. See [settings.py](configs/settings.py) for Hugging Face, Qdrant, model, and teacher settings. Keep credentials, tokens, and signed URLs out of Git.
- Use `pytest -rs` to see why a test was skipped. On December 23, **1,106 tests passed** on the development machine with all local data available. An earlier `git archive` copy passed **1,082 tests** and skipped four. Three required private data and one required Git metadata.
- On Windows, a long path containing two hashes can trigger `FileNotFoundError` when a test writes a review receipt. Clone into a shorter path or set `PYTEST_DEBUG_TEMPROOT` in the current PowerShell session before retrying.

```powershell
$env:PYTEST_DEBUG_TEMPROOT = (New-Item -ItemType Directory -Path "$env:TEMP\rag-pt" -Force).FullName
& $py -X utf8 -m pytest -q -rs
```

<a id="architecture"></a>

## 2. Architecture and scope

The ingestion pipeline builds a versioned corpus with traceable sources. The question-answering pipeline uses the applicable date to select evidence. The diagram shows how the components fit together. The [extractive baseline](src/rag/baseline.py) and the [controlled generation experiment on Dev](docs/generator_gate_d30.md) were evaluated separately.

```mermaid
flowchart TD
    M["Source manifest and PDFs"] --> P["Parse articles, clauses, points, and tables"]
    P --> C["Versioned corpus"]
    C --> I["BM25 and a BGE-M3 index in Qdrant"]
    C --> G["Cross-references and transitional rules"]
    Q["Question and session facts"] --> R["Route the query and resolve the applicable date"]
    R -->|Missing facts or outside scope| S["Clarify, abstain, or escalate"]
    R -->|Evidence needed| H["Filter by effective date and retrieve"]
    I --> H
    H --> K["Fuse rankings with RRF and rerank"]
    G --> E["Add parent provisions and related evidence"]
    K --> E
    E --> A["Extract a passage or generate a draft"]
    R -->|Calculation needed| T["Rule-based calculator"]
    G --> T
    A --> V["Check sources, dates, claims, and conditions"]
    T --> V
    V -->|Sufficient evidence| O["Response with sources"]
    V -->|Insufficient evidence| S
```

| Component | Implementation |
|---|---|
| [Date resolution](src/rag/temporal.py) | Distinguishes `query_date`, `event_date`, and `applicable_date`. A version is in its recorded validity window when `valid_from ≤ applicable_date < valid_to`. A null `valid_to` means the corpus has no recorded end date. |
| [Query routing](src/rag/query_router.py) | Six actions cover answering (`answer`), calculation (`calculate`), clarification (`clarify`), insufficient evidence (`abstain`), unsupported topics (`out_of_scope`), and referral to a specialist (`escalate`). In-memory sessions expire after 30 minutes of inactivity. |
| [E6-best retrieval](configs/best_retriever_d30.json) | Runs the original and rewritten queries through whitespace-tokenized BM25 and `BAAI/bge-m3`. Takes 40 results per list, combines them using reciprocal rank fusion (RRF) with `k=20`, then reranks 25 candidates with `BAAI/bge-reranker-v2-m3`. |
| [Evidence expansion](src/rag/expansion.py) | Selects up to five seed passages within 1,200 tokens. Another 1,200 tokens cover parent provisions and one hop of cross-references. [Exact provision lookup](src/rag/exact.py) has a separate path. |
| [Generation](src/utils/generator_gate_d30.py) | Uses `Qwen/Qwen2.5-7B-Instruct` as the reference model. Local benchmarks used the Q4_K_M GGUF build with llama.cpp. |
| [Verification](src/rag/verifier.py) | L1 checks IDs and quotations. L2 checks applicability dates. L3 assesses whether the evidence supports each claim. L4 checks completeness, conditions, and exceptions using the [reference graph](src/rag/l4.py). |
| [Calculation](src/rag/calculator.py) | Uses versioned rules and `Decimal` for overtime pay, annual leave, and severance pay. Each result includes the formula and legal basis. |

<a id="data"></a>

## 3. Legal corpus and evaluation data

The [source manifest](configs/legal_manifest.yaml) lists 17 documents checked on December 19, 2026. [Corpus v1](docs/corpus_d10.md) contains **7,584 chunks from 7,540 provision versions across 14 source documents**. One consolidated text and two laws available only through OCR are stored separately. Thirteen OCR blocks remain outside retrieval after AI review.

Each chunk has a `provision_id` identifying the legal provision, a `version_id` identifying its version, and a `chunk_id` identifying the passage. The corpus stores `verbatim_text` for quotations separately from `embedding_text` for retrieval. Corpus v1 records effective dates at document level. Applying individual provisions also requires checking [amendments and transitional rules](docs/provision_review_d21.md).

The dates below describe **the project's data coverage** as defined in the manifest.

| Topic | Coverage starts |
|---|---|
| Employment contracts, probation, working hours, leave, discipline, and termination | January 1, 2021 |
| Wages, regional minimum wages, and overtime | July 1, 2024 |
| Social insurance | July 1, 2025 |
| Employment and unemployment insurance | January 1, 2015. For 2015–2025, coverage is limited to questions the statutory text directly supports. [Historical decrees](docs/update_d9.md) are available for separate cross-checks. |

### Frozen evaluation splits

[Split manifest v1](configs/split_manifest.json) uses seed `20261217`. Questions from the same scenario group stay in the same split. The [15 provisions held out from training data generation](configs/heldout_provisions.json) remain in the index for retrieval evaluation.

| Split | Questions | Scenario groups | Purpose |
|---|---:|---:|---|
| Dev | 120 | 101 | Configuration selection and error analysis |
| Dev Adversarial | 30 | 30 | Difficult cases during development |
| Blind Test | 120 | 91 | Final evaluation after freezing the system |
| Release Adversarial | 30 | 30 | Difficult cases in the same final evaluation |

Use the [Dev data loader](src/training/eval_data.py) during development. Reserve Blind Test and Release Adversarial for a single evaluation round on Day 43. The [integrity check](docs/freeze_d18.md) reads file bytes to verify hashes without using the labels from either held-out split for configuration selection.

<a id="evaluation"></a>

## 4. Dev results and training decisions

### Retrieval

In the [Day 29 experiment](docs/reranker_gate_d29.md), 93 of 120 Dev questions required evidence. Under the same 2,400-token budget, retrieval found a complete set of evidence IDs for **63/93** questions with reranking disabled, **69/93** when reranking 25 candidates, and **68/93** when reranking 40. The project retained the 25-candidate configuration. A complete set of IDs can still omit relevant conditions from the retrieved passages.

### Answer generation

The [Day 30 comparison](docs/generator_gate_d30.md) used the same base Qwen2.5-7B-Instruct model in both runs. E6-best supplied retrieved passages. Oracle supplied reference evidence from the Dev labels. A response counted as fully successful if it selected the right action, covered the required content, and finished without truncation.

| Metric | E6-best + base Qwen | Oracle + base Qwen |
|---|---:|---:|
| Fully successful | **51/120 (42.50%)** | **62/120 (51.67%)** |
| Correct action | 85/120 (70.83%) | 77/120 (64.17%) |
| Correct content among questions answered | 55/106 (51.89%) | 75/106 (70.75%) |
| Invalid action codes | 10 | 18 |

The full-success rate for E6-best was 9.17 percentage points below Oracle. The 95% confidence interval for the difference, −21.24 to +2.59 points, includes zero. E6-best failed on 27 of the 69 questions for which retrieval found all required IDs. It succeeded on only one of the 27 questions that required no evidence.

**How to interpret the scores.** The experiment used Dev labels to identify questions requiring evidence and to set the retrieval date. It excluded the router, calculator, and verifier. The two runs shared 27 identical inputs, so 213 distinct responses accounted for 240 evaluations. The [Day 25 score](docs/gate_decisions.json) of 67/120 came from a different generation run and grading pass. Comparing the two scores alone cannot establish a change in model quality. See the [Day 30 metrics](docs/generator_gate_d30.json) and the [post-audit end-to-end experiment](docs/remediation_d24_d25_round3.md).

| Decision | Status and rationale |
|---|---|
| Gate A · Error analysis | Continue investigating retrieval, routing, and generation. The [decision log](docs/gate_decisions.md) records how the conclusions changed after each audit. |
| Gate B · Retriever training | **Closed.** The [negative-example audit](docs/false_negative_audit.md) found no human-confirmed negative examples. The original embedding model and reranker remain in use. E7, E8, and E9 have not run. |
| Gate C · Generator training | **Pilot only.** Checkpoint recovery passed on a T4. The teacher passed confirmation. The [merged collection](docs/silver_pairs.json) had 446 examples. The [current snapshot](docs/silver_pre_d34.json) has 516 of the required 1,500 and only two answers use multiple documents. [Bulk generation has stopped](docs/pre_d34.md). |

<a id="sft"></a>

## 5. Teacher evaluation, SFT data, and QLoRA

The teacher generates draft responses for supervised fine-tuning. In the [4B versus 14B comparison](docs/teacher_14b.md), Qwen3-14B with supporting rules achieved the best score of 73/100. On a different set, the [two-stage Gemini workflow](docs/teacher_staged.md) separated fact identification from answer writing. It scored 89/100 initially and 97/100 after shortening seven answers and correcting one label. Setting aside all five disputed cases leaves 95/100. Claude assisted with grading and cross-checks. Selection for large-scale generation requires all nine thresholds on a fresh set of 100 questions.

| Draft collection | Automated results | Limitations |
|---|---|---|
| [160-example pilot](docs/sft_pilot_d31.md) | [After rechecking](docs/sft_recovery.md), 44 examples passed and 116 remained quarantined. Of those, 13 also failed semantic verification. | Four calculations matched the calculator but triggered group similarity checks. |
| [Lookup and verbatim quotation](docs/sft_recovery.md) | Selected 1,500 of 3,063 candidates for a 1,200/300 draft split. None of the 360,000 cross-split pairs triggered an alert. | There were 4,648 similar pairs within splits. [Stricter filtering](docs/sft_sensitivity.json) retained 475 examples, of which 408 were abstentions. |
| [Evidence-backed legal scenarios](docs/sft_scenarios.md) | Initially, 22/101 passed. Rewriting 33 answers added 17 passing cases. The **39 selected scenarios** cover 25 topics, 36 articles, and six documents, split into 28 training and 11 validation drafts. | 62 cases remain on hold. All 39 selected scenarios call for an answer. Six require two sources of evidence. |

The 39-scenario round checked 45 claims. After removing the cited evidence for each claim, none of the 69 checks on the remaining passages reached the natural language inference (NLI) support threshold. None of the 741 retained question pairs crossed the similarity thresholds. The [detailed report](docs/sft_scenarios.json) records each check. Automated checks can still miss legal exceptions and semantically equivalent questions.

The [new teacher check](docs/teacher_transfer.json) reached 87/100 on unseen questions after the pre-existing length retry. Naturalness fell one point short of the 90% threshold. A [guarded rewrite](docs/teacher_guarded.json) reached 94/100 on the same questions. This is a development result. The [Gemini Web review](docs/sft_web_review.json) covered 194 examples. The follow-up audit identified seven problematic lookup candidates, including four in the old training preview.

The [Day 33.5 report](docs/sft_readiness.md) separates the 195 new pilot examples from a 47-item review queue assembled across pilots. All 40 validation questions remain in the denominator. Seven passed both local screening and strict model agreement. Colab returned HTTP 503 on both L4 and A100. The local mask check passed for all 195 drafts.

**Do not add these counts together to estimate the training set size.** The 475 examples are a filtered subset of the 1,500 lookup drafts. The frozen pilot files retain their original flags `training_allowed=false` and `review_status=pending_human`. **Zero examples are approved for training.**

The [v2.2 review](docs/silver_release.md) resolved the 136 distinct cases in the previous queues. After revisions, 98 have Silver labels in their original roles, 37 remain on hold and one was rejected. The teacher scored 94/100 initially on 100 new questions and 100/100 after preset revisions. A conservative score of 98/100 counts both Codex-only rechecks as failures. The three scores refer to the same set.

The [new SFT snapshot](docs/silver_release.json) has 444 Silver examples. A [cross-document pilot](docs/silver_pairs.json) added two, bringing the total to **446 from 1,567 drafts**. These include 296 point-selection tasks, 54 other answers, 43 clarifications and 53 abstentions. All use the same reference date. The next phase needs broader coverage of multi-document reasoning, exceptions and event dates.

On [Day 33](docs/dry_run_d33.md), a 50-step QLoRA dry run used 4-bit weights, FP16, and synthetic product codes on a Colab T4. Only the assistant response and end token contributed to the loss. The run saved a checkpoint at step 25, restored it from Drive, and verified its SHA-256 hash. PyTorch peak allocation was 8,886 MiB. The L4 request returned HTTP 503, so L4 performance remains unmeasured. This trial tested the training pipeline before using legal data.

<a id="replay"></a>

## 6. Reproduction and review

### Collect sources on a new machine

Read the [verified source inventory](docs/source_checks_d2.csv) before downloading. The crawler creates a new directory under `data/raw/` with an `index.json` file. The original collection contained 17 information pages, 19 original PDFs, and 14 supplemental Official Gazette PDFs supplied locally. The [Day 3 inventory](docs/source_checks_d3.csv) records each file's hash.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m src.ingestion.crawler --help
& $py -X utf8 -m src.ingestion.crawler
```

Use only verified snapshots with `status=complete`. For offline verification, replace the example path with the actual index path printed on the `Report` line. The second command below requires a complete local copy of the Day 2 sources.

```powershell
& $py -X utf8 -m src.ingestion.crawler --verify "data/raw/<snapshot>/index.json"
& $py -X utf8 -m src.ingestion.crawler --offline --manual-dir outputs/d2_sources --supplements outputs/d2_sources
```

If a PDF hash changes or the document metadata differs, check the original source before approving a new snapshot. Rebuilding the corpus also requires Poppler's `pdftotext`, OCR data, and the review steps in the [parser guide](docs/parser_d5.md), [completeness checks](docs/parser_completeness_d6.md), [chunking report](docs/chunker_d7.md), [reference graph review](docs/backlog_review_d8.md), and [corpus export guide](docs/corpus_d10.md).

### Replay experiments with local data

Use the matching versions of `data/processed/corpus_v1.jsonl`, the reference graph, `data/eval/` files, indexes, Day 10 tools, and frozen outputs from earlier experiments. The [Day 30 guide](docs/generator_gate_d30.md) lists the prerequisites for the comparison. Run the following commands in a separate PowerShell session.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m src.utils.freeze_splits --before-training
if ($LASTEXITCODE) { throw "Snapshot mismatch" }

$env:PYTHONPATH = "outputs/day10/vendor"
$env:OPENBLAS_NUM_THREADS = "1"
& $py -X utf8 -m src.utils.generator_gate_d30 replay
if ($LASTEXITCODE) { throw "Retrieval mismatch" }
& $py -X utf8 -m src.utils.generator_gate_d30 final | Out-Null
if ($LASTEXITCODE) { throw "Evaluation mismatch" }
Get-FileHash outputs/day30/final.json, docs/generator_gate_d30.json
```

To replay the [scenario checks](docs/sft_scenarios.md), you also need the two private inputs in `data/train/scenario_v1/`, the [previous draft collection](docs/sft_recovery.md), and the NLI and BGE caches. Missing cached results can trigger local GPU inference and a compute log entry. Use a separate version directory for new measurements to preserve frozen results.

```powershell
& $py -X utf8 -m src.training.sft_scenarios
if ($LASTEXITCODE) { throw "Scenario replay failed" }
Get-FileHash outputs/sft_scenarios/v1/report.json, docs/sft_scenarios.json
```

### Research labels and review records

Under the [AI review plan](docs/ai_review_plan.md), Codex records each decision, the evidence and unresolved disagreements. An accepted research label is **Silver** (`ai_reviewed`, `human_approved=false`). Gold requires documented expert review. The [decision log and verified reader](docs/silver_release.md#local-replay) keep AI reviews separate from the human receipt ledger.

### Review drafts locally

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

For an optional human review, check the question, conditions, exceptions, applicable date, and each cited provision. Record a reason for each decision and download the JSON file. The first command checks the queue status. Run the second only after exporting a review for that queue.

```powershell
& $py -X utf8 -m src.training.sft_receipts scenarios
& $py -X utf8 -m src.training.sft_receipts scenarios "$HOME\Downloads\scenarios_marks.json"
```

The [review ledger](src/training/sft_receipts.py) checks packet hashes and flags duplicate submissions, missing decisions, and disagreements. Reviewers enter their own names. Importing a review does not authorize training.

<a id="compute"></a>

## 7. Hardware and compute budget

- **Development machine.** Intel Core i5-12500H, approximately 16 GiB of RAM, and an RTX 3050 Laptop GPU with 4 GiB of VRAM. The [local Qwen GGUF benchmark](docs/local_d11.md) averaged 13.10 tokens per second with 18 layers on the GPU. This figure measures generation alone under the Day 11 test conditions.
- **Cloud hardware.** The project used a Kaggle T4 to [cross-check the reranker](docs/reranker_d14.md) and a Colab T4 for pilots including [checkpoint recovery](docs/dry_run_d33.md). Check the assigned GPU, available memory, CUDA version, and hourly cost before each new session.
- **Project budget.** The allocation is 200 Colab compute units (CU). The [compute ledger](logs/compute_budget.csv) records 0.36 CU of pilot usage through December 23, 2026. The last recorded account balance was 199.29 CU. Check the live balance before allocating a runtime.

| Stage in the [budget configuration](configs/settings.py) | CU cap |
|---|---:|
| Pilots | 10 |
| Embedding / reranker training | 20 / 20 |
| QLoRA v1 / optional v2 | 45 / 25 |
| Evaluation and export | 20 |
| Reserve | 60 |

Use `check_planned_run` from [compute_logger.py](src/utils/compute_logger.py) to check the estimate before a session and `append_run` to record usage afterward. Local and free Kaggle runs record zero CU. The CSV ledger cannot stop a runtime.

```powershell
& $py -X utf8 -c "from src.utils.compute_logger import summarize_cu_by_stage; print(summarize_cu_by_stage())"
```

<a id="roadmap"></a>

## 8. Remaining roadmap

| Milestone | Planned work |
|---|---|
| Before Day 34 | Target GPU measurement is complete. The 1,500-example minimum is out of reach with the current sources, so Day 34 is skipped. A smaller experiment would need a new Gate C decision. A [new query router](docs/pre_d34.md#asking-back-less) raises action accuracy on 98 unseen questions from 43% to 93%. A [new input reader](docs/pre_d34.md#reading-calculation-inputs) handles 46 of 50 unseen calculation requests correctly, up from 7. A [14B answer step](docs/pre_d34.md#larger-model) gives fewer wrong answers than the 7B step on 58 unseen questions, 4 instead of 18, or 8 instead of 18 according to a second AI grader. The graders disagree on how many more answers are complete. A [later prompt](docs/pre_d34.md#fewer-added-exceptions) answers 50 of 60 other unseen questions completely, and 41 of 60 behind the router. This step is an option that needs a rented GPU. No person has checked the marks. |
| Days 34–35 | Done without training, so there is no adapter to compare. Both base models [ran live](docs/router_d35.md#the-generators-run-live): Qwen2.5-7B on the project PC and Qwen3-14B on a rented T4, where one answer took 134 seconds. The router now picks the right action on 96 of 144 unseen questions, up from 79. Questions that lack a fact are still [mostly not asked back](docs/router_d35.md#questions-that-lack-a-fact). |
| Days 36–39 | Complete structured responses, independent verification, bounded repair, and calculator tool calls. Measure each component's contribution on Dev. |
| Days 40–42 | Build the FastAPI service and Gradio client. Test privacy, session isolation, prompt injection defenses, data updates, and rollback. Freeze the release criteria and both evaluation configurations. |
| Days 43–45 | Run the final evaluation, review critical errors, report uncertainty and costs, and determine the release scope. |

The [release criteria](configs/release_criteria.yaml) are still a draft. Tier 1 covers the research report and code. Tier 2 allows a limited interactive demo if the technical criteria are met. A public legal advisory service falls outside the 45-day project scope.

<a id="docs"></a>

## 9. Repository and documentation

| Path | Contents |
|---|---|
| [configs/](configs/) | Source manifest, compute limits, experiment settings, evaluation split hashes, and release criteria |
| [src/ingestion/](src/ingestion/) | Source collection and verification, legal document parsing, corpus construction, reference graphs, and version comparison |
| [src/rag/](src/rag/) | Routing, conversation state, retrieval, calculation, and verification |
| [src/training/](src/training/) | Dev evaluation, data preparation, teacher trials, review receipts, and QLoRA dry runs |
| [src/utils/](src/utils/) | Split integrity checks, controlled experiments, reporting, and compute accounting |
| [tests/](tests/) · [notebooks/](notebooks/) | Regression tests and embedding generation code |
| [api/](api/) · [app/](app/) | Placeholders for the service and interface. Neither has a runnable application yet. |
| [docs/](docs/) · [logs/compute_budget.csv](logs/compute_budget.csv) | Decision records, aggregate results, and measured costs |
| `data/` · `outputs/` · `checkpoints/` | Private data, intermediate results, and model weights excluded from Git by [.gitignore](.gitignore) |

[CI](.github/workflows/ci.yml) checks dependencies and imports, runs Ruff, and executes pytest. The [weekly source check](.github/workflows/weekly_source_check.yml) reads the manifest, checks verification deadlines, and reports editions awaiting review. Approving and publishing a new data snapshot are separate steps.

### Reports by project phase

Most linked research reports are in Vietnamese.

| Phase | Key documents |
|---|---|
| Days 1–6 · Sources and labels | [Source verification](docs/source_verification_d2.md) · [Annotation guidelines](docs/annotation_guideline.md) · [Annotation pilot](docs/annotation_pilot_d3.md) · [Parser](docs/parser_d4.md) · [OCR](docs/parser_d5.md) · [Reconstruction checks](docs/parser_completeness_d6.md) |
| Days 7–12 · Corpus and indexes | [Chunking](docs/chunker_d7.md) · [Reference graph](docs/reference_graph_d8.md) · [Backlog review](docs/backlog_review_d8.md) · [Updates](docs/update_d9.md) · [Corpus](docs/corpus_d10.md) · [GGUF](docs/local_d11.md) · [Indexes](docs/indexes_d12.md) |
| Days 13–18 · Retrieval and frozen splits | [Retrieval](docs/retrieval_d13.md) · [Reranker](docs/reranker_d14.md) · [Router](docs/router_d15.md) · [Citation verification](docs/verifier_d16.md) · [Split design](docs/splits_d17.md) · [Split freeze](docs/freeze_d18.md) |
| Days 19–23 · Baselines and comparisons | [E0 and Oracle](docs/evaluation_report.md) · [Temporal resolution](docs/temporal_d20.md) · [Cross-reference review](docs/reference_review_d20.md) · [Transitional rules](docs/provision_review_d21.md) · [Conversation](docs/conversation_d22.md) · [Ablations](docs/ablation_d23.md) |
| Days 24–25 · Verification and audits | [NLI and calculator](docs/verifier_d24.md) · [Gate A](docs/gate_decisions.md) · [Remediation round 1](docs/audit_remediation_d24_d25.md) · [Round 2](docs/audit_remediation_round2_d24_d25.md) · [Round 3](docs/remediation_d24_d25_round3.md) |
| Days 26–30 · Model selection | [Teacher](docs/teacher_selection.md) · [Negative examples](docs/false_negative_audit.md) · [Dense retrieval](docs/dense_gate_d28.md) · [Reranker](docs/reranker_gate_d29.md) · [E6-best and Oracle](docs/generator_gate_d30.md) |
| Days 31–33 and follow-up · SFT | [Pilot](docs/sft_pilot_d31.md) · [Data quality](docs/data_quality_d32.md) · [Qwen3-4B](docs/teacher_candidate_d32.md) · [QLoRA dry run](docs/dry_run_d33.md) · [Qwen3-14B](docs/teacher_14b.md) · [Two-stage teacher](docs/teacher_staged.md) · [Draft review](docs/sft_recovery.md) · [Evidence-backed scenarios](docs/sft_scenarios.md) |
