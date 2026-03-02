"""Repair loop controller — triage, patch, rebuild, retest cycle."""

from __future__ import annotations

import collections
import hashlib
import json
import logging
import re as _re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from darkfactory.config import load_config, resolve_path
from darkfactory.controllers.test_loop import run_test_loop

logger = logging.getLogger("darkfactory.repair_loop")

POLL_INTERVAL_SECONDS = 2

TRIAGE_REQUEST_FILENAME = "triage_request.md"
TRIAGE_RESPONSE_FILENAME = "triage_response.md"
CODER_REQUEST_FILENAME = "coder_request.md"
CODER_PATCH_FILENAME = "coder_patch.diff"

PROTECTED_PATH_PREFIXES = (
    "factory/spec/",
    "factory/inputs/",
    "factory/runs/",
    "spec/",
    "inputs/",
    "runs/",
)
PROTECTED_HOLDOUT_SEGMENT = "/holdout/"


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _read_safe(path_str: str) -> str:
    try:
        return Path(path_str).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return "(file not found)"



def _is_all_test_defect(triage_report: str) -> bool:
    """Return True if the triage report classifies ALL failures as TEST_DEFECT.

    Looks for category fields in the triage report (JSON or markdown).
    If every mentioned category is TEST_DEFECT, returns True.
    If no categories are found, returns False (conservative).
    """
    # Match "category": "..." in JSON-style output
    categories = _re.findall(r'"category"\s*:\s*"([^"]+)"', triage_report)
    # Also match markdown-style: **Category**: TEST_DEFECT or Category: TEST_DEFECT
    categories += _re.findall(r'[Cc]ategory[*]*\s*[:]\s*`?([A-Z_]+)`?', triage_report)
    if not categories:
        return False
    return all(c == "TEST_DEFECT" for c in categories)


def _load_summary(run_dir: Path) -> dict | None:
    summary_path = run_dir / "summary.json"
    if not summary_path.is_file():
        return None
    try:
        return json.loads(summary_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _extract_failure_context(summary: dict) -> dict:
    pack_paths = summary.get("pack_paths", [])
    verdict_paths = summary.get("verdict_paths", [])

    last_pack = pack_paths[-1] if pack_paths else "(none)"
    last_verdict_path = verdict_paths[-1] if verdict_paths else "(none)"

    last_log = "(none)"
    if verdict_paths:
        vp = Path(verdict_paths[-1])
        log_candidate = vp.parent.parent / "logs" / vp.name.replace(".json", ".log")
        if log_candidate.is_file():
            last_log = str(log_candidate)

    return {
        "iterations_run": summary.get("iterations_run", 0),
        "final_status": summary.get("final_status", "UNKNOWN"),
        "last_verdict": summary.get("last_verdict", {}),
        "last_pack": last_pack,
        "last_verdict_path": last_verdict_path,
        "last_log": last_log,
        "pack_content": _read_safe(last_pack),
        "verdict_content": _read_safe(last_verdict_path),
        "log_content": _read_safe(last_log) if last_log != "(none)" else "(no log)",
    }


def _write_triage_request(
    run_dir: Path,
    failure: dict,
    spec_dir: Path,
    fix_iteration: int,
) -> Path:
    triage_prompt = spec_dir / "triage_agent_prompt.md"
    response_path = run_dir / TRIAGE_RESPONSE_FILENAME

    lines = [
        f"# Triage Request — Fix Iteration {fix_iteration}",
        "",
        f"Generated: {_timestamp()}",
        f"Run directory: {run_dir}",
        f"Final status: {failure['final_status']}",
        f"Test iterations run: {failure['iterations_run']}",
        "",
        "---",
        "",
        "## Triage Prompt",
        "",
        f"Use: `{triage_prompt}`",
        "",
        "---",
        "",
        "## Failure Summary",
        "",
        "```json",
        json.dumps(failure["last_verdict"], indent=2),
        "```",
        "",
        "## Failing Scenario Pack",
        f"Path: `{failure['last_pack']}`",
        "```json",
        failure["pack_content"],
        "```",
        "",
        "## Verdict",
        f"Path: `{failure['last_verdict_path']}`",
        "```json",
        failure["verdict_content"],
        "```",
        "",
        "## Execution Log",
        f"Path: `{failure['last_log']}`",
        "```",
        failure["log_content"],
        "```",
        "",
        "---",
        "",
        "## Required Output",
        "",
        f"Write your triage report to: `{response_path}`",
        "Output must be plain markdown, no surrounding commentary.",
        "",
    ]

    request_path = run_dir / TRIAGE_REQUEST_FILENAME
    request_path.write_text("\n".join(lines), encoding="utf-8")
    return request_path


def _write_coder_request(
    run_dir: Path,
    failure: dict,
    spec_dir: Path,
    fix_iteration: int,
    triage_report: str,
) -> Path:
    coder_prompt = spec_dir / "coder_agent_prompt.md"
    patch_path = run_dir / CODER_PATCH_FILENAME

    lines = [
        f"# Coder Request — Fix Iteration {fix_iteration}",
        "",
        f"Generated: {_timestamp()}",
        f"Run directory: {run_dir}",
        f"Test iterations run: {failure['iterations_run']}",
        f"Final status: {failure['final_status']}",
        "",
        "---",
        "",
        "## Triage Report",
        "",
        triage_report,
        "",
        "---",
        "",
        "## Failure Summary",
        "",
        "```json",
        json.dumps(failure["last_verdict"], indent=2),
        "```",
        "",
        "## Failing Scenario Pack",
        f"Path: `{failure['last_pack']}`",
        "```json",
        failure["pack_content"],
        "```",
        "",
        "## Verdict",
        f"Path: `{failure['last_verdict_path']}`",
        "```json",
        failure["verdict_content"],
        "```",
        "",
        "## Execution Log",
        f"Path: `{failure['last_log']}`",
        "```",
        failure["log_content"],
        "```",
        "",
        "---",
        "",
        "## Agent Prompt",
        "",
        f"- Coder prompt: `{coder_prompt}`",
        "",
        "---",
        "",
        "## Required Output",
        "",
        "Output the COMPLETE updated file content for each file you modify.",
        "Each file must be in its own ```python code fence with a FILE: header line.",
        "Example (single file):",
        "```python",
        "FILE: path/to/file.py",
        "<entire file content>",
        "```",
        "",
        "If modifying multiple files, output multiple fenced blocks (one per file).",
        "Do NOT output a diff/patch. Include ALL code (both changed and unchanged).",
        "",
    ]

    request_path = run_dir / CODER_REQUEST_FILENAME
    request_path.write_text("\n".join(lines), encoding="utf-8")
    return request_path


def _unwrap_diff_lines(text: str) -> str:
    """Rejoin lines that were wrapped by a narrow terminal.

    In a valid unified diff every line starts with one of:
      ' ', '+', '-', '@', 'diff ', '--- ', '+++ ', '\\'
    Any line that doesn't match is a continuation of the previous line
    caused by terminal column wrapping.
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


def _fix_hunk_counts(diff_text: str) -> str:
    """Recalculate @@ hunk header line counts so git apply accepts the diff.

    LLM-generated diffs frequently have wrong counts in their @@ headers.
    We walk through each hunk, count the actual old/new lines, and rewrite
    the header with correct numbers.
    """
    import re

    lines = diff_text.splitlines(keepends=True)
    result: list[str] = []
    i = 0
    while i < len(lines):
        m = re.match(r'^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)', lines[i])
        if not m:
            result.append(lines[i])
            i += 1
            continue

        old_start = int(m.group(1))
        new_start = int(m.group(2))
        tail = m.group(3)  # text after @@, e.g. function name

        # Collect hunk body lines
        j = i + 1
        old_count = 0
        new_count = 0
        while j < len(lines):
            l = lines[j]
            if l.startswith('@@') or l.startswith('diff ') or l.startswith('--- ') or l.startswith('+++ '):
                break
            if l.startswith('-'):
                old_count += 1
            elif l.startswith('+'):
                new_count += 1
            elif l.startswith(' ') or l.rstrip('\n\r') == '':
                # Empty lines in context count for both
                old_count += 1
                new_count += 1
            elif l.startswith('\\'):
                pass  # "\ No newline at end of file"
            else:
                # Unknown line — treat as context
                old_count += 1
                new_count += 1
            j += 1

        result.append(f"@@ -{old_start},{old_count} +{new_start},{new_count} @@{tail}\n")
        # Append body lines unchanged
        for k in range(i + 1, j):
            result.append(lines[k])
        i = j

    return "".join(result)


def _extract_unified_diff(raw_text: str) -> str | None:
    lines = raw_text.splitlines()
    start_idx = None
    for i, line in enumerate(lines):
        if line.startswith("diff --git ") or line.startswith("--- "):
            start_idx = i
            break
    if start_idx is None:
        return None

    diff_lines = lines[start_idx:]
    while diff_lines and diff_lines[-1].strip() in {"```", "```diff", ""}:
        diff_lines.pop()

    joined = "\n".join(diff_lines).strip() + "\n"
    unwrapped = _unwrap_diff_lines(joined)
    return _fix_hunk_counts(unwrapped)


def _parse_patch_targets(diff_text: str) -> list[str]:
    targets: list[str] = []
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            parts = line.split()
            if len(parts) >= 4:
                b_path = parts[3]
                if b_path.startswith("b/"):
                    b_path = b_path[2:]
                targets.append(b_path)
    return sorted(set(targets))


def _patch_path_is_unsafe(path: str) -> str | None:
    """Return a reason string if the path is unsafe, or None if safe."""
    normalized = path.strip()
    # Reject absolute paths
    if normalized.startswith("/"):
        return "absolute path"
    # Reject directory traversal
    if ".." in normalized.split("/"):
        return "directory traversal (..)"
    # Reject protected paths
    if any(normalized.startswith(prefix) for prefix in PROTECTED_PATH_PREFIXES):
        return f"protected prefix ({normalized})"
    if PROTECTED_HOLDOUT_SEGMENT in normalized:
        return "holdout path"
    return None


FILE_BOUNDARY = "===FILE_BOUNDARY==="
MAX_FILES_PER_PATCH = 10
MAX_TOTAL_PATCH_BYTES = 512_000  # 500 KB


def _is_full_file_content(text: str) -> bool:
    """Detect if text is full file content (not a diff)."""
    # FILE: header or multi-file boundary is a strong signal
    if text.startswith("FILE:") or FILE_BOUNDARY in text:
        return True
    # If it starts with diff headers, it's a diff
    for line in text.splitlines()[:5]:
        stripped = line.strip()
        if stripped.startswith("diff --git") or stripped.startswith("---") or stripped.startswith("+++"):
            return False
    # If it has code markers, it's file content
    return any(kw in text for kw in ("import ", "def ", "class ", "@app.", "from ", "#!"))


def _find_repo_root(start: Path) -> Path:
    """Find the git repo root, falling back to start."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(start), capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            return Path(result.stdout.strip())
    except (subprocess.TimeoutExpired, OSError):
        pass
    return start


def _resolve_file_target(
    target_rel: str, repo_root: Path, project_root: Path,
) -> Path | None:
    """Resolve a relative file path against repo root or project root."""
    for base in [repo_root, project_root]:
        candidate = base / target_rel
        if candidate.parent.exists():
            return candidate
    return None


def _parse_single_file_section(section: str) -> tuple[str | None, str]:
    """Parse a single FILE: section into (rel_path, content)."""
    section = section.strip()
    target_rel = None
    content = section

    if section.startswith("FILE:"):
        first_line, rest = section.split("\n", 1) if "\n" in section else (section, "")
        target_rel = first_line[len("FILE:"):].strip()
        content = rest

    if target_rel:
        # Normalize: strip leading slashes, a/ b/ prefixes
        target_rel = target_rel.lstrip("/")
        for prefix in ("a/", "b/"):
            if target_rel.startswith(prefix):
                target_rel = target_rel[len(prefix):]

    return target_rel, content


def _apply_full_files(raw: str, project_root: Path) -> tuple[bool, list[str]]:
    """Write full file content for one or more files.

    Supports single-file (just FILE: header) and multi-file (FILE_BOUNDARY delimited).
    Writes are atomic: all files are validated first, then written together.
    """
    # Safety: total size check
    if len(raw.encode("utf-8")) > MAX_TOTAL_PATCH_BYTES:
        logger.warning("Patch too large (%d bytes > %d max). Skipping.",
                        len(raw.encode("utf-8")), MAX_TOTAL_PATCH_BYTES)
        return False, []

    # Split into sections
    sections = raw.split(FILE_BOUNDARY) if FILE_BOUNDARY in raw else [raw]

    # Safety: max file count
    if len(sections) > MAX_FILES_PER_PATCH:
        logger.warning("Too many files in patch (%d > %d max). Skipping.",
                        len(sections), MAX_FILES_PER_PATCH)
        return False, []

    repo_root = _find_repo_root(project_root)

    # Phase 1: validate all sections
    writes: list[tuple[Path, str, str]] = []  # (target_path, content, rel_path)
    all_targets: list[str] = []

    for section in sections:
        section = section.strip()
        if not section:
            continue

        target_rel, content = _parse_single_file_section(section)

        if not target_rel:
            logger.warning("Full-file section has no FILE: header — cannot determine target path.")
            return False, all_targets

        reason = _patch_path_is_unsafe(target_rel)
        if reason:
            logger.warning("File write blocked — unsafe path '%s': %s", target_rel, reason)
            return False, all_targets

        target_path = _resolve_file_target(target_rel, repo_root, project_root)
        if not target_path:
            logger.warning("Target directory does not exist for '%s' under %s or %s",
                            target_rel, repo_root, project_root)
            return False, all_targets

        writes.append((target_path, content, target_rel))
        all_targets.append(target_rel)

    if not writes:
        logger.warning("No valid file sections found in patch.")
        return False, []

    # Phase 2: write all files (atomic — all validated first)
    for target_path, content, target_rel in writes:
        target_path.write_text(content, encoding="utf-8")
        logger.info("Full file written: %s", target_path)

    logger.info("Wrote %d file(s): %s", len(writes), ", ".join(all_targets))
    return True, all_targets


def _apply_patch(patch_path: Path, project_root: Path) -> tuple[bool, list[str]]:
    raw = patch_path.read_text(encoding="utf-8")

    # Check if this is full file content (not a diff)
    if _is_full_file_content(raw):
        logger.info("Detected full-file content (not a diff). Writing directly.")
        return _apply_full_files(raw, project_root)

    cleaned = _extract_unified_diff(raw)
    if not cleaned:
        logger.warning("Patch file does not contain a unified diff or full file content.")
        return False, []

    targets = _parse_patch_targets(cleaned)
    for p in targets:
        reason = _patch_path_is_unsafe(p)
        if reason:
            logger.warning("Patch blocked — unsafe path '%s': %s", p, reason)
            return False, targets

    cleaned_path = patch_path.with_suffix(".cleaned.diff")
    cleaned_path.write_text(cleaned, encoding="utf-8")

    # Try progressively more lenient apply strategies
    strategies = [
        (["git", "apply", "--check", str(cleaned_path)],
         ["git", "apply", str(cleaned_path)],
         "git apply"),
        (["git", "apply", "--check", "--unidiff-zero", str(cleaned_path)],
         ["git", "apply", "--unidiff-zero", str(cleaned_path)],
         "git apply --unidiff-zero"),
    ]

    for check_cmd, apply_cmd, label in strategies:
        dry_run = subprocess.run(
            check_cmd, cwd=str(project_root), capture_output=True, text=True,
        )
        if dry_run.returncode != 0:
            logger.info("%s --check failed: %s", label, dry_run.stderr.strip()[:200])
            continue

        result = subprocess.run(
            apply_cmd, cwd=str(project_root), capture_output=True, text=True,
        )
        if result.returncode == 0:
            logger.info("Patch applied successfully via %s.", label)
            return True, targets
        logger.info("%s failed: %s", label, result.stderr.strip()[:200])

    # Final fallback: use the 'patch' command which is more lenient with counts
    patch_result = subprocess.run(
        ["patch", "-p1", "--no-backup-if-mismatch", "-i", str(cleaned_path)],
        cwd=str(project_root), capture_output=True, text=True,
    )
    if patch_result.returncode == 0:
        logger.info("Patch applied successfully via patch -p1.")
        return True, targets

    logger.warning("All patch strategies failed. Last error: %s", patch_result.stderr.strip()[:500])
    return False, targets


def _try_commit(project_root: Path, fix_iteration: int, paths: list[str]) -> None:
    if not paths:
        return
    try:
        subprocess.run(
            ["git", "add", "--", *paths],
            cwd=str(project_root), capture_output=True, timeout=30, check=False,
        )
        staged = subprocess.run(
            ["git", "diff", "--cached", "--quiet"],
            cwd=str(project_root), capture_output=True, timeout=30, check=False,
        )
        if staged.returncode == 0:
            return
        subprocess.run(
            ["git", "commit", "-m", f"darkfactory: fix iteration {fix_iteration}"],
            cwd=str(project_root), capture_output=True, text=True, timeout=30, check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        logger.info("Commit skipped: %s", exc)


def _rebuild_and_restart(
    project_root: Path,
    base_url: str,
    health_path: str,
    rebuild_cmd: str | None,
    restart_cmd: str | None,
    health_timeout_seconds: int,
) -> bool:
    if rebuild_cmd:
        logger.info("Rebuilding: %s", rebuild_cmd)
        try:
            result = subprocess.run(
                rebuild_cmd, shell=True, cwd=str(project_root),
                capture_output=True, text=True, timeout=600,
            )
            if result.returncode != 0:
                logger.warning("Rebuild failed: %s", result.stderr[-2000:])
                return False
        except (subprocess.TimeoutExpired, OSError) as exc:
            logger.warning("Rebuild failed: %s", exc)
            return False

    if restart_cmd:
        logger.info("Restarting: %s", restart_cmd)
        try:
            result = subprocess.run(
                restart_cmd, shell=True, cwd=str(project_root),
                capture_output=True, text=True, timeout=120,
            )
            if result.returncode != 0:
                logger.warning("Restart failed: %s", result.stderr[-2000:])
                return False
        except (subprocess.TimeoutExpired, OSError) as exc:
            logger.warning("Restart failed: %s", exc)
            return False

    if rebuild_cmd or restart_cmd:
        import urllib.request
        health_url = f"{base_url.rstrip('/')}{health_path}"
        logger.info("Waiting for health at %s (%ds)...", health_url, health_timeout_seconds)
        deadline = time.time() + health_timeout_seconds
        while time.time() < deadline:
            try:
                req = urllib.request.Request(health_url, method="GET")
                with urllib.request.urlopen(req, timeout=5) as resp:
                    if 200 <= resp.status < 300:
                        logger.info("Health check passed.")
                        return True
            except Exception:
                pass
            time.sleep(2)
        logger.warning("Health check failed after %ds.", health_timeout_seconds)
        return False

    return True


def _compute_failure_signature(summary: dict) -> str:
    verdict = summary.get("last_verdict", {})
    sig_parts = [
        verdict.get("factory_result", "UNKNOWN"),
        str(verdict.get("scenarios_failed", 0)),
        str(verdict.get("determinism_verified", False)),
    ]
    if "error" in verdict:
        sig_parts.append(str(verdict["error"]))
    raw = "|".join(sig_parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _detect_oscillation(signatures: list[str], threshold: int = 3) -> bool:
    counts = collections.Counter(signatures)
    return any(count >= threshold for count in counts.values())


def _wait_for_file(path: Path, min_mtime: float, timeout_seconds: int) -> bool:
    deadline = time.time() + timeout_seconds if timeout_seconds > 0 else None
    while True:
        if path.is_file() and path.stat().st_mtime >= min_mtime:
            time.sleep(0.5)
            return True
        if deadline is not None and time.time() > deadline:
            return False
        time.sleep(POLL_INTERVAL_SECONDS)


async def run_repair_loop(
    config_path: str,
    max_fix_iterations: int = 5,
    test_iterations: int = 10,
    base_url_override: str | None = None,
    agent_timeout_seconds: int = 1800,
    triage_timeout_seconds: int = 1200,
    patch_timeout_seconds: int = 1800,
    rebuild_cmd: str | None = None,
    restart_cmd: str | None = None,
    no_commit: bool = False,
    update_baseline: bool = False,
) -> int:
    """Run the outer repair loop.

    Returns 0 on PASS, 1 on failure/exhaustion.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )

    config = load_config(config_path)
    display = config.project.display_name
    base_url = base_url_override or config.service.base_url
    health_path = config.service.health_path
    project_root = config.factory_root.parent
    spec_dir = resolve_path(config, config.spec_dir)

    runs_dir = resolve_path(config, config.runs_dir)
    run_root = (runs_dir / _timestamp()).resolve()
    run_root.mkdir(parents=True, exist_ok=True)

    logger.info("=" * 60)
    logger.info("  %s Dark Factory — Repair Loop", display)
    logger.info("=" * 60)
    logger.info("Project root: %s", project_root)
    logger.info("Base URL: %s", base_url)
    logger.info("Max fix iterations: %d", max_fix_iterations)
    logger.info("Run root: %s", run_root)

    failure_signatures: list[str] = []

    for fix_iter in range(1, max_fix_iterations + 1):
        logger.info("")
        logger.info("=" * 60)
        logger.info("  REPAIR ITERATION %d/%d", fix_iter, max_fix_iterations)
        logger.info("=" * 60)

        run_dir = run_root / f"fix_{fix_iter}"
        run_dir.mkdir(parents=True, exist_ok=True)

        # 1) Run test loop (output_dir ensures summary.json lands in run_dir)
        exit_code = await run_test_loop(
            config_path=config_path,
            max_iterations=test_iterations,
            base_url_override=base_url,
            agent_timeout_seconds=agent_timeout_seconds,
            update_baseline=update_baseline,
            output_dir=str(run_dir),
        )

        if exit_code == 0:
            logger.info("Test loop PASSED!")
            return 0

        logger.info("Test loop FAILED (exit code %d)", exit_code)

        summary = _load_summary(run_dir)
        if summary is None:
            logger.warning("Cannot read summary.json from %s", run_dir)
            continue

        failure = _extract_failure_context(summary)

        # Guard: framework/internal errors should NOT be sent to triage/coder.
        # The coder agent cannot fix framework bugs — only application failures.
        last_verdict = failure.get("last_verdict", {})
        if "error" in last_verdict and isinstance(last_verdict["error"], str):
            err_msg = last_verdict["error"]
            if any(kw in err_msg.lower() for kw in ("runner failed", "internal error", "traceback", "exception")):
                logger.warning(
                    "Framework/internal error detected (not an application failure): %s — skipping triage/coder.",
                    err_msg[:200],
                )
                continue

        # Oscillation detection
        sig = _compute_failure_signature(summary)
        failure_signatures.append(sig)
        if _detect_oscillation(failure_signatures):
            logger.warning("Oscillation detected — breaking repair loop.")
            return 1

        # 2) Triage
        triage_request_path = _write_triage_request(run_dir, failure, spec_dir, fix_iter)
        triage_response_path = run_dir / TRIAGE_RESPONSE_FILENAME
        logger.info("Triage request: %s", triage_request_path)

        triage_ok = _wait_for_file(triage_response_path, triage_request_path.stat().st_mtime, triage_timeout_seconds)
        if triage_ok:
            triage_report = triage_response_path.read_text(encoding="utf-8")
        else:
            logger.warning("Triage timed out; using fallback.")
            triage_report = "## Triage Report\n\nNo triage response received. Use evidence below."

        # 2b) Check if triage classified all failures as TEST_DEFECT
        if _is_all_test_defect(triage_report):
            logger.info("Triage classified all failures as TEST_DEFECT. Skipping coder — only the test agent can fix these.")
            continue

        # 3) Coder
        coder_request_path = _write_coder_request(run_dir, failure, spec_dir, fix_iter, triage_report)
        patch_path = run_dir / CODER_PATCH_FILENAME
        logger.info("Coder request: %s", coder_request_path)

        patch_ok = _wait_for_file(patch_path, coder_request_path.stat().st_mtime, patch_timeout_seconds)
        if not patch_ok:
            logger.warning("Patch timed out. Skipping iteration.")
            continue

        # 4) Apply patch
        applied, patch_targets = _apply_patch(patch_path, project_root)
        if not applied:
            logger.warning("Failed to apply patch. Skipping iteration.")
            continue

        # 5) Commit
        if not no_commit:
            _try_commit(project_root, fix_iter, patch_targets)

        # 6) Rebuild/restart
        if rebuild_cmd or restart_cmd:
            ok = _rebuild_and_restart(
                project_root, base_url, health_path,
                rebuild_cmd, restart_cmd, config.service.health_timeout,
            )
            if not ok:
                logger.warning("Rebuild/restart failed. Skipping to next iteration.")
                continue

        logger.info("Patch applied. Re-running test loop...")

    logger.info("Max fix iterations (%d) exhausted.", max_fix_iterations)
    return 1
