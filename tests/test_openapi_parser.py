"""Tests for the OpenAPI parser module."""

import json
import tempfile
from pathlib import Path

import pytest
import yaml

from darkfactory.init.openapi_parser import (
    Endpoint,
    extract_response_keys,
    generate_example_body,
    parse_openapi,
)


def _write_spec(spec_dict: dict, suffix: str = ".yaml") -> Path:
    """Write a spec dict to a temp file and return the path."""
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=suffix, delete=False, encoding="utf-8")
    if suffix in (".yaml", ".yml"):
        yaml.dump(spec_dict, tmp)
    else:
        json.dump(spec_dict, tmp)
    tmp.flush()
    return Path(tmp.name)


MINIMAL_SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "Test API", "version": "1.0.0", "description": "A test API."},
    "servers": [{"url": "http://localhost:9000"}],
    "paths": {
        "/health": {
            "get": {
                "summary": "Health check",
                "operationId": "getHealth",
                "responses": {"200": {"description": "OK"}},
            }
        },
        "/api/items": {
            "get": {
                "summary": "List items",
                "operationId": "listItems",
                "responses": {
                    "200": {
                        "description": "OK",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "items": {"type": "array"},
                                        "total": {"type": "integer"},
                                    },
                                }
                            }
                        },
                    }
                },
            },
            "post": {
                "summary": "Create item",
                "operationId": "createItem",
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["name"],
                                "properties": {
                                    "name": {"type": "string"},
                                    "status": {"type": "string", "enum": ["active", "inactive"]},
                                },
                            }
                        }
                    }
                },
                "responses": {
                    "201": {
                        "description": "Created",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "id": {"type": "string"},
                                        "name": {"type": "string"},
                                    },
                                }
                            }
                        },
                    }
                },
            },
        },
        "/api/items/{itemId}": {
            "get": {
                "summary": "Get item by ID",
                "operationId": "getItem",
                "parameters": [
                    {"name": "itemId", "in": "path", "required": True, "schema": {"type": "string"}}
                ],
                "responses": {"200": {"description": "OK"}},
            },
            "delete": {
                "summary": "Delete item",
                "operationId": "deleteItem",
                "responses": {"204": {"description": "Deleted"}},
            },
        },
    },
}


class TestParseOpenapi:
    def test_parse_yaml(self):
        path = _write_spec(MINIMAL_SPEC, ".yaml")
        spec = parse_openapi(path)
        assert spec.title == "Test API"
        assert spec.version == "1.0.0"
        assert spec.base_url == "http://localhost:9000"
        assert len(spec.endpoints) == 5

    def test_parse_json(self):
        path = _write_spec(MINIMAL_SPEC, ".json")
        spec = parse_openapi(path)
        assert spec.title == "Test API"
        assert len(spec.endpoints) == 5

    def test_health_detection(self):
        path = _write_spec(MINIMAL_SPEC)
        spec = parse_openapi(path)
        assert spec.health_path == "/health"

    def test_endpoints_extracted(self):
        path = _write_spec(MINIMAL_SPEC)
        spec = parse_openapi(path)
        methods = {(ep.method, ep.path) for ep in spec.endpoints}
        assert ("GET", "/health") in methods
        assert ("GET", "/api/items") in methods
        assert ("POST", "/api/items") in methods
        assert ("GET", "/api/items/{itemId}") in methods
        assert ("DELETE", "/api/items/{itemId}") in methods

    def test_crud_classification(self):
        path = _write_spec(MINIMAL_SPEC)
        spec = parse_openapi(path)
        by_op = {ep.operation_id: ep for ep in spec.endpoints}
        assert by_op["listItems"].crud_type == "list"
        assert by_op["createItem"].crud_type == "create"
        assert by_op["getItem"].crud_type == "get"
        assert by_op["deleteItem"].crud_type == "delete"

    def test_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            parse_openapi("/nonexistent/spec.yaml")

    def test_endpoint_table(self):
        path = _write_spec(MINIMAL_SPEC)
        spec = parse_openapi(path)
        table = spec.endpoint_table_md
        assert "| Method | Path | Summary |" in table
        assert "GET" in table
        assert "/api/items" in table


class TestExtractResponseKeys:
    def test_object_properties(self):
        ep = Endpoint(method="GET", path="/items")
        ep.response_schema = {
            "type": "object",
            "properties": {"id": {}, "name": {}, "status": {}},
        }
        keys = extract_response_keys(ep)
        assert set(keys) == {"id", "name", "status"}

    def test_no_schema(self):
        ep = Endpoint(method="GET", path="/items")
        assert extract_response_keys(ep) == []

    def test_array_response(self):
        ep = Endpoint(method="GET", path="/items")
        ep.response_schema = {
            "type": "array",
            "items": {"type": "object", "properties": {"id": {}, "name": {}}},
        }
        keys = extract_response_keys(ep)
        assert set(keys) == {"id", "name"}


class TestGenerateExampleBody:
    def test_from_schema(self):
        ep = Endpoint(method="POST", path="/items")
        ep.request_body_schema = {
            "type": "object",
            "required": ["name"],
            "properties": {
                "name": {"type": "string"},
                "status": {"type": "string", "enum": ["active", "inactive"]},
            },
        }
        body = generate_example_body(ep)
        assert body is not None
        assert "name" in body

    def test_with_explicit_example(self):
        ep = Endpoint(method="POST", path="/items")
        ep.request_body_example = {"name": "explicit"}
        body = generate_example_body(ep)
        assert body == {"name": "explicit"}

    def test_no_schema(self):
        ep = Endpoint(method="POST", path="/items")
        assert generate_example_body(ep) is None
