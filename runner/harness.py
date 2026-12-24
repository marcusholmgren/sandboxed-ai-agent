#!/usr/bin/env python3
"""Minimal harness to run a Python script inside an isolated Apple container."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

_UNSET: Any = object()


@dataclass
class RunResult:
    container_name: str
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    duration_ms: int


@dataclass
class GateCheck:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class GateResult:
    accepted: bool
    checks: list[GateCheck]
    reason: str = ""


@dataclass
class VerifiedRunResult:
    run: RunResult
    gate: GateResult


AssertionFn = Callable[[RunResult], Any]


def evaluate_gate(
    result: RunResult,
    assertions: Sequence[AssertionFn] | None = None,
    *,
    expect_exit_code: int = 0,
    expect_stdout: str | None = None,
    expect_stdout_contains: Sequence[str] = (),
    expect_json: Any = _UNSET,
) -> GateResult:
    """Deterministically validate a sandbox RunResult on the host before acceptance."""
    checks: list[GateCheck] = []

    checks.append(
        GateCheck(
            name="not_timed_out",
            passed=not result.timed_out,
            detail="execution timed out" if result.timed_out else "completed within timeout",
        )
    )

    exit_ok = result.exit_code == expect_exit_code
    checks.append(
        GateCheck(
            name="exit_code",
            passed=exit_ok,
            detail=f"expected {expect_exit_code}, got {result.exit_code}",
        )
    )

    if expect_stdout is not None:
        actual = result.stdout.rstrip("\n")
        expected = expect_stdout.rstrip("\n")
        checks.append(
            GateCheck(
                name="expect_stdout",
                passed=actual == expected,
                detail=f"expected {expected!r}, got {actual!r}",
            )
        )

    for idx, needle in enumerate(expect_stdout_contains):
        checks.append(
            GateCheck(
                name=f"expect_contains[{idx}]",
                passed=needle in result.stdout,
                detail=f"missing substring {needle!r}" if needle not in result.stdout else f"found {needle!r}",
            )
        )

    if expect_json is not _UNSET:
        try:
            parsed = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            checks.append(
                GateCheck(
                    name="expect_json",
                    passed=False,
                    detail=f"invalid JSON output: {exc.msg}",
                )
            )
        else:
            json_ok = parsed == expect_json
            checks.append(
                GateCheck(
                    name="expect_json",
                    passed=json_ok,
                    detail=f"expected {expect_json!r}, got {parsed!r}",
                )
            )

    for idx, fn in enumerate(assertions or ()):
        name = getattr(fn, "__name__", f"assertion[{idx}]")
        try:
            outcome = fn(result)
        except AssertionError as exc:
            checks.append(GateCheck(name=name, passed=False, detail=str(exc) or "assertion failed"))
        except Exception as exc:  # noqa: BLE001
            checks.append(GateCheck(name=name, passed=False, detail=f"{type(exc).__name__}: {exc}"))
        else:
            if isinstance(outcome, tuple) and len(outcome) == 2:
                passed, detail = bool(outcome[0]), str(outcome[1])
            elif outcome is None:
                passed, detail = True, "ok"
            else:
                passed, detail = bool(outcome), "ok" if outcome else "returned False"
            checks.append(GateCheck(name=name, passed=passed, detail=detail))

    failed = [c.name for c in checks if not c.passed]
    accepted = len(failed) == 0
    reason = "" if accepted else f"rejected due to failed checks: {', '.join(failed)}"
    return GateResult(accepted=accepted, checks=checks, reason=reason)


def run_and_verify(
    script: str,
    assertions: Sequence[AssertionFn] | None = None,
    *,
    image: str = "sandbox-agent:day2",
    cpus: int = 1,
    memory: str = "256M",
    timeout_seconds: float = 10.0,
    expect_exit_code: int = 0,
    expect_stdout: str | None = None,
    expect_stdout_contains: Sequence[str] = (),
    expect_json: Any = _UNSET,
) -> VerifiedRunResult:
    """Execute script in the sandbox and run the host-side assertion gate."""
    run = run_script(
        script,
        image=image,
        cpus=cpus,
        memory=memory,
        timeout_seconds=timeout_seconds,
    )
    gate = evaluate_gate(
        run,
        assertions=assertions,
        expect_exit_code=expect_exit_code,
        expect_stdout=expect_stdout,
        expect_stdout_contains=expect_stdout_contains,
        expect_json=expect_json,
    )
    return VerifiedRunResult(run=run, gate=gate)


def _cleanup_container(name: str) -> None:
    """Force-stop and remove a named container if it is still lingering."""
    for cmd in (
        ["container", "kill", name],
        ["container", "delete", "--force", name],
    ):
        subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=10,
        )


def _decode_output(data: str | bytes | None) -> str:
    if data is None:
        return ""
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return data


def run_script(
    script: str,
    *,
    image: str = "sandbox-agent:day2",
    cpus: int = 1,
    memory: str = "256M",
    timeout_seconds: float = 10.0,
) -> RunResult:
    """Run Python source code in a hardened Apple container with a hard timeout."""
    name = f"sandbox-run-{uuid.uuid4().hex[:12]}"
    cmd = [
        "container",
        "run",
        "--rm",
        "--progress",
        "none",
        "--name",
        name,
        "--cap-drop=ALL",
        "--cpus",
        str(cpus),
        "--memory",
        memory,
        "--read-only",
        "--tmpfs",
        "/tmp",
        "--network",
        "none",
        "--no-dns",
        image,
        "python3",
        "-c",
        script,
    ]

    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        duration_ms = int((time.monotonic() - start) * 1000)
        return RunResult(
            container_name=name,
            exit_code=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            timed_out=False,
            duration_ms=duration_ms,
        )
    except subprocess.TimeoutExpired as exc:
        _cleanup_container(name)
        duration_ms = int((time.monotonic() - start) * 1000)
        return RunResult(
            container_name=name,
            exit_code=124,
            stdout=_decode_output(exc.stdout),
            stderr=_decode_output(exc.stderr),
            timed_out=True,
            duration_ms=duration_ms,
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run a Python script inside a hardened Apple container."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("script_path", nargs="?", type=Path, help="Path to a .py file")
    source.add_argument("-c", "--code", help="Inline Python code to execute")
    parser.add_argument("--image", default="sandbox-agent:day2", help="Container image")
    parser.add_argument("--cpus", type=int, default=1, help="CPU limit")
    parser.add_argument("--memory", default="256M", help="Memory limit (e.g. 256M)")
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="Execution timeout in seconds (default: 10)",
    )
    parser.add_argument(
        "--expect-exit-code",
        type=int,
        default=0,
        help="Expected container exit code for the gate (default: 0)",
    )
    parser.add_argument(
        "--expect-stdout",
        default=None,
        help="Expected exact stdout (trailing newline ignored)",
    )
    parser.add_argument(
        "--expect-contains",
        action="append",
        default=[],
        help="Substring that must appear in stdout (repeatable)",
    )
    parser.add_argument(
        "--expect-json",
        default=None,
        help="Expected JSON value printed to stdout",
    )
    args = parser.parse_args()

    expect_json: Any = _UNSET
    if args.expect_json is not None:
        try:
            expect_json = json.loads(args.expect_json)
        except json.JSONDecodeError as exc:
            parser.error(f"--expect-json is not valid JSON: {exc.msg}")

    script = args.code if args.code is not None else args.script_path.read_text("utf-8")
    verified = run_and_verify(
        script,
        image=args.image,
        cpus=args.cpus,
        memory=args.memory,
        timeout_seconds=args.timeout,
        expect_exit_code=args.expect_exit_code,
        expect_stdout=args.expect_stdout,
        expect_stdout_contains=args.expect_contains,
        expect_json=expect_json,
    )
    print(json.dumps(asdict(verified), indent=2))
    return 0 if verified.gate.accepted else 1


if __name__ == "__main__":
    sys.exit(main())
