# Pre-Day 34 backlog review

**December 25, 2026.** Gate C remains **pilot only**. Day 34 QLoRA v1 and the Day 35 E10 comparison are skipped. The base Qwen2.5-7B-Instruct model stays as the generator. No training on Silver examples has taken place.

## Results

| Item | Result |
|---|---|
| Constrained action codes | On the 120 locked development questions, E6-best rises from 51 to 54 successes and Oracle from 62 to 70. Clarify, out-of-scope, escalate and calculate score zero because this test runs the generator alone, without the query router. See [Router check](#router-check) |
| Draft reselection | 53 earlier drafts recovered with unchanged thresholds. 38 accepted, 15 held |
| New draft pilot | 84 drafts, limited by 46 clean unused clause pairs. 42 passed screening, 32 accepted, 10 held |
| A100 measurement | 50 synthetic steps at batch 8 without memory errors. Peak 20,279 MiB, 2,198 tokens per second. Resume at step 25 matched its checksum. 0.78 CU, including earlier pending charges |
| Trainer | [Configuration](../configs/qlora_v1.json) and runner are ready. The runner refuses to start without a Gate C file that binds the dataset and configuration checksums |

Codex made all 95 final label decisions after its own first pass, then read a separate Claude critique. Its credits ran out before the decisions were saved. Claude rebuilt the file from Codex's session log and recorded the session checksum. No decision was changed.

## Collection size

The [new research snapshot](silver_pre_d34.json) has **516 examples**, with 326 train and 190 validation. It extends the earlier [446-example snapshot](silver_pairs.json), which is unchanged. It passes the evaluation guard and the ledger, source, split overlap and mask checks. It is not a released or training-approved dataset.

Reused drafts get new IDs linked to their parents. Of the 516, 330 are point selections. The pilot adds 10 out-of-scope and 5 escalation examples, all worded from similar templates. The teacher was not certified for those two actions.

## Forecast

In the pilot, 17 of 69 drafts that need a statute source were accepted. The 95% interval is 16% to 36%. There are 1,310 unused clauses, and all of them failed the pilot's clean-pair filter.

| Scenario | Projected total |
|---|---:|
| Lower bound | 673 |
| Observed rate | 758 |
| Upper bound | 869 |
| Upper bound with the denser drafting of earlier rounds | 1,040 |

None reaches 1,500. Bulk generation stops under the rule set before the pilot. These projections cover one pass over the current corpus. New legal sources or a different task design would need a new estimate.

Compute is not the constraint. The upper-side estimate is 3.3 CU for the provisional set and 10.8 CU at 1,500 examples, against a 45 CU cap. These figures come from synthetic inputs.

## Router check

The Day 15 query router matches 116 of 120 development actions, but its rules were tuned on those questions. Two new question files were written and hash-locked to test it. The [second file](../configs/router_confirm.tsv) was locked before any errors were inspected and scored once, after the new router was frozen.

| Router | First file, used for development | Second file, scored once |
|---|---:|---:|
| Existing rules | 68/118 | 49/92 (53%, 95% interval 43% to 63%) |
| New router | 107/118 | 75/92 (82%, 95% interval 72% to 88%) |

The [new router](../src/training/router_llm.py) asks the local 7B model for five facts about the question, then fixed code picks the action. It keeps the existing rules only for complete calculator inputs and named missing facts.

**End to end on development questions: 70/120** (95% interval 49% to 67%). The run receives only the question and its date. The generator alone scored 54, using dates from the labels. The earlier full pipeline scored 72 with the rules tuned on these questions, so 70 is not an improvement on this set. The gain shows up on new questions.

- **Asking too much.** The new router declined or asked back on 15 of 91 answerable questions, often for a fact already stated. Fixed in the [next section](#asking-back-less).
- **Answer content.** Of 76 answerable questions that got an answer, 46 were correct. With complete evidence it was 37 of 56.
- **Retrieval.** Eight seed passages instead of five, in the same token budget, would complete the evidence for 72 of 93 questions instead of 69. Not adopted, because the gain is small and was measured on development data.
- **Semantic check.** Passage-level NLI barely separates correct from incorrect answers (AUC 0.57). It must not be used to approve or block answers.
- **Calculations.** Only 2 of 6 calculation requests in the second file were routed to the calculator.

Claude wrote and labelled both files and graded the outputs. No person or second model has checked them. [Aggregate results](router_pre_d34.json).

## Asking back less

The 7B model reads scope and time well but is poor at naming what is missing. It asked for a "type of marriage", or for a contract type the user had just stated. The [checklist router](../src/training/router_checklist.py) removes that job. A second short call picks what the user wants to know from a closed list. Code holds the facts each item depends on and checks whether the question states them.

A [third question file](../configs/router_confirm2.tsv) was locked before the fix was written. Over half of its answerable questions include the user's circumstances, the type that failed before. It was scored once, after the router was frozen.

| Router | Correct actions | Answerable questions answered | Real clarifications |
|---|---:|---:|---:|
| Existing rules | 42/98 (43%) | 30/44 | 2/24 |
| First new router | 71/98 (72%) | 37/44 | 11/24 |
| Checklist router | **91/98 (93%, 95% interval 86% to 97%)** | 41/44 | 22/24 |

On the development questions, 3 of 91 answerable questions are now declined or asked back, down from 15. The end-to-end score is **76/120** (95% interval 54% to 71%), up from 70. These questions were used to develop the router.

- **More answers also means more wrong ones.** Of the 12 extra answers, 7 are correct and 5 are not. Wrong answers rise from 30 to 35. Answer content is now the main weakness.
- **Calculations are recognised but not all computed.** The router finds 8 of 8, but the existing input parser accepts only 1 of 8. The rest would still be asked back in the application until the parser is improved.
- **Scope.** Two of eight out-of-scope questions, on theft and on rent, were treated as labour questions.

The router needs two model calls per question. It is not yet connected to `Baseline`. The same author wrote the questions, labels and code.

## Reading calculation inputs

The [new reader](../src/rag/calc_inputs.py) runs only after the router has identified a calculation. It accepts more phrasings, such as an hourly wage stated before the amount. Every number in the question must belong to exactly one input. A leftover, hedged or conflicting number makes it ask back, and the existing calculator still computes the amount.

[Fifty questions](../configs/calc_fresh.tsv) with expected amounts were locked before the reader was written. Nineteen of them lack an input or contain an unclear one. They were scored once, together with the checklist router.

| Pipeline | Correct outcome | Right amount when complete | Asked back when unclear | Wrong amounts |
|---|---:|---:|---:|---:|
| Existing router and parser | 7/50 | 2/31 | 5/19 | 0 |
| Checklist router and new reader | **46/50 (92%, 95% interval 81% to 97%)** | 27/31 | 19/19 | 0 |

The four misses were unneeded questions, because the router did not recognise phrases such as "hai tiếng" (two hours). The reader now has the last word on missing inputs, which gives 50/50 on the same file. That figure was measured after the errors were seen. [Aggregate results](calculation_pre_d34.json).

## Answer content

**The new answer step is not adopted. It showed no gain on new questions.**

The step shows whole clauses in legal order instead of loose points, leaves out penalty decrees unless a fine is asked about, and uses a stricter prompt that asks for the legal basis first. On development questions, complete evidence rises from 69 to 77 of 93 within a budget of 1,800 tokens.

| Answer step | Development pipeline | 42 locked questions |
|---|---:|---:|
| Before | 76/120, or 86/120 under the later grading standard | 27/42 (64%) |
| Whole clauses, basis first | 94/120 | 27/42 (64%, 95% interval 49% to 77%) |

- **The development gain is about 8 questions, not 18.** The new answers were graded in a later session with a looser standard. Ten earlier answers would pass under that standard. This recheck was not blind.
- **The locked result is a tie.** Each step was correct on five questions that the other missed. The [locked questions](../configs/answer_fresh.tsv) skip routing and use articles that the development set does not cover. Both answers were graded without showing which step wrote them.
- **The model misreads evidence it was given.** Of the nine new failures inspected, eight had the governing clause in the context. It allowed an annex to extend a contract, although the clause forbids it.
- **It often names the article instead of copying the sentence.** The intended check against the quoted text therefore did not happen.

These results point to the generator as the next limit. A larger model on the same locked files would be a cheap test, but those files are now used, so a claim would need new ones. [Aggregate results](answers_pre_d34.json).

**Colab.** Generation can now run on a Colab T4 with the same model file and llama.cpp build through [`colab_run`](../src/training/colab_run.py). The 84 locked answers took 8.3 minutes and 0.15 CU, about five of them spent compiling GPU code at startup. A further 0.20 CU went to finding that startup problem. Development answers were generated locally.

## Not done

- Semantic threshold recalibration. The owner has not approved its risk standard. It was deferred because the estimated gain of 90 to 150 examples would not close the gap.
- Private Hugging Face export, which depends on a training-ready dataset.
- Codex review of the merge code, forecast and Gate C entries. The owner assigned these decisions to Claude after Codex ran out of credits.
