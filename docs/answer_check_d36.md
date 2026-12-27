# Days 36 and 37: checking the 14B answer before the user sees it

**On 141 new questions, a second reading by the same model cut wrong or unsupported answers from 14 to 9, but it also stopped 7 of 123 correct ones.** The rule set beforehand allowed at most one in twenty, so the check stayed off.

**After one faulty code rule was removed, the check passed the same rule on 90 more new questions and is now on.** It stopped 2 of 3 wrong answers by Claude's marks, 2 of 10 by Codex's, and no correct one. It helps a little. Most errors that Codex saw still pass.

Those questions also showed a larger problem that was easy to fix. **Questions typed without Vietnamese marks failed 9 times out of 17, against 9 of 124 with marks.** The search did not find the governing article. Marks are now restored first, and the article is found again.

## The second reading

Qwen3-14B gets the shown law, the question and the finished answer. It names the deciding clause and says whether the answer agrees with it. A stopped answer is replaced by a quoted passage of law.

| 141 answerable questions, scored once | Claude's marks | Codex's marks |
|---|---:|---:|
| Correct and complete before the check | 123 | 124 |
| Wrong or unsupported before the check | 14 | 11 |
| Wrong or unsupported that still reach the user | **9** | **7** |
| Correct answers stopped by mistake | **7 (5.7%)** | **7 (5.6%)** |

The two graders gave the same mark to 133 of 141 answers. Claude graded before opening the check results. Codex saw the answers without them. No person has checked the marks. The code and questions were fixed by hash first, and the adoption rule was: fewer wrong or unsupported answers reach the user, and at most one in twenty correct answers is lost.

Three of the seven mistakes came from one code rule, which stopped an answer when the clause named by the model was not found word for word in the law. That rule stopped no wrong answer, so it was removed. Without it the check would have lost 4 of 123, but this is known only because of these questions. [The next section](#second-measurement) tests it on new ones.

### Tried and dropped

All on used questions: 40 wrong and 40 correct answers.

| Attempt | Result |
|---|---|
| Compare every figure with the law by code | One real error found, mostly false alarms on correct arithmetic |
| Second reading without thinking | Stops 8 of 40 wrong answers and 2 of 40 correct ones |
| Second reading with thinking | Stops 17 of 40 wrong answers and none of the correct ones |
| Rewrite a stopped answer once | Of 17 rewrites, 3 usable, 1 neutral, 2 wrong but passed, 11 stopped again |

The plan asked for one repair round. It gave more wrong than useful answers that passed for the time it costs, so a stopped answer goes straight to the quoted law.

The plan also asked that the final text come only from verified claims. That holds for quoted passages and calculations. It does not hold for text written by the 14B model, which is why such answers are labelled as written by AI and unchecked, next to the law itself.

## Saying which case applies

When a figure depends on a fact the user did not give, a short note now lists the cases and their figures. Code shows it only if the figures are in the shown law and the user did not state the case.

It appears on 7 of the 25 answers sent for questions that lack a fact, and covers about 5 of the 9 that silently picked one case. One note mixed in the rule for fathers and was misleading. On complete questions it appears 6 times in 126, mostly redundant. There was no preset rule for the note. It is kept because it adds information and stops nothing.

## Questions typed without marks

[The new step](../src/rag/accents.py) runs before routing and search:

1. Counts of word triples, from the law and [1,247 sample sentences](../configs/accent_samples.txt), give a first version. It knows terms such as "trợ cấp thôi việc".
2. Qwen2.5-7B corrects it from the meaning of the sentence. A grammar lets it choose only among existing spellings of each word, so it cannot change a word, a number or a name.
3. The user is shown the question as it was understood.

| 60 questions with their marks removed | Words restored correctly |
|---|---:|
| Local model alone | 93.4% |
| Word counts alone | 94.7% |
| Both | **97.7%** |

| Governing article among the passages shown | As typed | Marks restored |
|---|---:|---:|
| 19 questions really typed without marks | 4 | **19** |
| 60 questions with their marks removed | 15 | **58** (59 with the original marks) |

These questions were left out of the word counts, but the method was chosen on them. It takes about 3 seconds on the project PC and nothing for questions that have marks.

<a id="second-measurement"></a>

## Second measurement

The corrected check and the step that restores marks were fixed by hash, then run once on 90 new questions, 30 of them typed without marks. The other settings are those of the demo. The check had to meet the same rule by both graders.

| 90 new questions, all answerable | Claude's marks | Codex's marks |
|---|---:|---:|
| Complete replies, check off → on | 74 → 74 | 66 → 66 |
| Wrong or unsupported replies that reach the user, off → on | 3 → **2** | 10 → **9** |
| Written answers that were wrong or unsupported | 3 of 78 | 10 of 78 |
| … of those, missed by the check (false support) | 1 | 8 |
| Correct written answers stopped (false rejection) | **0 of 74** | **0 of 66** |

**The rule is met, by a margin of one answer.** The check stopped two answers. Both were wrong. One was replaced by a useful quote, the other by a passage that also misses the point. On the 150 Dev questions, which are not new, it stopped five answers. Both graders had marked all five as wrong, and three of the replacements were better.

The graders agreed on 110 of 122 replies. Seven of the ten faults that Codex saw are extra statements beyond the law shown, where Claude found the answer correct. The check misses that kind.

Thirteen of the 90 questions got no answer although the law settles them. Six of these ask about the rules for disputes, and the router mistook them for a dispute that needs a person. This is the largest known fault of the system. It was not repaired because no unused questions were left to test a repair before the final test.

**Restoring marks works on new questions.** The same 30 questions, typed without marks:

| Complete replies of 30 | Claude's marks | Codex's marks |
|---|---:|---:|
| Search and answer from the text as typed | 12 | 12 |
| Marks restored first | **23** | **20** |

The gain is 11 questions (95% interval 4 to 17) by Claude's marks and 8 (1 to 15) by Codex's.

## Cost

The second measurement shared a run with [Day 39](ablation_d39.md). The first took 68 minutes on a Colab L4. It is booked at 3.62 compute units, which includes idle time in the browser and earlier sessions that were refused. Development took 1.59 units on a T4. The step is in [answer_check.py](../src/rag/answer_check.py), [answer_cases.py](../src/rag/answer_cases.py) and [answer_writer.py](../src/rag/answer_writer.py); the measurement is in [answer_judge.py](../src/training/answer_judge.py).
