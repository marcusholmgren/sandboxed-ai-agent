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


@dataclass
class RunResult:
    container_name: str
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    duration_ms: int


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
    args = parser.parse_args()

    script = args.code if args.code is not None else args.script_path.read_text("utf-8")
    result = run_script(
        script,
        image=args.image,
        cpus=args.cpus,
        memory=args.memory,
        timeout_seconds=args.timeout,
    )
    print(json.dumps(asdict(result), indent=2))
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
