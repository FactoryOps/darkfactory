"""Assertion evaluators for scenario pack validation."""

from __future__ import annotations

import logging
from typing import Any

from darkfactory.http_client import StepResponse
from darkfactory.templating import resolve_dotted_path

logger = logging.getLogger("darkfactory.assertions")


def eval_status(spec: dict, response: StepResponse, scenario_id: str, **_: Any) -> bool:
    expected = spec["status"]
    if response.status != expected:
        logger.error(
            "[%s] status assertion failed: expected %d, got %d | body=%s",
            scenario_id, expected, response.status, response.body_text[:500],
        )
        return False
    return True


def eval_json_has_keys(spec: dict, response: StepResponse, scenario_id: str, **_: Any) -> bool:
    keys = spec["json_has_keys"]
    if not isinstance(response.json_body, dict):
        logger.error("[%s] json_has_keys: response is not a JSON object | body=%s", scenario_id, response.body_text[:500])
        return False
    ok = True
    for k in keys:
        if k not in response.json_body:
            logger.error("[%s] json_has_keys: missing key '%s' | body=%s", scenario_id, k, response.body_text[:500])
            ok = False
    return ok


def eval_json_contains(spec: dict, response: StepResponse, scenario_id: str, **_: Any) -> bool:
    pairs = spec["json_contains"]
    root = response.json_body
    if root is None:
        logger.error("[%s] json_contains: response is not valid JSON", scenario_id)
        return False
    ok = True
    for key, expected in pairs.items():
        actual = resolve_dotted_path(root, key) if "." in key else root.get(key) if isinstance(root, dict) else None
        if actual is None:
            logger.error("[%s] json_contains: path '%s' not found | expected=%s", scenario_id, key, expected)
            ok = False
            continue
        if not _value_matches(actual, expected):
            logger.error("[%s] json_contains: mismatch at '%s' | expected=%s, actual=%s", scenario_id, key, expected, actual)
            ok = False
    return ok


def _value_matches(actual: Any, expected: Any) -> bool:
    """Match logic: strings use substring, arrays use subset, else equality."""
    if isinstance(actual, str) and isinstance(expected, str):
        return expected in actual
    if isinstance(actual, list) and isinstance(expected, list):
        return all(e in actual for e in expected)
    return actual == expected


def eval_json_compare(spec: dict, response: StepResponse, scenario_id: str, **_: Any) -> bool:
    comparisons = spec["json_compare"]
    root = response.json_body
    if root is None:
        logger.error("[%s] json_compare: response is not valid JSON", scenario_id)
        return False
    ok = True
    for path, operators in comparisons.items():
        actual = resolve_dotted_path(root, path) if "." in path else root.get(path) if isinstance(root, dict) else None
        if actual is None:
            logger.error("[%s] json_compare: path '%s' not found", scenario_id, path)
            ok = False
            continue
        try:
            actual_num = float(actual)
        except (TypeError, ValueError):
            logger.error("[%s] json_compare: value at '%s' is not numeric: %s", scenario_id, path, actual)
            ok = False
            continue
        for op, threshold in operators.items():
            if threshold is None:
                continue
            threshold_num = float(threshold)
            passed = _numeric_check(op, actual_num, threshold_num)
            if not passed:
                logger.error("[%s] json_compare: %s %s %s failed (actual=%s)", scenario_id, path, op, threshold_num, actual_num)
                ok = False
            else:
                logger.info("[%s] json_compare: %s %s %s passed", scenario_id, path, op, threshold_num)
    return ok


def _numeric_check(op: str, actual: float, expected: float) -> bool:
    ops = {
        "gte": actual >= expected,
        "lte": actual <= expected,
        "gt": actual > expected,
        "lt": actual < expected,
        "eq": abs(actual - expected) < 1e-9,
    }
    return ops.get(op, False)


def eval_headers_contain(spec: dict, response: StepResponse, scenario_id: str, **_: Any) -> bool:
    expected_headers = spec["headers_contain"]
    ok = True
    # Normalize response headers to lowercase keys for case-insensitive matching
    lower_headers = {k.lower(): v for k, v in response.headers.items()}
    for header_name, expected_value in expected_headers.items():
        actual = lower_headers.get(header_name.lower())
        if actual is None:
            logger.error("[%s] headers_contain: header '%s' not found", scenario_id, header_name)
            ok = False
        elif expected_value not in actual:
            logger.error("[%s] headers_contain: header '%s' expected to contain '%s', got '%s'", scenario_id, header_name, expected_value, actual)
            ok = False
    return ok


def eval_json_schema(spec: dict, response: StepResponse, scenario_id: str, **_: Any) -> bool:
    """Validate response JSON against a JSON Schema snippet."""
    schema = spec["json_schema"]
    if response.json_body is None:
        logger.error("[%s] json_schema: response is not valid JSON", scenario_id)
        return False
    try:
        import jsonschema
        jsonschema.validate(instance=response.json_body, schema=schema)
        return True
    except Exception as exc:
        logger.error("[%s] json_schema: validation failed: %s", scenario_id, exc)
        return False


def eval_step_assert(
    spec: dict,
    response: StepResponse,
    scenario_id: str,
    step_responses: list[StepResponse | None] | None = None,
    **kwargs: Any,
) -> bool:
    """Evaluate assertions against a specific step's response."""
    step_idx = spec["step"]
    sub_asserts = spec["step_assert"]
    if step_responses is None or step_idx >= len(step_responses):
        logger.error("[%s] step_assert: no response for step %d", scenario_id, step_idx)
        return False
    sr = step_responses[step_idx]
    if sr is None:
        logger.error("[%s] step_assert: step %d was a sleep (no response)", scenario_id, step_idx)
        return False
    ok = True
    for sub in sub_asserts:
        if not eval_assert(sub, sr, scenario_id, step_responses=step_responses, **kwargs):
            ok = False
    return ok


# Assertion type registry
_ASSERTION_MAP: dict[str, Any] = {
    "status": eval_status,
    "json_has_keys": eval_json_has_keys,
    "json_contains": eval_json_contains,
    "json_compare": eval_json_compare,
    "headers_contain": eval_headers_contain,
    "json_schema": eval_json_schema,
}

# These are handled by the runner directly (they require re-execution or baseline state)
RUNNER_HANDLED_ASSERTIONS = {"deterministic", "plan_signature_stable_across_runs", "baseline_plan_signature"}


def eval_assert(
    assertion: dict,
    response: StepResponse,
    scenario_id: str,
    step_responses: list[StepResponse | None] | None = None,
    **kwargs: Any,
) -> bool:
    """Evaluate a single assertion dict against a response.

    Returns True if the assertion passes, False otherwise.
    Assertions that require runner-level handling (deterministic, plan_signature, baseline)
    return True here and are handled by the runner.
    """
    # Step-scoped assertion
    if "step" in assertion and "step_assert" in assertion:
        return eval_step_assert(assertion, response, scenario_id, step_responses=step_responses, **kwargs)

    # Runner-handled assertions — return True here, runner evaluates them separately
    for key in RUNNER_HANDLED_ASSERTIONS:
        if key in assertion:
            return True

    # Standard assertions
    for key, evaluator in _ASSERTION_MAP.items():
        if key in assertion:
            return evaluator(assertion, response, scenario_id, step_responses=step_responses, **kwargs)

    logger.warning("[%s] Unknown assertion type: %s", scenario_id, list(assertion.keys()))
    return False
