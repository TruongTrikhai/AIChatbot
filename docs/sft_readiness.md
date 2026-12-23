# Day 33.5 · SFT data quality and review

December 23, 2026. **Gate C remains at pilot only.** No example has human sign-off. No training data were published and QLoRA v1 has not started. The 1,500–3,500 clean-example target remains outstanding.

## Teacher check

We froze [100 new questions](../configs/teacher_transfer.tsv) across 20 articles and 40 provisions before inference. Each group contains an incomplete and a complete situation, a second single-source question, a two-source question, and a missing-evidence question. Four questions predate both passages. Groups exclude the previous teacher exercises and the original Day 31 source pairs. Ten questions in each category use first-person wording. The model receives synthetic questions and public passages. The expected actions and source keys remain local.

| Experiment | Overall | Natural | Complete evidence | Interpretation |
|---|---:|---:|---:|---|
| [First pass](teacher_transfer.json) | 84/100 | 86/100 | 57/60 | Three failures of format or length |
| Same protocol with the pre-existing length retry | 87/100 | 89/100 | 60/60 | Missed the 90% naturalness threshold. Holding all disagreements reduces overall success to 86/100. |
| [Numbered passages and shorter answers](teacher_revision.json) | 89/100 | 90/100 | 55/60 | Changed 21 responses. Five triggered the number check. |
| [Keep the previous text if verification fails](teacher_guarded.json) | 94/100 | 95/100 | 60/60 | Accepted 16 revisions before reading the grades. Seven more cases passed, with zero regressions on this set. |

The first two rows measure transfer. The last two are development results on the same 100 questions. The revised writer receives the original clause numbers, which the previous input formatter removed. It avoids boilerplate qualifications. Claude graded replacements without access to reference labels. One original grading batch contained incompatible arrays. Both were discarded and the batch was repeated with a stricter JSON instruction. Retain all 14 original disputes and failures for human review. Test the revised policy on unseen groups before claiming generalization.

The historical [two-stage report](teacher_staged.json) was replayed with the new evaluator. Every field except the code fingerprint matched the original. Its 97/100 result still includes a label correction.

## Gemini Web review

The [returned review](sft_web_review.json) covered five prior disputes, 39 scenario drafts and 150 stratified lookup drafts. The import checked the packet token, 194 unique aliases and full coverage. All five disputes and all 39 scenarios received an AI “OK”. Of the lookup examples, 124 received “OK”, 24 were uncertain and two needed a fix. The bridge cannot authenticate the reviewer. These opinions are stored separately from human receipts.

The first export omitted the hierarchy field. A check against the frozen corpus confirmed all 668 location and text pairs in the 334 clarification candidates, including the 26 flagged examples. The new export includes the hierarchy and document reference. Two issues were independently confirmed.

- L039 presents identical text under two different locations. Asking the reader to choose one adds no information for this verbatim request.
- L041 incorrectly matched the amount 7.500.000 within 37.500.000. The matcher now checks word and numeric boundaries, including grouped digits and dates.

Across 3,063 lookup candidates the updated audit found five boundary errors and two identical-text pairs. Four were in the old training preview and three had already been excluded. The original files remain frozen for replay. Use the exclusion ledger in `outputs/d335/web/local_holds.json`. None of the seven was in the strict 475. Of that subset, 25 shared a Dev article, 14 a version and one a cited version. No exact normalized question or answer matched the corresponding Dev references. We set the 25 aside along with 12 sharing a new teacher article. Capping abstentions left a separate 73-item lookup control. Holding unresolved Web flags leaves 68. The lookup control is excluded from the scenario mix.

## New data and validation

The [195-example pilot](sft_readiness.json) contains 160 Gemini drafts from 40 article groups, 20 missing-source or time contrasts, 10 out-of-scope questions and five calculator cases. The 40 validation questions from ten groups were frozen before generating training-side drafts and retained irrespective of scores. They cover 30 answers and ten clarifications. They do not measure abstention, calculation or cross-document reasoning. Ten answer cases require both passages from the same article. There are 17 within-validation similarity links. Treat the ten groups as the sampling units.

| Check | Passed / applicable |
|---|---:|
| ChatML and token budget, each | 195/195 |
| Date validity or intentional invalidity | 185/185 |
| Citation binding | 125/125 |
| NLI support | 56/120 |
| Other passage alone insufficient | 116/120 |
| Reference graph | 122/125 |
| Calculator agreement | 5/5 |
| Duplicate and protected-group screen | 60/195 |
| All applicable local checks | 39/195 |

All five calculations came from the Day 24 tool. Their overlap flags keep them out of the review mix. Screening used frozen Day 17 embeddings, previous exercises and Dev. The frozen evaluation manifest passed verification. No blind or release labels were used to generate examples.

[Claude review](sft_judge.json) covered all 40 validation examples and all 28 unflagged training-side drafts. It gave full scores to 36/40 and 27/28 respectively. Requiring the proposed source or action to agree reduces these to 32/40 and 19/28. Seven of 40 validation examples passed both automated screening and this stricter assessment. The discrepancy warrants manual inspection. The original denominator stays at 40.

The [mixed review queue](sft_balance.json) starts from 55 drafts across three pilots. After excluding three candidates associated with similarity alerts and limiting out-of-scope examples, 47 remain. They comprise 33 answers including eight requiring two sources, four clarifications, seven abstentions and three out-of-scope examples. No surviving pair triggered a cross-split alert in 1,880 comparisons. This is a review sample, with too few clarification cases and no retained calculation. The 47 overlap previous collections.

## Execution and remaining work

The local Qwen tokenizer verified the assistant completion and end-token boundary on all 195 drafts. It identified 8,512 supervised tokens and 96,127 masked tokens. The longest sequence had 766 tokens. The check measures token spans only. The previous 50-step T4 trial remains the only successful QLoRA run. Colab returned HTTP 503 for L4, A100 and an L4 retry through the public API. No runtime was assigned. Three local GPU runs cost zero CU.

The next human review should prioritize the 14 teacher cases, 17 new judge disagreements, and the 47 mixed drafts. Reconcile flags before expanding the sample, especially fact-specific follow-ups, numerical thresholds, exceptions and rules requiring multiple documents. Obtain fresh validation evidence for the revised teacher. Recheck the final source and scenario groups, measurement on the target GPU, and dataset hashes before recording a new Gate C decision. The private Hugging Face training release remains pending.

## Local replay

Use the original private input files and caches described in [the earlier scenario report](sft_scenarios.md). The writer and reviewer commands replay locally without `--send`. A missing GPU cache can trigger local inference. The Web response is local to the machine that received it. The standalone Colab probe builder only writes a script.

```powershell
$py = ".\.venv\Scripts\python.exe"
$env:PYTHONPATH = "outputs/day10/vendor"
$env:OPENBLAS_NUM_THREADS = "1"
& $py -X utf8 -m src.utils.freeze_splits --before-training
if ($LASTEXITCODE) { throw "Snapshot mismatch" }
& $py -X utf8 -m src.training.teacher_staged transfer score
if ($LASTEXITCODE) { throw "Transfer replay failed" }
foreach ($name in "teacher_revision","sft_readiness","sft_judge","sft_balance","sft_web_review") {
    & $py -X utf8 -m "src.training.$name"
    if ($LASTEXITCODE) { throw "Replay failed for $name" }
}
```

The offline HTML packets and model responses remain under `outputs/`. The public repository includes aggregate reports and replay code. Human submissions are handled by [the receipt validator](../src/training/sft_receipts.py). Neither a model response nor a receipt can authorize training.
