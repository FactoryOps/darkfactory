"""Tests for the pack_validator module."""

import pytest

from darkfactory.pack_validator import PackValidationError, validate_scenario_pack


def _minimal_pack(**overrides):
    pack = {
        "name": "test",
        "description": "test pack",
        "base_url": "http://localhost:8080",
        "scenarios": [
            {
                "id": "t_001",
                "name": "Test scenario",
                "steps": [{"http": {"method": "GET", "path": "/health"}}],
                "assert": [{"status": 200}],
            }
        ],
    }
    pack.update(overrides)
    return pack


class TestValidPacks:
    def test_minimal_valid(self):
        validate_scenario_pack(_minimal_pack())

    def test_with_sleep_step(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["steps"].append({"sleep_ms": 100})
        validate_scenario_pack(pack)

    def test_with_json_body(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["steps"] = [
            {"http": {"method": "POST", "path": "/api/items", "json": {"name": "x"}}}
        ]
        validate_scenario_pack(pack)

    def test_with_headers(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["steps"] = [
            {"http": {"method": "GET", "path": "/api/items", "headers": {"Accept": "application/json"}}}
        ]
        validate_scenario_pack(pack)

    def test_multiple_scenarios(self):
        pack = _minimal_pack()
        pack["scenarios"].append({
            "id": "t_002",
            "name": "Second scenario",
            "steps": [{"http": {"method": "GET", "path": "/api/v1/items"}}],
            "assert": [{"status": 200}],
        })
        validate_scenario_pack(pack)


class TestInvalidPacks:
    def test_not_dict(self):
        with pytest.raises(PackValidationError, match="JSON object"):
            validate_scenario_pack([1, 2, 3])

    def test_missing_required_top_keys(self):
        with pytest.raises(PackValidationError, match="Missing top-level"):
            validate_scenario_pack({"name": "x"})

    def test_empty_scenarios(self):
        with pytest.raises(PackValidationError, match="non-empty list"):
            validate_scenario_pack(_minimal_pack(scenarios=[]))

    def test_duplicate_id(self):
        pack = _minimal_pack()
        pack["scenarios"].append(pack["scenarios"][0].copy())
        with pytest.raises(PackValidationError, match="duplicate"):
            validate_scenario_pack(pack)

    def test_missing_scenario_keys(self):
        pack = _minimal_pack()
        pack["scenarios"] = [{"id": "t_001"}]
        with pytest.raises(PackValidationError, match="missing keys"):
            validate_scenario_pack(pack)

    def test_empty_steps(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["steps"] = []
        with pytest.raises(PackValidationError, match="non-empty list"):
            validate_scenario_pack(pack)

    def test_step_missing_http_and_sleep(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["steps"] = [{"other": True}]
        with pytest.raises(PackValidationError, match="'http' or 'sleep_ms'"):
            validate_scenario_pack(pack)

    def test_http_missing_method(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["steps"] = [{"http": {"path": "/x"}}]
        with pytest.raises(PackValidationError, match="missing 'method'"):
            validate_scenario_pack(pack)

    def test_http_missing_path(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["steps"] = [{"http": {"method": "GET"}}]
        with pytest.raises(PackValidationError, match="missing 'path'"):
            validate_scenario_pack(pack)

    def test_body_not_allowed(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["steps"] = [{"http": {"method": "POST", "path": "/x", "body": "raw"}}]
        with pytest.raises(PackValidationError, match="'body' is not allowed"):
            validate_scenario_pack(pack)

    def test_expect_status_not_allowed(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["steps"] = [{"http": {"method": "GET", "path": "/x", "expect_status": 200}}]
        with pytest.raises(PackValidationError, match="'expect_status' is not allowed"):
            validate_scenario_pack(pack)

    def test_negative_sleep(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["steps"] = [{"sleep_ms": -1}]
        with pytest.raises(PackValidationError, match="non-negative integer"):
            validate_scenario_pack(pack)

    def test_assert_not_list(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["assert"] = "not a list"
        with pytest.raises(PackValidationError, match="must be a list"):
            validate_scenario_pack(pack)

    def test_empty_id(self):
        pack = _minimal_pack()
        pack["scenarios"][0]["id"] = ""
        with pytest.raises(PackValidationError, match="non-empty string"):
            validate_scenario_pack(pack)
