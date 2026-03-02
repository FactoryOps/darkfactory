"""Gate mode controller — CI gate that runs default + optional holdout packs."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from darkfactory.baseline import Baseline
from darkfactory.config import FactoryConfig, load_config, resolve_path
from darkfactory.runner import run_scenario_pack
from darkfactory.verdict import Verdict

logger = logging.getLogger("darkfactory.gate")


async def run_gate(
    config_path: str,
    run_holdout: bool = False,
    update_baseline: bool = False,
) -> int:
    """Run gate mode: default pack + optional holdout, aggregate verdict.

    Returns 0 on PASS, 1 on FAIL.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )

    config = load_config(config_path)
    display = config.project.display_name

    print("=" * 50)
    print(f"  {display} Dark Factory — Gate Mode")
    print("=" * 50)
    print()

    # Optionally start docker
    if config.docker.compose_file:
        compose_path = resolve_path(config, config.docker.compose_file)
        if compose_path.is_file():
            logger.info("Starting docker compose services...")
            try:
                subprocess.run(
                    ["docker", "compose", "-f", str(compose_path), "up", "-d", "--build"],
                    check=True, capture_output=True, text=True, timeout=300,
                )
            except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
                logger.warning("Docker compose start failed (continuing): %s", exc)

    base_url = config.service.base_url

    # Run default pack
    default_pack = resolve_path(config, config.packs.default)
    if not default_pack.is_file():
        logger.error("Default pack not found: %s", default_pack)
        return 1

    baselines_dir = resolve_path(config, config.baselines_dir)
    baselines_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Running default pack: %s", default_pack)
    default_bl_path = baselines_dir / "default.json"
    default_bl = Baseline.load(default_bl_path) or Baseline(pack_name="default")
    try:
        default_verdict, default_bl_changed = await run_scenario_pack(
            pack_path=str(default_pack),
            baseline=default_bl,
            update_baseline=update_baseline,
            base_url_override=base_url,
            signature_fields=config.signature_fields,
        )
    except Exception as exc:
        logger.error("Default pack failed: %s", exc)
        default_verdict = Verdict.fail_verdict()
        default_bl_changed = False

    if default_bl_changed and update_baseline:
        default_bl.save(default_bl_path)

    # Run holdout pack
    holdout_verdict: Verdict | None = None
    if run_holdout and config.packs.holdout:
        holdout_pack = resolve_path(config, config.packs.holdout)
        if holdout_pack.is_file():
            logger.info("Running holdout pack: %s", holdout_pack)
            holdout_bl_path = baselines_dir / "holdout.json"
            holdout_bl = Baseline.load(holdout_bl_path) or Baseline(pack_name="holdout")
            try:
                holdout_verdict, holdout_bl_changed = await run_scenario_pack(
                    pack_path=str(holdout_pack),
                    baseline=holdout_bl,
                    update_baseline=update_baseline,
                    base_url_override=base_url,
                    signature_fields=config.signature_fields,
                )
            except Exception as exc:
                logger.error("Holdout pack failed: %s", exc)
                holdout_verdict = Verdict.fail_verdict()
                holdout_bl_changed = False

            if holdout_bl_changed and update_baseline:
                holdout_bl.save(holdout_bl_path)
        else:
            logger.warning("Holdout pack not found: %s", holdout_pack)

    # Aggregate
    overall = "PASS"
    if default_verdict.factory_result != "PASS":
        overall = "FAIL"
    if holdout_verdict and holdout_verdict.factory_result != "PASS":
        overall = "FAIL"

    # Check determinism — both packs must pass if they ran determinism checks
    determinism_verified = default_verdict.determinism_verified
    if holdout_verdict:
        determinism_verified = default_verdict.determinism_verified and holdout_verdict.determinism_verified

    # Check if determinism is optional
    spec_dir = resolve_path(config, config.spec_dir)
    acceptance_path = spec_dir / "acceptance.md"
    determinism_optional = False
    if acceptance_path.is_file():
        acceptance_text = acceptance_path.read_text(encoding="utf-8")
        determinism_optional = "DETERMINISM_OPTIONAL" in acceptance_text

    if not determinism_verified and not determinism_optional:
        overall = "FAIL"

    # Write combined verdict
    final_verdict = Verdict(
        factory_result=overall,
        scenarios_total=default_verdict.scenarios_total + (holdout_verdict.scenarios_total if holdout_verdict else 0),
        scenarios_passed=default_verdict.scenarios_passed + (holdout_verdict.scenarios_passed if holdout_verdict else 0),
        scenarios_failed=default_verdict.scenarios_failed + (holdout_verdict.scenarios_failed if holdout_verdict else 0),
        determinism_verified=determinism_verified,
    )

    verdict_path = config.factory_root / "verdict.json"
    final_verdict.save(verdict_path)
    logger.info("Verdict written: %s", verdict_path)
    print(final_verdict.to_json())

    print()
    print("=" * 50)
    if overall == "PASS":
        print("  FACTORY ACCEPTED")
    else:
        print("  FACTORY REJECTED")
    print("=" * 50)

    # Shutdown docker
    if config.docker.compose_file:
        compose_path = resolve_path(config, config.docker.compose_file)
        if compose_path.is_file():
            try:
                subprocess.run(
                    ["docker", "compose", "-f", str(compose_path), "down", "--volumes", "--remove-orphans"],
                    check=False, capture_output=True, text=True, timeout=60,
                )
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass

    return 0 if overall == "PASS" else 1
