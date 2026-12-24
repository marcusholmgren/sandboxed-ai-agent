"""Unit tests for the deterministic assertion gate in runner.harness."""

from __future__ import annotations

import unittest

from runner.harness import RunResult, evaluate_gate


def _make_result(
    *,
    exit_code: int = 0,
    stdout: str = "",
    stderr: str = "",
    timed_out: bool = False,
) -> RunResult:
    return RunResult(
        container_name="sandbox-run-test",
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        timed_out=timed_out,
        duration_ms=42,
    )


class TestEvaluateGate(unittest.TestCase):
    def test_accepts_valid_output(self) -> None:
        result = _make_result(stdout='{"approved": false, "payout": 0}\n')
        gate = evaluate_gate(
            result,
            expect_stdout_contains=["approved"],
            expect_json={"approved": False, "payout": 0},
        )
        self.assertTrue(gate.accepted)
        self.assertEqual(gate.reason, "")

    def test_rejects_timeout(self) -> None:
        result = _make_result(exit_code=124, timed_out=True)
        gate = evaluate_gate(result)
        self.assertFalse(gate.accepted)
        self.assertIn("not_timed_out", gate.reason)
        self.assertIn("exit_code", gate.reason)

    def test_rejects_wrong_exit_code(self) -> None:
        result = _make_result(exit_code=2, stdout="ok\n")
        gate = evaluate_gate(result, expect_stdout="ok")
        self.assertFalse(gate.accepted)
        self.assertIn("exit_code", gate.reason)

    def test_rejects_mismatched_stdout(self) -> None:
        result = _make_result(stdout="unexpected\n")
        gate = evaluate_gate(result, expect_stdout="expected")
        self.assertFalse(gate.accepted)
        self.assertIn("expect_stdout", gate.reason)

    def test_rejects_missing_substring(self) -> None:
        result = _make_result(stdout="claim reviewed\n")
        gate = evaluate_gate(result, expect_stdout_contains=["claim", "verified"])
        self.assertFalse(gate.accepted)
        self.assertIn("expect_contains[1]", gate.reason)

    def test_rejects_invalid_json(self) -> None:
        result = _make_result(stdout="not json\n")
        gate = evaluate_gate(result, expect_json={"ok": True})
        self.assertFalse(gate.accepted)
        self.assertIn("expect_json", gate.reason)

    def test_rejects_mismatched_json(self) -> None:
        result = _make_result(stdout='{"payout": 99999}\n')
        gate = evaluate_gate(result, expect_json={"payout": 0})
        self.assertFalse(gate.accepted)
        self.assertIn("expect_json", gate.reason)

    def test_custom_assertion_error_rejects(self) -> None:
        def payout_within_cap(res: RunResult) -> None:
            amount = int(res.stdout.strip())
            assert amount <= 1000, f"payout {amount} exceeds cap"

        bad = evaluate_gate(_make_result(stdout="5000\n"), assertions=[payout_within_cap])
        self.assertFalse(bad.accepted)
        self.assertIn("payout_within_cap", bad.reason)
        self.assertEqual(bad.checks[-1].detail, "payout 5000 exceeds cap")

        good = evaluate_gate(_make_result(stdout="500\n"), assertions=[payout_within_cap])
        self.assertTrue(good.accepted)


if __name__ == "__main__":
    unittest.main()
