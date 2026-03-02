# Petstore Demo — Step-by-Step Guide

Run the full Dark Factory autonomous loop on a local Python Petstore API. Starting from a stub app (all endpoints return 501), the system converges to a fully passing test suite in **2 iterations**.

## Prerequisites

- **Python 3.11+**
- **Dark Factory** installed (`pip install -e .` from the darkfactory root)
- **One of the following LLM CLIs**:
  - **Claude CLI** (`claude -p`) — recommended, no wrapper needed
  - **OpenAI Codex CLI** (`codex` command) — uses included `codex-agent.sh` wrapper
  - Any other CLI that reads a prompt from stdin and writes a response to stdout

## Step 1: Install Petstore Dependencies

```bash
cd examples/petstore
pip install -r requirements.txt
```

This installs FastAPI, Uvicorn, and Pydantic.

## Step 2: Start the API Server

In a **separate terminal**:

```bash
cd examples/petstore
uvicorn app.main:app --port 8000 --reload
```

The `--reload` flag enables auto-reload when Dark Factory writes code changes. Verify it's running:

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

## Step 3: Check Initial State

The app starts with **2 working endpoints** (health + findByStatus) and **15 stubs** returning 501:

```bash
darkfactory run \
  --pack examples/petstore/inputs/scenario_pack.defaults.json \
  --base-url http://localhost:8000
```

**Expected**: 2 pass, ~10 fail.

## Step 4: Run Autonomous Mode

From the **darkfactory root** directory:

```bash
rm -rf examples/petstore/runs/*

# With Claude (recommended)
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --agent-cmd "claude -p" \
  --skip-docker \
  --test-iterations 1

# Or with Codex
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --agent-cmd "bash examples/petstore/codex-agent.sh" \
  --skip-docker \
  --test-iterations 1
```

### What Happens

1. **Iteration 1**: Test agent generates ~38 scenarios → most fail (501). Triage identifies `NOT_IMPLEMENTED`. Coder implements all endpoints in `app/main.py`.
2. **Iteration 2**: Test agent generates ~29 new, deeper scenarios against the now-working API (CRUD lifecycles, error handling, cross-resource flows, invariants). All pass.
3. **Output**: `FACTORY CONVERGED — ALL TESTS PASS`

Typical wall-clock time: **~7 minutes** with Claude, **~4 minutes** with Codex.

### Flags Explained

| Flag | Purpose |
|------|---------|
| `--config` | Path to `factory.yaml` (project configuration) |
| `--agent-cmd` | LLM CLI command (e.g. `claude -p` or `bash codex-agent.sh`) |
| `--skip-docker` | We're running the app locally, not via Docker |
| `--test-iterations 1` | One test generation pass per repair cycle (faster iteration) |

## Step 5: Inspect the Results

After convergence, explore the `runs/` directory:

```
examples/petstore/runs/<timestamp>/
├── fix_1/                          # First repair iteration
│   ├── agent_request.json          # What was sent to the test agent
│   ├── agent_response.json         # Test agent's scenario pack
│   ├── verdicts/                   # Test execution results
│   ├── summary.json                # Pass/fail summary
│   ├── triage_request.md           # Failure report sent to triage
│   ├── triage_response.md          # Triage agent's diagnosis
│   ├── coder_request.md            # Triage + instructions sent to coder
│   └── coder_patch.diff             # Coder's full-file output
├── fix_2/                          # Second iteration (should pass)
│   ├── agent_request.json
│   ├── agent_response.json
│   ├── verdicts/
│   └── summary.json                # factory_result: PASS
```

### Reading the Summary

```bash
cat examples/petstore/runs/*/fix_*/summary.json | python3 -m json.tool
```

Look for:
- `factory_result`: `PASS` or `FAIL`
- `scenarios_passed` / `scenarios_total`: convergence progress

## Step 6: Run Holdout Tests (Optional)

After convergence, validate against the holdout pack (unseen scenarios):

```bash
darkfactory run \
  --pack examples/petstore/inputs/holdout/scenario_pack.holdout.json \
  --base-url http://localhost:8000
```

## Step 7: Reset and Re-run (Optional)

To start from scratch (stub state):

```bash
# Reset main.py to stubs
git checkout examples/petstore/app/main.py

# Clear previous runs
rm -rf examples/petstore/runs/*

# Run again
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --agent-cmd "claude -p" \
  --skip-docker \
  --test-iterations 1
```

## Using a Different LLM

Replace `--agent-cmd` with your LLM CLI:

```bash
# OpenAI Codex (via wrapper script)
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --agent-cmd "bash examples/petstore/codex-agent.sh" \
  --skip-docker

# Mix LLMs per role
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --test-cmd "claude -p" \
  --triage-cmd "claude -p" \
  --coder-cmd "bash examples/petstore/codex-agent.sh" \
  --skip-docker
```

## Troubleshooting

### App Not Running

```
ERROR darkfactory.http Health check failed
```

Make sure `uvicorn app.main:app --port 8000 --reload` is running in another terminal.

### Claude Not Found

```
claude: command not found
```

Install the Claude CLI: see [Anthropic's CLI documentation](https://docs.anthropic.com/en/docs/claude-cli).

### Codex Not Found

```
codex: command not found
```

Install the Codex CLI: `npm install -g @openai/codex` and authenticate.

### Patch Not Applied

```
WARNING darkfactory.repair_loop Target directory does not exist
```

Make sure you're running `darkfactory auto` from the **darkfactory root** directory (not from `examples/petstore/`). The `FILE:` header paths are relative to the git repo root.

### Slow Convergence

If it takes more than 3 iterations, check `runs/<timestamp>/fix_N/coder_patch.diff` to see what the coder is generating. The coder prompt in `spec/coder_agent_prompt.md` can be tuned to improve output quality.
