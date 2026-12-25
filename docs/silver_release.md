# Silver research review and Gate C

**December 25, 2026.** The [v2.2 plan](ai_review_plan.md) authorizes AI review for research. Gate C remains **pilot only**. Day 34 QLoRA v1 is skipped. No training on these examples has taken place.

## What changed

The [review ledger](silver_review.json) accounts for all 144 queue entries. Eight entries repeat another item, leaving 136 distinct cases. The queues cover 14 teacher cases, 17 disagreements, 47 mixed examples, 40 validation questions and 26 web flags. The original 40 remain in the validation denominator.

Codex accepted 87, held 31, requested 17 revisions and rejected one. Of 136 decisions, 67 involved self-review, 130 have another model's comments and six have a separate Codex pass only. These counts overlap. [Revisions](silver_repairs.json) retain parent IDs. Gemini reviewed all 17 edits. [Rechecking](silver_recheck.json) accepted 11 and held six, including five semantic check failures and one clarification that still asked the user for a legal classification. The final backlog disposition is **98 Silver, 37 held and one rejected**. These are diagnostic labels. No teacher, prior validation or control example enters the new splits.

## Teacher confirmation

[The protocol](../configs/teacher_confirm.tsv) fixes 20 source groups and five tasks per group. The runner checks prior teacher articles, development and Day 33.5 groups before exporting a request. The [results](teacher_confirm.json) preserve first-pass and post-retry metrics. The initial 94/100 missed format and evidence coverage. The preset shortening and style rules changed 27 drafts. The revised answers scored 100/100 on this same confirmation set. Claude reviewed the first answers and 25 changes. Codex reviewed the last two changes after Claude quota ran out. Scoring both as failures for meaning and style still yields **98/100 and nine passing criteria**. This measures agreement with AI reviewers on a limited synthetic test.

Misaligned grading batches were discarded and replayed with the correct item order. A malformed score required a fresh response. The parser accepts a prose preface followed by exactly one valid result array. Original responses and checksums remain local. No thresholds were tuned on these results.

## New data

The [snapshot](silver_release.json) contains two tasks. The teacher generated 755 drafts on 151 clause pairs. The second task produced 792 nonempty questions from 794 requests. It asks for a verbatim point selected from a parent clause and competing points. The answer is extracted from the locked corpus. For training research, these are different skills.

| Stage | Guarded responses | Point selection | Total |
|---|---:|---:|---:|
| Nonempty drafts | 755 | 792 | 1,547 |
| Entered full checks | 706 | 792 | 1,498 |
| Passed checks | 179 | 356 | 535 |
| Held during AI review | 31 | 60 | 91 |
| Silver | 148 | 296 | 444 |

Across both tasks 754 drafts triggered duplicate checks and 276 failed semantic support. Failures overlap. The screen includes source and date checks, evidence graph review, ablation, numeric checks, semantic inference or exact transcription as applicable, tokenizer round trips and duplicate checks. A separate 866-item literal lookup control retained 33 diagnostic candidates. None counts toward SFT.

Codex read all 535 candidates. Gemini received the 356 selection questions with both passages and no target key. Two initially plausible answers were ambiguous on reinspection. The first combined two behaviors covered by different points. The second allowed more than one document. Both remain on hold. Codex also retained 58 holds despite matching Gemini choices. The generator and passage reviewer share a model family. The reviews are correlated and carry no expert certification.

The frozen 444 comprise **294 train and 150 validation**. There are 348 answers, 43 clarifications and 53 abstentions. Twelve answers need two provisions. No answer in this snapshot requires two documents. All examples use December 22, 2026 as their reference date. Selection accounts for two thirds of the set. Decree 283 appears in 129 contexts. There are no calculations. The nominal topic count mixes topic names with document identifiers. It cannot establish breadth. The Qwen mask check verified 444 examples and 18,369 supervised tokens including end tokens. The longest example had 880 tokens.

## Targeted comparison pilot and current totals

A [second pilot](silver_pairs.json) tests 20 author-selected questions that require two documents. Codex wrote the questions and Gemini generated the answers. The original split assignments constrain document pairing. Additional screening checked the 444 earlier examples and prior controls. Eleven failures involved semantic support, six involved source removal and two involved similarity, with overlap. Four passed. Codex and Gemini separately flagged two answers that referred to both sources as “đoạn này”. The other two identify distinct requirements. This is a small feasibility check, with all four decisions involving self-review and a second Gemini pass.

The merged snapshot contains **446 Silver examples from 1,567 drafts**, with 295 train and 151 validation. There are 350 answers including 296 point selections, 43 clarifications and 53 abstentions. Fourteen answers cite two provisions. Two of those cite two documents. Masks round-trip for all 446 examples with 18,492 supervised tokens. There are zero human approvals. Both snapshots remain research-only. The merged count includes the original 444.

**Gate C stays at pilot only.** The target is 1,500–3,500 distinct clean examples. The shortfall is 1,054. The [D30 measurements](generator_gate_d30.json) remain 51/120 with E6-best and 62/120 with oracle context. The evaluation manifest and holdout policy passed preflight. [D33](dry_run_d33.md) validated checkpoint recovery on synthetic inputs with a T4. The L4 and A100 requests again returned HTTP 503. Neither target throughput nor peak memory was measured. The 45 CU ceiling is unchanged. The Colab balance remained 199.29 CU and there were no active assignments at the check.

The [source inventory](silver_coverage.json) accounts for 2,810 eligible fragments. The three designs already used 1,408 as targets or context. Of the 1,402 others, 392 are articles or areas, 649 fall outside the short-text filter, 148 are points requiring context, and 80 fall outside the pair length or punctuation rules. Only 133 remaining clauses meet the pair text criteria, including 49 with possible explicit references. The inventory counts fragments, not distinct legal scenarios. It excludes the standalone lookup control from the definition of prior use.

The existing generators have exhausted their locked requests. The next data pass should resolve missing context and exceptions in related clauses, include event dates and add multi-document questions with independent evidence for each claim. The collection is dominated by quotations. More copies of the same rules would distort both the sample count and the task distribution. Any extension needs a fresh ledger, cross-split comparison and a new gate decision.

## Local replay

Run from the repository root with the original ignored artifacts, pinned tokenizer, model caches and corpus available. The commands below replay stored responses without sending requests. Network generation is separate and requires an explicit protocol digest. A fresh checkout contains the review notes, code and aggregate results only.

```powershell
$env:PYTHONPATH = "outputs/day10/vendor"
$env:OPENBLAS_NUM_THREADS = "1"
python -m src.utils.freeze_splits --before-training
python -m src.training.silver_review
python -m src.training.silver_repairs
python -m src.training.silver_critique
python -m src.training.teacher_confirm
python -m src.training.silver_screen 0 1 2 3 4 5 6 7 --cases
python -m src.training.silver_match
python -m src.training.silver_release
python -m src.training.silver_pairs
python -m src.training.silver_pairs --review
python -m src.training.silver_pairs --close
python -m src.training.silver_coverage
```

Use `src.training.silver_pairs.research("train")` or `research("val")` to verify and read the merged snapshot. The original snapshot is in `outputs/silver/v22` and the combined one is in `outputs/silver/pairs`. The reader checks content, ledger and split digests against the tracked reports. Digests bind JSON values including array order using the project's canonical serialization. They provide integrity checks. The training and human-approval flags stay false. Each new content revision needs a new snapshot directory, review and digest.
