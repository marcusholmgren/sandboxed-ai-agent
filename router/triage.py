#!/usr/bin/env python3
"""Vendor-agnostic Pydantic AI triage agent for cyber/code alerts."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models import Model

from router.metrics import (
    CallMetrics,
    ModelPricing,
    build_call_metrics,
    log_call_metrics,
)

TRIAGE_INSTRUCTIONS = (
    "You are a security and code triage analyst. Classify the incoming vulnerability "
    "or log alert into a severity level, category (one of sql_injection, "
    "hardcoded_secret, broken_auth, benign), whether it needs escalation to a "
    "frontier model for deeper analysis, a confidence score between 0 and 1, and a "
    "concise rationale grounded strictly in the alert text."
)


class AlertTriage(BaseModel):
    severity: Literal["low", "medium", "high", "critical"]
    category: Literal["sql_injection", "hardcoded_secret", "broken_auth", "benign"]
    needs_escalation: bool
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str


def model_label(model: Model | str) -> str:
    if isinstance(model, str):
        return model
    return getattr(model, "model_name", type(model).__name__)


def build_triage_agent(model: Model | str) -> Agent[None, AlertTriage]:
    """Build a triage agent decoupled from any single LLM vendor.

    Examples of `model`:
      - "openai:gpt-4o-mini"
      - "anthropic:claude-sonnet-4-5"
      - "google-gla:gemini-2.5-flash"
      - "ollama:gemma4:latest"
      - "test" (built-in Pydantic AI TestModel for offline checks)
    """
    return Agent(
        model,
        output_type=AlertTriage,
        instructions=TRIAGE_INSTRUCTIONS,
    )


def triage_alert_with_metrics(
    alert: str,
    *,
    model: Model | str,
    pricing: ModelPricing | None = None,
    log_path: Path | str | None = None,
) -> tuple[AlertTriage, CallMetrics]:
    """Classify an alert and automatically capture token cost and latency metrics."""
    agent = build_triage_agent(model)
    start = time.monotonic()
    result = agent.run_sync(alert)
    latency_ms = (time.monotonic() - start) * 1000.0

    usage = result.usage
    metrics = build_call_metrics(
        model=model_label(model),
        input_tokens=int(usage.input_tokens or 0),
        output_tokens=int(usage.output_tokens or 0),
        latency_ms=latency_ms,
        usage_cost=float(usage.cost) if usage.cost is not None else None,
        pricing=pricing,
    )
    log_call_metrics(metrics, log_path=log_path)
    return result.output, metrics


def triage_alert(
    alert: str,
    *,
    model: Model | str,
    pricing: ModelPricing | None = None,
    log_path: Path | str | None = None,
) -> AlertTriage:
    """Classify a single alert using the specified model backend."""
    triage, _ = triage_alert_with_metrics(
        alert,
        model=model,
        pricing=pricing,
        log_path=log_path,
    )
    return triage


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Classify a cyber/code alert with a swappable Pydantic AI model."
    )
    parser.add_argument(
        "--model",
        default=os.getenv("TRIAGE_MODEL", "test"),
        help="Model identifier (e.g. openai:gpt-4o-mini, anthropic:..., ollama:..., test)",
    )
    parser.add_argument(
        "--alert",
        required=True,
        help="Alert or log message to triage",
    )
    parser.add_argument(
        "--log-file",
        default=None,
        help="Optional JSONL file to append call metrics (or set TRIAGE_METRICS_LOG)",
    )
    parser.add_argument(
        "--with-metrics",
        action="store_true",
        help="Include latency, token, and cost metrics in the JSON output",
    )
    args = parser.parse_args()

    triage, metrics = triage_alert_with_metrics(
        args.alert,
        model=args.model,
        log_path=args.log_file,
    )
    if args.with_metrics:
        print(json.dumps({"triage": triage.model_dump(), "metrics": metrics.to_dict()}, indent=2))
    else:
        print(triage.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
