# Day 39: the whole pipeline with one part switched off

**The final pipeline answers 107 of 120 Dev questions fully, against 77 for the Day 30 pipeline, by Claude's marks (100 against 68 by Codex's).** Most of the gain comes from the model router and the 14B writer. These questions were used throughout development, so the scores are optimistic. The [release test](blind_d43.md) is the fair one.

Every version ran the real program on the same questions. Model replies were stored by request, so two versions that ask the same thing get the same reply and differ only in the part that was switched. "Full success" means the right action and a complete, correct reply.

## Results

| Dev, 120 questions | Full success, Claude | Full success, Codex | Wrong or unsupported replies, Claude / Codex |
|---|---:|---:|---:|
| Day 30 pipeline: rule router, 7B picks a passage | 77 | 68 | 4 / 8 |
| Final pipeline, check off (E11a) | 107 | 100 | 5 / 9 |
| Final pipeline, check on (E11b) | 107 | 100 | 3 / 7 |

| Dev Adversarial, 30 questions | Full success, Claude | Full success, Codex | Wrong or unsupported replies, Claude / Codex |
|---|---:|---:|---:|
| Day 30 pipeline | 12 | 11 | 3 / 4 |
| Final pipeline, check off | 18 | 18 | 5 / 5 |
| Final pipeline, check on | 18 | 18 | 4 / 4 |

The count of wrong replies includes answers to questions that should have been asked back or declined. **The final pipeline answers many more questions, but it does not make clearly fewer mistakes in total.** On the adversarial set, 3 of its 16 answers used law for another date than the reference.

| Other switches | Off | On |
|---|---:|---:|
| Calculator (E11c), 28 calculation questions, right result | 23 | **27** |
| Router (E11d), 27 Dev questions that must not be answered, full success, Claude / Codex | 1 / 1 | **24 / 22** |
| Router, 10 such adversarial questions, Claude / Codex | 1 / 1 | **7 / 7** |

- **Calculator.** Without it, the 14B model forgot seniority leave twice, was wrong by a factor of six on one severance payment, and gave no figure twice. With it, no result was wrong; one question typed without marks was asked back needlessly. These questions had been used once before.
- **Router.** Without it, the writer answers nearly everything. It often says that the law shown has no basis, but it does not ask for the missing fact.
- **Check.** It helps a little everywhere and cost no correct answer in this run. [The decision](answer_check_d36.md#second-measurement) rests on 90 new questions.

## Method

- Code, questions and the rule for the check were fixed by hash before the run.
- Replies were shuffled and their version hidden. Claude and Codex graded them separately with the same instructions. They gave the same mark to 217 of 241 Dev replies and 59 of 65 adversarial ones. Results of the calculator were compared by code. No person has checked the marks.
- 682 requests ran on a Colab T4 in 3 h 42 min, for 4.62 compute units. L4, A100 and G4 were not available.

[All figures](ablation_d39.json), [questions and versions](../src/training/pipeline_eval.py), [scoring](../src/training/pipeline_report.py).
