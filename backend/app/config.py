"""Runtime configuration. Every value comes from an environment variable with a safe local default."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: os.environ.get("DATABASE_URL", "sqlite:///./support_agent.db")
    )
    # LLM gateway: "offline" (deterministic, no network), "anthropic", or "openai_compatible" (vLLM etc.)
    llm_provider: str = field(default_factory=lambda: os.environ.get("LLM_PROVIDER", "offline"))
    llm_model: str = field(default_factory=lambda: os.environ.get("LLM_MODEL", "claude-opus-5-5"))
    judge_model: str = field(default_factory=lambda: os.environ.get("JUDGE_MODEL", "claude-opus-5-5"))
    openai_base_url: str = field(
        default_factory=lambda: os.environ.get("OPENAI_COMPATIBLE_BASE_URL", "http://localhost:8001/v1")
    )
    # $ per 1M tokens, used for the $/ticket metric (defaults match Claude Opus 5.5 list price)
    price_input_per_mtok: float = field(default_factory=lambda: _float("LLM_PRICE_INPUT_PER_MTOK", 4.0))
    price_output_per_mtok: float = field(default_factory=lambda: _float("LLM_PRICE_OUTPUT_PER_MTOK", 20.0))
    cost_budget_per_ticket: float = field(default_factory=lambda: _float("COST_BUDGET_PER_TICKET", 0.50))

    # Gates (PRD Q-2, Q-3, R-7)
    tone_threshold: float = field(default_factory=lambda: _float("TONE_THRESHOLD", 4.0))
    accuracy_lock_pct: float = field(default_factory=lambda: _float("ACCURACY_LOCK_PCT", 95.0))
    accuracy_lock_min_reviews: int = field(default_factory=lambda: _int("ACCURACY_LOCK_MIN_REVIEWS", 200))
    similarity_accept: float = field(default_factory=lambda: _float("SIMILARITY_ACCEPT", 0.90))

    # Expected HITL wait shown on the portal (minutes), until live p95 telemetry replaces it
    expected_review_wait_min: int = field(default_factory=lambda: _int("EXPECTED_REVIEW_WAIT_MIN", 10))

    otel_endpoint: str | None = field(
        default_factory=lambda: os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") or None
    )
    service_name: str = field(default_factory=lambda: os.environ.get("OTEL_SERVICE_NAME", "support-agent-api"))
    cors_origins: str = field(
        default_factory=lambda: os.environ.get("CORS_ORIGINS", "http://localhost:3000")
    )
    grafana_url: str = field(default_factory=lambda: os.environ.get("GRAFANA_URL", "http://localhost:3001"))


settings = Settings()
