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

**End to end on development questions: 70/120** (95% interval 49% to 67%). The run receives only the question and its date. The generator alone scored 54, using dates from the labels. The earlier full pipeline scored 72 with the rules tuned on these questions, so 70 is not an improvement on this set. On new questions only the choice of action was measured, and it improved. No full answer has been scored on new questions with this router.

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

The router needs two model calls per question. It was [connected to `Baseline`](#connected-to-baseline) later. The same author wrote the questions, labels and code.

## Reading calculation inputs

The [new reader](../src/rag/calc_inputs.py) runs only after the router has identified a calculation. It accepts more phrasings, such as an hourly wage stated before the amount. Before an amount is computed, every number it recognises must belong to one input. A leftover, hedged or conflicting number makes it ask back, and the existing calculator still computes the amount.

[Fifty questions](../configs/calc_fresh.tsv) with expected amounts were locked before the reader was written. Nineteen of them lack an input or contain an unclear one. They were scored once, together with the checklist router.

| Pipeline | Correct outcome | Right amount when complete | Asked back when unclear | Wrong amounts |
|---|---:|---:|---:|---:|
| Existing router and parser | 7/50 | 2/31 | 5/19 | 0 |
| Checklist router and new reader | **46/50 (92%, 95% interval 81% to 97%)** | 27/31 | 19/19 | 0 |

The four misses were unneeded questions, because the router did not recognise phrases such as "hai tiếng" (two hours). The reader now has the last word on missing inputs, which gives 50/50 on the same file. That figure was measured after the errors were seen. [Aggregate results](calculation_pre_d34.json).

### Second check

**The first test missed confident wrong amounts.** Codex tried 104 phrasings before its credits ran out. Several gave an amount although the formula did not fit: severance that had already been paid, leave after six months of maternity leave, overtime for two people, or "hai mươi bốn năm" read as four years. In the tried cases these now give the right value or a question back. The reader also accepts text without accents, "9 củ", "10tr5", "2 giờ 30 phút" and total service minus insured service.

[Fifty more questions](../configs/calc_confirm.tsv) were locked before these fixes and scored once.

| Pipeline | Correct outcome | Right amount when complete | Asked back when unclear | Wrong amounts |
|---|---:|---:|---:|---:|
| Existing router and parser | 7/50 | 1/28 | 6/22 | 0 |
| Checklist router and corrected reader | **40/50 (80%, 95% interval 67% to 89%)** | 20/28 | 20/22 | 0 |

Nine of the ten misses were calculations that the router sent to a plain answer. That is now corrected, which gives 49/50 on the same file. The later figure was measured after the errors were seen. Claude wrote these questions, because Codex stopped before finishing its own set.

## Connected to `Baseline`

`Baseline(store, expander, generate, read=...)` now routes with the [model router](../src/rag/model_router.py). `read` is a constrained call to the local model. Without it, the rule router is used as before. It also takes over when the call raises an error or a reply contains a value outside the allowed lists. A valid but wrong reply is not detected.

- **Same decisions.** Replaying the stored model replies through `Baseline` gives 117/118, 115/120, 91/92 and 91/98 on the four router files. The router alone had 90/92 on the third. The calculation step added later changes one of its actions. The replay gives 50/50 and 49/50 on the two calculation files. All of these files were already used, so this checks the connection and is not new evidence.
- **Follow-up turns.** A missing input can be given in the next message. A short reply such as "Tôi đóng được 40 tháng" now joins the earlier question. A doubtful number is dropped, so a later turn cannot use it.
- **Review by Codex.** It reproduced seven faults in this connection, all now corrected with tests. A written date outside coverage was answered as of today. Two kinds of message could give a wrong overtime amount: pay already received, and an extra sum or another person's shift stated across two turns. A late reply could attach to a newer question, a new topic could join a waiting calculation, and some model errors were not caught.
- **Live check.** With the local 7B model, one calculation, one question back, one out-of-scope question and two retrieval questions ended as expected.
- **Limits.** Each new question costs two more short model calls. Without a rented GPU, `Baseline` still answers by quoting one passage. [Written answers](#larger-model) need the 14B model.

## Answer content

**With the 7B model, the new answer step showed no gain on new questions. With a 14B model it did, and that version is now connected.**

The step shows whole clauses in legal order instead of loose points, leaves out penalty decrees unless a fine is asked about, and uses a stricter prompt that asks for the legal basis first. On development questions, complete evidence rises from 69 to 77 of 93 within a budget of 1,800 tokens.

| Answer step | Development pipeline | 42 locked questions |
|---|---:|---:|
| Before | 76/120, or 86/120 under the later grading standard | 27/42 (64%) |
| Whole clauses, basis first | 94/120 | 27/42 (64%, 95% interval 49% to 77%) |

- **The development gain is about 8 questions, not 18.** The new answers were graded in a later session with a looser standard. Ten earlier answers would pass under that standard. This recheck was not blind.
- **The locked result is a tie.** Each step was correct on five questions that the other missed. The [locked questions](../configs/answer_fresh.tsv) skip routing and use articles that the development set does not cover. Both answers were graded without showing which step wrote them.
- **The model misreads evidence it was given.** Of the nine new failures inspected, eight had the governing clause in the context. It allowed an annex to extend a contract, although the clause forbids it.
- **Codex saw a small gain.** Grading the same answers without arm names, it accepted 22 of 42 for the old step and 26 for the new one. On the 89 development questions sent to the generator it accepted 50, and 71 for the new step.
- **It often names the article instead of copying the sentence.** The intended check against the quoted text therefore did not happen.

These results pointed to the generator as the next limit. [Aggregate results](answers_pre_d34.json).

### Larger model

Four 14B variants were tried on questions that were already used. On the 42 used locked questions, Qwen3-14B with thinking gave 36 complete answers. The other three gave 33 or 34, and the 7B step gave 28 in the same grading. That variant and the adoption rule were fixed before the last [58 locked questions](../configs/answer_confirm.tsv) were scored once.

| 58 new questions | Complete | Wrong | Other faults |
|---|---:|---:|---:|
| Qwen2.5-7B, step before this work | 35 (60%, 95% interval 47% to 72%) | 18 | 5 |
| Qwen3-14B, whole clauses, thinking | **48 (83%, 71% to 90%)** | 4 | 6 |
| 14B behind the model router in `Baseline` | 43 (74%, 62% to 84%) | 4 | 11, of which 7 were not answered |

- **The adoption rule is met.** The 14B step alone was correct on 16 questions and the 7B step alone on 3 (exact paired p = 0.0044). It also gave fewer wrong answers.
- **The gain has two causes.** The comparison changes the model and the way evidence is shown. It does not measure model size alone.
- **A second grader does not confirm the size of the gain.** The table uses Claude's marks. Claude also wrote the questions and the code. Codex later graded the same answers without arm names and accepted 30 for the 14B step and 33 for the 7B step. It saw one article per question and rejected 18 answers of the 14B step for added claims. After reading every passage the model was shown, it found 11 of those claims supported. That gives 41 for the 14B step. The 7B step has five such answers that were not read again, so its count is between 33 and 38.
- **Both graders see fewer wrong answers with 14B.** Claude counts 18 and 4, Codex 18 and 8. No person has checked the marks.
- **The third row is a replay.** The router read these questions after they had been used. It stopped five that the 14B step answers completely.

The prompt and evidence length of this step were later changed, see [Fewer added exceptions](#fewer-added-exceptions).

**In `Baseline`.** `Baseline(..., write=HttpWriter(url, key))` uses the [answer writer](../src/rag/answer_writer.py) for ordinary questions. Exact lookups, calculations and transition rules are unchanged. For all 51 questions that the router let through, the request was identical to the one that was graded.

- **Fallback.** One passage is quoted, as before, when the GPU is unreachable, a shown source is stale, or the reply is empty, cut off, partly in Chinese or names an article that was not shown.
- **What the user sees.** The answer, up to three related articles and a note that AI wrote it and nobody checked it. The governing article is among the three for 42 of the 43 complete answers. This ordering was chosen on the same questions.
- **No correctness check.** A wrong reading of the right clause passes. Checking the numbers in the answer was tried and dropped, because eight of its nine alarms on the 58 questions were on complete answers.
- **Not run live.** The HTTP client is tested against a local test server only. A Qwen3-14B server on a rented GPU still has to be started and tried with `python -m src.utils.check_baseline --writer-url`.
- **Privacy.** With this option the question and the passages leave the computer. The client requires HTTPS and a key.

**Colab.** Generation can now run on a Colab T4 with the same model file and llama.cpp build through [`colab_run`](../src/training/colab_run.py). The 84 locked answers took 8.3 minutes and 0.15 CU, about five of them spent compiling GPU code at startup. A further 0.20 CU went to finding that startup problem. Development answers were generated locally. The 14B trials, the final comparison and the router replay ran on a T4 and used 2.85 CU. A100, L4 and G4 had no free capacity. The 45 CU reserved for QLoRA are untouched.

### Fewer added exceptions

**The 14B step now adds far fewer unsupported exceptions. The number of plainly wrong answers did not clearly change.**

About half of its faulty answers added an exception that did not apply, because the prompt asked for one. Two replacement prompts were tried on 48 used questions, which include every question the first prompt had failed. The chosen prompt allows an exception only when it belongs to the clause being applied and could change the result for this user, and asks the model to locate each statement in the text first. The evidence budget was then raised from 1,800 to 3,600 tokens. On development questions with labelled dates, complete evidence rises from 77 to 84 of 93.

| 48 used questions | Complete | Wrong or unsupported claim |
|---|---:|---:|
| First prompt | 29 | 13 |
| New prompt | 38 | 5 |
| New prompt, 3,600 tokens | 39 | 4 |

The prompt, budget, router and adoption rules were fixed before [83 new questions](../configs/refine_fresh.tsv) were scored once. Sixty need an answer, 14 an expert and 9 the user's own document.

| 60 new questions | First prompt | New step |
|---|---:|---:|
| Complete, Claude | 47 (78%, 95% interval 66% to 87%) | 50 (83%, 72% to 91%) |
| Wrong or unsupported claim, Claude | 13 | **5** |
| Complete, Codex | 38, or 43 after a second reading | 50 |
| Wrong or unsupported claim, Codex | 21 | **6** |
| Complete behind the router, Claude | 38 | 41 |

- **The adoption rule is met.** It asked for no fewer complete answers and fewer that are wrong or add an unsupported claim. In Claude's marks neither difference is significant (exact paired p = 0.61 and 0.057). In Codex's first marks both are (p = 0.012 and 0.0007). Five of the ten added claims that Codex first rejected in the old answers are supported by other passages.
- **Shorter answers lose some conditions.** Claude marked five new answers as incomplete and none of the old ones.
- **Remaining errors.** Four of the ten faulty new answers lacked the governing clause. The others had it. One denies that a worker aged 65 can sign a third fixed-term contract, although the clause allows it.
- **The old style is recognisable.** Its answers often contain the word for "exception", so hiding the arm names does not fully blind the grader.

**Fewer wrong escalations.** The router now escalates only when both model readings point to a dispute or the wording is contested, and answers general questions about documents. On the 83 questions, correct actions rise from 69 to 71. It misses one of 14 escalations and answers or misreads two of nine private-document questions, the same as before. The difference is too small to be conclusive. Nine of the 60 answerable questions are still asked back, declined or escalated, and the 14B step answers all nine completely. This is now the largest single loss.

[Aggregate results](refine_pre_d34.json). The four Colab T4 sessions used 2.06 CU.

## Not done

- A person who knows labour law to review answers, and a live run of the 14B server. The owner decided to publish a research version without legal review.
- Semantic threshold recalibration. The owner has not approved its risk standard. It was deferred because the estimated gain of 90 to 150 examples would not close the gap.
- Private Hugging Face export, which depends on a training-ready dataset.
- Codex review of the merge code, forecast and Gate C entries. The owner assigned these decisions to Claude after Codex ran out of credits.
