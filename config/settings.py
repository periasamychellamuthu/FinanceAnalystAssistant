"""Environment-backed application settings.

This module intentionally contains only runtime configuration parsing. Business
rules belong in server/.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")


def _load_secrets_manager_env() -> None:
    """Load JSON environment values from AWS Secrets Manager when configured.

    The deployed AgentCore runtime passes only the secret name. The runtime IAM
    role grants permission to read it. Local development can keep using `.env`.
    """

    secret_name = os.getenv("APP_SECRET_NAME") or os.getenv("AWS_SECRET_NAME")
    if not secret_name:
        return

    try:
        import boto3
    except ImportError as exc:  # pragma: no cover - deployment configuration error
        raise RuntimeError("boto3 is required when APP_SECRET_NAME is configured") from exc

    region_name = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")
    client = boto3.client("secretsmanager", region_name=region_name)
    response = client.get_secret_value(SecretId=secret_name)
    secret_string = response.get("SecretString")
    if not secret_string:
        return

    values = json.loads(secret_string)
    for key, value in values.items():
        if value is not None:
            os.environ.setdefault(str(key), str(value))


_load_secrets_manager_env()


@dataclass(frozen=True)
class Settings:
    app_env: str = "development"
    app_name: str = "Finance Analyst Assistant"
    api_cors_origins: tuple[str, ...] = ("http://localhost:5173",)
    model_provider: str = "gemini"
    transcript_provider: str = "alpha_vantage"
    ticker_provider: str = "yfinance"
    period_provider: str = "yfinance"
    price_provider: str = "yfinance"
    ratio_provider: str = "yfinance"
    gemini_api_key: str | None = None
    gemini_model_id: str = "gemini-1.5-flash"
    groq_api_key: str | None = None
    groq_model_id: str = "openai/gpt-oss-120b"
    groq_openai_base_url: str = "https://api.groq.com/openai/v1"
    financial_modeling_prep_api_key: str | None = None
    alpha_vantage_api_key: str | None = None
    tavily_api_key: str | None = None
    database_url: str | None = None
    rebalancing_chroma_path: str = ".chroma/rebalancing"
    rebalancing_chroma_collection: str = "rebalancing_episodic_memory"
    ticker_lookup_cache_ttl_seconds: int = 3600
    postgres_pool_min_size: int = 1
    postgres_pool_max_size: int = 5
    langsmith_tracing: bool = False
    langsmith_project: str | None = None
    langsmith_api_key: str | None = None
    hf_token: str | None = None
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_provider: str = "local"


def _split_csv(value: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
    if not value:
        return default
    return tuple(item.strip() for item in value.split(",") if item.strip())


def load_settings() -> Settings:
    """Load settings from process environment.

    Provider-specific classes validate required API keys when they are used.
    """

    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        app_name=os.getenv("APP_NAME", "Finance Analyst Assistant"),
        api_cors_origins=_split_csv(
            os.getenv("API_CORS_ORIGINS"),
            ("http://localhost:5173",),
        ),
        model_provider=os.getenv("MODEL_PROVIDER", "gemini").strip().lower(),
        transcript_provider=os.getenv("TRANSCRIPT_PROVIDER", "alpha_vantage").strip().lower(),
        ticker_provider=os.getenv("TICKER_PROVIDER", "yfinance").strip().lower(),
        period_provider=os.getenv("PERIOD_PROVIDER", "yfinance").strip().lower(),
        price_provider=os.getenv("PRICE_PROVIDER", "yfinance").strip().lower(),
        ratio_provider=os.getenv("RATIO_PROVIDER", "yfinance").strip().lower(),
        gemini_api_key=os.getenv("GEMINI_API_KEY"),
        gemini_model_id=os.getenv("GEMINI_MODEL_ID", "gemini-1.5-flash"),
        groq_api_key=os.getenv("GROQ_API_KEY"),
        groq_model_id=os.getenv("GROQ_MODEL_ID", "openai/gpt-oss-120b"),
        groq_openai_base_url=os.getenv(
            "GROQ_OPENAI_BASE_URL",
            "https://api.groq.com/openai/v1",
        ),
        financial_modeling_prep_api_key=os.getenv("FINANCIAL_MODELING_PREP_API_KEY"),
        alpha_vantage_api_key=os.getenv("ALPHA_VANTAGE_API_KEY"),
        tavily_api_key=os.getenv("TAVILY_API_KEY"),
        database_url=os.getenv("DATABASE_URL"),
        rebalancing_chroma_path=os.getenv("REBALANCING_CHROMA_PATH", ".chroma/rebalancing"),
        rebalancing_chroma_collection=os.getenv("REBALANCING_CHROMA_COLLECTION", "rebalancing_episodic_memory"),
        ticker_lookup_cache_ttl_seconds=int(os.getenv("TICKER_LOOKUP_CACHE_TTL_SECONDS", "3600")),
        postgres_pool_min_size=int(os.getenv("POSTGRES_POOL_MIN_SIZE", "1")),
        postgres_pool_max_size=int(os.getenv("POSTGRES_POOL_MAX_SIZE", "5")),
        langsmith_tracing=os.getenv("LANGSMITH_TRACING", "false").strip().lower()
        in {"1", "true", "yes", "on"},
        langsmith_project=os.getenv("LANGSMITH_PROJECT"),
        langsmith_api_key=os.getenv("LANGSMITH_API_KEY"),
        hf_token=os.getenv("HF_TOKEN"),
        embedding_model=os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
        embedding_provider=os.getenv("EMBEDDING_PROVIDER", "local").strip().lower(),
    )


settings = load_settings()
