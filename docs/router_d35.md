# Day 35: fewer wrong routes

**On 144 new questions by another author, the router now handles 96 correctly instead of 79.** The gain is mostly in questions about the user's own papers. Questions that lack a fact are still passed on: only 5 of 38 are asked back.

| Expected action | Before | After |
|---|---:|---:|
| Answer from the law | 39 of 46 | 41 |
| Abstain, only the user's own paper can tell | 7 of 30 | **22** |
| Escalate a dispute | 15 of 15 | 15 |
| Out of scope | 13 of 15 | 13 |
| Ask for a missing fact | 5 of 38 | 5 |
| **All** | **79 (55%, 95% interval 47% to 63%)** | **96 (67%, 59% to 74%)** |

The new router is right on 19 questions the old one missed, and wrong on 2 it had right (exact paired p = 0.0002). The rule set before scoring asked for more correct actions and no fewer correct escalations, abstentions or out-of-scope replies. It is met.

## What changed

- **An item that asks for facts must be what the question asks.** The second model call picks the nearest item on a list, so "when is my reprimand cleared?" was read as "was my dismissal lawful?" and the user was asked for the reason. Such items are now kept only if the wording asks for them.
- **Household work and wage cases stay in scope**, and personal income tax does not.
- **A third model call for papers.** When the question names a contract, notice, schedule or similar paper, the local model chooses between "in the law" and "in that paper". Asked about every question it would be wrong on about one in five ordinary ones, so it runs only when such a paper is named.

## How it was measured

1. Rules were developed on [124 questions](../configs/router_develop.tsv) written by Claude and on older used files.
2. A first version was fixed, then scored on [200 questions](../configs/router_new.tsv) written by Codex without seeing the change. **It showed no gain:** 158 before, 159 after, and two abstentions fewer, so it did not meet the rule. [First result](router_d35_first.json).
3. That file showed the two weak points, missing facts and private papers, and led to the third call. It is a used file from then on.
4. The second version was fixed before a [new Codex file](../configs/router_final.tsv) was read, and scored once. [Result](router_d35.json). Six of its 150 questions were dropped first because they resembled used ones.

The first 200 questions are long and state many facts. The 144 are short and closer to what people type, which may be why the old router does worse on them.

## Questions that lack a fact

**This is not solved.** The router asks back only for facts on its list. When some other fact is missing, the 14B answer step picks one case without saying so. "How much for two hours of overtime in the daytime?" gets the rate for a normal weekday, although the user never said which kind of day it was.

Every attempt was tuned on used questions: 23 that lack a fact, and up to 60 complete ones. The plain prompt never asked for the missing fact.

| Attempt with 14B | Found, of 23 | Complete questions harmed |
|---|---:|---:|
| One more rule in the prompt | 1 of the first 17 | not measured |
| Fill in a form before answering | about 7 | 8 of 24 |
| Separate check of the finished answer | 4 | 3 of 60 |
| Same check, code compares the wording | 16 | 22 of 60 |
| Second question: pick the user's case | 6 | 4 of 60 |
| Second question: rule out each case | 7 | 11 of 60 |
| Same, with thinking | 6 | 5 of 60 |

The model usually lists the right cases from the law. It then assumes the common one, even when told not to. None of these is used, and the locked questions kept for this step were not spent. The first four attempts are in [answer_split.py](../src/training/answer_split.py) and [answer_gaps.py](../src/training/answer_gaps.py); the short second questions and the wording rule were throwaway scripts.

Users should therefore be told which facts an answer assumes. That belongs with the answer check planned for Days 36 and 37.

## The generators, run live

Both models now run through `Baseline` with real servers, not stored replies.

- **On the project PC:** the Qwen2.5-7B Q4_K_M file matches its recorded hash. Search, citation check, routing and calculation passed all five probes.
- **On a rented Colab T4:** Qwen3-14B wrote the answer to one probation-pay question correctly ("at least 85%"), and the session closed by itself. It cost 0.11 compute units.
- **It is slow.** That answer took 93 seconds to generate and 134 seconds in all, not counting several minutes to start the server. If the server fails or takes more than 240 seconds, the user gets a passage of the law instead.

This shows that the connection works. One question says nothing about answer quality; see the [earlier comparison](pre_d34.md#larger-model) for that. Reproduce with `python -m src.utils.check_baseline --colab T4`.

## Limits

- All labels come from AI. No person has checked them.
- Two of 15 unrelated questions are still answered, and 8 of 30 questions about private papers are still missed. In an earlier trial the 14B answer step said "no basis in the law" on all 13 such questions that reached it, so a miss there does not lead to an invented figure.
- Accents matter: rules on wording work less well on questions typed without them.

Reproduce with `python -m src.training.router_refine develop|freeze|final`. The final run used the local GGUF, like `Baseline`.
