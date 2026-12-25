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


## Tests

8 unittest cases covering valid output, timeout, wrong exit code, mismatched stdout, missing substring, invalid JSON, mismatched JSON, and custom assertion failures.

```bash
uv run -m unittest discover -s tests -v
```

`test-payloads.py` with the 3 malicious/broken mock payloads (infinite_loop, attempted_file_write, attempted_outbound_http),
```bash
python3 scripts/test-payloads.py
```
