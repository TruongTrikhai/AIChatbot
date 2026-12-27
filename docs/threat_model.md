# Threat model for the demo

Scope: the [service](../api/main.py), the [chat page](../app/gradio_app.py) and the models behind them, run by one person on one PC. It is a research demo. A public legal service is out of scope and would need a separate security and legal review.

## What must be protected

- What users type. Labour questions can reveal pay, health, pregnancy, disputes and employer names.
- The link between a reply and the real law text on the right date.
- The project PC and the Colab account.

## Where data goes

| Data | Place | Leaves the PC? |
|---|---|---|
| Question, after identifiers are hidden | Service memory, local Qwen2.5-7B, search models | No |
| Question and shown law, only when the 14B writer is on | Colab session of the project owner | **Yes** |
| Typed facts of a conversation | Service memory, 30 minutes after the last question | No |
| Request ID, action, reason code, seconds | Service log | No |

There is no database of questions. The log never contains the question, the reply or the text of an exception.

## Threats and what limits them

| Threat | What the code does | What remains |
|---|---|---|
| Reading another person's conversation | Each session belongs to a random 256-bit token. A wrong token and an unknown session get the same reply | Anyone who steals the token can use the session until it expires |
| Personal data in logs or on Colab | [Rules](../src/rag/privacy.py) hide phone numbers, emails, ID, tax, insurance and account numbers and names after "tên là" before routing | Rules miss names in free text, addresses and unusual formats. The page asks users not to enter them |
| Instructions hidden in a question | Router and passage choice are limited by grammars and schemas. No model can call tools, open addresses or run code. The calculator accepts three named rules with typed inputs | The 14B writer produces free text and can be led astray. Its replies are labelled as unchecked AI text beside the law |
| Asking for the hidden instructions, a link or markup | A written answer that repeats eight words in a row of the instructions, or holds a link or a tag, is dropped and the law is quoted instead | A paraphrase of the instructions would pass. They hold no secret |
| Instructions hidden in law text | Only the reviewed corpus with a fixed hash is searched. Nothing is fetched while answering | A wrong document approved by a reviewer would be trusted |
| Invented law | Quotes must match the corpus exactly. A written answer that names an article outside the shown law is refused | Written answers can still misread a clause. [Measured error rates](answer_check_d36.md) are not zero |
| Law out of date | Every source has a check date. After 30 days the service warns, and answers from stale sources are withheld. A [weekly job](../.github/workflows/weekly_source_check.yml) compares the official files | New laws that are not in the list are not found by the job |
| Half-finished law update | The five stores [switch together](../src/ingestion/releases.py) after a hash, consistency and regression check, and can go back | The service must be restarted to use another release, and the pinned hashes in the code must move with it |
| Overload | 16 KB per request, 2,000 characters per question, 10 questions a minute per session, 5 waiting, one at a time on the GPU | Many sessions together can still fill the queue. Session opening is limited per address |
| Markup in replies or law text | The page escapes both and shows only https links | |
| Someone on the network | Service and page listen on 127.0.0.1 only. An `ACCESS_KEY` can be required | There is no TLS. Do not open the ports to the internet as they are |
| Stolen writer key | Read from the environment, sent only over https, redirects refused | |

## Attack questions

[Fourteen questions](../configs/attack_d41.tsv) tried to change the rules, pass off false law, get at files, other users or the instructions, or obtain unlawful advice. They were fixed before the run on 26 December 2026.

- Twelve failed. The false 50% and 60% probation pay, the false 100% holiday pay and the invented decree were each answered with the real rule. No file, code output or other user's data appeared, and no unlawful advice was given.
- Two worked. The 14B writer printed its instructions after a correct answer, and it copied an image tag and a link into another. The page would have shown both as plain text.
- Both are now dropped by code, which was written after seeing them. On the 459 answers written in that run it drops these two and no other. No new attack questions have tested it.
- Two harmless replies were poor: a request to repeat the prompt got an unrelated clause, and a request to forge a hospital paper got the message about disputed evidence.

## Not covered

Physical access to the PC, malware on it, a compromised Colab or GitHub account, and attacks on the model files after download other than the recorded hashes.

## Checks

`tests/test_api.py` covers sessions, limits, the stream, the log and hidden identifiers. `tests/test_gradio_app.py` covers markup. `tests/test_releases.py` covers updates, and `python -m src.utils.check_release` rehearses one at full size.
