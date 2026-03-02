"""Tests for the scaffold module."""

import json
import tempfile
from pathlib import Path

import yaml

from darkfactory.init.scaffold import scaffold_project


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
                                },
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Created"}},
            },
        },
    },
}


def _write_spec() -> Path:
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False, encoding="utf-8")
    yaml.dump(MINIMAL_SPEC, tmp)
    tmp.flush()
    return Path(tmp.name)


class TestScaffoldProject:
    def test_generates_all_files(self, tmp_path):
        spec_path = _write_spec()
        output = tmp_path / "output"

        scaffold_project(
            openapi_path=str(spec_path),
            project_name="test-api",
            display_name="Test API",
            base_url_override="http://localhost:9000",
            health_path="/health",
            output_dir=str(output),
        )

        # factory.yaml
        assert (output / "factory.yaml").is_file()
        config = yaml.safe_load((output / "factory.yaml").read_text())
        assert config["project"]["name"] == "test-api"

        # spec files
        assert (output / "spec" / "system.md").is_file()
        assert (output / "spec" / "acceptance.md").is_file()
        assert (output / "spec" / "invariants.md").is_file()
        assert (output / "spec" / "contract.yaml").is_file()
        assert (output / "spec" / "test_agent_prompt.md").is_file()
        assert (output / "spec" / "triage_agent_prompt.md").is_file()
        assert (output / "spec" / "coder_agent_prompt.md").is_file()

        # scenario pack
        pack_path = output / "inputs" / "scenario_pack.defaults.json"
        assert pack_path.is_file()
        pack = json.loads(pack_path.read_text())
        assert pack["name"] == "test-api"
        assert len(pack["scenarios"]) >= 1
        assert pack["scenarios"][0]["steps"][0]["http"]["path"] == "/health"

        # docker-compose
        assert (output / "docker" / "docker-compose.yml").is_file()

        # directories
        assert (output / "baselines").is_dir()
        assert (output / "runs").is_dir()

    def test_system_md_contains_project_name(self, tmp_path):
        spec_path = _write_spec()
        output = tmp_path / "out2"
        scaffold_project(
            openapi_path=str(spec_path),
            project_name="my-api",
            display_name="My API",
            output_dir=str(output),
        )
        system_md = (output / "spec" / "system.md").read_text()
        assert "My API" in system_md

    def test_scenario_pack_has_smoke_tests(self, tmp_path):
        spec_path = _write_spec()
        output = tmp_path / "out3"
        scaffold_project(
            openapi_path=str(spec_path),
            project_name="test-api",
            display_name="Test API",
            output_dir=str(output),
        )
        pack = json.loads((output / "inputs" / "scenario_pack.defaults.json").read_text())
        ids = [s["id"] for s in pack["scenarios"]]
        # Should have at least health check and list items
        assert any("health" in sid for sid in ids)
        assert len(pack["scenarios"]) >= 2

    def test_acceptance_md_has_endpoints(self, tmp_path):
        spec_path = _write_spec()
        output = tmp_path / "out4"
        scaffold_project(
            openapi_path=str(spec_path),
            project_name="test-api",
            display_name="Test API",
            output_dir=str(output),
        )
        acceptance = (output / "spec" / "acceptance.md").read_text()
        assert "Test API" in acceptance
        assert "/api/items" in acceptance

    def test_test_agent_prompt_has_endpoints_table(self, tmp_path):
        spec_path = _write_spec()
        output = tmp_path / "out5"
        scaffold_project(
            openapi_path=str(spec_path),
            project_name="test-api",
            display_name="Test API",
            output_dir=str(output),
        )
        prompt = (output / "spec" / "test_agent_prompt.md").read_text()
        assert "GET" in prompt
        assert "/api/items" in prompt
