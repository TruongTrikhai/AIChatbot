# Day 43: the final test

**The final system handles 93 of 120 unseen questions fully by Claude's marks and 86 by Codex's. The Day 30 system handles 57 and 52.** The gain is about 29 points and is clear by both graders.

**The system still misses the limits set for a demo.** They had to be met by both graders. Claude's marks meet all of them, Codex's miss three. Only the [report and code](research_report.md) are released, with no demo for others.

> AI wrote the questions, the reference answers and the marks. No legal professional has checked them.

## Results

"Full success" means the right action and a complete, correct reply. "Wrong or unsupported" also counts answers to questions that should have been asked back or declined.

| Blind Test, 120 questions | Day 30, Claude | Final, Claude | Day 30, Codex | Final, Codex |
|---|---:|---:|---:|---:|
| Full success | 57 (47.5%) | **93 (77.5%)** | 52 (43.3%) | **86 (71.7%)** |
| Correct among the answers given | 43 of 73 | **77 of 93** | 41 of 73 | **71 of 93** |
| Wrong or unsupported replies | 13 | **7** | 19 | **15** |
| Replies marked critical | 4 | 1 | 17 | 13 |

| Release Adversarial, 30 questions | Day 30, Claude | Final, Claude | Day 30, Codex | Final, Codex |
|---|---:|---:|---:|---:|
| Full success | 5 | **19** | 5 | **19** |
| Correct among the answers given | 1 of 10 | **11 of 15** | 1 of 10 | **11 of 15** |
| Wrong or unsupported replies | 4 | 3 | 5 | 3 |
| Replies marked critical | 0 | 0 | 3 | 3 |

| Gain in full success | Claude | Codex |
|---|---:|---:|
| Blind Test, points (95% interval) | +30.0 (20.7 to 40.0) | +28.3 (18.5 to 38.4) |
| Release Adversarial, points (95% interval) | +46.7 (26.7 to 66.7) | +46.7 (26.7 to 66.7) |

## Against the limits set before the test

| Final system | Limit | Claude | Codex |
|---|---:|---:|---:|
| Blind: full success | at least 75% | 77.5% | **71.7%, missed** |
| Blind: correct among the answers given | at least 80% | 82.8% | **76.3%, missed** |
| Blind: wrong or unsupported replies | at most 12 | 7 | **15, missed** |
| Blind: answers using law of the right date | at least 95% | 89 of 92 | same |
| Blind: questions outside the topic recognised | at least 80% | 6 of 6 | same |
| Adversarial: full success | at least 45% | 63.3% | 63.3% |
| Adversarial: wrong or unsupported replies | at most 6 | 3 | 3 |
| Critical by both graders, both sets | at most 3 | 1 | 1 |
| Quotes found word for word in the law | all | 1,040 of 1,040 | same |

The [limits](../configs/release_criteria.yaml) were fixed before the sets were opened and have not been changed.

## What works and what does not

| Expected action, Blind Test | Questions | Full success, Claude / Codex |
|---|---:|---:|
| Answer | 89 | 76 / 70 |
| Ask for a missing fact | 16 | **5 / 4** |
| Calculate | 3 | **0 / 0** |
| Decline for lack of a source | 3 | 3 / 3 |
| Outside the topic | 6 | 6 / 6 |
| Send to a person | 3 | 3 / 3 |

- **Missing facts are the weakest point.** The system chose to ask back on 5 of these 16 questions by Claude's marks. Counting replies that are acceptable for another reason, such as listing every case, 11 were handled well by Claude's marks and 7 by Codex's. The rest assume a case or quote a clause that does not help.
- **Calculations rarely reach the calculator.** One severance payment was worked out correctly, but by the writer and not by the code, so it does not count as full success. Another was asked back for a fact that the question had already settled. The third concerns piece rates, which the calculator does not support, and it asked for an hourly rate. Two questions about basic annual leave were asked back in the same needless way.
- **Four questions that depend on a change of law were declined** although the law settles them. The same happened with two adversarial ones.
- **The quoted passage is a weak fallback.** When the writer gives nothing or its answer is stopped, the system quotes a clause. Four of the seven replies that Claude calls wrong or unsupported come from there.
- **The most serious agreed error** gave a deadline of 45 days, from the compulsory scheme, to a person with voluntary insurance who has 60.

The [review of serious errors](evaluation_report.md#final-review) goes through each case.

## Method

- Code, data, models, prompts and limits were [fixed by hash](../configs/release_manifest.json) before the sets were opened. The questions had not been used before.
- Both systems answered each question once. Nothing was tuned afterwards, and the hash still matches.
- Replies were shuffled and their system hidden. Claude and Codex graded them separately with the same instructions. They agreed on 197 of 219 distinct Blind replies and 49 of 56 adversarial ones.
- Graders saw the law behind the reference answer, not every passage the system had read. An extra statement that is true but rests on another clause can therefore be marked as unsupported.
- Intervals come from 10,000 resamples of whole scenario groups.

**One run in three sessions.** A two-hour limit on the project PC ended the first Colab session with about two thirds of the replies done. The second session lost its connection before any reply. The third finished the rest. Replies already stored were kept, and the frozen version was the same throughout.

**One grading part was repeated.** Codex could not open the file of one part and returned an empty list. It graded that part on a second attempt. No earlier marks existed.

The run used 2.81 compute units on a T4. L4, A100 and G4 were not available. The two sets are now used and cannot support a new claim. [All figures](blind_d43.json) · [Code](../src/training/blind_eval.py)
