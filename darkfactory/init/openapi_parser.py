"""Parse OpenAPI 3.x specs and extract endpoint metadata for scaffolding."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class EndpointParam:
    name: str
    location: str  # "path", "query", "header"
    required: bool = False
    schema_type: str = "string"


@dataclass
class Endpoint:
    method: str  # GET, POST, PUT, PATCH, DELETE
    path: str
    operation_id: str = ""
    summary: str = ""
    description: str = ""
    parameters: list[EndpointParam] = field(default_factory=list)
    request_body_schema: dict | None = None
    request_body_example: dict | None = None
    response_statuses: list[int] = field(default_factory=list)
    response_schema: dict | None = None
    response_example: dict | None = None
    tags: list[str] = field(default_factory=list)

    @property
    def has_path_params(self) -> bool:
        return bool(re.search(r"\{[^}]+\}", self.path))

    @property
    def path_param_names(self) -> list[str]:
        return re.findall(r"\{([^}]+)\}", self.path)

    @property
    def crud_type(self) -> str:
        """Heuristic CRUD classification."""
        m = self.method.upper()
        if m == "GET" and not self.has_path_params:
            return "list"
        if m == "GET" and self.has_path_params:
            return "get"
        if m == "POST" and not self.has_path_params:
            return "create"
        if m in ("PUT", "PATCH") and self.has_path_params:
            return "update"
        if m == "DELETE" and self.has_path_params:
            return "delete"
        return "other"


@dataclass
class APISpec:
    title: str = ""
    description: str = ""
    version: str = ""
    base_url: str = ""
    endpoints: list[Endpoint] = field(default_factory=list)
    health_path: str | None = None

    @property
    def endpoint_table_md(self) -> str:
        """Generate a markdown table of endpoints."""
        lines = ["| Method | Path | Summary |", "|--------|------|---------|"]
        for ep in self.endpoints:
            lines.append(f"| {ep.method.upper()} | `{ep.path}` | {ep.summary} |")
        return "\n".join(lines)


def parse_openapi(path: str | Path) -> APISpec:
    """Parse an OpenAPI 3.x spec file (YAML or JSON) and extract endpoint metadata.

    Args:
        path: Path to the OpenAPI spec file.

    Returns:
        Parsed APISpec with all endpoints.

    Raises:
        FileNotFoundError: If spec file does not exist.
        ValueError: If spec cannot be parsed.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"OpenAPI spec not found: {path}")

    content = path.read_text(encoding="utf-8")

    if path.suffix in (".yaml", ".yml"):
        raw = yaml.safe_load(content)
    else:
        raw = json.loads(content)

    if not isinstance(raw, dict):
        raise ValueError("OpenAPI spec must be a YAML/JSON object")

    spec = APISpec()

    # Info
    info = raw.get("info", {})
    spec.title = info.get("title", "")
    spec.description = info.get("description", "")
    spec.version = info.get("version", "")

    # Base URL
    servers = raw.get("servers", [])
    if servers and isinstance(servers, list):
        spec.base_url = servers[0].get("url", "")

    # Parse paths
    paths = raw.get("paths", {})
    for path_str, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue

        for method in ("get", "post", "put", "patch", "delete"):
            operation = path_item.get(method)
            if not operation or not isinstance(operation, dict):
                continue

            endpoint = _parse_operation(method, path_str, operation, raw)
            spec.endpoints.append(endpoint)

            # Detect health endpoint
            if method == "get" and _is_health_path(path_str, operation):
                spec.health_path = path_str

    return spec


def _parse_operation(method: str, path: str, operation: dict, root: dict) -> Endpoint:
    """Parse a single path+method operation."""
    ep = Endpoint(
        method=method.upper(),
        path=path,
        operation_id=operation.get("operationId", ""),
        summary=operation.get("summary", ""),
        description=operation.get("description", ""),
        tags=operation.get("tags", []),
    )

    # Parameters
    for param in operation.get("parameters", []):
        if isinstance(param, dict):
            ep.parameters.append(EndpointParam(
                name=param.get("name", ""),
                location=param.get("in", "query"),
                required=param.get("required", False),
                schema_type=param.get("schema", {}).get("type", "string"),
            ))

    # Request body
    req_body = operation.get("requestBody", {})
    if isinstance(req_body, dict):
        content = req_body.get("content", {})
        json_content = content.get("application/json", {})
        if isinstance(json_content, dict):
            schema = json_content.get("schema", {})
            ep.request_body_schema = _resolve_ref(schema, root)
            example = json_content.get("example")
            if example is None and isinstance(schema, dict):
                example = schema.get("example")
            ep.request_body_example = example

    # Responses
    responses = operation.get("responses", {})
    for status_str in responses:
        try:
            ep.response_statuses.append(int(status_str))
        except ValueError:
            pass

    # Primary success response schema
    for status_code in ["200", "201", "202", "204"]:
        if status_code in responses:
            resp_obj = responses[status_code]
            if isinstance(resp_obj, dict):
                content = resp_obj.get("content", {})
                json_content = content.get("application/json", {})
                if isinstance(json_content, dict):
                    schema = json_content.get("schema", {})
                    ep.response_schema = _resolve_ref(schema, root)
                    ep.response_example = json_content.get("example")
            break

    return ep


def _resolve_ref(schema: dict | Any, root: dict, depth: int = 0) -> dict | Any:
    """Resolve a single level of $ref in a schema."""
    if depth > 10 or not isinstance(schema, dict):
        return schema

    ref = schema.get("$ref")
    if ref and isinstance(ref, str):
        parts = ref.lstrip("#/").split("/")
        current = root
        for part in parts:
            if isinstance(current, dict):
                current = current.get(part, {})
            else:
                return schema
        return _resolve_ref(current, root, depth + 1) if isinstance(current, dict) else current

    return schema


def _is_health_path(path: str, operation: dict) -> bool:
    """Heuristic: is this a health/status endpoint?"""
    path_lower = path.lower()
    summary_lower = (operation.get("summary", "") + " " + operation.get("description", "")).lower()
    keywords = ["health", "status", "ping", "alive", "ready", "liveness"]
    return any(kw in path_lower or kw in summary_lower for kw in keywords)


def extract_response_keys(endpoint: Endpoint) -> list[str]:
    """Extract expected response keys from a response schema."""
    schema = endpoint.response_schema
    if not isinstance(schema, dict):
        return []

    # Array response — check items first
    if schema.get("type") == "array":
        items = schema.get("items", {})
        if isinstance(items, dict):
            item_props = items.get("properties", {})
            if isinstance(item_props, dict) and item_props:
                return list(item_props.keys())
        return []

    props = schema.get("properties", {})
    if isinstance(props, dict) and props:
        return list(props.keys())

    return []


def generate_example_body(endpoint: Endpoint) -> dict | None:
    """Generate an example request body from the endpoint schema."""
    if endpoint.request_body_example:
        return endpoint.request_body_example

    schema = endpoint.request_body_schema
    if not isinstance(schema, dict):
        return None

    return _generate_example_from_schema(schema)


def _generate_example_from_schema(schema: dict, depth: int = 0) -> Any:
    """Generate example values from a JSON Schema."""
    if depth > 5:
        return None

    if "example" in schema:
        return schema["example"]

    schema_type = schema.get("type", "object")

    if schema_type == "string":
        enum = schema.get("enum")
        if enum and isinstance(enum, list):
            return enum[0]
        return schema.get("default", "example")

    if schema_type == "integer":
        return schema.get("default", 1)

    if schema_type == "number":
        return schema.get("default", 1.0)

    if schema_type == "boolean":
        return schema.get("default", True)

    if schema_type == "array":
        items = schema.get("items", {})
        if isinstance(items, dict):
            item_example = _generate_example_from_schema(items, depth + 1)
            return [item_example] if item_example is not None else []
        return []

    if schema_type == "object":
        props = schema.get("properties", {})
        if not isinstance(props, dict):
            return {}
        result = {}
        required = set(schema.get("required", []))
        for key, prop_schema in props.items():
            if isinstance(prop_schema, dict) and (key in required or depth == 0):
                result[key] = _generate_example_from_schema(prop_schema, depth + 1)
        return result

    return None
