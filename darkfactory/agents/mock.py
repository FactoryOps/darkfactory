"""Mock agent for smoke testing the dark factory pipeline.

Generates a minimal scenario pack that tests the health endpoint.
Can be used as: echo "prompt" | python -m darkfactory.agents.mock
"""

from __future__ import annotations

import json
import sys


def generate_mock_pack(base_url: str = "http://localhost:8080") -> dict:
    """Generate a minimal smoke-test scenario pack."""
    return {
        "name": "mock-smoke",
        "description": "Mock agent: minimal health check scenario",
        "base_url": base_url,
        "scenarios": [
            {
                "id": "mock_001_health",
                "name": "Health check returns 200",
                "steps": [
                    {
                        "http": {
                            "method": "GET",
                            "path": "/health",
                        }
                    }
                ],
                "assert": [
                    {"status": 200}
                ],
            }
        ],
    }


def generate_mock_triage() -> str:
    """Generate a mock triage report."""
    return """## Triage Report

### Summary
Mock triage: test failure requires investigation.

### Failing Scenarios
- scenario_id: unknown
  assertion: unknown
  expected: unknown
  actual: unknown
  category: INFRASTRUCTURE

### Root Cause Analysis
Mock triage agent — no real analysis performed.

### Recommended Fix Location
- [ ] Application code
- [ ] Scenario pack
- [x] Infrastructure

### Suggested Fix
Check that the service is running and healthy.

### Blast Radius
Unknown — mock triage.

### Evidence
(mock agent — no real evidence)
"""


def generate_mock_patch() -> str:
    """Generate a mock (empty) patch."""
    return "# Mock agent: no patch generated\n"


def main() -> None:
    """Read prompt from stdin, detect request type, write appropriate response."""
    prompt = sys.stdin.read()

    if "scenario pack" in prompt.lower() or "agent_request" in prompt.lower():
        # Extract base_url from prompt if present
        base_url = "http://localhost:8080"
        if '"base_url"' in prompt:
            import re
            m = re.search(r'"base_url"\s*:\s*"([^"]+)"', prompt)
            if m:
                base_url = m.group(1)
        print(json.dumps(generate_mock_pack(base_url), indent=2))
    elif "triage" in prompt.lower():
        print(generate_mock_triage())
    elif "coder" in prompt.lower() or "diff" in prompt.lower() or "patch" in prompt.lower():
        print(generate_mock_patch())
    else:
        # Default: scenario pack
        print(json.dumps(generate_mock_pack(), indent=2))


if __name__ == "__main__":
    main()
