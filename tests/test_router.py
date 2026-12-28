"""Unit tests for the vendor-agnostic Pydantic AI triage module."""

from __future__ import annotations

import unittest

from pydantic_ai.models.test import TestModel

from router.triage import AlertTriage, build_triage_agent, triage_alert


class TestTriageRouter(unittest.TestCase):
    def test_returns_validated_alert_triage_with_test_model(self) -> None:
        model = TestModel(
            custom_output_args={
                "severity": "high",
                "category": "sql_injection",
                "needs_escalation": True,
                "confidence": 0.92,
                "rationale": "Unsanitized user input concatenated into SQL query.",
            }
        )
        triage = triage_alert(
            "ALERT: SQL query built via f-string in /api/claims",
            model=model,
        )
        self.assertIsInstance(triage, AlertTriage)
        self.assertEqual(triage.severity, "high")
        self.assertEqual(triage.category, "sql_injection")
        self.assertTrue(triage.needs_escalation)
        self.assertAlmostEqual(triage.confidence, 0.92)

    def test_swapping_models_requires_no_logic_change(self) -> None:
        cheap_model = TestModel(
            custom_output_args={
                "severity": "low",
                "category": "benign",
                "needs_escalation": False,
                "confidence": 0.95,
                "rationale": "Routine health check log.",
            }
        )
        frontier_model = TestModel(
            custom_output_args={
                "severity": "critical",
                "category": "broken_auth",
                "needs_escalation": True,
                "confidence": 0.88,
                "rationale": "Token signature check skipped on admin route.",
            }
        )

        cheap_result = build_triage_agent(cheap_model).run_sync("GET /health 200 OK").output
        frontier_result = build_triage_agent(frontier_model).run_sync(
            "JWT alg=none accepted on /admin"
        ).output

        self.assertFalse(cheap_result.needs_escalation)
        self.assertTrue(frontier_result.needs_escalation)
        self.assertEqual(frontier_result.severity, "critical")

    def test_string_test_model_alias_works(self) -> None:
        triage = triage_alert("Suspicious outbound DNS query", model="test")
        self.assertIsInstance(triage, AlertTriage)
        self.assertIn(triage.severity, ("low", "medium", "high", "critical"))
        self.assertIn(
            triage.category,
            ("sql_injection", "hardcoded_secret", "broken_auth", "benign"),
        )
        self.assertGreaterEqual(triage.confidence, 0.0)
        self.assertLessEqual(triage.confidence, 1.0)


if __name__ == "__main__":
    unittest.main()
