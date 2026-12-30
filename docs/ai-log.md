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
