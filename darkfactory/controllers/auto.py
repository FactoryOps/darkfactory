"""Autonomous mode controller — agent driver + repair loop, fully unattended."""

from __future__ import annotations

import asyncio
import logging
import subprocess
import threading
import time
from pathlib import Path

from darkfactory.config import load_config, resolve_path
from darkfactory.controllers.repair_loop import run_repair_loop
from darkfactory.http_client import health_check as _health_check

logger = logging.getLogger("darkfactory.auto")


async def run_auto(
    config_path: str,
    agent_cmd: str,
    test_cmd: str | None = None,
    triage_cmd: str | None = None,
    coder_cmd: str | None = None,
    skip_docker: bool = False,
    max_fix_iterations: int = 5,
    test_iterations: int = 10,
    update_baseline: bool = False,
) -> int:
    """Run fully autonomous mode: docker → health → agent driver → repair loop.

    Returns 0 on PASS, 1 on failure.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )

    config = load_config(config_path)
    display = config.project.display_name
    base_url = config.service.base_url

    test_cmd = test_cmd or agent_cmd
    triage_cmd = triage_cmd or agent_cmd
    coder_cmd = coder_cmd or agent_cmd

    print("=" * 50)
    print(f"  {display} Dark Factory — Autonomous Mode")
    print("=" * 50)
    print()
    logger.info("base-url: %s", base_url)
    logger.info("test-cmd: %s", test_cmd)
    logger.info("triage-cmd: %s", triage_cmd)
    logger.info("coder-cmd: %s", coder_cmd)
    logger.info("skip-docker: %s", skip_docker)

    compose_path = None
    if config.docker.compose_file:
        compose_path = resolve_path(config, config.docker.compose_file)

    # Start docker if configured
    if not skip_docker and compose_path and compose_path.is_file():
        logger.info("Starting docker compose services...")
        try:
            subprocess.run(
                ["docker", "compose", "-f", str(compose_path), "up", "-d", "--build"],
                check=True, capture_output=True, text=True, timeout=300,
            )
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
            logger.error("Docker compose start failed: %s", exc)
            return 1

        # Wait for health
        import httpx
        async with httpx.AsyncClient() as client:
            try:
                await _health_check(
                    client, base_url, config.service.health_path,
                    config.service.health_timeout,
                )
            except RuntimeError as exc:
                logger.error("Health check failed: %s", exc)
                return 1

    # Start agent driver in background
    runs_dir = resolve_path(config, config.runs_dir)
    runs_dir.mkdir(parents=True, exist_ok=True)
    spec_dir = resolve_path(config, config.spec_dir)

    driver_args = dict(
        runs_dir=runs_dir, spec_dir=spec_dir,
        test_cmd=test_cmd, triage_cmd=triage_cmd, coder_cmd=coder_cmd,
    )
    driver_proc = _start_agent_driver(**driver_args)

    # Monitor driver in a background thread — restart if it crashes
    stop_monitor = threading.Event()
    monitor = _DriverMonitor(driver_args, driver_proc, stop_monitor)
    monitor.start()

    try:
        # Run repair loop
        exit_code = await run_repair_loop(
            config_path=config_path,
            max_fix_iterations=max_fix_iterations,
            test_iterations=test_iterations,
            update_baseline=update_baseline,
        )
    finally:
        # Stop driver monitor
        stop_monitor.set()
        monitor.join(timeout=5)

        # Stop agent driver
        proc = monitor.current_proc
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()

        # Stop docker
        if not skip_docker and compose_path and compose_path.is_file():
            logger.info("Stopping docker services...")
            try:
                subprocess.run(
                    ["docker", "compose", "-f", str(compose_path), "down", "--volumes", "--remove-orphans"],
                    check=False, capture_output=True, text=True, timeout=60,
                )
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass

    print()
    if exit_code == 0:
        print("=" * 50)
        print("  FACTORY CONVERGED — ALL TESTS PASS")
        print("=" * 50)
    else:
        print("=" * 50)
        print("  FACTORY DID NOT CONVERGE")
        print("=" * 50)

    return exit_code


class _DriverMonitor(threading.Thread):
    """Background thread that restarts the agent driver if it crashes."""

    def __init__(
        self,
        driver_args: dict,
        initial_proc: subprocess.Popen | None,
        stop_event: threading.Event,
        check_interval: float = 5.0,
    ) -> None:
        super().__init__(daemon=True, name="driver-monitor")
        self._args = driver_args
        self.current_proc = initial_proc
        self._stop = stop_event
        self._interval = check_interval

    def run(self) -> None:
        while not self._stop.is_set():
            if self.current_proc is not None and self.current_proc.poll() is not None:
                rc = self.current_proc.returncode
                logger.warning("Agent driver crashed (exit %d) — restarting...", rc)
                self.current_proc = _start_agent_driver(**self._args)
            self._stop.wait(self._interval)


def _start_agent_driver(
    runs_dir: Path,
    spec_dir: Path,
    test_cmd: str,
    triage_cmd: str,
    coder_cmd: str,
) -> subprocess.Popen | None:
    """Start the Python agent driver as a subprocess."""
    try:
        import sys
        proc = subprocess.Popen(
            [
                sys.executable, "-m", "darkfactory.agents.driver",
                "--watch-dir", str(runs_dir),
                "--spec-dir", str(spec_dir),
                "--test-cmd", test_cmd,
                "--triage-cmd", triage_cmd,
                "--coder-cmd", coder_cmd,
            ],
        )
        logger.info("Agent driver started (PID %d)", proc.pid)
        return proc
    except OSError as exc:
        logger.error("Failed to start agent driver: %s", exc)
        return None
