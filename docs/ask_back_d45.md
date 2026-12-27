# Asking back after reading the law

After release `v1.0.0-research`, the system gained one step. Before it writes an answer, Qwen3-14B reads the passages found and lists the results that people sending this same question could get. If there are several, a second short reading checks whether the user already said which case is theirs, or only asks about the rule itself. Otherwise the system asks for the deciding fact and shows the result of each case. It never asks twice in a row. [Code](../src/rag/answer_gap.py)

## Result on new questions

160 questions written by Codex, fixed by hash before the step was built and answered once. Nobody else read them before scoring. Both versions are the same pipeline, with and without the step.

| | Without | With |
|---|---:|---:|
| Right action | 110 | **117** |
| Asked back when a fact was missing, of 32 | 5 | **13** |
| Answerable questions asked back or declined, of 96 | 20 | 21 |

Eight questions improved and one got worse (sign test, p = 0.04). The rule set beforehand was more right actions and at most three more answerable questions lost, so the step stays on. [Figures](ask_back_d45.json)

- **More than half of the missing facts are still not noticed** (17 of 32 were answered, 2 were declined).
- **None of the 12 calculations reached the calculator, with or without the step.** Eleven were asked back although the numbers were there. This is an older fault, [repaired later](calculation_d45.md).
- **Only the action was scored.** The wording of the replies was not graded, and the labels were written by AI.
- Each answer now takes one or two more calls to the 14B model.

## Why no adapter was trained for this

The router sees only the question. A LoRA adapter trained on 2,808 questions told missing facts from complete questions no better than chance (AUC 0.50 on 84 validation questions), because the question does not show which facts the law depends on. Reading the law first solved more of the problem without training.

| Validation set, 38 questions with a missing fact and 46 without | Asked back rightly | Asked back or declined wrongly |
|---|---:|---:|
| Router before | 4 | 4 |
| Trained adapter on the local PC | 2 | 2 |
| New step alone, on passages the system found | 22 | 0 |

The prompt was chosen on this set, so its last row is not a fair estimate. The table of new questions is.

## Also changed

- Questions that mention transitional rules now get a written answer with a warning. They were always declined before. The effect has not been measured.
- An answer that was lost while the model was thinking is written once more. The effect has not been measured.

The published Blind Test results describe the release, not this version.
