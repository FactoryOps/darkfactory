# Petstore Example — Autonomous Development with Dark Factory

This example demonstrates Dark Factory's autonomous test-and-repair loop using a **deliberately incomplete** Python Petstore API. Starting from stub endpoints (all return 501), the system uses an LLM agent to iteratively implement all endpoints until all tests pass.

**Verified**: Converges from stubs to **29/29 passing** scenarios in **2 iterations** with Claude (`claude -p`). Also works with OpenAI Codex via the included wrapper script.

> **Want to run it?** See **[QUICKSTART.md](QUICKSTART.md)** for step-by-step instructions.

## How It Works

1. **Start incomplete** — 17 route stubs, only 2 implemented (health + findByStatus).
2. **Test agent generates scenarios** — Creates scenario packs tailored to the current API state (38 scenarios on first pass).
3. **Runner executes** — Most fail with 501. The triage agent classifies each as `NOT_IMPLEMENTED`.
4. **Coder agent implements** — Generates full-file content for `main.py` with all endpoints implemented.
5. **Test agent adapts** — Sees a working API now, generates deeper behavioral tests (29 scenarios covering CRUD, error handling, cross-resource flows, invariants).
6. **Converge** — All tests pass. `FACTORY CONVERGED — ALL TESTS PASS`.

## Supported LLMs

| Agent | Command | Notes |
|-------|---------|-------|
| **Claude** (recommended) | `claude -p` | Direct stdin/stdout, no wrapper needed |
| **Codex** | `bash codex-agent.sh` | Wrapper script bridges Codex JSON event stream |
| **Any CLI LLM** | custom command | Must read prompt from stdin, write response to stdout |

You can also mix LLMs per role (e.g. Claude for test/triage, Codex for coder).

## What's Included

```
petstore/
├── app/                              # Python API (FastAPI)
│   ├── main.py                       # Route handlers (deliberately incomplete)
│   ├── models.py                     # Pydantic models (complete)
│   └── store.py                      # In-memory data store (complete)
├── requirements.txt                  # Python dependencies
├── codex-agent.sh                    # Codex CLI wrapper script
├── factory.yaml                      # Dark Factory configuration
├── QUICKSTART.md                     # Step-by-step run guide
├── spec/
│   ├── contract.yaml                 # OpenAPI 3.0 spec (Petstore v3)
│   ├── system.md                     # System description + implementation status
│   ├── acceptance.md                 # Acceptance criteria (AC-PET, AC-ORD, AC-USR)
│   ├── invariants.md                 # Must-hold properties (I-01 through I-10)
│   ├── test_agent_prompt.md          # Test generation prompt (with assertion rules)
│   ├── triage_agent_prompt.md        # Triage prompt (TEST_DEFECT classification)
│   └── coder_agent_prompt.md         # Coder prompt (full-file output format)
├── inputs/
│   ├── scenario_pack.defaults.json   # Default smoke + CRUD tests
│   └── holdout/
│       └── scenario_pack.holdout.json # Advanced holdout tests
├── baselines/                        # (created at runtime)
└── runs/                             # (created at runtime — per-iteration artifacts)
```

## Architecture

The app is split so the coder agent primarily modifies `main.py`, but the multi-file protocol supports changes to any file:

| File | Status | Purpose |
|------|--------|---------|
| `app/main.py` | **Incomplete** — primary patch target | FastAPI route handlers |
| `app/models.py` | Complete | Pydantic models (Pet, Order, User, ApiResponse) |
| `app/store.py` | Complete | Thread-safe in-memory CRUD store |

The `store.py` provides all needed methods (`add_pet`, `get_pet`, `place_order`, `create_user`, etc.). Implementing an endpoint means replacing a 501 stub with a few lines that call the appropriate store method and return a JSONResponse.

### Agent Communication

The coder agent outputs full file content using the `FILE:` header protocol:

````
```python
FILE: examples/petstore/app/main.py
<entire file content>
```
````

Multiple files are supported — each in its own fenced code block. See the main Dark Factory README for protocol details.

### Codex Wrapper

`codex-agent.sh` bridges the gap between Dark Factory's stdin/stdout protocol and Codex's JSON event stream:
1. Reads prompt from stdin
2. Calls `codex exec - --json` to run non-interactively
3. Parses concatenated JSON events and extracts the last `agent_message` text

### Triage Intelligence

The triage agent classifies failures into categories that control the repair loop:

| Category | Action |
|----------|--------|
| `NOT_IMPLEMENTED` | Coder agent implements the endpoint |
| `CONTRACT_VIOLATION` | Coder agent fixes the response format |
| `TEST_DEFECT` | **Coder step is skipped** — only the test agent can fix bad assertions |

This prevents the coder from wasting iterations on test-agent bugs.

## Initially Implemented (Stubs)

| Endpoint | Status |
|----------|--------|
| `GET /health` | ✅ Implemented |
| `GET /api/v3/pet/findByStatus` | ✅ Implemented |
| All other 15 endpoints | ❌ Returns 501 (stub) |

After convergence, all 17 endpoints are fully implemented by the coder agent.

## Quick Commands

```bash
# Run smoke tests only
darkfactory run \
  --pack examples/petstore/inputs/scenario_pack.defaults.json \
  --base-url http://localhost:8000

# Run fully autonomous with Claude
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --agent-cmd "claude -p" \
  --skip-docker --test-iterations 1

# Run fully autonomous with Codex
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --agent-cmd "bash examples/petstore/codex-agent.sh" \
  --skip-docker --test-iterations 1

# Run holdout tests (after convergence)
darkfactory run \
  --pack examples/petstore/inputs/holdout/scenario_pack.holdout.json \
  --base-url http://localhost:8000

# Reset to stubs and re-run
git checkout examples/petstore/app/main.py
rm -rf examples/petstore/runs/*
```
