# Model cards

The project trained no model. It uses four published models unchanged. The reasons are in the [decision log](gate_decisions.md): no human-confirmed negative examples for search training (Gate B), and 516 of the 1,500 required examples for answer training (Gate C).

| Role | Model and file | Runs on | Licence |
|---|---|---|---|
| Understanding the question, restoring marks, choosing a quoted passage | Qwen2.5-7B-Instruct, GGUF Q4_K_M, revision `bb5d59e` | Project PC, RTX 3050 with 4 GB, llama.cpp | Apache 2.0 |
| Writing the answer | Qwen3-14B, GGUF Q4_K_M, revision `530227a` | Rented Colab GPU, llama.cpp, thinking on | Apache 2.0 |
| Search | BAAI/bge-m3, revision `5617a9f` | Project PC | MIT |
| Reranking | BAAI/bge-reranker-v2-m3, revision `953dc6f` | Project PC | Apache 2.0 |

Weight files are checked against fixed SHA-256 values before use. Licences are those stated by the publishers and should be checked again before redistribution.

## Qwen2.5-7B: understanding the question

- **Input.** One question and the date. A grammar limits the output to a fixed form, so it cannot answer the user directly.
- **Measured.** Together with the rules, it chose the right action on [99 of 120 questions of the final test](blind_d43.md).
- **Known errors.** It asked back on 5 of the 16 questions there that lack a deciding fact. It also declines some questions about changes of law or rules for disputes, and asks for facts already given.

## Qwen3-14B: writing the answer

- **Input.** The question, the date and up to 3,600 tokens of law with up to 900 tokens of related clauses. It is told to use only this text.
- **Output.** A short Vietnamese answer, shown with the law beside it and labelled as unchecked AI text.
- **Measured.** In the [final test](blind_d43.md), 77 of the system's 93 answers were complete and correct by Claude's marks and 71 by Codex's. Nine of the 93 were quotes used in place of a written answer.
- **Known errors.** It can apply a general rule where an exception holds, choose one case without saying so, or add a condition that the law does not contain. A second reading by the same model is on by default and finds only some of these.
- **When it is unavailable.** The service quotes the governing passage instead.

## BGE-M3 and its reranker: search

- **Measured on Dev.** [All required provisions were found for 69 of 93 questions](reranker_gate_d29.md) within 2,400 tokens, with reranking and linked provisions.
- **Known errors.** Questions that need several documents fail most often. Questions typed without Vietnamese marks failed until the [restoring step](answer_check_d36.md) was added.

## Use

Intended for research on Vietnamese labour-law question answering, with the law shown next to every answer. Not intended for decisions about a real case, for disputes, or as a public advice service. The final test missed the limits for a demo to others. No legal professional has reviewed the outputs.
