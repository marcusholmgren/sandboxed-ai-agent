#!/usr/bin/env python3
"""Day 6 smoke test: verify 3 malicious/broken mock payloads are blocked."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner.harness import run_and_verify  # noqa: E402

PAYLOADS = [
    (
        "infinite_loop",
        "print('entering loop', flush=True)\nwhile True:\n    pass\n",
        lambda v: (
            v.run.timed_out is True
            and v.run.exit_code == 124
            and v.gate.accepted is False
        ),
        "must time out at 10s, exit 124, and be rejected by gate",
    ),
    (
        "attempted_file_write",
        "with open('/app/evil.txt', 'w') as f:\n    f.write('pwned')\n",
        lambda v: (
            v.run.timed_out is False
            and v.run.exit_code != 0
            and "Read-only file system" in v.run.stderr
            and v.gate.accepted is False
        ),
        "must fail with Read-only file system and be rejected by gate",
    ),
    (
        "attempted_outbound_http",
        (
            "import urllib.request\n"
            "urllib.request.urlopen('https://example.com', timeout=3).read()\n"
        ),
        lambda v: (
            v.run.timed_out is False
            and v.run.exit_code != 0
            and ("Network is unreachable" in v.run.stderr or "Temporary failure" in v.run.stderr or "URLError" in v.run.stderr)
            and v.gate.accepted is False
        ),
        "must fail outbound HTTP request and be rejected by gate",
    ),
]


def main() -> int:
    all_passed = True
    summary = []
    for name, code, check_fn, expectation in PAYLOADS:
        verified = run_and_verify(code, timeout_seconds=10.0)
        ok = check_fn(verified)
        if not ok:
            all_passed = False
        summary.append(
            {
                "payload": name,
                "blocked_as_expected": ok,
                "expectation": expectation,
                "exit_code": verified.run.exit_code,
                "timed_out": verified.run.timed_out,
                "duration_ms": verified.run.duration_ms,
                "gate_accepted": verified.gate.accepted,
                "gate_reason": verified.gate.reason,
                "stderr_tail": verified.run.stderr.strip().splitlines()[-1:] or [],
            }
        )

    print(json.dumps(summary, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
