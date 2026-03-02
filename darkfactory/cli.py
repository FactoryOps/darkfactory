"""Dark Factory CLI — entry point for all commands."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import click

from darkfactory import __version__


@click.group()
@click.version_option(version=__version__, prog_name="darkfactory")
def main() -> None:
    """Dark Factory — Generic API behavioral testing and autonomous repair."""


@main.command()
@click.option("--pack", required=True, type=click.Path(exists=True), help="Path to scenario pack JSON.")
@click.option("--base-url", default=None, help="Override base URL from the pack.")
@click.option("--health-path", default=None, help="Health check endpoint path (overrides pack setting).")
@click.option("--verdict-path", default=None, help="Path to write verdict JSON.")
@click.option("--baseline-path", default=None, help="Path to baseline JSON.")
@click.option("--update-baseline", is_flag=True, default=False, help="Record/update baseline signatures.")
def run(pack: str, base_url: str | None, health_path: str | None, verdict_path: str | None, baseline_path: str | None, update_baseline: bool) -> None:
    """Run a single scenario pack against a target API."""
    from darkfactory.runner import run_scenario_pack_from_cli

    exit_code = asyncio.run(run_scenario_pack_from_cli(
        pack_path=pack,
        base_url_override=base_url,
        health_path_override=health_path,
        verdict_path=verdict_path,
        baseline_path=baseline_path,
        update_baseline=update_baseline,
    ))
    sys.exit(exit_code)


@main.command()
@click.option("--config", "config_path", default="factory.yaml", type=click.Path(), help="Path to factory.yaml.")
@click.option("--holdout/--no-holdout", default=False, help="Also run holdout pack.")
@click.option("--update-baseline", is_flag=True, default=False, help="Record/update baseline plan signatures.")
def gate(config_path: str, holdout: bool, update_baseline: bool) -> None:
    """CI gate mode — run default (and optionally holdout) packs, exit pass/fail."""
    from darkfactory.controllers.gate import run_gate

    exit_code = asyncio.run(run_gate(
        config_path=config_path,
        run_holdout=holdout,
        update_baseline=update_baseline,
    ))
    sys.exit(exit_code)


@main.command()
@click.option("--config", "config_path", default="factory.yaml", type=click.Path(), help="Path to factory.yaml.")
@click.option("--iterations", default=10, type=int, help="Max test iterations.")
@click.option("--base-url", default=None, help="Override base URL.")
@click.option("--agent-timeout", default=1800, type=int, help="Seconds to wait for agent response.")
@click.option("--update-baseline", is_flag=True, default=False, help="Record/update baseline plan signatures.")
def loop(config_path: str, iterations: int, base_url: str | None, agent_timeout: int, update_baseline: bool) -> None:
    """Test generation loop — iteratively generate and run scenario packs."""
    from darkfactory.controllers.test_loop import run_test_loop

    exit_code = asyncio.run(run_test_loop(
        config_path=config_path,
        max_iterations=iterations,
        base_url_override=base_url,
        agent_timeout_seconds=agent_timeout,
        update_baseline=update_baseline,
    ))
    sys.exit(exit_code)


@main.command()
@click.option("--config", "config_path", default="factory.yaml", type=click.Path(), help="Path to factory.yaml.")
@click.option("--max-fix-iterations", default=5, type=int, help="Max repair cycles.")
@click.option("--test-iterations", default=1, type=int, help="Max test iterations per repair cycle (default: 1).")
@click.option("--base-url", default=None, help="Override base URL.")
@click.option("--agent-timeout", default=1800, type=int, help="Seconds to wait for test agent response (default: 1800).")
@click.option("--triage-timeout", default=1200, type=int, help="Seconds to wait for triage agent response (default: 1200).")
@click.option("--patch-timeout", default=1800, type=int, help="Seconds to wait for coder agent response (default: 1800).")
@click.option("--rebuild-cmd", default=None, help="Shell command to rebuild after patches.")
@click.option("--restart-cmd", default=None, help="Shell command to restart service after rebuild.")
@click.option("--no-commit", is_flag=True, default=False, help="Skip auto-committing patches to git.")
@click.option("--update-baseline", is_flag=True, default=False, help="Record/update baseline plan signatures.")
def repair(config_path: str, max_fix_iterations: int, test_iterations: int,
           base_url: str | None, agent_timeout: int, triage_timeout: int,
           patch_timeout: int, rebuild_cmd: str | None, restart_cmd: str | None,
           no_commit: bool, update_baseline: bool) -> None:
    """Repair loop — triage, patch, rebuild, retest until pass or exhausted."""
    from darkfactory.controllers.repair_loop import run_repair_loop

    exit_code = asyncio.run(run_repair_loop(
        config_path=config_path,
        max_fix_iterations=max_fix_iterations,
        test_iterations=test_iterations,
        base_url_override=base_url,
        agent_timeout_seconds=agent_timeout,
        triage_timeout_seconds=triage_timeout,
        patch_timeout_seconds=patch_timeout,
        rebuild_cmd=rebuild_cmd,
        restart_cmd=restart_cmd,
        no_commit=no_commit,
        update_baseline=update_baseline,
    ))
    sys.exit(exit_code)


@main.command()
@click.option("--config", "config_path", default="factory.yaml", type=click.Path(), help="Path to factory.yaml.")
@click.option("--agent-cmd", required=True, help="Default agent CLI command for all roles.")
@click.option("--test-cmd", default=None, help="Override agent for test generation.")
@click.option("--triage-cmd", default=None, help="Override agent for triage.")
@click.option("--coder-cmd", default=None, help="Override agent for code repair.")
@click.option("--skip-docker", is_flag=True, default=False, help="Don't start/stop Docker — assume service is already running.")
@click.option("--max-fix-iterations", default=5, type=int, help="Max repair cycles before giving up (default: 5).")
@click.option("--test-iterations", default=1, type=int, help="Max test generation passes per repair cycle (default: 1).")
@click.option("--update-baseline", is_flag=True, default=False, help="Record/update baseline plan signatures.")
def auto(config_path: str, agent_cmd: str, test_cmd: str | None,
         triage_cmd: str | None, coder_cmd: str | None, skip_docker: bool,
         max_fix_iterations: int, test_iterations: int, update_baseline: bool) -> None:
    """Autonomous mode — agent driver + repair loop, fully unattended."""
    from darkfactory.controllers.auto import run_auto

    exit_code = asyncio.run(run_auto(
        config_path=config_path,
        agent_cmd=agent_cmd,
        test_cmd=test_cmd,
        triage_cmd=triage_cmd,
        coder_cmd=coder_cmd,
        skip_docker=skip_docker,
        max_fix_iterations=max_fix_iterations,
        test_iterations=test_iterations,
        update_baseline=update_baseline,
    ))
    sys.exit(exit_code)


@main.command()
@click.option("--openapi", required=True, type=click.Path(exists=True), help="Path to OpenAPI 3.x spec (YAML or JSON).")
@click.option("--name", required=True, help="Project short name (e.g., tmf620-product-catalog).")
@click.option("--display-name", default=None, help="Human-readable project name.")
@click.option("--base-url", default=None, help="Override base URL from spec.")
@click.option("--health-path", default="/health", help="Health check endpoint path.")
@click.option("--output", "output_dir", default=".", type=click.Path(), help="Output directory for generated project.")
def init(openapi: str, name: str, display_name: str | None, base_url: str | None,
         health_path: str, output_dir: str) -> None:
    """Scaffold a new dark factory project from an OpenAPI spec."""
    from darkfactory.init.scaffold import scaffold_project

    scaffold_project(
        openapi_path=openapi,
        project_name=name,
        display_name=display_name or name,
        base_url_override=base_url,
        health_path=health_path,
        output_dir=output_dir,
    )
    click.echo(f"Project scaffolded at: {Path(output_dir).resolve()}")


if __name__ == "__main__":
    main()
