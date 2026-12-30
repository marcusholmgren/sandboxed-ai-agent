"""Unit tests for automated cost tracking and latency logging."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pydantic_ai.models.test import TestModel

from router.metrics import ModelPricing, compute_cost_usd
from router.routing import route_alert
from router.triage import triage_alert_with_metrics


class TestMetricsTracking(unittest.TestCase):
    def test_override_pricing_calculates_exact_cost(self) -> None:
        cost, source = compute_cost_usd(
            "ollama:gemma4:latest",
            input_tokens=1_000,
            output_tokens=500,
            pricing=ModelPricing(input_per_1m_usd=0.20, output_per_1m_usd=0.80),
        )
        self.assertEqual(source, "override")
        self.assertAlmostEqual(cost, 0.0006, places=8)

    def test_usage_cost_takes_precedence_over_local_zero(self) -> None:
        cost, source = compute_cost_usd(
            "openai:gpt-4o-mini",
            input_tokens=100,
            output_tokens=50,
            usage_cost=0.00125,
        )
        self.assertEqual(source, "usage")
        self.assertAlmostEqual(cost, 0.00125, places=8)

    def test_local_ollama_and_test_models_default_to_zero(self) -> None:
        self.assertEqual(compute_cost_usd("ollama:gemma4:latest", 500, 100), (0.0, "local_zero"))
        self.assertEqual(compute_cost_usd("test", 500, 100), (0.0, "local_zero"))

    def test_triage_logs_jsonl_metrics(self) -> None:
        model = TestModel(
            custom_output_args={
                "severity": "low",
                "category": "benign",
                "needs_escalation": False,
                "confidence": 0.95,
                "rationale": "Routine check.",
            }
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "nested" / "metrics.jsonl"
            triage, metrics = triage_alert_with_metrics(
                "GET /health 200 OK",
                model=model,
                log_path=log_file,
            )
            self.assertEqual(triage.category, "benign")
            self.assertGreaterEqual(metrics.latency_ms, 0.0)
            self.assertEqual(metrics.total_tokens, metrics.input_tokens + metrics.output_tokens)

            lines = log_file.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 1)
            record = json.loads(lines[0])
            self.assertEqual(record["model"], metrics.model)
            self.assertEqual(record["cost_source"], metrics.cost_source)

    def test_route_alert_aggregates_call_metrics(self) -> None:
        small = TestModel(
            custom_output_args={
                "severity": "high",
                "category": "sql_injection",
                "needs_escalation": True,
                "confidence": 0.9,
                "rationale": "Unsafe query.",
            }
        )
        frontier = TestModel(
            custom_output_args={
                "severity": "critical",
                "category": "sql_injection",
                "needs_escalation": True,
                "confidence": 0.99,
                "rationale": "Confirmed SQL injection.",
            }
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "routing_metrics.jsonl"
            decision = route_alert(
                "f\"SELECT * FROM claims WHERE id = '{claim_id}'\"",
                small_model=small,
                frontier_model=frontier,
                log_path=log_file,
            )
            self.assertEqual(len(decision.calls), 2)
            self.assertEqual(
                decision.total_tokens,
                sum(c.total_tokens for c in decision.calls),
            )
            self.assertAlmostEqual(
                decision.total_latency_ms,
                sum(c.latency_ms for c in decision.calls),
                places=2,
            )
            lines = log_file.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 2)


if __name__ == "__main__":
    unittest.main()
