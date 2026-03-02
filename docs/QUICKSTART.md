# Quick Start: From OpenAPI Spec to Running Dark Factory in 5 Minutes

## Prerequisites

- Python 3.11+
- Docker (optional, for running target services)
- An OpenAPI 3.x spec for your API (YAML or JSON)

## Step 1: Install Dark Factory

```bash
cd darkfactory
pip install -e .
```

## Step 2: Scaffold Your Project

```bash
darkfactory init \
  --openapi path/to/your-api.yaml \
  --name my-api \
  --display-name "My API" \
  --base-url http://localhost:8080 \
  --output ./my-api-factory
```

This generates:

```
my-api-factory/
├── factory.yaml
├── spec/
│   ├── system.md
│   ├── invariants.md
│   ├── acceptance.md
│   ├── contract.yaml
│   ├── test_agent_prompt.md
│   ├── triage_agent_prompt.md
│   └── coder_agent_prompt.md
├── inputs/
│   └── scenario_pack.defaults.json
├── docker/
│   └── docker-compose.yml
├── baselines/
└── runs/
```

## Step 3: Review Generated Files

- **`factory.yaml`** — Project configuration. Adjust `base_url`, `health_path`, and `signature_fields` for your domain.
- **`inputs/scenario_pack.defaults.json`** — Auto-generated smoke tests. Add more scenarios as needed.
- **`spec/contract.yaml`** — Your OpenAPI spec (copied). This is the source of truth for contract compliance.
- **`docker/docker-compose.yml`** — Skeleton. Fill in your service's image/build.

## Step 4: Start Your API Service

Either run it locally or use docker:

```bash
# If you configured docker-compose.yml:
docker compose -f my-api-factory/docker/docker-compose.yml up -d

# Or run your service however you normally do:
./start-my-api.sh
```

## Step 5: Run the Smoke Tests

```bash
darkfactory run \
  --pack my-api-factory/inputs/scenario_pack.defaults.json \
  --base-url http://localhost:8080
```

You'll see output like:

```
{
  "factory_result": "PASS",
  "scenarios_total": 5,
  "scenarios_passed": 5,
  "scenarios_failed": 0,
  "determinism_verified": false
}

PASS
```

## Step 6: CI Gate Mode

For CI pipelines:

```bash
darkfactory gate --config my-api-factory/factory.yaml
# Exit code: 0 = PASS, 1 = FAIL
```

## Step 7: Autonomous Mode (Optional)

Run the full autonomous loop with an LLM agent:

```bash
darkfactory auto \
  --config my-api-factory/factory.yaml \
  --agent-cmd "claude -p"
```

This will:
1. Start docker services
2. Run test generation loop (LLM generates scenario packs)
3. On failure: triage → patch → rebuild → retest
4. Repeat until all tests pass or max iterations exhausted

## Try the Petstore Example First

Before scaffolding your own project, try the included Petstore example to see Dark Factory in action. The Petstore is a local Python FastAPI app — no Docker required.

```bash
# Install petstore dependencies
pip install -r examples/petstore/requirements.txt

# Start the Petstore API (in a separate terminal)
cd examples/petstore && uvicorn app.main:app --port 8000 --reload

# Run 13 smoke tests
darkfactory run \
  --pack examples/petstore/inputs/scenario_pack.defaults.json \
  --base-url http://localhost:8000

# Run fully autonomous mode with Codex
darkfactory auto \
  --config examples/petstore/factory.yaml \
  --agent-cmd "bash examples/petstore/codex-agent.sh" \
  --skip-docker \
  --test-iterations 1
```

See `examples/petstore/QUICKSTART.md` for a detailed step-by-step guide, or `examples/petstore/README.md` for architecture details.

## What's Next?

- **Add more scenarios**: Write additional scenario packs in `inputs/` for edge cases, error handling, and CRUD flows.
- **Enable determinism testing**: Add `deterministic` or `plan_signature_stable_across_runs` assertions to verify your API produces consistent results.
- **Record baselines**: Run with `--update-baseline` to snapshot current behavior as a regression guard.
- **Customize agent prompts**: Edit `spec/test_agent_prompt.md` to guide the LLM toward your API's specific behaviors.
