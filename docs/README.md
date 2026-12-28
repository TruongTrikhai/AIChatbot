# Documentation index

**New here?** Start with the [guide in Vietnamese](guide/README.md). It explains every part from zero. For the results, read the [research report](research_report.md).

The other files in this folder are the project's research record, most of them in Vietnamese. A suffix such as `d23` is the step of the plan. Scripts and saved results refer to these paths, and some store their hash, so the files are not moved or renamed. Files ending in `.json` and `.csv` hold the figures behind the report of the same name.

## Main documents

| Document | Content |
| --- | --- |
| [Research report](research_report.md) | Research questions, all experiments, cost and limits |
| [Evaluation report](evaluation_report.md) | How the system was scored, and the review of serious errors |
| [Final test](blind_d43.md) | Blind Test and harder questions |
| [Data cards](data_cards.md) and [model cards](model_cards.md) | Sources, licences, versions and known errors |
| [Threat model](threat_model.md) | Privacy and security |
| [Decision log](gate_decisions.md) | Each decision and the rule set before it |

## Law texts

| Step | Record |
| --- | --- |
| Sources | [Source checks](source_verification_d2.md) |
| Parsing | [Structure](parser_d4.md), [full set](parser_d5.md), [completeness](parser_completeness_d6.md) |
| Passages and versions | [Chunking](chunker_d7.md), [corpus v1](corpus_d10.md) |
| References between provisions | [Reference graph](reference_graph_d8.md), [review of open items](backlog_review_d8.md), [dated review](reference_review_d20.md) |
| Changes of law | [Updates](update_d9.md), [validity and transitional rules](provision_review_d21.md) |

## Questions and labels

| Step | Record |
| --- | --- |
| Labelling | [Guideline](annotation_guideline.md), [pilot](annotation_pilot_d3.md) |
| Splits | [Duplicates and split](splits_d17.md), [freeze](freeze_d18.md) |

## Search

| Step | Record |
| --- | --- |
| Indexes and retrieval | [Indexes](indexes_d12.md), [retrieval by date](retrieval_d13.md), [choosing the version](temporal_d20.md) |
| Reranking | [Reranker and expansion](reranker_d14.md), [decision](reranker_gate_d29.md) |
| Comparison | [Ablation on Dev](ablation_d23.md), [decision on BGE-M3](dense_gate_d28.md), [false negatives](false_negative_audit.md) |

## Answers

| Step | Record |
| --- | --- |
| Routing and dialogue | [First router](router_d15.md), [fewer wrong routes](router_d35.md), [conversation](conversation_d22.md) |
| Local model | [Setup](local_d11.md), [Day 30 comparison](generator_gate_d30.md) |
| Checking | [Citations](verifier_d16.md), [semantic checks and calculator](verifier_d24.md), [second reading](answer_check_d36.md) |
| Whole pipeline | [Work before Day 34](pre_d34.md), [ablation](ablation_d39.md), [speed and memory](benchmark_d42.md) |
| Repairs after the release | [Asking back](ask_back_d45.md), [calculations](calculation_d45.md) |
| Audits of Days 24 and 25 | [Round 1](audit_remediation_d24_d25.md), [round 2](audit_remediation_round2_d24_d25.md), [round 3](remediation_d24_d25_round3.md) |

## Training data

No training data was approved and no trained model is in use.

| Step | Record |
| --- | --- |
| Teacher models | [Selection](teacher_selection.md), [constrained teacher](teacher_candidate_d32.md), [4B against 14B](teacher_14b.md), [rubric](teacher_14b_rubric.md), [two stages](teacher_staged.md) |
| Draft examples | [Pilot](sft_pilot_d31.md), [quality](data_quality_d32.md), [recovery](sft_recovery.md), [scenarios](sft_scenarios.md), [readiness](sft_readiness.md) |
| AI-reviewed labels | [Review plan](ai_review_plan.md), [Silver release](silver_release.md) |
| Training code | [50-step trial](dry_run_d33.md) |
