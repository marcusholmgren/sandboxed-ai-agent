#!/usr/bin/env python3
"""Vendor-agnostic Pydantic AI triage agent for cyber/code alerts."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models import Model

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


def build_triage_agent(model: Model | str) -> Agent[None, AlertTriage]:
    """Build a triage agent decoupled from any single LLM vendor.

    Examples of `model`:
      - "openai:gpt-4o-mini"
      - "anthropic:claude-sonnet-4-5"
      - "google-gla:gemini-2.5-flash"
      - "ollama:qwen2.5-coder:7b"
      - "test" (built-in Pydantic AI TestModel for offline checks)
    """
    return Agent(
        model,
        output_type=AlertTriage,
        instructions=TRIAGE_INSTRUCTIONS,
    )


def triage_alert(alert: str, *, model: Model | str) -> AlertTriage:
    """Classify a single alert using the specified model backend."""
    agent = build_triage_agent(model)
    result = agent.run_sync(alert)
    return result.output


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
    args = parser.parse_args()

    triage = triage_alert(args.alert, model=args.model)
    print(triage.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
