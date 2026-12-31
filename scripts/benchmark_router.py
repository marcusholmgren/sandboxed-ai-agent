#!/usr/bin/env python3
"""Day 13 benchmark: compare (a) frontier-only vs. (b) routed multi-model on data/alerts.json."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from router.routing import RoutingPolicy, route_alert  # noqa: E402
from router.triage import triage_alert_with_metrics  # noqa: E402

CSV_FIELDS = [
    "mode",
    "alert_id",
    "kind",
    "expected_category",
    "predicted_category",
    "category_correct",
    "expected_severity",
    "predicted_severity",
    "severity_correct",
    "detection_correct",
    "escalated",
    "escalation_reason",
    "initial_model",
    "final_model",
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "cost_usd",
    "cost_sources",
    "latency_ms",
]


def _score_row(
    *,
    mode: str,
    item: dict[str, Any],
    predicted_category: str,
    predicted_severity: str,
    escalated: bool,
    escalation_reason: str,
    initial_model: str,
    final_model: str,
    input_tokens: int,
    output_tokens: int,
    total_tokens: int,
    cost_usd: float,
    cost_sources: str,
    latency_ms: float,
) -> dict[str, Any]:
    expected_cat = item["expected_category"]
    expected_sev = item["expected_severity"]
    return {
        "mode": mode,
        "alert_id": item["id"],
        "kind": item["kind"],
        "expected_category": expected_cat,
        "predicted_category": predicted_category,
        "category_correct": predicted_category == expected_cat,
        "expected_severity": expected_sev,
        "predicted_severity": predicted_severity,
        "severity_correct": predicted_severity == expected_sev,
        "detection_correct": (predicted_category != "benign") == (expected_cat != "benign"),
        "escalated": escalated,
        "escalation_reason": escalation_reason,
        "initial_model": initial_model,
        "final_model": final_model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "cost_usd": round(cost_usd, 8),
        "cost_sources": cost_sources,
        "latency_ms": round(latency_ms, 2),
    }


def _relative_to_root(path: Path) -> str:
    """Return path relative to repo root (forward slashes), or absolute if outside root."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def _summarize(mode: str, rows: list[dict[str, Any]], frontier_model: str) -> dict[str, Any]:
    n = len(rows)
    escalated_count = sum(1 for r in rows if r["escalated"])
    frontier_calls = sum(1 for r in rows if r["final_model"] == frontier_model)
    cat_acc = sum(1 for r in rows if r["category_correct"]) / n if n else 0.0
    sev_acc = sum(1 for r in rows if r["severity_correct"]) / n if n else 0.0
    det_acc = sum(1 for r in rows if r["detection_correct"]) / n if n else 0.0
    total_cost = sum(float(r["cost_usd"]) for r in rows)
    total_latency_ms = sum(float(r["latency_ms"]) for r in rows)
    total_tokens = sum(int(r["total_tokens"]) for r in rows)
    return {
        "mode": mode,
        "alerts": n,
        "escalated_count": escalated_count,
        "escalation_rate_pct": round(escalated_count / n * 100, 1) if n else 0.0,
        "frontier_calls": frontier_calls,
        "category_accuracy_pct": round(cat_acc * 100, 1),
        "severity_accuracy_pct": round(sev_acc * 100, 1),
        "detection_accuracy_pct": round(det_acc * 100, 1),
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_cost, 8),
        "avg_cost_usd": round(total_cost / n, 8) if n else 0.0,
        "total_latency_ms": round(total_latency_ms, 2),
        "avg_latency_ms": round(total_latency_ms / n, 2) if n else 0.0,
    }


def main() -> int:
    load_dotenv(ROOT / ".env")
    os.environ.setdefault("OLLAMA_BASE_URL", "http://localhost:11434/v1")

    parser = argparse.ArgumentParser(
        description="Benchmark frontier-only vs routed multi-model alert triage."
    )
    parser.add_argument("--alerts", type=Path, default=ROOT / "data" / "alerts.json")
    parser.add_argument("--small-model", default="ollama:gemma4:latest")
    parser.add_argument("--frontier-model", default="google:gemini-3.8-flash")
    parser.add_argument(
        "--min-severity",
        choices=("low", "medium", "high", "critical"),
        default="high",
    )
    parser.add_argument("--min-confidence", type=float, default=0.75)
    parser.add_argument("--csv-out", type=Path, default=ROOT / "reports" / "benchmark_results.csv")
    parser.add_argument("--summary-out", type=Path, default=ROOT / "reports" / "benchmark_summary.json")
    parser.add_argument("--log-file", type=Path, default=ROOT / "logs" / "benchmark_metrics.jsonl")
    args = parser.parse_args()

    alerts = json.loads(args.alerts.read_text(encoding="utf-8"))
    policy = RoutingPolicy(
        min_escalation_severity=args.min_severity,
        min_confidence=args.min_confidence,
    )

    frontier_rows: list[dict[str, Any]] = []
    routed_rows: list[dict[str, Any]] = []

    print(f"Running {len(alerts)} alerts through (a) frontier-only: {args.frontier_model}", flush=True)
    for item in alerts:
        triage, metrics = triage_alert_with_metrics(
            item["input"],
            model=args.frontier_model,
            log_path=args.log_file,
        )
        frontier_rows.append(
            _score_row(
                mode="frontier_only",
                item=item,
                predicted_category=triage.category,
                predicted_severity=triage.severity,
                escalated=False,
                escalation_reason="frontier_only",
                initial_model=args.frontier_model,
                final_model=args.frontier_model,
                input_tokens=metrics.input_tokens,
                output_tokens=metrics.output_tokens,
                total_tokens=metrics.total_tokens,
                cost_usd=metrics.cost_usd,
                cost_sources=metrics.cost_source,
                latency_ms=metrics.latency_ms,
            )
        )
        print(
            f"  [frontier] {item['id']} -> {triage.category}/{triage.severity} "
            f"(cat_ok={triage.category == item['expected_category']}, "
            f"${metrics.cost_usd:.6f}, {metrics.latency_ms:.0f}ms)",
            flush=True,
        )

    print(
        f"Running {len(alerts)} alerts through (b) routed: "
        f"{args.small_model} -> {args.frontier_model} "
        f"(min_sev={policy.min_escalation_severity}, min_conf={policy.min_confidence})",
        flush=True,
    )
    for item in alerts:
        decision = route_alert(
            item["input"],
            small_model=args.small_model,
            frontier_model=args.frontier_model,
            policy=policy,
            log_path=args.log_file,
        )
        in_tok = sum(c.input_tokens for c in decision.calls)
        out_tok = sum(c.output_tokens for c in decision.calls)
        sources = ",".join(c.cost_source for c in decision.calls)
        routed_rows.append(
            _score_row(
                mode="routed",
                item=item,
                predicted_category=decision.final_triage.category,
                predicted_severity=decision.final_triage.severity,
                escalated=decision.escalated,
                escalation_reason=decision.reason,
                initial_model=decision.initial_model,
                final_model=decision.final_model,
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=decision.total_tokens,
                cost_usd=decision.total_cost_usd,
                cost_sources=sources,
                latency_ms=decision.total_latency_ms,
            )
        )
        print(
            f"  [routed]   {item['id']} -> {decision.final_triage.category}/{decision.final_triage.severity} "
            f"(escalated={decision.escalated}, cat_ok={decision.final_triage.category == item['expected_category']}, "
            f"${decision.total_cost_usd:.6f}, {decision.total_latency_ms:.0f}ms)",
            flush=True,
        )

    all_rows = frontier_rows + routed_rows
    args.csv_out.parent.mkdir(parents=True, exist_ok=True)
    with args.csv_out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(all_rows)

    frontier_summary = _summarize("frontier_only", frontier_rows, args.frontier_model)
    routed_summary = _summarize("routed", routed_rows, args.frontier_model)

    frontier_cost = frontier_summary["total_cost_usd"]
    savings_pct = (
        round((frontier_cost - routed_summary["total_cost_usd"]) / frontier_cost * 100, 1)
        if frontier_cost > 0
        else 0.0
    )
    summary = {
        "small_model": args.small_model,
        "frontier_model": args.frontier_model,
        "policy": {
            "min_escalation_severity": policy.min_escalation_severity,
            "min_confidence": policy.min_confidence,
        },
        "frontier_only": frontier_summary,
        "routed": routed_summary,
        "cost_savings_pct": savings_pct,
        "csv_path": _relative_to_root(args.csv_out),
        "metrics_log_path": _relative_to_root(args.log_file),
    }

    args.summary_out.parent.mkdir(parents=True, exist_ok=True)
    args.summary_out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print("\n=== SUMMARY ===")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
