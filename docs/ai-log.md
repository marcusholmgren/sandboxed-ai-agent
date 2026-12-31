## Week 1: Build a Verifiable, Sandboxed Execution Loop
- Goal: Ship a Sandboxed AI Agent Runner (a Dockerized Python/FastAPI service that runs an AI-generated patch or script in an isolated, read-only container with network egress disabled and automated test validation before output is accepted).

Daily 15-Minute Actions:

Day 1: Write down the threat model for an AI agent running code in a finance/insurance environment (top 5 blast-radius risks).

Day 2: Create a minimal Dockerfile with a non-root user and drop all Linux capabilities (--cap-drop=ALL).

Day 3: Configure Docker runtime limits (CPU, memory, read-only root filesystem, --network=none).

Day 4: Write a small Python harness using the Apple Container to spin up the container, run a script, and enforce a 10-second timeout.

Day 5: Add a deterministic unit-test gate inside the harness that rejects any output failing assertions.

Day 6: Test it against 3 malicious/broken mock payloads (infinite loop, attempted file write, attempted outbound HTTP call).

Day 7: Push the repo to GitHub with a 1-page architecture README explaining how it enforces verification by design.

## Week 2: Model-Agnostic Routing & Cost-to-Outcome Benchmarking

Day 8: Set up LiteLLM (or a thin OpenAI-compatible router interface) in Python to decouple your code from any single vendor.

Day 9: Pull or spin up a small open-weight model locally via Ollama (e.g., a 3B–8B parameter model) for zero-token-margin triage.

Day 10: Gather 20 synthetic security log entries or vulnerable code snippets (SQL injection, hardcoded secret, broken auth).

Day 11: Write the routing rule: small model scores confidence/severity; only items above a threshold escalate to a frontier API.

Day 12: Add automated cost tracking (compute/token cost per request) and latency logging to every call.

Day 13: Run the 20 snippets through (a) frontier-only vs. (b) routed multi-model and compare detection accuracy and cost.

## Benchmark Comparison (20 Alerts)

| Metric | Frontier-Only (`gemini-3.8-flash`) | Routed (`gemma4` → `gemini-3.8-flash`) | Delta |
|---|---:|---:|---:|
| Frontier API calls | `20` (`100%`) | `9` (`45.0%` escalated) | **−55.0% calls** |
| Category accuracy | `85.0%` (`17/20`) | **`90.0%` (`18/20`)** | **+5.0 pp** |
| Severity accuracy | **`90.0%` (`18/20`)** | `85.0%` (`17/20`) | −5.0 pp |
| Binary detection accuracy | `85.0%` (`17/20`) | **`90.0%` (`18/20`)** | **+5.0 pp** |
| Total cost (USD) | `\$0.028974` | **`\$0.016319`** | **−43.7% cost** |
| Avg cost / alert | `\$0.001449` | **`\$0.000816`** | **−43.7%** |
| Total tokens | `12,216` | `23,673` | +93.8% (local tokens free) |
| Avg latency / alert | **`8,113.5 ms`** | `10,837.5 ms` | +33.6% |

### Key Takeaways
- **43.7% cost savings with equal-or-better detection:** The router kept 11 of 20 alerts local on `gemma4:latest` and cut Gemini calls from `20` to `9` while improving category/detection accuracy from `85%` to `90%` (local `gemma4:latest` flagged `alert-10` as `hardcoded_secret/medium` instead of `benign/low`, which also accounted for the 5 pp dip in severity accuracy).
- **Latency tradeoff:** Routed mode averaged `10.8s` vs `8.1s` because the 9 escalated alerts waited sequentially for *both* local `gemma4:latest` and `gemini-3.8-flash`.
- **Shared misses (both modes):**
  - `alert-05` (slow dynamic `ORDER BY` log — ambiguous without seeing query code, both classified `benign/low`).
  - `alert-07` (`DATABASE_URL` with `<REDACTED_PASSWORD>` — Gemini treated the redacted placeholder as benign even though the router escalated it!).
- **Exact billing:** `google:gemini-3.8-flash` reported exact token costs via Pydantic AI `usage.cost` (`cost_source: "usage"`), and local `ollama:gemma4:latest` used `0.0` (`local_zero`).
