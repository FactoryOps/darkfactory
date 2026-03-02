"""Plan signature computation for determinism verification."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def _sort_json_value(value: Any) -> Any:
    """Recursively sort all object keys in a JSON value for stable serialization."""
    if isinstance(value, dict):
        return {k: _sort_json_value(v) for k, v in sorted(value.items())}
    elif isinstance(value, list):
        return [_sort_json_value(item) for item in value]
    return value


def compute_plan_signature(
    json_response: Any,
    fields: list[str],
) -> tuple[str, str] | None:
    """Compute a deterministic plan signature from an HTTP response JSON.

    Extracts the specified fields, normalizes key order, serializes to
    canonical JSON, and returns (sha256_hex, canonical_json).

    Returns None if json_response is not a dict or fields cannot be extracted.
    """
    if not isinstance(json_response, dict):
        return None

    canonical_parts: dict[str, Any] = {}
    for field_name in sorted(fields):
        val = json_response.get(field_name)
        if val is None:
            canonical_parts[field_name] = None
        else:
            canonical_parts[field_name] = _sort_json_value(val)

    canonical_json = json.dumps(canonical_parts, sort_keys=True, separators=(",", ":"))
    hash_hex = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

    return hash_hex, canonical_json
