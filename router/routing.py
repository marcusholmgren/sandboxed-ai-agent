#!/usr/bin/env python3
"""Threshold-based routing rule: small model first, frontier model on escalation."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic_ai.models import Model

from router.metrics import CallMetrics, ModelPricing
from router.triage import AlertTriage, model_label, triage_alert_with_metrics

Severity = Literal["low", "medium", "high", "critical"]

SEVERITY_RANK: dict[Severity, int] = {
    "low": 0,
    "medium": 1,
    "high": 2,
    "critical": 3,
}


@dataclass(frozen=True)
class RoutingPolicy:
    """Deterministic escalation thresholds evaluated on the small model's score."""

    min_escalation_severity: Severity = "high"
    min_confidence: float = 0.75
    respect_model_flag: bool = False


@dataclass(frozen=True)
class RoutingDecision:
    alert: str
    initial_model: str
    final_model: str
    escalated: bool
    reason: str
    initial_triage: AlertTriage
    final_triage: AlertTriage
    calls: list[CallMetrics] = field(default_factory=list)
    total_cost_usd: float = 0.0
    total_latency_ms: float = 0.0
    total_tokens: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "alert": self.alert,
            "initial_model": self.initial_model,
            "final_model": self.final_model,
            "escalated": self.escalated,
            "reason": self.reason,
            "initial_triage": self.initial_triage.model_dump(),
            "final_triage": self.final_triage.model_dump(),
            "calls": [c.to_dict() for c in self.calls],
            "total_cost_usd": self.total_cost_usd,
            "total_latency_ms": self.total_latency_ms,
            "total_tokens": self.total_tokens,
        }


def should_escalate(
    triage: AlertTriage,
    policy: RoutingPolicy | None = None,
) -> tuple[bool, str]:
    """Return (escalate, reason) from the small model's severity/confidence score."""
    active_policy = policy or RoutingPolicy()
    reasons: list[str] = []

    if SEVERITY_RANK[triage.severity] >= SEVERITY_RANK[active_policy.min_escalation_severity]:
        reasons.append(
            f"severity={triage.severity} >= {active_policy.min_escalation_severity}"
        )

    if triage.confidence < active_policy.min_confidence:
        reasons.append(
            f"confidence={triage.confidence:.2f} < {active_policy.min_confidence:.2f}"
        )

    if active_policy.respect_model_flag and triage.needs_escalation:
        reasons.append("model flagged needs_escalation=true")

    if reasons:
        return True, "; ".join(reasons)
    return False, "below escalation thresholds"


def route_alert(
    alert: str,
    *,
    small_model: Model | str,
    frontier_model: Model | str,
    policy: RoutingPolicy | None = None,
    pricing_map: dict[str, ModelPricing] | None = None,
    log_path: Path | str | None = None,
) -> RoutingDecision:
    """Triage with `small_model` and escalate to `frontier_model` only if above threshold."""
    active_policy = policy or RoutingPolicy()
    prices = pricing_map or {}
    small_label = model_label(small_model)
    frontier_label = model_label(frontier_model)

    initial_triage, initial_metrics = triage_alert_with_metrics(
        alert,
        model=small_model,
        pricing=prices.get(small_label),
        log_path=log_path,
    )
    calls = [initial_metrics]
    escalate, reason = should_escalate(initial_triage, active_policy)

    if not escalate:
        return RoutingDecision(
            alert=alert,
            initial_model=small_label,
            final_model=small_label,
            escalated=False,
            reason=reason,
            initial_triage=initial_triage,
            final_triage=initial_triage,
            calls=calls,
            total_cost_usd=round(sum(c.cost_usd for c in calls), 8),
            total_latency_ms=round(sum(c.latency_ms for c in calls), 2),
            total_tokens=sum(c.total_tokens for c in calls),
        )

    final_triage, final_metrics = triage_alert_with_metrics(
        alert,
        model=frontier_model,
        pricing=prices.get(frontier_label),
        log_path=log_path,
    )
    calls.append(final_metrics)
    return RoutingDecision(
        alert=alert,
        initial_model=small_label,
        final_model=frontier_label,
        escalated=True,
        reason=reason,
        initial_triage=initial_triage,
        final_triage=final_triage,
        calls=calls,
        total_cost_usd=round(sum(c.cost_usd for c in calls), 8),
        total_latency_ms=round(sum(c.latency_ms for c in calls), 2),
        total_tokens=sum(c.total_tokens for c in calls),
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Route an alert through a small model and escalate only above threshold."
    )
    parser.add_argument(
        "--small-model",
        default=os.getenv("SMALL_TRIAGE_MODEL", "ollama:gemma4:latest"),
        help="Small/local triage model",
    )
    parser.add_argument(
        "--frontier-model",
        default=os.getenv("FRONTIER_TRIAGE_MODEL", "test"),
        help="Frontier escalation model",
    )
    parser.add_argument(
        "--min-severity",
        choices=("low", "medium", "high", "critical"),
        default="high",
        help="Escalate at or above this severity (default: high)",
    )
    parser.add_argument(
        "--min-confidence",
        type=float,
        default=0.75,
        help="Escalate when small-model confidence is below this value (default: 0.75)",
    )
    parser.add_argument(
        "--log-file",
        default=None,
        help="Optional JSONL file to append call metrics (or set TRIAGE_METRICS_LOG)",
    )
    parser.add_argument("--alert", required=True, help="Alert text to route")
    args = parser.parse_args()

    policy = RoutingPolicy(
        min_escalation_severity=args.min_severity,
        min_confidence=args.min_confidence,
    )
    decision = route_alert(
        args.alert,
        small_model=args.small_model,
        frontier_model=args.frontier_model,
        policy=policy,
        log_path=args.log_file,
    )
    print(json.dumps(decision.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
