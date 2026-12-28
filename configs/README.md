# Configuration and question sets

Many of these files are bound by hash to saved results. Do not edit or rename them. New work needs new files.

| Files | Purpose |
| --- | --- |
| [settings.py](settings.py) | Paths, models and defaults of the service |
| [legal_manifest.yaml](legal_manifest.yaml) | Official law sources, their dates and scope |
| [best_retriever_d30.json](best_retriever_d30.json) | The search settings in use |
| [release_criteria.yaml](release_criteria.yaml) | Limits set before the final test |
| `release_manifest.json`, `release_run.json` | Hashes of the released system and the record of its final run |
| `split_manifest.*`, `heldout_provisions.json` | Hashes and grouping of the evaluation sets |
| `reference_reviews.json` | Dated reviews of links between provisions |
| `accent_samples.txt` | Phrases used to restore Vietnamese marks |
| `router_*.tsv` | Questions used to develop and check the router |
| `answer_*.tsv`, `check_fresh.tsv`, `refine_fresh.tsv`, `calc_*.tsv` | Questions used to check answers and calculations |
| `attack_d41.tsv` | Attack questions for the demo |
| `retriever_*`, `sft_*`, `silver_*`, `teacher_*`, `qlora_v1.json` | Research on training data and teacher models. None of it was approved for training |
