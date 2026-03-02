"""Template resolution for {{steps.N.field}} placeholders in scenario packs."""

from __future__ import annotations

import re
from typing import Any

from darkfactory.http_client import StepResponse

_TEMPLATE_RE = re.compile(r"\{\{steps\.(\d+)\.([\w.]+)\}\}")


def _resolve_dotted_path(root: Any, path: str) -> Any | None:
    """Resolve a dotted path like 'final_state.fixed' against a JSON value."""
    current = root
    for segment in path.split("."):
        if isinstance(current, dict):
            current = current.get(segment)
            if current is None:
                return None
        else:
            return None
    return current


def render_template(template: str, step_responses: list[StepResponse | None]) -> str:
    """Resolve all {{steps.N.field.subfield}} placeholders in a string."""
    result = template

    while True:
        match = _TEMPLATE_RE.search(result)
        if not match:
            break

        full_match = match.group(0)
        step_idx = int(match.group(1))
        field_path = match.group(2)

        replacement = ""
        if step_idx < len(step_responses):
            sr = step_responses[step_idx]
            if sr is not None:
                if field_path == "status_code":
                    replacement = str(sr.status)
                elif field_path == "body_text":
                    replacement = sr.body_text
                elif field_path.startswith("json.") and sr.json_body is not None:
                    json_path = field_path[5:]  # strip "json." prefix
                    val = _resolve_dotted_path(sr.json_body, json_path)
                    if val is not None:
                        replacement = str(val) if not isinstance(val, str) else val
                elif sr.json_body is not None:
                    val = _resolve_dotted_path(sr.json_body, field_path)
                    if val is not None:
                        replacement = str(val) if not isinstance(val, str) else val

        result = result[:match.start()] + replacement + result[match.end():]

    return result


def render_json_templates(value: Any, step_responses: list[StepResponse | None]) -> Any:
    """Recursively resolve {{steps.N.field}} templates in a JSON value."""
    if isinstance(value, str):
        return render_template(value, step_responses)
    elif isinstance(value, dict):
        return {k: render_json_templates(v, step_responses) for k, v in value.items()}
    elif isinstance(value, list):
        return [render_json_templates(item, step_responses) for item in value]
    return value


def resolve_dotted_path(root: Any, path: str) -> Any | None:
    """Public wrapper for dotted path resolution."""
    return _resolve_dotted_path(root, path)
