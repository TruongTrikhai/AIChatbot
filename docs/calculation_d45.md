# Reading the figures of a calculation

The system often asked for figures that the question had already given. In the test of the [ask-back step](ask_back_d45.md), none of the 12 calculations reached the calculator. This change repairs how the figures are read. The formulas are the same.

## How it works

1. Fixed phrasings read the question first, as before. They now cover more ways of writing, such as "từ 22h tới 1h", "62k5", "không bị sa thải" and "chốt phép 2026".
2. If they do not match, Qwen2.5-7B on the local PC copies the user's words for each input. It never calculates. [Code](../src/rag/calc_model.py)
3. Code turns the words into numbers and has the last say. It drops a figure that is not in the question and a choice that no word supports. If any number in the question is left over, the system asks back.
4. Some stories never reach the model: doubted figures, a second person or shift, money already paid, unpaid leave, a changed job.

## Result on new questions

Codex wrote three sets. Each was fixed by hash before scoring, and nobody read it until then. The first two showed faults that were repaired before the next set, so **only the third row describes the current version**.

| Set | Right sums, before | Right sums, now | Wrong sums, before | Wrong sums, now | Rule |
|---|---:|---:|---:|---:|---|
| 1 · 77 questions | 6 of 45 | 12 of 45 | 1 | 1 | Met |
| 2 · 87 questions | 10 of 45 | 31 of 45 | 1 | **4** | **Not met** |
| 3 · 89 questions | 6 of 45 | **36 of 45** | 1 | 1 | Met |

A wrong sum is a wrong amount, or an amount given when the system should have asked back or explained the rule. The rule for sets 2 and 3 was more right sums, at most two wrong sums and one more than before, and at most one more rule question lost. In set 3 no rule question was lost. [Figures](calculation_d45.json) · [Decisions 43 to 45](gate_decisions.md)

## Limits

- **Nine of 45 complete questions in set 3 were still not calculated.** Eight were asked back and one got a written answer.
- **A wrong sum is still possible.** Each result lists the inputs it used, so the user can check them.
- **Time already paid for is not subtracted.** Such severance questions are asked back.
- Questions and labels were written by AI. No legal professional checked them.
- The reading takes about four seconds on the local PC and needs no rented GPU.

## Changed after the third set was scored

- The one wrong sum came from "chưa tròn một năm" being read as twelve months. This is fixed. The other 88 results stayed the same.
- In a conversation, an older check asked again about dates and days that had been read correctly. A new question with a complete sum now skips it, and a short reply to the question asked is joined to the sum. Set 3 then gives 36 right sums in a conversation, where the earlier version gives 5. The set had been seen by then, so this only shows that both paths now agree.

The published Blind Test results describe the release, not this version.
