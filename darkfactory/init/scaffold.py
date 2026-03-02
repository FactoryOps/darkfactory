"""Project scaffolding — generate a complete dark factory project from an OpenAPI spec."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jinja2 import Environment, PackageLoader, select_autoescape

from darkfactory.init.openapi_parser import (
    APISpec,
    Endpoint,
    extract_response_keys,
    generate_example_body,
    parse_openapi,
)


def scaffold_project(
    openapi_path: str,
    project_name: str,
    display_name: str,
    base_url_override: str | None = None,
    health_path: str = "/health",
    output_dir: str = ".",
) -> Path:
    """Scaffold a complete dark factory project from an OpenAPI spec.

    Args:
        openapi_path: Path to OpenAPI 3.x spec (YAML or JSON).
        project_name: Short project name (e.g., "tmf620-product-catalog").
        display_name: Human-readable name.
        base_url_override: Override base URL from spec.
        health_path: Health check endpoint path.
        output_dir: Output directory.

    Returns:
        Path to the generated project root.
    """
    spec = parse_openapi(openapi_path)
    base_url = base_url_override or spec.base_url or "http://localhost:8080"
    detected_health = spec.health_path or health_path

    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    env = _get_template_env()

    context = _build_template_context(
        spec=spec,
        project_name=project_name,
        display_name=display_name,
        base_url=base_url,
        health_path=detected_health,
    )

    # Generate factory.yaml
    _render_to_file(env, "factory.yaml.j2", out / "factory.yaml", context)

    # Generate spec files
    spec_dir = out / "spec"
    spec_dir.mkdir(parents=True, exist_ok=True)
    _render_to_file(env, "system.md.j2", spec_dir / "system.md", context)
    _render_to_file(env, "acceptance.md.j2", spec_dir / "acceptance.md", context)
    _render_to_file(env, "invariants.md.j2", spec_dir / "invariants.md", context)
    _render_to_file(env, "test_agent_prompt.md.j2", spec_dir / "test_agent_prompt.md", context)
    _render_to_file(env, "triage_agent_prompt.md.j2", spec_dir / "triage_agent_prompt.md", context)
    _render_to_file(env, "coder_agent_prompt.md.j2", spec_dir / "coder_agent_prompt.md", context)

    # Copy the OpenAPI spec as contract.yaml
    import shutil
    contract_dest = spec_dir / "contract.yaml"
    shutil.copy2(openapi_path, contract_dest)

    # Generate scenario pack
    inputs_dir = out / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    scenario_pack = _generate_scenario_pack(spec, project_name, base_url, detected_health)
    (inputs_dir / "scenario_pack.defaults.json").write_text(
        json.dumps(scenario_pack, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Generate docker-compose skeleton
    docker_dir = out / "docker"
    docker_dir.mkdir(parents=True, exist_ok=True)
    _render_to_file(env, "docker-compose.yml.j2", docker_dir / "docker-compose.yml", context)

    # Create empty directories
    (out / "baselines").mkdir(parents=True, exist_ok=True)
    (out / "runs").mkdir(parents=True, exist_ok=True)

    return out


def _get_template_env() -> Environment:
    """Create Jinja2 environment loading templates from the package."""
    return Environment(
        loader=PackageLoader("darkfactory.init", "templates"),
        autoescape=select_autoescape([]),
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def _build_template_context(
    spec: APISpec,
    project_name: str,
    display_name: str,
    base_url: str,
    health_path: str,
) -> dict[str, Any]:
    """Build the template context dict from parsed spec and user inputs."""
    return {
        "project_name": project_name,
        "display_name": display_name,
        "base_url": base_url,
        "health_path": health_path,
        "api_title": spec.title,
        "api_description": spec.description,
        "api_version": spec.version,
        "endpoints": spec.endpoints,
        "endpoints_table": spec.endpoint_table_md,
        "endpoint_count": len(spec.endpoints),
    }


def _render_to_file(env: Environment, template_name: str, output_path: Path, context: dict) -> None:
    """Render a Jinja2 template to a file."""
    try:
        template = env.get_template(template_name)
        content = template.render(**context)
        output_path.write_text(content, encoding="utf-8")
    except Exception as exc:
        # Fallback: write a placeholder
        output_path.write_text(
            f"# TODO: Template rendering failed for {template_name}: {exc}\n",
            encoding="utf-8",
        )


def _generate_scenario_pack(
    spec: APISpec,
    project_name: str,
    base_url: str,
    health_path: str,
) -> dict:
    """Generate a default scenario pack with smoke tests for all endpoints."""
    scenarios: list[dict] = []
    counter = 1

    # Health check scenario
    scenarios.append({
        "id": f"{project_name[:10]}_001_health",
        "name": "Health check returns 200",
        "steps": [{"http": {"method": "GET", "path": health_path}}],
        "assert": [{"status": 200}],
    })
    counter += 1

    # Group endpoints by resource path (strip params)
    for ep in spec.endpoints:
        sid = f"{project_name[:10]}_{counter:03d}_{ep.operation_id or ep.crud_type}"
        scenario = _endpoint_to_scenario(ep, sid, spec)
        if scenario:
            scenarios.append(scenario)
            counter += 1

    return {
        "name": project_name,
        "description": f"Auto-generated smoke tests for {spec.title or project_name}",
        "base_url": base_url,
        "health_path": health_path,
        "timeouts": {
            "health_check_seconds": 30,
            "request_seconds": 10,
            "scenario_seconds": 60,
        },
        "retry": {
            "max_attempts": 3,
            "backoff_ms": 1000,
        },
        "scenarios": scenarios,
    }


def _endpoint_to_scenario(ep: Endpoint, scenario_id: str, spec: APISpec) -> dict | None:
    """Convert a single endpoint to a scenario."""
    crud = ep.crud_type

    if crud == "list":
        # GET /resources — expect 200
        expected_keys = extract_response_keys(ep)
        asserts: list[dict] = [{"status": 200}]
        if expected_keys:
            asserts.append({"json_has_keys": expected_keys[:5]})
        return {
            "id": scenario_id,
            "name": f"{ep.method} {ep.path} returns 200",
            "steps": [{"http": {"method": ep.method, "path": ep.path}}],
            "assert": asserts,
        }

    if crud == "create":
        # POST /resources — expect 200 or 201
        example_body = generate_example_body(ep)
        step: dict[str, Any] = {"method": ep.method, "path": ep.path}
        if example_body:
            step["json"] = example_body
        expected_status = 201 if 201 in ep.response_statuses else 200
        asserts = [{"status": expected_status}]
        expected_keys = extract_response_keys(ep)
        if expected_keys:
            asserts.append({"json_has_keys": expected_keys[:5]})
        return {
            "id": scenario_id,
            "name": f"{ep.method} {ep.path} creates resource",
            "steps": [{"http": step}],
            "assert": asserts,
        }

    if crud == "get":
        # GET /resources/{id} — skip for now (needs a real ID)
        # Generate with placeholder comment
        return {
            "id": scenario_id,
            "name": f"{ep.method} {ep.path} returns resource (needs valid ID)",
            "steps": [{"http": {"method": ep.method, "path": ep.path.replace("{", "{{placeholder_").replace("}", "}}")}}],
            "assert": [{"status": 200}],
        }

    if crud == "delete":
        return None  # Skip delete in smoke tests

    if crud == "update":
        return None  # Skip update in smoke tests

    # Other — simple status check
    step_dict: dict[str, Any] = {"method": ep.method, "path": ep.path}
    example_body = generate_example_body(ep)
    if example_body and ep.method in ("POST", "PUT", "PATCH"):
        step_dict["json"] = example_body
    return {
        "id": scenario_id,
        "name": f"{ep.method} {ep.path} smoke test",
        "steps": [{"http": step_dict}],
        "assert": [{"status": 200}],
    }
