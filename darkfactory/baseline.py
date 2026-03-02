"""Baseline management for plan signature regression testing."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class BaselineItem:
    hash: str
    canonical: str


@dataclass
class Baseline:
    version: int = 1
    pack_name: str = ""
    created_at: str = ""
    updated_at: str = ""
    items: dict[str, BaselineItem] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> Baseline | None:
        """Load a baseline from a JSON file. Returns None if not found or invalid."""
        if not path.is_file():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            items = {}
            for k, v in raw.get("items", {}).items():
                items[k] = BaselineItem(hash=v["hash"], canonical=v["canonical"])
            return cls(
                version=raw.get("version", 1),
                pack_name=raw.get("pack_name", ""),
                created_at=raw.get("created_at", ""),
                updated_at=raw.get("updated_at", ""),
                items=items,
            )
        except (json.JSONDecodeError, KeyError, TypeError):
            return None

    def save(self, path: Path) -> None:
        """Save baseline to a JSON file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        data: dict[str, Any] = {
            "version": self.version,
            "pack_name": self.pack_name,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "items": {
                k: {"hash": v.hash, "canonical": v.canonical}
                for k, v in self.items.items()
            },
        }
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def record(self, scenario_id: str, hash_val: str, canonical: str) -> None:
        """Record or update a baseline item."""
        self.items[scenario_id] = BaselineItem(hash=hash_val, canonical=canonical)
        self.updated_at = _now_iso()
        if not self.created_at:
            self.created_at = self.updated_at


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
