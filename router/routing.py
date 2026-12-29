#!/usr/bin/env python3
"""Threshold-based routing rule: small model first, frontier model on escalation."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from typing import Literal

from pydantic_ai.models import Model

from router.triage import AlertTriage, build_triage_agent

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

    def to_dict(self) -> dict[str, object]:
        return {
            "alert": self.alert,
            "initial_model": self.initial_model,
            "final_model": self.final_model,
            "escalated": self.escalated,
            "reason": self.reason,
            "initial_triage": self.initial_triage.model_dump(),
            "final_triage": self.final_triage.model_dump(),
        }


def _model_label(model: Model | str) -> str:
    if isinstance(model, str):
        return model
    return getattr(model, "model_name", type(model).__name__)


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
) -> RoutingDecision:
    """Triage with `small_model` and escalate to `frontier_model` only if above threshold."""
    active_policy = policy or RoutingPolicy()
    small_label = _model_label(small_model)
    frontier_label = _model_label(frontier_model)

    initial_triage = build_triage_agent(small_model).run_sync(alert).output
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
        )

    final_triage = build_triage_agent(frontier_model).run_sync(alert).output
    return RoutingDecision(
        alert=alert,
        initial_model=small_label,
        final_model=frontier_label,
        escalated=True,
        reason=reason,
        initial_triage=initial_triage,
        final_triage=final_triage,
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
    )
    print(json.dumps(decision.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
