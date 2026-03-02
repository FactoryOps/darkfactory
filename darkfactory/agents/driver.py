"""Agent driver — monitors run directories and invokes external agent CLIs.

Bridges the file-based handoff protocol with autonomous agent CLIs.
Can be run as a module: python -m darkfactory.agents.driver
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

POLL_INTERVAL = 3

AGENT_REQUEST = "agent_request.json"
AGENT_RESPONSE = "agent_response.json"
TRIAGE_REQUEST = "triage_request.md"
TRIAGE_RESPONSE = "triage_response.md"
CODER_REQUEST = "coder_request.md"
CODER_PATCH = "coder_patch.diff"


def log(msg: str) -> None:
    print(f"[agent-driver] {msg}", flush=True)


def warn(msg: str) -> None:
    print(f"[agent-driver] WARNING: {msg}", file=sys.stderr, flush=True)


def _extract_json(raw: str) -> str | None:
    """Extract JSON from agent output that may contain markdown fences."""
    # Try as-is
    try:
        obj = json.loads(raw)
        return json.dumps(obj, indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        pass

    # Try markdown fenced block
    m = re.search(r"```(?:json)?\s*\n(\{.*?\})\s*\n```", raw, re.DOTALL)
    if m:
        try:
            obj = json.loads(m.group(1))
            return json.dumps(obj, indent=2, ensure_ascii=False)
        except json.JSONDecodeError:
            pass

    # Try outermost { ... }
    first = raw.find("{")
    last = raw.rfind("}")
    if first >= 0 and last > first:
        try:
            obj = json.loads(raw[first:last + 1])
            return json.dumps(obj, indent=2, ensure_ascii=False)
        except json.JSONDecodeError:
            pass

    return None


def _unwrap_diff_lines(text: str) -> str:
    """Rejoin lines that were wrapped by a narrow terminal.

    In a valid unified diff every line starts with one of:
      ' ', '+', '-', '@', 'diff ', '--- ', '+++ ', '\\'
    Any line that doesn't match is a continuation of the previous line
    caused by terminal column wrapping.  We strip trailing whitespace
    from the previous line before joining so padding inserted by the
    terminal doesn't corrupt the content.
    """
    result: list[str] = []
    for line in text.splitlines():
        if result and not (
            line.startswith((" ", "+", "-", "@", "diff ", "--- ", "+++ ", "\\"))
            or line == ""
        ):
            result[-1] = result[-1].rstrip() + line
        else:
            result.append(line)
    return "\n".join(result)


def _extract_diff(raw: str) -> str | None:
    """Extract unified diff from agent output."""
    lines = raw.splitlines()
    start_idx = None
    for i, line in enumerate(lines):
        if line.startswith("diff --git ") or line.startswith("--- "):
            start_idx = i
            break
    if start_idx is None:
        return None

    diff_lines = lines[start_idx:]
    while diff_lines and diff_lines[-1].strip() in ("", "```", "```diff"):
        diff_lines.pop()

    if not diff_lines:
        return None
    joined = "\n".join(diff_lines)
    return _unwrap_diff_lines(joined)


def _invoke_agent(cmd: str, prompt: str) -> str | None:
    """Invoke an agent command with prompt on stdin, return stdout."""
    try:
        result = subprocess.run(
            cmd, input=prompt, shell=True,
            capture_output=True, text=True, timeout=1800,
        )
        if result.returncode == 0:
            return result.stdout
        warn(f"Agent command failed (exit {result.returncode}): {result.stderr[:500]}")
        return result.stdout if result.stdout else None
    except (subprocess.TimeoutExpired, OSError) as exc:
        warn(f"Agent invocation failed: {exc}")
        return None


def invoke_test_agent(run_dir: Path, spec_dir: Path, cmd: str) -> None:
    request_file = run_dir / AGENT_REQUEST
    response_file = run_dir / AGENT_RESPONSE
    prompt_file = spec_dir / "test_agent_prompt.md"

    if not prompt_file.is_file():
        warn(f"Test agent prompt not found: {prompt_file}")
        return

    log(f"Invoking test agent for: {request_file}")

    prompt = prompt_file.read_text(encoding="utf-8")
    prompt += "\n\n---\n\n## Agent Request (Context)\n\n```json\n"
    prompt += request_file.read_text(encoding="utf-8")
    prompt += "\n```\n\n---\n\nGenerate a scenario pack JSON. Output ONLY the JSON."

    raw = _invoke_agent(cmd, prompt)
    if raw is None:
        warn("Test agent produced no output.")
        return

    clean = _extract_json(raw)
    if clean:
        response_file.write_text(clean, encoding="utf-8")
        log(f"Test agent response written: {response_file}")
    else:
        response_file.write_text(raw, encoding="utf-8")
        warn("JSON extraction failed; wrote raw output.")


def invoke_triage_agent(run_dir: Path, spec_dir: Path, cmd: str) -> None:
    request_file = run_dir / TRIAGE_REQUEST
    response_file = run_dir / TRIAGE_RESPONSE
    prompt_file = spec_dir / "triage_agent_prompt.md"

    if not prompt_file.is_file():
        warn(f"Triage prompt not found: {prompt_file}")
        return

    log(f"Invoking triage agent for: {request_file}")

    prompt = prompt_file.read_text(encoding="utf-8")
    prompt += "\n\n---\n\n## Triage Request\n\n"
    prompt += request_file.read_text(encoding="utf-8")
    prompt += "\n\n---\n\nProduce a triage report. Output ONLY the markdown."

    raw = _invoke_agent(cmd, prompt)
    if raw:
        response_file.write_text(raw, encoding="utf-8")
        log(f"Triage response written: {response_file}")
    else:
        warn("Triage agent produced no output.")


FILE_BOUNDARY = "===FILE_BOUNDARY==="


def _extract_file_contents(raw: str) -> list[tuple[str | None, str]]:
    """Extract full file content from ALL fenced code blocks in agent output.

    Looks for ```python ... ``` blocks, each optionally with a FILE: header line.
    Returns list of (file_path_or_None, content) tuples.
    """
    results: list[tuple[str | None, str]] = []
    for pattern in [r"```python\s*\n(.+?)^```", r"```\s*\n(.+?)^```"]:
        for m in re.finditer(pattern, raw, re.DOTALL | re.MULTILINE):
            content = m.group(1)
            file_path = None
            # Extract optional FILE: header line
            if content.startswith("FILE:"):
                header, rest = content.split("\n", 1) if "\n" in content else (content, "")
                file_path = header[len("FILE:"):].strip()
                content = rest
            content = content.rstrip() + "\n"
            if len(content) > 50 and any(kw in content for kw in ("import ", "def ", "class ", "@app.", "from ", "#")):
                # Avoid duplicates (same content matched by both patterns)
                if not any(c == content for _, c in results):
                    results.append((file_path, content))
        if results:
            break  # Found matches with ```python, skip generic ``` pattern
    return results


def _extract_file_content(raw: str) -> tuple[str | None, str | None]:
    """Extract the first file content block. Backwards-compatible wrapper."""
    files = _extract_file_contents(raw)
    if files:
        return files[0]
    return None, None


def invoke_coder_agent(run_dir: Path, spec_dir: Path, cmd: str) -> None:
    request_file = run_dir / CODER_REQUEST
    patch_file = run_dir / CODER_PATCH
    prompt_file = spec_dir / "coder_agent_prompt.md"

    if not prompt_file.is_file():
        warn(f"Coder prompt not found: {prompt_file}")
        return

    log(f"Invoking coder agent for: {request_file}")

    prompt = prompt_file.read_text(encoding="utf-8")
    prompt += "\n\n---\n\n## Coder Request\n\n"
    prompt += request_file.read_text(encoding="utf-8")
    prompt += "\n\n---\n\nOutput the COMPLETE updated file content for each file you modify. Each file must be in its own ```python code fence with a FILE: header line. Example:\n```python\nFILE: path/to/file.py\n<full file content>\n```\nIf modifying multiple files, output multiple fenced blocks. Do NOT output a diff."

    raw = _invoke_agent(cmd, prompt)
    if raw is None:
        warn("Coder agent produced no output.")
        return

    # Try full-file extraction first (supports multiple files)
    file_entries = _extract_file_contents(raw)
    if file_entries:
        sections = []
        targets = []
        for fpath, fcontent in file_entries:
            header = f"FILE: {fpath}\n" if fpath else ""
            sections.append(header + fcontent)
            targets.append(fpath or "unknown")
        patch_file.write_text(FILE_BOUNDARY.join(sections), encoding="utf-8")
        log(f"Coder full-file content written: {patch_file} (targets: {', '.join(targets)})")
        return

    # Fallback: try diff extraction for backwards compatibility
    clean = _extract_diff(raw)
    if clean:
        patch_file.write_text(clean, encoding="utf-8")
        log(f"Coder patch (diff) written: {patch_file}")
    else:
        patch_file.write_text(raw, encoding="utf-8")
        warn("Neither file content nor diff extraction succeeded; wrote raw output.")


class _HandledTracker:
    """Track which files we've already processed by path:mtime."""

    def __init__(self) -> None:
        self._handled: set[str] = set()

    def is_new(self, request_path: Path, response_path: Path) -> bool:
        if not request_path.is_file():
            return False
        mtime = str(request_path.stat().st_mtime)
        key = f"{request_path}:{mtime}"
        if key in self._handled:
            return False
        if response_path.is_file() and response_path.stat().st_mtime >= request_path.stat().st_mtime:
            self._handled.add(key)
            return False
        return True

    def mark(self, request_path: Path) -> None:
        mtime = str(request_path.stat().st_mtime)
        self._handled.add(f"{request_path}:{mtime}")


def monitor_directory(
    watch_dir: Path,
    spec_dir: Path,
    test_cmd: str,
    triage_cmd: str,
    coder_cmd: str,
    poll_interval: int = POLL_INTERVAL,
) -> None:
    """Continuously monitor a directory tree for agent request files."""
    tracker = _HandledTracker()
    log(f"Monitoring: {watch_dir}")

    while True:
        # Scan watch_dir, direct children (timestamp dirs), and their fix_N subdirs
        candidate_dirs = [watch_dir]
        candidate_dirs.extend(sorted(watch_dir.glob("fix_*")))
        # Also scan direct children that are directories (run timestamps)
        for child in sorted(watch_dir.iterdir()):
            if child.is_dir() and child.name != "__pycache__":
                candidate_dirs.append(child)
                # Scan fix_N subdirectories inside timestamp dirs
                candidate_dirs.extend(sorted(child.glob("fix_*")))

        for cdir in candidate_dirs:
            if not cdir.is_dir():
                continue

            # Test agent
            req = cdir / AGENT_REQUEST
            resp = cdir / AGENT_RESPONSE
            if tracker.is_new(req, resp):
                invoke_test_agent(cdir, spec_dir, test_cmd)
                tracker.mark(req)

            # Triage
            req = cdir / TRIAGE_REQUEST
            resp = cdir / TRIAGE_RESPONSE
            if tracker.is_new(req, resp):
                invoke_triage_agent(cdir, spec_dir, triage_cmd)
                tracker.mark(req)

            # Coder
            req = cdir / CODER_REQUEST
            resp = cdir / CODER_PATCH
            if tracker.is_new(req, resp):
                invoke_coder_agent(cdir, spec_dir, coder_cmd)
                tracker.mark(req)

        time.sleep(poll_interval)


def main() -> None:
    parser = argparse.ArgumentParser(description="Dark Factory Agent Driver")
    parser.add_argument("--watch-dir", required=True, help="Directory to monitor")
    parser.add_argument("--spec-dir", required=True, help="Spec directory with agent prompts")
    parser.add_argument("--test-cmd", required=True, help="Test agent CLI command")
    parser.add_argument("--triage-cmd", required=True, help="Triage agent CLI command")
    parser.add_argument("--coder-cmd", required=True, help="Coder agent CLI command")
    parser.add_argument("--poll-interval", type=int, default=POLL_INTERVAL)
    args = parser.parse_args()

    monitor_directory(
        watch_dir=Path(args.watch_dir),
        spec_dir=Path(args.spec_dir),
        test_cmd=args.test_cmd,
        triage_cmd=args.triage_cmd,
        coder_cmd=args.coder_cmd,
        poll_interval=args.poll_interval,
    )


if __name__ == "__main__":
    main()
