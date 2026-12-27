# Research report

**Question.** How well can a small system answer Vietnamese labour-law questions with the law that applies on the right date, on one laptop and at most 200 Colab compute units?

**Answer.** On 120 unseen questions, the final system replied fully and correctly to 93 by Claude's marks and 86 by Codex's. The Day 30 system reached 57 and 52. It used 21.6 compute units and no training.

**It is not good enough for a demo.** The limits set before the test had to be met by both graders, and Codex's marks miss three of them. By the stricter count, one answer in four is incomplete or wrong. Only this report and the code are released.

> Every question, label and mark in this project was written by AI. No legal professional has checked them. The scores compare versions of the system. They do not show that it is safe for real cases.

## What was built

A question goes through these steps:

1. Vietnamese marks are restored if they are missing.
2. Qwen2.5-7B reads the question. It decides whether the law can answer it, a fact is missing, a calculation is wanted, or the topic is outside the system.
3. A search over 7,584 passages keeps only law in force on the date in question. It combines word search and BGE-M3, then a reranker orders the results.
4. Overtime pay, annual leave and severance pay are calculated by code when the question is recognised as a calculation. If it is not, the writer may do the sum itself.
5. Qwen3-14B writes an answer from the clauses found. If it cannot, the governing passage is quoted.
6. The law is shown beside every answer.

## Final test

| Questions never used before | Day 30 system | Final system |
|---|---:|---:|
| Blind Test, full success of 120, Claude / Codex | 57 / 52 | **93 / 86** |
| Release Adversarial, full success of 30, Claude / Codex | 5 / 5 | **19 / 19** |
| Wrong or unsupported replies, both sets, Claude / Codex | 17 / 24 | **10 / 18** |

The gain on the Blind Test is 30.0 points by Claude's marks (95% interval 20.7 to 40.0) and 28.3 by Codex's (18.5 to 38.4). Everything was fixed by hash before the questions were opened, and each system answered once.

- **Strong:** finding law of the right date (89 of 92 answers), exact quotes (1,040 of 1,040), and recognising questions outside the topic (6 of 6).
- **Weak:** questions that lack a deciding fact, calculations, and questions about changes of law.
- **Lower than on Dev,** where the same system reached 107 and 100 of 120. That gap is what repeated tuning on Dev was worth.

A review of the 21 replies that either grader suspected found 12 real errors, 11 of which could cost the user money, a right or a deadline. In half of the 12, the law shown was not the clause the question needed.

[Full results and limits](blind_d43.md) · [Review of serious errors](evaluation_report.md#final-review)

## RQ1. Does filtering by date help to find the right version of the law?

**Yes for the passages, little for the answers so far.** On 93 Dev questions, passages valid on the right date rose from 815 to 930 of 930 (+12.4 points, 95% interval +7.9 to +17.6). For 46 questions the filter removed every result with a wrong date. The number of questions with all required provisions rose only from 55 to 56 of 93.

Most Dev questions concern current law, where the filter has little to remove. For the four historical questions, valid passages rose from 17 to 40 of 40. Four questions are too few for a general claim. [Details](ablation_d23.md)

## RQ2. Do legal boundaries and linked provisions help to find all the evidence?

**Yes, both.** All rows use the same 2,400-token limit.

| Change on Dev | Questions with all required provisions | Those needing several provisions |
|---|---:|---:|
| Fixed pieces of 400 characters → pieces that follow articles and clauses | 45 → 56 of 93 | 11 → 15 of 47 |
| Reranked passages only → with parent clauses and one step of references | 51 → 69 of 93 | 9 → 24 of 47 |
| Same tokens spent on more search results → on linked provisions | 60 → 69 of 93 | 18 → 24 of 47 |

The first row uses word search alone, so it cannot be compared with the others. Almost half of the questions that need several provisions still miss at least one. [Details](ablation_d23.md)

## RQ3. Does fine-tuning help within 200 compute units?

**Not answered. No model was trained.** Both conditions set in advance failed:

- **Search models.** Training needs passages confirmed as wrong. None were confirmed by a person, and the data did not show that the models were the weak point. [Decision](dense_gate_d28.md)
- **Answer model.** The plan required 1,500 reviewed examples. The sources gave 516, mostly exercises in choosing a clause, while the model was weak at asking back and declining. [Decision](gate_decisions.md)

The training code was tested once for 50 steps with made-up data, so the pipeline works. The 45 units set aside for training were not spent. What helped instead was replacing the model that writes the answer:

| New questions, first use | Smaller or older step | Qwen3-14B step |
|---|---:|---:|
| Wrong answers of 58, Claude's marks | 18 | 4 |
| Wrong answers of 58, Codex's marks | 18 | 8 |

This comparison changed both the model and the amount of law it sees. The graders did not agree on how many more answers were complete. [Details](pre_d34.md#larger-model)

## RQ4. Does checking the answer reduce serious errors, and what does it cost?

**A second reading by the same model reduces them a little. Asking back and calculating by code matter more.**

| Part switched on | Effect | Cost |
|---|---|---|
| Second reading, 90 new questions | Wrong or unsupported replies 3 → 2 (Claude) and 10 → 9 (Codex); no correct answer lost | One more request to the 14B model for each answer |
| Second reading, first version, 141 other new questions | 14 → 9 and 11 → 7, but 7 correct answers lost, partly through a code rule that was then removed | same |
| Calculator, 28 questions | Wrong or missing results 5 → 1 | None |
| Router, 27 Dev questions that must not be answered | Handled fully: 1 → 24 (Claude) or 22 (Codex) | About one request to the local 7B model |

The check finds plain contradictions with the law. It misses statements that go beyond it, which are most of what Codex objected to. The system still contains wrong answers that look sure. [Details](answer_check_d36.md)

## All experiments

"Full success" means the right action and a complete, correct reply. The E-numbers come from the plan. **Rows from different days were graded separately and must not be subtracted from each other.** Unless noted, rows use Dev.

| ID | Configuration | Result on Dev | Source |
|---|---|---|---|
| E0 | Qwen2.5-7B without any law | 13/120 full success | [Day 19](evaluation_report.md) |
| Oracle | Qwen2.5-7B with the correct law given | 60/120 on Day 19; 62/120 on Day 30 | [Day 19](evaluation_report.md), [Day 30](generator_gate_d30.md) |
| E1 | Word search (BM25) | 49/93 questions with all provisions in the top 10 | [Day 23](ablation_d23.md) |
| E2 | Meaning search (BGE-M3) | 52/93 | same |
| E3 | Both combined | 56/93 | same |
| E4 | Both, reranked | 56/93; recall in the top 5 rises from 66.9% to 71.3% | same |
| E5a | Fixed pieces of 400 characters → legal boundaries | 45 → 56/93 within 2,400 tokens | same |
| E5b | Parent clauses off → on | 51 → 62/93 | same |
| E5c | References off → on, with parents | 62 → 69/93 | same |
| E6a | Date filter off → on | 815 → 930 of 930 passages valid on the date | same |
| E6-best | Best search with Qwen2.5-7B | 51/120 full success; Oracle 62/120 in the same run | [Day 30](generator_gate_d30.md) |
| E7, E8, E9 | Fine-tuned search, reranker, both | **Not run.** No confirmed negative examples | [Gate B](gate_decisions.md) |
| E10 | Fine-tuned answer model | **Not run.** 516 of 1,500 required examples | [Gate C](gate_decisions.md) |
| E11a | Final pipeline, second reading off | 107/120 full success by Claude's marks, 100 by Codex's | [Day 39](ablation_d39.md) |
| E11b | Second reading on | 107 and 100; wrong or unsupported replies fall from 5 to 3 and from 9 to 7 | same |
| E11c | Calculator off → on | 23 → 27 of 28 calculations right (not Dev questions) | same |
| E11d | Router off → on | 1 → 24 (Claude) or 22 (Codex) of 27 questions that must not be answered | same |

## Cost

**21.6 of the 200 compute units were used**, all on rented Colab GPUs.

| Work | Compute units | Limit |
|---|---:|---:|
| Tests of the training code and of rented GPUs | 1.14 | 10 |
| Training of search models | 0 | 40 |
| Training of the answer model | 0 | 70 |
| Running Qwen3-14B for measurements, final test included | 19.93 | 20 |
| Reserve, used to finish the final test | 0.52 | 60 |

About 16 hours of this were on a T4 and one hour on an L4. The router, the search and the older tests ran on the project PC, where about 5 hours of graphics card time were recorded. The account balance fell by 0.33 units more than the sum of the sessions, because idle time between them is also charged. [Ledger](../logs/compute_budget.csv)

## Limits

- **AI wrote and graded the questions.** Codex and Claude may share the same misreadings of the law. Where both graded, both results are reported.
- **The Dev set was used many times.** Its scores are optimistic. Claims about single steps rest on new questions that were fixed before the run and scored once.
- **Few rare cases.** Each main set has three questions that need a person and two or three calculations.
- **The answer model is not deterministic across machines.** Running several requests at once can change a wording.
- **Scope.** Local practice, court decisions, company rules and collective agreements are absent. Law passed after December 27, 2026 is unknown.

## Next steps

The final test was used once and cannot serve again. Any repair below needs new questions.

1. **Have a labour-law professional review a sample.** This matters most: all scores rest on AI labels.
2. **Repair how calculations are recognised.** The system asked for facts that the question already gave, and it has no rule for piece rates. A later repair [raised right sums from 6 to 36 of 45 new questions](calculation_d45.md).
3. **Stop declining questions about rules for disputes or changes of law.** The router confuses a question about the rule with a personal dispute, and any change of law with a case that needs review.
4. **Ask back when a deciding fact is missing.** The released system usually answers with an assumption instead. A later step [raised this from 5 to 13 of 32 new questions](ask_back_d45.md).
5. **Train only if these need it.** The missing examples are of asking back and declining, not of choosing a clause.
