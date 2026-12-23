# Sandboxed AI Agent




## Usage


Run default image command
```bash
./scripts/run-sandbox.sh
```

Run a custom command inside the sandbox
```bash
./scripts/run-sandbox.sh python3 -c "print('hello from sandbox')"
```

Override limits or image
```bash
CPUS=2 MEMORY=512M IMAGE=sandbox-agent:day2 ./scripts/run-sandbox.sh
```

### Harness

Run inline Python code (10s default timeout)
```bash
uv run runner/harness.py -c "import os; print('ok', os.getuid())"
```

Run a Python file with a custom timeout
```bash
uv run runner/harness.py path/to/script.py --timeout 5
```
