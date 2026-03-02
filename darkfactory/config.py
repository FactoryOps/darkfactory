"""Load and validate factory.yaml configuration."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class ProjectConfig:
    name: str
    display_name: str


@dataclass
class ServiceConfig:
    base_url: str = "http://localhost:8080"
    health_path: str = "/health"
    health_timeout: int = 60


@dataclass
class DockerConfig:
    compose_file: str | None = None


@dataclass
class PacksConfig:
    default: str = "inputs/scenario_pack.defaults.json"
    holdout: str | None = None


@dataclass
class FactoryConfig:
    project: ProjectConfig
    service: ServiceConfig = field(default_factory=ServiceConfig)
    docker: DockerConfig = field(default_factory=DockerConfig)
    packs: PacksConfig = field(default_factory=PacksConfig)
    spec_dir: str = "spec"
    baselines_dir: str = "baselines"
    runs_dir: str = "runs"
    signature_fields: list[str] = field(default_factory=list)

    # Resolved at load time
    factory_root: Path = field(default_factory=lambda: Path("."))


_ENV_VAR_RE = re.compile(r"\$\{(\w+)(?::([^}]*))?\}")


def _resolve_env_vars(value: str) -> str:
    """Resolve ${VAR} and ${VAR:default} patterns in string values."""
    def _replace(match: re.Match) -> str:
        var_name = match.group(1)
        default = match.group(2)
        env_val = os.environ.get(var_name)
        if env_val is not None:
            return env_val
        if default is not None:
            return default
        return match.group(0)
    return _ENV_VAR_RE.sub(_replace, value)


def _get(data: dict[str, Any], *keys: str, default: Any = None) -> Any:
    current = data
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key, default)
        if current is default:
            return default
    return current


def load_config(config_path: str | Path) -> FactoryConfig:
    """Load a factory.yaml configuration file.

    Args:
        config_path: Path to the factory.yaml file.

    Returns:
        Parsed and validated FactoryConfig.

    Raises:
        FileNotFoundError: If the config file does not exist.
        ValueError: If required fields are missing.
    """
    config_path = Path(config_path).resolve()
    if not config_path.is_file():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    factory_root = config_path.parent

    # Project (required)
    project_name = _get(raw, "project", "name")
    if not project_name:
        raise ValueError("factory.yaml: project.name is required")
    project_display = _get(raw, "project", "display_name", default=project_name)

    # Service
    base_url = _resolve_env_vars(_get(raw, "service", "base_url", default="http://localhost:8080"))
    health_path = _get(raw, "service", "health_path", default="/health")
    health_timeout = int(_get(raw, "service", "health_timeout", default=60))

    # Docker
    compose_file = _get(raw, "docker", "compose_file")

    # Packs
    default_pack = _get(raw, "packs", "default", default="inputs/scenario_pack.defaults.json")
    holdout_pack = _get(raw, "packs", "holdout")

    # Directories
    spec_dir = _get(raw, "spec_dir", default="spec")
    baselines_dir = _get(raw, "baselines_dir", default="baselines")
    runs_dir = _get(raw, "runs_dir", default="runs")

    # Signature fields
    sig_fields = _get(raw, "signature_fields", default=[])
    if not isinstance(sig_fields, list):
        sig_fields = []

    return FactoryConfig(
        project=ProjectConfig(name=project_name, display_name=project_display),
        service=ServiceConfig(base_url=base_url, health_path=health_path, health_timeout=health_timeout),
        docker=DockerConfig(compose_file=compose_file),
        packs=PacksConfig(default=default_pack, holdout=holdout_pack),
        spec_dir=spec_dir,
        baselines_dir=baselines_dir,
        runs_dir=runs_dir,
        signature_fields=sig_fields,
        factory_root=factory_root,
    )


def resolve_path(config: FactoryConfig, relative: str) -> Path:
    """Resolve a path relative to the factory root."""
    return (config.factory_root / relative).resolve()
