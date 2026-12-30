"""Automated token/compute cost tracking and latency logging for model calls."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

CostSource = Literal["usage", "genai_prices", "override", "local_zero"]

DEFAULT_LOG_PATH_ENV = "TRIAGE_METRICS_LOG"


@dataclass(frozen=True)
class ModelPricing:
    """Explicit per-1M-token pricing override (USD), e.g. for local compute estimates."""

    input_per_1m_usd: float
    output_per_1m_usd: float


@dataclass(frozen=True)
class CallMetrics:
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    latency_ms: float
    cost_usd: float
    cost_source: CostSource
    timestamp_utc: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_cost_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    *,
    usage_cost: float | None = None,
    pricing: ModelPricing | None = None,
) -> tuple[float, CostSource]:
    """Compute request cost in USD and report which pricing source was used."""
    if pricing is not None:
        cost = (
            input_tokens * pricing.input_per_1m_usd
            + output_tokens * pricing.output_per_1m_usd
        ) / 1_000_000.0
        return round(cost, 8), "override"

    if usage_cost is not None and usage_cost > 0:
        return round(float(usage_cost), 8), "usage"

    if model == "test" or model.startswith(("ollama:", "test:")):
        return 0.0, "local_zero"

    try:
        import genai_prices

        provider_id, _, model_ref = model.partition(":")
        if not model_ref:
            provider_id, model_ref = "", model
        price = genai_prices.calc_price(
            genai_prices.Usage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            ),
            model_ref=model_ref,
            provider_id=provider_id or None,
        )
        return round(float(price.total_price), 8), "genai_prices"
    except Exception:  # noqa: BLE001
        return 0.0, "local_zero"


def build_call_metrics(
    *,
    model: str,
    input_tokens: int,
    output_tokens: int,
    latency_ms: float,
    usage_cost: float | None = None,
    pricing: ModelPricing | None = None,
) -> CallMetrics:
    cost_usd, cost_source = compute_cost_usd(
        model,
        input_tokens,
        output_tokens,
        usage_cost=usage_cost,
        pricing=pricing,
    )
    return CallMetrics(
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens,
        latency_ms=round(latency_ms, 2),
        cost_usd=cost_usd,
        cost_source=cost_source,
        timestamp_utc=datetime.now(UTC).isoformat(),
    )


def resolve_log_path(log_path: Path | str | None) -> Path | None:
    if log_path is not None:
        return Path(log_path)
    env_value = os.getenv(DEFAULT_LOG_PATH_ENV)
    return Path(env_value) if env_value else None


def log_call_metrics(metrics: CallMetrics, log_path: Path | str | None = None) -> None:
    """Append a single CallMetrics record as a JSON line if a log path is configured."""
    target = resolve_log_path(log_path)
    if target is None:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(metrics.to_dict()) + "\n")
