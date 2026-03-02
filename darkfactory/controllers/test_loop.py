"""Test loop controller — iterative test generation and execution."""

from __future__ import annotations

import json
import logging
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from darkfactory.baseline import Baseline
from darkfactory.config import FactoryConfig, load_config, resolve_path
from darkfactory.pack_validator import PackValidationError, validate_scenario_pack
from darkfactory.runner import run_scenario_pack
from darkfactory.verdict import Verdict

logger = logging.getLogger("darkfactory.test_loop")

SPEC_FILES = [
    "system.md",
    "invariants.md",
    "acceptance.md",
    "contract.yaml",
    "test_agent_prompt.md",
]
OPTIONAL_SPEC_FILES = [
    "scope.md",
    "coder_agent_prompt.md",
]

AGENT_REQUEST_FILENAME = "agent_request.json"
AGENT_RESPONSE_FILENAME = "agent_response.json"
POLL_INTERVAL_SECONDS = 2


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _load_spec_files(spec_dir: Path) -> dict[str, str]:
    specs: dict[str, str] = {}
    for name in SPEC_FILES:
        path = spec_dir / name
        if path.is_file():
            specs[name] = path.read_text(encoding="utf-8")
        else:
            logger.warning("Spec file missing: %s", path)
    for name in OPTIONAL_SPEC_FILES:
        path = spec_dir / name
        if path.is_file():
            specs[name] = path.read_text(encoding="utf-8")
    return specs


def _copy_spec_files(spec_dir: Path, context_dir: Path) -> None:
    context_dir.mkdir(parents=True, exist_ok=True)
    for name in SPEC_FILES + OPTIONAL_SPEC_FILES:
        src = spec_dir / name
        if src.is_file():
            shutil.copy2(src, context_dir / name)


def _determinism_required(acceptance_text: str) -> bool:
    return "DETERMINISM_OPTIONAL" not in acceptance_text


def _build_context_blob(
    specs: dict[str, str],
    iteration: int,
    base_url: str,
    previous_pack: dict | None,
    previous_verdict: dict | None,
    previous_log: str | None,
) -> dict[str, Any]:
    return {
        "iteration": iteration,
        "base_url": base_url,
        "spec": specs,
        "previous_pack": previous_pack,
        "previous_verdict": previous_verdict,
        "previous_log": previous_log,
    }


def _write_agent_request(out_dir: Path, blob: dict) -> Path:
    path = out_dir / AGENT_REQUEST_FILENAME
    path.write_text(json.dumps(blob, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def _wait_for_agent_response(
    out_dir: Path,
    request_path: Path,
    timeout_seconds: int,
) -> dict | None:
    path = out_dir / AGENT_RESPONSE_FILENAME
    logger.info("Waiting for agent response at: %s", path)
    request_mtime = request_path.stat().st_mtime

    deadline = time.time() + timeout_seconds if timeout_seconds > 0 else None
    while True:
        if path.is_file() and path.stat().st_mtime >= request_mtime:
            break
        if deadline is not None and time.time() > deadline:
            logger.warning("Timed out waiting for agent response after %ds", timeout_seconds)
            return None
        time.sleep(POLL_INTERVAL_SECONDS)

    text = path.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        logger.warning("agent_response.json is not valid JSON: %s", exc)
        return None


def _check_acceptance(verdict: Verdict, require_determinism: bool) -> bool:
    if verdict.factory_result != "PASS":
        return False
    if require_determinism and not verdict.determinism_verified:
        return False
    return True


def _write_summary(
    summary_path: Path,
    iterations_run: int,
    final_status: str,
    pass_iteration: int | None,
    last_verdict: dict,
    pack_paths: list[str],
    verdict_paths: list[str],
) -> None:
    summary = {
        "iterations_run": iterations_run,
        "final_status": final_status,
        "pass_iteration": pass_iteration,
        "last_verdict": last_verdict,
        "pack_paths": pack_paths,
        "verdict_paths": verdict_paths,
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Summary written: %s", summary_path)


async def run_test_loop(
    config_path: str,
    max_iterations: int = 10,
    base_url_override: str | None = None,
    agent_timeout_seconds: int = 1800,
    update_baseline: bool = False,
    output_dir: str | None = None,
) -> int:
    """Run the test generation loop.

    Args:
        output_dir: If provided, use this directory for output instead of
                    generating a timestamped subdirectory under runs_dir.

    Returns 0 on PASS, 1 on failure/exhaustion.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )

    config = load_config(config_path)
    display = config.project.display_name
    base_url = base_url_override or config.service.base_url

    spec_dir = resolve_path(config, config.spec_dir)
    specs = _load_spec_files(spec_dir)
    require_det = _determinism_required(specs.get("acceptance.md", ""))
    logger.info("Determinism required: %s", require_det)

    runs_dir = resolve_path(config, config.runs_dir)
    if output_dir:
        out_dir = Path(output_dir).resolve()
    else:
        out_dir = (runs_dir / _timestamp()).resolve()
    packs_dir = out_dir / "packs"
    verdicts_dir = out_dir / "verdicts"
    logs_dir = out_dir / "logs"
    context_dir = out_dir / "context"

    for d in [packs_dir, verdicts_dir, logs_dir, context_dir]:
        d.mkdir(parents=True, exist_ok=True)

    _copy_spec_files(spec_dir, context_dir)
    logger.info("Output directory: %s", out_dir)

    baselines_dir = resolve_path(config, config.baselines_dir)
    baselines_dir.mkdir(parents=True, exist_ok=True)

    previous_pack: dict | None = None
    previous_verdict: dict | None = None
    previous_log: str | None = None
    pack_paths_list: list[str] = []
    verdict_paths_list: list[str] = []
    pass_iteration: int | None = None
    final_status = "MAX_ITERATIONS_EXHAUSTED"
    iterations_run = 0

    for iteration in range(1, max_iterations + 1):
        iterations_run = iteration
        logger.info("===== Iteration %d/%d =====", iteration, max_iterations)

        blob = _build_context_blob(
            specs=specs,
            iteration=iteration,
            base_url=base_url,
            previous_pack=previous_pack,
            previous_verdict=previous_verdict,
            previous_log=previous_log,
        )
        req_path = _write_agent_request(out_dir, blob)
        logger.info("Agent request written: %s", req_path)

        pack_data = _wait_for_agent_response(out_dir, req_path, agent_timeout_seconds)
        if pack_data is None:
            previous_pack = None
            previous_verdict = {"error": "agent response missing or invalid"}
            previous_log = None
            continue

        pack_data["base_url"] = base_url

        try:
            validate_scenario_pack(pack_data)
        except PackValidationError as exc:
            logger.warning("Pack validation failed: %s", exc)
            previous_pack = pack_data
            previous_verdict = {"error": f"pack validation failed: {exc}"}
            previous_log = None
            continue

        pack_path = packs_dir / f"iteration_{iteration}.json"
        pack_path.write_text(json.dumps(pack_data, indent=2, ensure_ascii=False), encoding="utf-8")
        pack_paths_list.append(str(pack_path))

        response_file = out_dir / AGENT_RESPONSE_FILENAME
        response_file.unlink(missing_ok=True)

        verdict_path = verdicts_dir / f"iteration_{iteration}.json"
        bl_path = baselines_dir / f"{pack_data.get('name', 'unknown')}.json"
        baseline = Baseline.load(bl_path) or Baseline(pack_name=pack_data.get("name", "unknown"))

        try:
            verdict, bl_changed = await run_scenario_pack(
                pack_path=str(pack_path),
                baseline=baseline,
                update_baseline=update_baseline,
                base_url_override=base_url,
                signature_fields=config.signature_fields,
            )
        except Exception as exc:
            logger.error("Runner failed: %s", exc)
            previous_pack = pack_data
            previous_verdict = {"error": f"runner failed: {exc}"}
            previous_log = None
            continue

        if bl_changed and update_baseline:
            baseline.save(bl_path)

        verdict.save(verdict_path)
        verdict_paths_list.append(str(verdict_path))
        previous_verdict = verdict.to_dict()
        previous_pack = pack_data

        logger.info("Verdict: %s", json.dumps(verdict.to_dict(), indent=2))

        if _check_acceptance(verdict, require_det):
            logger.info("PASS on iteration %d!", iteration)
            pass_iteration = iteration
            final_status = "PASS"
            break
        else:
            logger.info("Not yet passing. Continuing...")

    summary_path = out_dir / "summary.json"
    _write_summary(
        summary_path=summary_path,
        iterations_run=iterations_run,
        final_status=final_status,
        pass_iteration=pass_iteration,
        last_verdict=previous_verdict or {},
        pack_paths=pack_paths_list,
        verdict_paths=verdict_paths_list,
    )

    return 0 if final_status == "PASS" else 1
