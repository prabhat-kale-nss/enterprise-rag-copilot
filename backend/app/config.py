"""All configuration comes from environment variables or the .env file."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
IST = timezone(timedelta(hours=5, minutes=30), "IST")


def now_ist() -> datetime:
    return datetime.now(IST)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # Storage
    state_dir: str = str(ROOT / "runtime" / "state")
    data_dir: str = str(ROOT / "data")
    qdrant_url: str = ""  # empty = embedded Qdrant inside state_dir
    collection: str = "kb_chunks"

    # Secrets (no defaults: setup creates them in .env)
    jwt_secret: str = ""
    demo_password: str = ""
    api_key_retail: str = ""
    api_key_logistics: str = ""

    # JWT
    jwt_issuer: str = "northwind-copilot"
    jwt_audience: str = "northwind-copilot-api"
    jwt_minutes: int = 480

    # LLM: "openai_compatible" (llama.cpp, Ollama, vLLM, ...) or "extractive" (offline, CI only)
    llm_provider: str = "openai_compatible"
    llm_base_url: str = "http://127.0.0.1:8090/v1"
    llm_api_key: str = "not-needed"
    llm_model: str = "qwen2.5-1.5b-instruct"
    llm_timeout_seconds: float = 180
    # Reference prices only: the local model is free, this estimates a hosted equivalent.
    cost_per_1k_input_usd: float = 0.00015
    cost_per_1k_output_usd: float = 0.0006

    # Embeddings and retrieval
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_cache: str = str(ROOT / "runtime" / "embeddings")
    chunk_strategy: str = "section"  # "section" (final) or "fixed" (baseline)
    top_k: int = 5
    review_threshold: float = 0.70
    scope_threshold: float = 0.53
    max_retries: int = 2

    # Limits
    max_question_chars: int = 500
    max_upload_mb: int = 5
    rate_limit_per_minute: int = 60
    login_limit_per_minute: int = 20
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def db_path(self) -> Path:
        return Path(self.state_dir) / "app.db"


settings = Settings()