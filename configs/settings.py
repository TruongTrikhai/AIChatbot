"""Cấu hình trung tâm cho hệ thống Temporal and Evidence-Aware Legal RAG (v2.1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import os
import uuid

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)
QDRANT_UUID_NAMESPACE = uuid.UUID("7f3b8d9a-4f12-4a91-9e1e-8c9d42f10a31")


def make_qdrant_point_id(version_id: str, chunk_id: str) -> str:
    """Sinh Qdrant Point ID ổn định bằng UUIDv5 từ version_id + chunk_id (V21-05).

    Đảm bảo các chunk anh em trong cùng một version_id và các phiên bản khác nhau
    của cùng một điều khoản không bao giờ ghi đè nhau.
    """
    if not version_id.strip() or not chunk_id.strip():
        raise ValueError("version_id và chunk_id không được để trống.")
    return str(uuid.uuid5(QDRANT_UUID_NAMESPACE, f"{version_id}:{chunk_id}"))


@dataclass(frozen=True)
class PathConfig:
    root: Path = PROJECT_ROOT
    configs: Path = PROJECT_ROOT / "configs"
    data_raw: Path = PROJECT_ROOT / "data" / "raw"
    data_processed: Path = PROJECT_ROOT / "data" / "processed"
    data_eval: Path = PROJECT_ROOT / "data" / "eval"
    data_train: Path = PROJECT_ROOT / "data" / "train"
    qdrant_local_path: Path = PROJECT_ROOT / "data" / "qdrant_storage"
    docs: Path = PROJECT_ROOT / "docs"
    logs: Path = PROJECT_ROOT / "logs"
    manifest_file: Path = PROJECT_ROOT / "configs" / "legal_manifest.yaml"
    release_criteria_file: Path = PROJECT_ROOT / "configs" / "release_criteria.yaml"
    compute_budget_csv: Path = PROJECT_ROOT / "logs" / "compute_budget.csv"


@dataclass(frozen=True)
class ComputeBudgetCaps:
    """Nguồn ngân sách chuẩn duy nhất (Single Source of Truth — V21-07)."""

    pilot_pool: float = 10.0
    embedding_training: float = 20.0
    reranker_training: float = 20.0
    qlora_v1: float = 45.0
    qlora_v2_optional: float = 25.0
    eval_and_export: float = 20.0
    buffer: float = 60.0

    @property
    def active_cap(self) -> float:
        return (
            self.pilot_pool
            + self.embedding_training
            + self.reranker_training
            + self.qlora_v1
            + self.qlora_v2_optional
            + self.eval_and_export
        )

    @property
    def total_cap(self) -> float:
        return self.active_cap + self.buffer

    def stage_cap(self, stage: str) -> float:
        mapping = {
            "pilot": self.pilot_pool,
            "embedding": self.embedding_training,
            "reranker": self.reranker_training,
            "qlora_v1": self.qlora_v1,
            "qlora_v2": self.qlora_v2_optional,
            "eval_export": self.eval_and_export,
            "buffer": self.buffer,
        }
        if stage not in mapping:
            raise ValueError(f"Unknown compute budget stage: {stage!r}. Valid: {sorted(mapping)}")
        return mapping[stage]


@dataclass(frozen=True)
class RetrievalConfig:
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
    reranker_model: str = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
    collection_name: str = os.getenv("QDRANT_COLLECTION", "vn_labor_corpus_v1_bge_m3")
    qdrant_url: str = os.getenv("QDRANT_URL", "")
    qdrant_api_key: str = field(default_factory=lambda: os.getenv("QDRANT_API_KEY", ""), repr=False)
    # D23 Dev selection, bound to the v1 analyzer in docs/ablation_d23.json.
    bm25_tokenizer: str = "whitespace"
    top_k_dense: int = 40
    top_k_bm25: int = 40
    top_k_fused: int = 25
    top_k_rerank: int = 5
    rrf_k: int = 20
    expansion_token_budget: int = 1200
    expansion_max_hops: int = 1


@dataclass(frozen=True)
class LLMConfig:
    backend: str = os.getenv("LLM_BACKEND", "ollama_openai")
    model_name: str = os.getenv("LLM_MODEL_NAME", "Qwen/Qwen2.5-7B-Instruct")
    lora_adapter_path: str = os.getenv("LORA_ADAPTER_PATH", "")
    api_base_url: str = os.getenv("LLM_API_BASE_URL", "http://localhost:11434/v1")
    api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", "ollama"), repr=False)
    temperature: float = 0.0
    max_new_tokens: int = 1024


@dataclass(frozen=True)
class Settings:
    project_name: str = (
        "Temporal and Evidence-Aware Retrieval-Augmented Generation "
        "for Vietnamese Labor Law Question Answering"
    )
    version: str = "0.2.1"
    paths: PathConfig = field(default_factory=PathConfig)
    compute: ComputeBudgetCaps = field(default_factory=ComputeBudgetCaps)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)


settings = Settings()

# Historical D14 logits were computed over these exact E3 candidate lists.
D13_RETRIEVAL = RetrievalConfig(top_k_dense=20, top_k_bm25=20, rrf_k=60)
