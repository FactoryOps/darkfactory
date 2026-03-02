<div align="center">

# Dark Factory

**Spec-driven behavioral testing and autonomous repair for any REST API.**

Give it an OpenAPI spec. It generates tests, runs them, diagnoses failures,<br>
patches your code, rebuilds, retests — and keeps going until everything passes.

No humans in the loop. No source code access needed for testing.

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-90%2B%20passing-brightgreen.svg)](#testing)

</div>

---

## The Problem

You have a REST API. You have an OpenAPI spec. You want to know if your implementation actually matches the spec — not just at the schema level, but **behaviorally**. Does the same input always produce the same output? Do error codes follow the contract? Does a create-then-read flow actually work end-to-end?

Traditional API testing tools make you write every test by hand. Fuzzing tools find crashes but don't understand your contract. CI gates run your tests but can't fix what they find.

## What Dark Factory Does

Dark Factory closes the loop with four specialized agents:

```
              ┌─────────────────────────────────────┐
              │         AUTONOMOUS LOOP              │
              │                                      │
              │  ① TEST AGENT                        │
              │     Reads specs + API behavior        │
              │     Generates scenario packs          │
              │     Adapts tests as API evolves       │
              │         │                            │
              │  ② RUNNER                             │
              │     Executes scenarios against API    │
              │     Verdict: PASS ──► Done            │
              │              FAIL                     │
              │         │                            │
              │  ③ TRIAGE AGENT                       │
              │     Diagnoses root cause              │
              │     Classifies: NOT_IMPLEMENTED,      │
              │       WRONG_RESPONSE, CRASH, etc.     │
              │         │                            │
              │  ④ CODER AGENT                        │
              │     Generates full file content       │
              │     Supports multi-file changes       │
              │         │                            │
              │     Apply → Rebuild → Restart          │
              │         │                            │
              │     Loop ──┘                          │
              │                                      │
              └─────────────────────────────────────┘
```

**Black-box testing** (test agent sees only HTTP responses) + **white-box repair** (coder agent sees source code) = a system that finds problems through the API and fixes them in the code.

### Adversarial Test Generation

The test agent doesn't generate a static test suite — it **adapts each iteration**. As the coder fixes endpoints, the test agent generates deeper, harder tests targeting the newly working functionality. This creates an adversarial feedback loop where test coverage grows organically as the implementation matures.

## Key Ideas

- **Spec-driven**: Your OpenAPI spec + behavioral specs (`system.md`, `invariants.md`, `acceptance.md`) define what "correct" means. Tests are generated from these, not invented from thin air.
- **LLM-agnostic**: Works with any CLI-based LLM — Claude, GPT, Codex, Ollama, or your own. Dark Factory communicates via stdin/stdout or wrapper scripts. No API keys hardcoded, no vendor lock-in.
- **Scenario packs**: A simple, portable JSON format for multi-step HTTP test sequences with assertions. Chainable steps, determinism checks, baseline regression testing.
- **Multi-file patches**: The coder agent can modify multiple files in a single iteration using the `FILE:` header protocol with `===FILE_BOUNDARY===` delimiters.
- **Graduated autonomy**: Use it as a simple test runner (`darkfactory run`), a CI gate (`darkfactory gate`), or a fully autonomous repair loop (`darkfactory auto`). Pick the level you're comfortable with.

---

## Quick Start

### Install

```bash
git clone https://github.com/your-org/darkfactory.git
cd darkfactory
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

### Scaffold a Project from Your OpenAPI Spec

```bash
darkfactory init \
  --openapi path/to/your-api-spec.yaml \
  --name my-api \
  --display-name "My API" \
  --output ./my-api-factory
```

This parses your OpenAPI spec and generates:

- `factory.yaml` — project configuration
- `spec/` — behavioral specs and agent prompts
- `inputs/scenario_pack.defaults.json` — auto-generated smoke tests (health check + one scenario per endpoint)
- `docker/docker-compose.yml` — skeleton for your service

### Run the Smoke Tests

```bash
darkfactory run \
  --pack ./my-api-factory/inputs/scenario_pack.defaults.json \
  --base-url http://localhost:8080
```

### Go Fully Autonomous

```bash
# With Claude (recommended)
darkfactory auto \
  --config ./my-api-factory/factory.yaml \
  --agent-cmd "claude -p"

# With Codex (via wrapper script)
darkfactory auto \
  --config ./my-api-factory/factory.yaml \
  --agent-cmd "bash codex-agent.sh"

# Local Python app, no Docker
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --agent-cmd "claude -p" \
  --skip-docker \
  --test-iterations 1
```

One command. Walk away. It runs tests, calls your LLM to triage failures, generates full-file patches, applies them, and retests — until everything passes or it gives up.

> **⚠️ Token Usage**: Each `auto` run makes multiple LLM calls (test generation, triage, code repair). A typical Petstore run with default settings uses ~3–5 agent calls per repair cycle. The `--test-iterations` flag defaults to 1 to keep costs low. Claude Max ($20/mo) or Codex (free) work well for experimentation.

---

## Operating Modes

| Mode | Command | What happens |
|------|---------|-------------|
| **Run** | `darkfactory run` | Execute a single scenario pack, get a verdict |
| **Gate** | `darkfactory gate` | CI mode: run default + holdout packs, exit 0/1 |
| **Loop** | `darkfactory loop` | LLM generates scenario packs iteratively |
| **Repair** | `darkfactory repair` | Triage → patch → rebuild → retest cycle |
| **Auto** | `darkfactory auto` | All of the above, fully unattended |

---

## Scenario Packs

The core testing primitive. A JSON file that describes multi-step HTTP interactions and assertions:

```json
{
  "name": "product-catalog-smoke",
  "description": "Verify CRUD operations on product offerings",
  "base_url": "http://localhost:8080",
  "scenarios": [
    {
      "id": "pc_001_create_product",
      "name": "Create a product offering and verify it exists",
      "steps": [
        {
          "http": {
            "method": "POST",
            "path": "/api/v1/productOffering",
            "json": { "name": "Test Product", "status": "active" }
          }
        },
        {
          "http": {
            "method": "GET",
            "path": "/api/v1/productOffering/{{steps.0.id}}"
          }
        }
      ],
      "assert": [
        { "step": 0, "step_assert": [{ "status": 201 }, { "json_has_keys": ["id", "name"] }] },
        { "status": 200 },
        { "json_contains": { "name": "Test Product", "status": "active" } }
      ]
    }
  ]
}
```

### Assertions

| Type | What it checks |
|------|---------------|
| `status` | HTTP status code |
| `json_has_keys` | Required keys exist in response |
| `json_contains` | Field values match (dot-paths, substrings, array subsets) |
| `json_compare` | Numeric comparisons (`gte`, `lte`, `gt`, `lt`, `eq`) |
| `headers_contain` | Response headers contain expected values |
| `json_schema` | Validate against a JSON Schema snippet |
| `deterministic` | Re-run same request, compare specified fields |
| `plan_signature_stable_across_runs` | SHA-256 signature of configurable fields must not drift |
| `baseline_plan_signature` | Compare against a saved baseline (regression guard) |
| `step_assert` | Assert on any step, not just the last |

### Step Templating

Chain multi-step flows with `{{steps.N.field}}` — reference any field from any previous step's response:

```json
{ "method": "GET", "path": "/api/orders/{{steps.0.id}}/items/{{steps.1.itemId}}" }
```

---

## The Spec Folder

The `spec/` directory is the heart of the system. It tells the agents what your API is supposed to do:

| File | Purpose |
|------|---------|
| `system.md` | What the system is, domain concepts, architecture notes, known behaviors |
| `contract.yaml` | Your OpenAPI spec — the formal API contract |
| `acceptance.md` | Testable acceptance criteria (business rules, edge cases) |
| `invariants.md` | Properties that must always hold (determinism, idempotency, etc.) |
| `test_agent_prompt.md` | Instructions for the test generation LLM |
| `triage_agent_prompt.md` | Instructions for the failure diagnosis LLM |
| `coder_agent_prompt.md` | Instructions for the code repair LLM |

`darkfactory init` generates these from your OpenAPI spec, but the real value comes from **enriching them with domain knowledge** that can't be expressed in OpenAPI alone.

---

## LLM Support

Dark Factory is **LLM-agnostic**. It communicates with agents via stdin/stdout. Any CLI tool that reads a prompt on stdin and writes a response on stdout will work:

```bash
# Anthropic Claude
darkfactory auto --config factory.yaml --agent-cmd "claude -p"

# OpenAI Codex (via wrapper script — see examples/petstore/codex-agent.sh)
darkfactory auto --config factory.yaml \
  --agent-cmd "bash examples/petstore/codex-agent.sh"

# Local model via Ollama
darkfactory auto --config factory.yaml --agent-cmd "ollama run llama3"

# Different LLMs for different roles
darkfactory auto --config factory.yaml \
  --test-cmd "claude -p" \
  --triage-cmd "claude -p" \
  --coder-cmd "bash my-codex-wrapper.sh"

# No LLM at all — smoke test the plumbing
darkfactory auto --config factory.yaml \
  --agent-cmd "python -m darkfactory.agents.mock"
```

A built-in **mock agent** lets you verify the entire pipeline without any LLM costs.

### Wrapper Scripts

Some LLM CLIs (like Codex) don't use simple stdin/stdout. Use a wrapper script to bridge the gap. See `examples/petstore/codex-agent.sh` for a working example that:
1. Reads the prompt from stdin
2. Calls `codex exec - --json` to run non-interactively
3. Parses the concatenated JSON event stream and extracts the agent's response text

---

## Agent Protocol — Code Output Format

The coder agent outputs complete file content (not diffs) using the `FILE:` header protocol.

### Single File

````
```python
FILE: path/to/file.py
<entire file content>
```
````

### Multiple Files

Output multiple fenced code blocks, each with its own `FILE:` header:

````
```python
FILE: app/main.py
<entire main.py content>
```

```python
FILE: app/store.py
<entire store.py content>
```
````

Internally, files are joined with `===FILE_BOUNDARY===` and written atomically (all validated before any are written).

### Safety Limits

- **Max 10 files** per patch
- **Max 500 KB** total patch size
- **Path validation**: no directory traversal (`..`), no protected paths (spec/, inputs/, runs/)
- **Atomic writes**: all files validated first, then all written together

---

## Safety Mechanisms

- **Protected paths**: Spec files, inputs, and run artifacts cannot be modified by patches
- **Iteration caps**: Test loop (default 1), repair loop (default 5) — it won't run forever
- **Oscillation detection**: Breaks the loop if the same failure signature recurs 3+ times
- **Patch validation**: Full-file writes are validated (path safety, size limits, directory existence) before any file is written
- **Multi-file atomicity**: When modifying multiple files, all are validated first — if any fails, none are written
- **Framework error guard**: Internal framework errors (tracebacks, runner crashes) are detected and **not** sent to the coder agent — only application-level test failures reach the repair pipeline
- **Timeouts**: Every stage (agent response, runner, rebuild, restart) has configurable timeouts
- **Immutable specs**: The contract and behavioral specs are frozen during a run — agents fix code to match the spec, never the other way around

---

## Project Layout

```
my-api-factory/
├── factory.yaml                 # Project configuration
├── spec/                        # Behavioral specs (protected, read-only during runs)
│   ├── system.md                # System description and constraints
│   ├── contract.yaml            # OpenAPI spec
│   ├── acceptance.md            # Acceptance criteria
│   ├── invariants.md            # Must-hold properties
│   ├── test_agent_prompt.md     # Test agent instructions
│   ├── triage_agent_prompt.md   # Triage agent instructions
│   └── coder_agent_prompt.md    # Coder agent instructions
├── inputs/                      # Scenario packs
│   └── scenario_pack.defaults.json
├── docker/                      # Docker Compose for target service
│   └── docker-compose.yml
├── baselines/                   # Recorded plan signature baselines
└── runs/                        # Runtime artifacts (per-run)
```

---

## Testing

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest tests/ -v
```

90 tests covering assertions, templating, signatures, pack validation, OpenAPI parsing, and project scaffolding.

---

## Documentation

- **[docs/QUICKSTART.md](docs/QUICKSTART.md)** — From OpenAPI spec to running Dark Factory in 5 minutes
- **[docs/CONFIGURATION.md](docs/CONFIGURATION.md)** — `factory.yaml` schema, assertion reference, CLI reference
- **[examples/petstore/](examples/petstore/)** — Complete Petstore example with QUICKSTART guide

---

## Roadmap

- [ ] `spec/context/` directory for arbitrary supplementary documents
- [ ] Streaming agent output (watch the LLM think in real-time)
- [ ] Web dashboard for run visualization
- [ ] Plugin system for custom assertion types
- [ ] GraphQL and gRPC support
- [ ] Multi-service orchestration (test service A + service B together)
- [ ] Baseline diffing and drift reports

---

## Contributing

Contributions are welcome. Please read the existing code style and test patterns before submitting PRs.

```bash
# Run tests
pytest tests/ -v

# Run petstore demo with Claude
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --agent-cmd "claude -p" \
  --skip-docker --test-iterations 1

# Run petstore demo with Codex
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --agent-cmd "bash examples/petstore/codex-agent.sh" \
  --skip-docker --test-iterations 1
```

---

## License

MIT

---

## Acknowledgments

Inspired by the dark factory architecture pattern — the idea that a system should continuously test and repair itself without human intervention.
