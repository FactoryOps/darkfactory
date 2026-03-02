"""Verdict data model for factory run results."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class Verdict:
    factory_result: str  # "PASS" or "FAIL"
    scenarios_total: int = 0
    scenarios_passed: int = 0
    scenarios_failed: int = 0
    determinism_verified: bool = False
    timestamp: str = ""

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def to_dict(self) -> dict:
        return {
            "factory_result": self.factory_result,
            "scenarios_total": self.scenarios_total,
            "scenarios_passed": self.scenarios_passed,
            "scenarios_failed": self.scenarios_failed,
            "determinism_verified": self.determinism_verified,
            "timestamp": self.timestamp,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> Verdict | None:
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(
                factory_result=data.get("factory_result", "FAIL"),
                scenarios_total=data.get("scenarios_total", 0),
                scenarios_passed=data.get("scenarios_passed", 0),
                scenarios_failed=data.get("scenarios_failed", 0),
                determinism_verified=data.get("determinism_verified", False),
                timestamp=data.get("timestamp", ""),
            )
        except (json.JSONDecodeError, TypeError):
            return None

    @classmethod
    def fail_verdict(cls, error: str | None = None) -> Verdict:
        return cls(factory_result="FAIL")
