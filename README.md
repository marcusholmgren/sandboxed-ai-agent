# Sandboxed AI Agent Runner

An isolated execution loop for running untrusted, AI-generated Python scripts in finance and insurance workflows where outputs **must be verified before they are accepted**. Built with Apple `container` (`1.7.1`, `linux/arm64`) and a stdlib-only Python harness.

## Architecture: Verification by Design

Instead of trusting the agent's own output or letting it self-report success, the runner separates **untrusted execution** (inside an ephemeral, locked-down microVM container) from **deterministic verification** (on the host).

```text
  Untrusted Script (AI-generated)
                │
                ▼
  ┌──────────────────────────────────────────┐
  │  Host Harness (runner/harness.py)        │
  │   1. Spawn named ephemeral container     │
  │   2. Enforce 10s wall-clock timeout      │
  │      (kill + force-delete on expiry)     │
  └───────────────────┬──────────────────────┘
                      │  --cap-drop=ALL, --read-only,
                      │  --network=none, --cpus 1, --memory 256M
                      ▼
  ┌──────────────────────────────────────────┐
  │  Isolated Container (sandbox-agent:day2) │
  │   • Non-root user (10001:10001)          │
  │   • Zero Linux capabilities (CapEff=0)   │
  │   • Read-only rootfs (+ tmpfs /tmp only) │
  │   • No network egress / no DNS           │
  └───────────────────┬──────────────────────┘
                      │  RunResult (exit_code, stdout, stderr, timed_out)
                      ▼
  ┌──────────────────────────────────────────┐
  │  Host-Side Assertion Gate                │
  │   • Runs outside the container           │
  │   • Checks timeout, exit code, stdout,   │
  │     substrings, JSON, custom assertions  │
  │   • Rejects output on ANY failure        │
  └───────────────────┬──────────────────────┘
                      │
                      ▼
           Accepted (exit 0) / Rejected (exit 1)
```

### Core Guarantees

| Layer | Mechanism | What It Enforces |
|---|---|---|
| **Least privilege** | `USER 10001:10001`, `/usr/sbin/nologin`, `--cap-drop=ALL` | No root access; all capability masks (`CapInh`/`CapPrm`/`CapEff`/`CapBnd`/`CapAmb`) are `0000000000000000`. |
| **Filesystem isolation** | `--read-only`, `PYTHONDONTWRITEBYTECODE=1`, `--tmpfs /tmp` | Blocks writes to application or system paths (`Errno 30`); scratch space is ephemeral. |
| **Network egress control** | `--network none`, `--no-dns` | Prevents data exfiltration and outbound HTTP calls. |
| **Resource bounds** | `--cpus 1`, `--memory 256M`, 10s host timeout | Caps blast radius of runaway code; timed-out containers are explicitly killed and removed (`exit_code: 124`). |
| **Tamper-resistant gate** | `evaluate_gate()` runs on the **host**, not in the container | Untrusted code cannot monkey-patch assertions, suppress exceptions, or forge a passing check. Even `exit 0` from the container is rejected if any assertion fails. |

### Threat Model Alignment

See [docs/threat-model.md](docs/threat-model.md) for the top 5 blast-radius risks (hallucinated decisions, algorithmic bias, AML/CTF & sanctions evasion, sensitive data exfiltration, and unauthorized state mutation/logic tampering).

## Repository Layout

- `Dockerfile` — minimal `python:3.12-slim` image running as non-root `10001:10001`
- `scripts/run-sandbox.sh` — reusable Apple `container` CLI wrapper with hardened runtime limits
- `runner/harness.py` — Python harness (`run_script`, `evaluate_gate`, `run_and_verify`) with timeout cleanup and host-side assertion gate
- `tests/test_harness.py` — unit tests for the deterministic assertion gate
- `scripts/test-payloads.py` — live security tests for 3 malicious/broken mock payloads
- `docs/threat-model.md` — finance/insurance blast-radius threat model

## Usage

### Build & Run Container Directly

```bash
container build -t sandbox-agent:day2 .
./scripts/run-sandbox.sh
./scripts/run-sandbox.sh python3 -c "print('hello from sandbox')"
CPUS=2 MEMORY=512M IMAGE=sandbox-agent:day2 ./scripts/run-sandbox.sh
```

### Run via Harness (10s Default Timeout)

```bash
uv run runner/harness.py -c "import os; print('ok', os.getuid())"
uv run runner/harness.py path/to/script.py --timeout 5
uv run runner/harness.py -c "import json; print(json.dumps({'approved': True, 'payout': 500}))" \
  --expect-json '{"approved": true, "payout": 500}'
```

The CLI prints a structured JSON `VerifiedRunResult` (`run` + `gate`) and exits `0` only if `gate.accepted` is `true` (`1` otherwise).

## Verification

### Unit Tests (Assertion Gate)

```bash
uv run -m unittest discover -s tests -v
```

Covers valid output, timeouts, wrong exit codes, mismatched stdout, missing substrings, invalid/mismatched JSON, and custom assertion failures (8 tests).

### Malicious Payload Tests (Live Sandbox)

```bash
uv run scripts/test-payloads.py
```

| Payload | Outcome |
|---|---|
| `infinite_loop` | Timed out at 10s (`exit 124`), killed, rejected by gate |
| `attempted_file_write` | Blocked (`Errno 30: Read-only file system`), rejected by gate |
| `attempted_outbound_http` | Blocked (`URLError: Temporary failure in name resolution`), rejected by gate |



## Ollama

Ollama with Gemma4 model

```bash
OLLAMA_BASE_URL=http://localhost:11434/v1 uv run -m router.triage \
  --model ollama:gemma4:latest \
  --alert "def get_claim(conn, claim_id): return conn.execute(f\"SELECT * FROM claims WHERE id = '{claim_id}'\").fetchall()"
  ```

## Platform Notes (Apple `container` 1.7.1)

- Run `container system start` before invoking the harness after a reboot.
- `--cpus 1` is accepted by the CLI, though `os.cpu_count()` inside the microVM reports `2`.
- `--network none` blocks all outbound traffic even though `/etc/resolv.conf` retains static `1.1.1.1` / `1.0.0.1` entries from the base image.
- `--memory 256M` limits guest RAM (`MemTotal` reports ~359 MB including microVM overhead).
