# Configuration Reference

## `factory.yaml`

The central configuration file for a Dark Factory project. All paths are relative to the directory containing this file.

```yaml
project:
  name: my-api                          # Short name (used in IDs, logs, commits)
  display_name: My API                  # Human-readable name (used in banners)

service:
  base_url: http://localhost:8080       # Target API base URL (supports ${ENV_VAR} syntax)
  health_path: /health                  # Health check endpoint path
  health_timeout: 60                    # Seconds to wait for health check

docker:
  compose_file: docker/docker-compose.yml  # Optional: path to docker-compose file

packs:
  default: inputs/scenario_pack.defaults.json  # Default scenario pack
  holdout: inputs/holdout/pack.json            # Optional: holdout pack for gate mode

spec_dir: spec                          # Directory containing spec files
baselines_dir: baselines                # Directory for saved baselines
runs_dir: runs                          # Directory for runtime artifacts

signature_fields:                       # Fields used for plan_signature assertions
  - id                                  # Customize per your API's domain model
  - name
  - status
```

### Environment Variable Substitution

String values in `factory.yaml` support `${VAR}` and `${VAR:default}` syntax:

```yaml
service:
  base_url: ${MY_API_URL:http://localhost:8080}
```

---

## Scenario Pack Format

### Top-Level Fields

| Field | Required | Description |
|-------|----------|-------------|
| `name` | Yes | Unique pack name |
| `description` | Yes | What this pack tests |
| `base_url` | Yes | Target API base URL |
| `health_path` | No | Health endpoint (default: `/health`) |
| `auth` | No | Authentication config |
| `timeouts` | No | Timeout configuration |
| `retry` | No | Retry configuration |
| `signature_fields` | No | Override signature fields from `factory.yaml` |
| `scenarios` | Yes | Array of scenario objects |

### Auth Config

```json
{
  "auth": {
    "header": "Authorization",
    "key_env": "MY_API_KEY"
  }
}
```

The runner reads the API key from the environment variable specified in `key_env` and sends it as the specified header on every request.

### Timeout Config

```json
{
  "timeouts": {
    "health_check_seconds": 30,
    "request_seconds": 10,
    "scenario_seconds": 60
  }
}
```

### Retry Config

```json
{
  "retry": {
    "max_attempts": 3,
    "backoff_ms": 1000
  }
}
```

---

## Scenario Object

| Field | Required | Description |
|-------|----------|-------------|
| `id` | Yes | Unique scenario identifier |
| `name` | Yes | Human-readable description |
| `steps` | Yes | Array of step objects |
| `assert` | Yes | Array of assertion objects |

### Step Types

**HTTP Step:**
```json
{
  "http": {
    "method": "GET",
    "path": "/api/resources",
    "headers": { "Accept": "application/json" },
    "json": { "name": "test" }
  }
}
```

**Sleep Step:**
```json
{
  "sleep_ms": 1000
}
```

### Per-Request Headers

Each HTTP step can include a `headers` object. These are merged with the global auth header (per-step headers take precedence).

### Step Templating

Reference previous step responses using `{{steps.N.field}}`:

```json
{
  "steps": [
    { "http": { "method": "POST", "path": "/api/items", "json": {"name": "test"} } },
    { "http": { "method": "GET", "path": "/api/items/{{steps.0.json.id}}" } }
  ]
}
```

The `json.` prefix accesses the response JSON body. Supports nested paths: `{{steps.0.json.data.nested.field}}`

Other accessible fields:
- `{{steps.0.json.field}}` — JSON response body field
- `{{steps.0.status_code}}` — HTTP status code
- `{{steps.0.body_text}}` — Raw response body text

---

## Assertion Types

### `status`

Assert the HTTP status code of the response.

```json
{ "status": 200 }
```

### `json_has_keys`

Assert that the response JSON object contains the listed keys.

```json
{ "json_has_keys": ["id", "name", "createdAt"] }
```

### `json_contains`

Assert that response fields match expected values. Supports:
- **Dotted paths**: `"data.user.name"` resolves nested fields
- **String matching**: substring match (expected must be contained in actual)
- **Array matching**: subset match (all expected elements must be in actual)
- **Other types**: exact equality

```json
{ "json_contains": { "status": "active", "data.type": "product" } }
```

### `json_compare`

Numeric comparisons on response fields. Operators: `gte`, `lte`, `gt`, `lt`, `eq`.

```json
{ "json_compare": { "total": { "gte": 1 }, "duration_ms": { "lte": 5000 } } }
```

### `headers_contain`

Assert that response headers contain expected substrings. Case-insensitive header name matching.

```json
{ "headers_contain": { "Content-Type": "application/json" } }
```

### `json_schema`

Validate the response body against a JSON Schema snippet.

```json
{
  "json_schema": {
    "type": "object",
    "required": ["id", "name"],
    "properties": {
      "id": { "type": "string" },
      "name": { "type": "string" }
    }
  }
}
```

### `deterministic`

Re-run the last HTTP step and compare specified fields between the two runs. Fields default to the pack's `signature_fields` (configured in `factory.yaml`).

```json
{ "deterministic": { "compare": ["id", "name", "status"] } }
```

### `plan_signature_stable_across_runs`

Compute a SHA-256 signature from the configured `signature_fields` and verify it matches between two runs.

```json
{ "plan_signature_stable_across_runs": true }
```

### `baseline_plan_signature`

Compare the plan signature against a previously recorded baseline. Run with `--update-baseline` to record.

```json
{ "baseline_plan_signature": true }
```

### `step_assert` (Step-Scoped Assertions)

Assert on a specific step's response (not just the last step):

```json
{
  "step": 0,
  "step_assert": [
    { "status": 201 },
    { "json_has_keys": ["id"] }
  ]
}
```

---

## CLI Reference

### `darkfactory init`

Scaffold a new project from an OpenAPI spec.

```bash
darkfactory init --openapi spec.yaml --name my-api --output ./my-api-factory
```

| Flag | Required | Description |
|------|----------|-------------|
| `--openapi` | Yes | Path to OpenAPI 3.x spec |
| `--name` | Yes | Project short name |
| `--display-name` | No | Human-readable name (defaults to `--name`) |
| `--base-url` | No | Override base URL from spec |
| `--health-path` | No | Health endpoint path (default: `/health`) |
| `--output` | No | Output directory (default: `.`) |

### `darkfactory run`

Run a single scenario pack.

```bash
darkfactory run --pack pack.json --base-url http://localhost:8080
```

| Flag | Required | Description |
|------|----------|-------------|
| `--pack` | Yes | Path to scenario pack JSON |
| `--base-url` | No | Override base URL from pack |
| `--health-path` | No | Override health check endpoint path |
| `--verdict-path` | No | Path to write verdict JSON |
| `--baseline-path` | No | Path to baseline JSON |
| `--update-baseline` | No | Record/update baseline signatures |

### `darkfactory gate`

CI gate mode — run default (and optionally holdout) packs, exit pass/fail.

```bash
darkfactory gate --config factory.yaml --holdout --update-baseline
```

| Flag | Required | Default | Description |
|------|----------|---------|-------------|
| `--config` | No | `factory.yaml` | Path to `factory.yaml` |
| `--holdout / --no-holdout` | No | `--no-holdout` | Also run holdout pack |
| `--update-baseline` | No | off | Record/update baseline plan signatures |

### `darkfactory loop`

Test generation loop — iteratively generate and run scenario packs via an LLM agent.

```bash
darkfactory loop --config factory.yaml --iterations 10
```

| Flag | Required | Default | Description |
|------|----------|---------|-------------|
| `--config` | No | `factory.yaml` | Path to `factory.yaml` |
| `--iterations` | No | `10` | Max test generation iterations |
| `--base-url` | No | from config | Override base URL |
| `--agent-timeout` | No | `1800` | Seconds to wait for agent response |
| `--update-baseline` | No | off | Record/update baseline plan signatures |

### `darkfactory repair`

Repair loop — triage failures, generate patches, apply, rebuild, retest until pass or exhausted.

```bash
darkfactory repair --config factory.yaml --max-fix-iterations 5
```

| Flag | Required | Default | Description |
|------|----------|---------|-------------|
| `--config` | No | `factory.yaml` | Path to `factory.yaml` |
| `--max-fix-iterations` | No | `5` | Max repair cycles |
| `--test-iterations` | No | `10` | Max test iterations per repair cycle |
| `--base-url` | No | from config | Override base URL |
| `--agent-timeout` | No | `1800` | Seconds to wait for test agent response |
| `--triage-timeout` | No | `1200` | Seconds to wait for triage agent response |
| `--patch-timeout` | No | `1800` | Seconds to wait for coder agent response |
| `--rebuild-cmd` | No | none | Shell command to rebuild service after patches |
| `--restart-cmd` | No | none | Shell command to restart service after rebuild |
| `--no-commit` | No | off | Skip auto-committing patches to git |
| `--update-baseline` | No | off | Record/update baseline plan signatures |

### `darkfactory auto`

Fully autonomous mode — starts the agent driver, repair loop, and optionally Docker. One command to run the entire test-triage-patch cycle unattended.

```bash
# Single LLM for all roles
darkfactory auto --config factory.yaml --agent-cmd "claude -p"

# Different LLMs per role
darkfactory auto --config factory.yaml \
  --agent-cmd "claude -p" \
  --coder-cmd "bash codex-agent.sh"
```

| Flag | Required | Default | Description |
|------|----------|---------|-------------|
| `--config` | No | `factory.yaml` | Path to `factory.yaml` |
| `--agent-cmd` | **Yes** | — | Default LLM CLI command (used for all roles unless overridden) |
| `--test-cmd` | No | `--agent-cmd` | Override LLM command for **test generation** agent |
| `--triage-cmd` | No | `--agent-cmd` | Override LLM command for **triage** agent |
| `--coder-cmd` | No | `--agent-cmd` | Override LLM command for **code repair** agent |
| `--skip-docker` | No | off | Don't start/stop Docker — assume service is already running |
| `--max-fix-iterations` | No | `5` | Max repair cycles before giving up |
| `--test-iterations` | No | `10` | Max test generation passes per repair cycle |
| `--update-baseline` | No | off | Record/update baseline plan signatures |

#### Per-Role Agent Commands

You can use different LLMs for different roles. Each role has distinct characteristics:

| Role | Flag | What it does | Ideal model traits |
|------|------|--------------|--------------------|
| **Test agent** | `--test-cmd` | Generates scenario pack JSON from specs | Strong JSON output, spec comprehension |
| **Triage agent** | `--triage-cmd` | Diagnoses failures, classifies root cause | Analytical reasoning, API knowledge |
| **Coder agent** | `--coder-cmd` | Generates full file content to fix failures | Code generation, large context window |

If only `--agent-cmd` is provided, it is used for all three roles.

**Examples:**

```bash
# Claude for everything (recommended)
darkfactory auto --config factory.yaml --agent-cmd "claude -p" --skip-docker

# Codex for everything (via wrapper)
darkfactory auto --config factory.yaml \
  --agent-cmd "bash examples/petstore/codex-agent.sh" --skip-docker

# Claude for test+triage, Codex for coding
darkfactory auto --config factory.yaml \
  --test-cmd "claude -p" \
  --triage-cmd "claude -p" \
  --coder-cmd "bash examples/petstore/codex-agent.sh" \
  --skip-docker

# Local model via Ollama
darkfactory auto --config factory.yaml --agent-cmd "ollama run llama3" --skip-docker
```

---

## Agent Protocol — Code Output Format

The coder agent outputs **complete file content** (not diffs) using the `FILE:` header protocol. This avoids issues with LLM-generated diffs that have incorrect line numbers or corrupted hunk headers.

### Single File Output

The agent wraps the full file content in a fenced code block with a `FILE:` header on the first line:

````
```python
FILE: path/to/file.py
<entire file content>
```
````

### Multi-File Output

To modify multiple files in one iteration, the agent outputs multiple fenced code blocks:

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

### How It Works Internally

1. The **agent driver** (`agents/driver.py`) extracts all fenced code blocks from the agent's output
2. Multiple files are joined with the `===FILE_BOUNDARY===` delimiter and written to `coder_patch.diff`
3. The **repair loop** (`controllers/repair_loop.py`) splits on the boundary, validates all paths, then writes files atomically

### Safety Limits

| Limit | Value | Purpose |
|-------|-------|---------|
| Max files per patch | 10 | Prevent runaway multi-file changes |
| Max total patch size | 500 KB | Prevent oversized writes |
| Path validation | No `..`, no protected paths | Prevent directory traversal |
| Atomic writes | All-or-nothing | Prevent partial file updates |
