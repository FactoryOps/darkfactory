"""Scenario pack validation against the expected schema."""

from __future__ import annotations

from typing import Any


class PackValidationError(Exception):
    """Raised when a scenario pack fails validation."""


def validate_scenario_pack(pack: Any) -> None:
    """Validate a scenario pack dict against the required schema.

    Raises:
        PackValidationError: On any violation.
    """
    if not isinstance(pack, dict):
        raise PackValidationError("Pack must be a JSON object")

    required_top = {"name", "description", "base_url", "scenarios"}
    missing_top = required_top - set(pack.keys())
    if missing_top:
        raise PackValidationError(f"Missing top-level keys: {sorted(missing_top)}")

    if not isinstance(pack["scenarios"], list) or len(pack["scenarios"]) == 0:
        raise PackValidationError("'scenarios' must be a non-empty list")

    seen_ids: set[str] = set()
    for idx, scenario in enumerate(pack["scenarios"]):
        prefix = f"scenarios[{idx}]"
        if not isinstance(scenario, dict):
            raise PackValidationError(f"{prefix}: must be an object")

        required_scenario = {"id", "name", "steps", "assert"}
        missing_scenario = required_scenario - set(scenario.keys())
        if missing_scenario:
            raise PackValidationError(f"{prefix}: missing keys: {sorted(missing_scenario)}")

        sid = scenario["id"]
        if not isinstance(sid, str) or not sid.strip():
            raise PackValidationError(f"{prefix}: 'id' must be a non-empty string")
        if sid in seen_ids:
            raise PackValidationError(f"{prefix}: duplicate id '{sid}'")
        seen_ids.add(sid)

        if not isinstance(scenario["steps"], list) or len(scenario["steps"]) == 0:
            raise PackValidationError(f"{prefix}: 'steps' must be a non-empty list")

        for step_idx, step in enumerate(scenario["steps"]):
            step_prefix = f"{prefix}.steps[{step_idx}]"
            if not isinstance(step, dict):
                raise PackValidationError(f"{step_prefix}: must be an object")
            has_http = "http" in step
            has_sleep = "sleep_ms" in step

            if not has_http and not has_sleep:
                raise PackValidationError(f"{step_prefix}: must contain 'http' or 'sleep_ms'")

            if has_sleep:
                val = step["sleep_ms"]
                if not isinstance(val, int) or isinstance(val, bool) or val < 0:
                    raise PackValidationError(f"{step_prefix}: 'sleep_ms' must be a non-negative integer")

            if has_http:
                http = step["http"]
                if not isinstance(http, dict):
                    raise PackValidationError(f"{step_prefix}.http: must be an object")
                if "method" not in http:
                    raise PackValidationError(f"{step_prefix}.http: missing 'method'")
                if "path" not in http:
                    raise PackValidationError(f"{step_prefix}.http: missing 'path'")
                if not isinstance(http["method"], str) or not http["method"].strip():
                    raise PackValidationError(f"{step_prefix}.http: 'method' must be a non-empty string")
                if not isinstance(http["path"], str) or not http["path"].strip():
                    raise PackValidationError(f"{step_prefix}.http: 'path' must be a non-empty string")
                if "body" in http:
                    raise PackValidationError(f"{step_prefix}.http: 'body' is not allowed; use 'json' instead")
                if "expect_status" in http:
                    raise PackValidationError(
                        f"{step_prefix}.http: 'expect_status' is not allowed; use assert[].status instead"
                    )

        if not isinstance(scenario["assert"], list):
            raise PackValidationError(f"{prefix}: 'assert' must be a list")
