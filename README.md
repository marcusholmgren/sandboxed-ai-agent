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
