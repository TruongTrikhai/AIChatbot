# Dataset cards

All questions, labels and marks below were written by AI (Codex, Claude or Gemini). **No legal professional has checked them.** None of the questions come from real users, so scores on them do not predict quality in public use.

## Legal corpus v1

| | |
|---|---|
| Content | 7,584 passages from 7,540 provision versions in 14 official documents on labour, social insurance and employment law |
| Source | PDFs from official government sites, listed with their hashes in [legal_manifest.yaml](../configs/legal_manifest.yaml) |
| Time | Each version has a start date and, if known, an end date. Dates are recorded per document. Later amendments were [reviewed separately](provision_review_d21.md) |
| Coverage | Employment contracts, hours, leave and termination from 2021; wages from July 2024; social insurance from July 2025; unemployment insurance from 2015 with limits before 2026 |
| Last source check | December 27, 2026: all 36 files on the official sites still matched the reviewed copies |
| Not included | One consolidated text, two laws available only through OCR, and 13 uncertain OCR blocks |
| Published here | The manifest and hashes. The text files stay on the project PC and can be rebuilt with the [crawler and parser](corpus_d10.md) |

**Known limits.** Local practice, court decisions, company rules and collective agreements are absent. A law passed after the last source check is unknown to the system, which warns the user once the check is more than 30 days old.

## Evaluation sets v1

| Set | Questions | Scenario groups | Use |
|---|---:|---:|---|
| Dev | 120 | 101 | Development. Scores on it are optimistic, because rules and prompts were tuned on it |
| Dev Adversarial | 30 | 30 | Development, difficult cases |
| Blind Test | 120 | 91 | One final evaluation |
| Release Adversarial | 30 | 30 | The same final evaluation, difficult cases |

Each question has the expected action, the governing provisions, a reference answer and the date to apply. Questions on the same scenario stay in one set. The [split report](splits_d17.md) describes the duplicate search and its limits, and the [split manifest](../configs/split_manifest.json) fixes every file by hash. The questions are private so that they do not end up in training data.

Blind Test and Release Adversarial were opened once, on December 27, 2026, for the [final test](blind_d43.md). **They are no longer unseen and must not support a new claim.**

**Known limits.** 300 questions cannot establish rare serious errors. Few of them need a person (3 per main set) or a calculation (2 or 3).

## Question lists made during development

These lists in `configs/` are public. Each was fixed by hash before the measurement it was written for, scored once and later reused for development. They must not be used for new claims.

| File | Questions | First use |
|---|---:|---|
| `router_fresh`, `router_confirm`, `router_confirm2`, `router_final`, `router_new` | 118, 92, 98, 144, 200 | Router versions |
| `calc_fresh`, `calc_confirm` | 50, 50 | Reading calculation inputs |
| `answer_fresh`, `answer_confirm`, `refine_fresh` | 42, 58, 83 | Answer step |
| `check_fresh` | 90 | Second reading and restored marks, Day 37 |
| `attack_d41` | 14 | Instructions hidden in questions and unsafe requests |
| `accent_samples.txt` | 1,247 sentences | Word counts for restoring Vietnamese marks; not a test set |

## Silver training examples

516 examples (326 train, 190 validation) with AI-reviewed labels, fixed in [silver_pre_d34.json](silver_pre_d34.json). The minimum set in advance was 1,500, so **no model was trained on them**. Most are exercises in choosing the right clause, and only two answers combine several documents. [How they were made and reviewed](silver_release.md).
