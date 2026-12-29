"""Unit tests for threshold-based multi-model routing."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from pydantic_ai.models.test import TestModel

from router.routing import RoutingPolicy, route_alert, should_escalate
from router.triage import AlertTriage


def _triage(
    *,
    severity: str = "low",
    category: str = "benign",
    confidence: float = 0.95,
    needs_escalation: bool = False,
) -> AlertTriage:
    return AlertTriage(
        severity=severity,  # type: ignore[arg-type]
        category=category,  # type: ignore[arg-type]
        confidence=confidence,
        needs_escalation=needs_escalation,
        rationale="test",
    )


class TestRoutingRule(unittest.TestCase):
    def test_low_severity_high_confidence_does_not_escalate(self) -> None:
        escalate, reason = should_escalate(_triage(severity="low", confidence=0.95))
        self.assertFalse(escalate)
        self.assertEqual(reason, "below escalation thresholds")

    def test_high_severity_escalates(self) -> None:
        escalate, reason = should_escalate(_triage(severity="high", confidence=0.98))
        self.assertTrue(escalate)
        self.assertIn("severity=high >= high", reason)

    def test_low_confidence_escalates_even_when_low_severity(self) -> None:
        escalate, reason = should_escalate(_triage(severity="low", confidence=0.60))
        self.assertTrue(escalate)
        self.assertIn("confidence=0.60 < 0.75", reason)

    def test_confidence_boundary_is_not_escalated(self) -> None:
        escalate, _ = should_escalate(_triage(severity="medium", confidence=0.75))
        self.assertFalse(escalate)

    def test_custom_policy_medium_severity_escalates(self) -> None:
        policy = RoutingPolicy(min_escalation_severity="medium", min_confidence=0.80)
        escalate, reason = should_escalate(_triage(severity="medium", confidence=0.90), policy)
        self.assertTrue(escalate)
        self.assertIn("severity=medium >= medium", reason)

    def test_respect_model_flag_is_opt_in(self) -> None:
        triage = _triage(severity="low", confidence=0.95, needs_escalation=True)
        self.assertFalse(should_escalate(triage, RoutingPolicy(respect_model_flag=False))[0])
        escalate, reason = should_escalate(triage, RoutingPolicy(respect_model_flag=True))
        self.assertTrue(escalate)
        self.assertIn("needs_escalation", reason)

    def test_route_alert_skips_frontier_when_below_threshold(self) -> None:
        small = TestModel(
            custom_output_args={
                "severity": "low",
                "category": "benign",
                "needs_escalation": False,
                "confidence": 0.96,
                "rationale": "Health check.",
            }
        )
        frontier = TestModel(
            custom_output_args={
                "severity": "critical",
                "category": "broken_auth",
                "needs_escalation": True,
                "confidence": 0.99,
                "rationale": "Should never be called.",
            }
        )
        with patch.object(frontier, "request", wraps=frontier.request) as frontier_spy:
            decision = route_alert(
                "GET /health 200 OK",
                small_model=small,
                frontier_model=frontier,
            )

        self.assertFalse(decision.escalated)
        self.assertEqual(decision.final_triage.category, "benign")
        frontier_spy.assert_not_called()

    def test_route_alert_calls_frontier_when_above_threshold(self) -> None:
        small = TestModel(
            custom_output_args={
                "severity": "high",
                "category": "sql_injection",
                "needs_escalation": True,
                "confidence": 0.91,
                "rationale": "Unparameterized query.",
            }
        )
        frontier = TestModel(
            custom_output_args={
                "severity": "critical",
                "category": "sql_injection",
                "needs_escalation": True,
                "confidence": 0.99,
                "rationale": "Confirmed exploitable SQL injection.",
            }
        )
        decision = route_alert(
            "f\"SELECT * FROM claims WHERE id = '{claim_id}'\"",
            small_model=small,
            frontier_model=frontier,
        )

        self.assertTrue(decision.escalated)
        self.assertEqual(decision.initial_triage.severity, "high")
        self.assertEqual(decision.final_triage.severity, "critical")
        self.assertIn("severity=high >= high", decision.reason)


if __name__ == "__main__":
    unittest.main()
