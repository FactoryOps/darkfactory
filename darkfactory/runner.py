"""Scenario pack runner — executes scenarios and produces verdicts."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

from darkfactory.assertions import RUNNER_HANDLED_ASSERTIONS, eval_assert
from darkfactory.baseline import Baseline
from darkfactory.http_client import (
    StepResponse,
    build_client,
    health_check,
    send_with_retry,
)
from darkfactory.signature import compute_plan_signature
from darkfactory.templating import render_json_templates, render_template, resolve_dotted_path
from darkfactory.verdict import Verdict

logger = logging.getLogger("darkfactory.runner")

# Default signature fields — empty by default; configure via factory.yaml signature_fields
DEFAULT_SIGNATURE_FIELDS: list[str] = []
# Default deterministic compare fields — empty by default; configure via scenario pack or config
DEFAULT_DETERMINISTIC_COMPARE: list[str] = []


def _load_pack(path: str) -> dict:
    content = Path(path).read_text(encoding="utf-8")
    return json.loads(content)


async def run_scenario_pack(
    pack_path: str,
    baseline: Baseline,
    update_baseline: bool = False,
    base_url_override: str | None = None,
    signature_fields: list[str] | None = None,
    health_path_override: str | None = None,
) -> tuple[Verdict, bool]:
    """Run all scenarios in a pack and return (verdict, baseline_changed).

    Args:
        pack_path: Path to the scenario pack JSON file.
        baseline: Baseline object for plan signature comparison.
        update_baseline: If True, record new baselines instead of failing.
        base_url_override: Override the base_url from the pack.
        signature_fields: Default fields for signature assertions (from config).

    Returns:
        Tuple of (Verdict, baseline_changed).
    """
    pack = _load_pack(pack_path)
    pack_name = pack.get("name", "unknown")
    base_url = base_url_override or pack.get("base_url", "http://localhost:8080")

    sig_fields = pack.get("signature_fields") or signature_fields or DEFAULT_SIGNATURE_FIELDS

    if not sig_fields:
        logger.warning(
            "No signature_fields configured. Determinism and baseline assertions "
            "will fail. Set signature_fields in factory.yaml or the scenario pack."
        )

    logger.info("Loaded pack '%s': %d scenarios (signature_fields=%s)", pack_name, len(pack.get("scenarios", [])), sig_fields)

    # Timeouts & retry
    timeouts = pack.get("timeouts", {})
    health_timeout_s = timeouts.get("health_check_seconds", 30)
    request_timeout_s = timeouts.get("request_seconds", 10)

    retry = pack.get("retry", {})
    max_attempts = retry.get("max_attempts", 3)
    backoff_ms = retry.get("backoff_ms", 1000)

    # Auth
    auth = pack.get("auth", {})
    auth_header = auth.get("header")
    auth_key_env = auth.get("key_env")
    auth_key = os.environ.get(auth_key_env, "") if auth_key_env else ""

    client = build_client(auth_header=auth_header, auth_key=auth_key)
    baseline_changed = False

    try:
        # Health check
        health_path = health_path_override or pack.get("health_path", "/health")
        await health_check(client, base_url, health_path, health_timeout_s)

        failed = 0
        determinism_ran = False
        determinism_all_passed = True
        scenarios = pack.get("scenarios", [])

        for scenario in scenarios:
            sid = scenario["id"]
            sname = scenario["name"]
            logger.info("[%s] Running: %s", sid, sname)

            step_responses: list[StepResponse | None] = []
            last_response: StepResponse | None = None

            # Execute steps
            for step in scenario["steps"]:
                if "http" in step:
                    http = step["http"]
                    rendered_path = render_template(http["path"], step_responses)
                    rendered_json = render_json_templates(http.get("json"), step_responses) if http.get("json") is not None else None

                    url = f"{base_url.rstrip('/')}{rendered_path}"

                    # Merge per-step headers with global auth
                    step_headers = http.get("headers")

                    resp = await send_with_retry(
                        client=client,
                        method=http["method"],
                        url=url,
                        json_body=rendered_json,
                        headers=step_headers,
                        timeout_seconds=request_timeout_s,
                        max_attempts=max_attempts,
                        backoff_ms=backoff_ms,
                    )
                    logger.info("[%s] %s %s → %d", sid, http["method"], rendered_path, resp.status)
                    step_responses.append(resp)
                    last_response = resp

                elif "sleep_ms" in step:
                    await asyncio.sleep(step["sleep_ms"] / 1000.0)
                    step_responses.append(None)

            if last_response is None:
                logger.error("[%s] No HTTP step executed, cannot assert", sid)
                failed += 1
                continue

            # Evaluate assertions
            ok = True
            for assertion in scenario.get("assert", []):
                # Handle runner-level assertions
                if "deterministic" in assertion:
                    determinism_ran = True
                    det_ok = await _eval_deterministic(
                        assertion["deterministic"], scenario, last_response,
                        step_responses, client, base_url, request_timeout_s,
                        max_attempts, backoff_ms, sid,
                    )
                    if not det_ok:
                        ok = False
                        determinism_all_passed = False

                elif "plan_signature_stable_across_runs" in assertion:
                    if assertion["plan_signature_stable_across_runs"]:
                        determinism_ran = True
                        sig_ok = await _eval_plan_signature_stable(
                            scenario, last_response, step_responses, client,
                            base_url, request_timeout_s, max_attempts, backoff_ms,
                            sig_fields, sid,
                        )
                        if not sig_ok:
                            ok = False
                            determinism_all_passed = False

                elif "baseline_plan_signature" in assertion:
                    if assertion["baseline_plan_signature"]:
                        determinism_ran = True
                        bl_ok, bl_changed = _eval_baseline_signature(
                            scenario, last_response, baseline, update_baseline,
                            sig_fields, sid,
                        )
                        if bl_changed:
                            baseline_changed = True
                        if not bl_ok:
                            ok = False

                else:
                    rendered_assertion = render_json_templates(assertion, step_responses)
                    if not eval_assert(rendered_assertion, last_response, sid, step_responses=step_responses):
                        ok = False

            if ok:
                logger.info("[%s] PASS", sid)
            else:
                failed += 1
                logger.error("[%s] FAIL", sid)

        total = len(scenarios)
        passed = total - failed
        determinism_verified = determinism_ran and determinism_all_passed

        verdict = Verdict(
            factory_result="PASS" if failed == 0 else "FAIL",
            scenarios_total=total,
            scenarios_passed=passed,
            scenarios_failed=failed,
            determinism_verified=determinism_verified,
        )
        return verdict, baseline_changed

    finally:
        await client.aclose()


async def _eval_deterministic(
    det_spec: dict,
    scenario: dict,
    last_response: StepResponse,
    step_responses: list[StepResponse | None],
    client: Any,
    base_url: str,
    timeout_s: float,
    max_attempts: int,
    backoff_ms: int,
    scenario_id: str,
) -> bool:
    """Re-run the last HTTP step and compare specified fields."""
    compare_fields = det_spec.get("compare") or DEFAULT_DETERMINISTIC_COMPARE

    last_http = None
    for step in reversed(scenario["steps"]):
        if "http" in step:
            last_http = step["http"]
            break

    if last_http is None:
        logger.error("[%s] deterministic: no HTTP step to re-run", scenario_id)
        return False

    rendered_path = render_template(last_http["path"], step_responses)
    rendered_json = render_json_templates(last_http.get("json"), step_responses) if last_http.get("json") is not None else None
    url = f"{base_url.rstrip('/')}{rendered_path}"

    try:
        run_b = await send_with_retry(
            client=client, method=last_http["method"], url=url,
            json_body=rendered_json, headers=last_http.get("headers"),
            timeout_seconds=timeout_s, max_attempts=max_attempts, backoff_ms=backoff_ms,
        )
    except RuntimeError as exc:
        logger.error("[%s] deterministic: Run B failed: %s", scenario_id, exc)
        return False

    if run_b.status < 200 or run_b.status >= 300:
        logger.error("[%s] deterministic: Run B returned %d", scenario_id, run_b.status)
        return False

    ok = True
    for path in compare_fields:
        val_a = _get_field(last_response.json_body, path)
        val_b = _get_field(run_b.json_body, path)
        if val_a is None or val_b is None:
            logger.error("[%s] deterministic: path '%s' missing (A=%s, B=%s)", scenario_id, path, val_a, val_b)
            ok = False
        elif val_a != val_b:
            logger.error("[%s] deterministic: '%s' differs (A=%s, B=%s)", scenario_id, path, val_a, val_b)
            ok = False
        else:
            logger.info("[%s] deterministic: '%s' match", scenario_id, path)
    return ok


async def _eval_plan_signature_stable(
    scenario: dict,
    last_response: StepResponse,
    step_responses: list[StepResponse | None],
    client: Any,
    base_url: str,
    timeout_s: float,
    max_attempts: int,
    backoff_ms: int,
    sig_fields: list[str],
    scenario_id: str,
) -> bool:
    """Compute plan signature for Run A and Run B, check they match."""
    sig_a = compute_plan_signature(last_response.json_body, sig_fields) if last_response.json_body else None

    last_http = None
    for step in reversed(scenario["steps"]):
        if "http" in step:
            last_http = step["http"]
            break

    if last_http is None:
        logger.error("[%s] plan_signature: no HTTP step to re-run", scenario_id)
        return False

    rendered_path = render_template(last_http["path"], step_responses)
    rendered_json = render_json_templates(last_http.get("json"), step_responses) if last_http.get("json") is not None else None
    url = f"{base_url.rstrip('/')}{rendered_path}"

    try:
        run_b = await send_with_retry(
            client=client, method=last_http["method"], url=url,
            json_body=rendered_json, headers=last_http.get("headers"),
            timeout_seconds=timeout_s, max_attempts=max_attempts, backoff_ms=backoff_ms,
        )
    except RuntimeError as exc:
        logger.error("[%s] plan_signature: Run B failed: %s", scenario_id, exc)
        return False

    if run_b.status < 200 or run_b.status >= 300:
        logger.error("[%s] plan_signature: Run B returned %d", scenario_id, run_b.status)
        return False

    sig_b = compute_plan_signature(run_b.json_body, sig_fields) if run_b.json_body else None

    if sig_a is None or sig_b is None:
        logger.error("[%s] plan_signature: could not compute signature from one or both responses", scenario_id)
        return False

    hash_a, canon_a = sig_a
    hash_b, canon_b = sig_b

    if hash_a == hash_b:
        logger.info("[%s] plan_signature: match (%s)", scenario_id, hash_a)
        return True
    else:
        logger.error("[%s] plan_signature: mismatch (A=%s, B=%s)", scenario_id, hash_a, hash_b)
        logger.error("[%s] canonical_a=%s", scenario_id, canon_a)
        logger.error("[%s] canonical_b=%s", scenario_id, canon_b)
        return False


def _eval_baseline_signature(
    scenario: dict,
    last_response: StepResponse,
    baseline: Baseline,
    update_baseline: bool,
    sig_fields: list[str],
    scenario_id: str,
) -> tuple[bool, bool]:
    """Compare plan signature against baseline. Returns (passed, baseline_changed)."""
    sig = compute_plan_signature(last_response.json_body, sig_fields) if last_response.json_body else None
    if sig is None:
        logger.error("[%s] baseline: could not compute signature", scenario_id)
        return False, False

    hash_val, canonical = sig
    existing = baseline.items.get(scenario_id)

    if existing is not None:
        if existing.hash == hash_val:
            logger.info("[%s] baseline: match (%s)", scenario_id, hash_val)
            return True, False
        elif update_baseline:
            logger.info("[%s] baseline: updated (old=%s, new=%s)", scenario_id, existing.hash, hash_val)
            baseline.record(scenario_id, hash_val, canonical)
            return True, True
        else:
            logger.error("[%s] baseline: mismatch (expected=%s, actual=%s)", scenario_id, existing.hash, hash_val)
            return False, False
    else:
        if update_baseline:
            logger.info("[%s] baseline: recorded new (%s)", scenario_id, hash_val)
            baseline.record(scenario_id, hash_val, canonical)
            return True, True
        else:
            logger.error("[%s] baseline: no existing baseline (run with --update-baseline)", scenario_id)
            return False, False


def _get_field(json_body: Any, path: str) -> Any | None:
    if json_body is None:
        return None
    if "." in path:
        return resolve_dotted_path(json_body, path)
    if isinstance(json_body, dict):
        return json_body.get(path)
    return None


async def run_scenario_pack_from_cli(
    pack_path: str,
    base_url_override: str | None = None,
    health_path_override: str | None = None,
    verdict_path: str | None = None,
    baseline_path: str | None = None,
    update_baseline: bool = False,
    signature_fields: list[str] | None = None,
) -> int:
    """CLI entry point for running a single scenario pack.

    Returns exit code: 0 for PASS, 1 for FAIL.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )

    pack = _load_pack(pack_path)
    pack_name = pack.get("name", "unknown")

    # Resolve baseline path
    if baseline_path:
        bl_path = Path(baseline_path)
    else:
        factory_dir = Path(pack_path).resolve().parent
        # Walk up to find a directory named factory or use parent
        while factory_dir.name not in ("factory", "") and factory_dir != factory_dir.parent:
            factory_dir = factory_dir.parent
        bl_path = factory_dir / "baselines" / f"{pack_name}.json"

    baseline = Baseline.load(bl_path) or Baseline(pack_name=pack_name)

    # Safety: check baseline pack name
    if baseline.items and baseline.pack_name and baseline.pack_name != pack_name:
        logger.error("Baseline pack_name mismatch: baseline=%s, current=%s", baseline.pack_name, pack_name)
        print("\nFAIL\n")
        return 1

    try:
        verdict, baseline_changed = await run_scenario_pack(
            pack_path=pack_path,
            baseline=baseline,
            update_baseline=update_baseline,
            base_url_override=base_url_override,
            signature_fields=signature_fields,
            health_path_override=health_path_override,
        )
    except Exception as exc:
        logger.error("Pack execution failed: %s", exc)
        verdict = Verdict.fail_verdict()
        baseline_changed = False

    # Save baseline if changed
    if baseline_changed and update_baseline:
        baseline.save(bl_path)
        logger.info("Baseline saved: %s", bl_path)

    # Write verdict
    if verdict_path:
        v_path = Path(verdict_path)
    else:
        v_path = Path(pack_path).parent / "verdict.json"
    verdict.save(v_path)
    logger.info("Verdict written: %s", v_path)

    print(verdict.to_json())

    if verdict.factory_result == "PASS":
        print("\nPASS\n")
        return 0
    else:
        print("\nFAIL\n")
        return 1
