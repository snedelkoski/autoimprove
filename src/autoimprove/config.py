"""Configuration constants for autoimprove.

Directory and file name constants used by the CLI and status command.
The actual config.yaml schema is documented in INSTRUCTIONS.md and
written by the coding agent, not by this tool.
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constants — directory/file names inside .autoimprove/
# ---------------------------------------------------------------------------

AUTOIMPROVE_DIR = ".autoimprove"
INSTRUCTIONS_FILE = "INSTRUCTIONS.md"
CONFIG_FILE = "config.yaml"
PROGRAM_FILE = "program.md"
EVAL_HARNESS_FILE = "eval_harness.py"
RESULTS_FILE = "results.tsv"
RUN_LOG_FILE = "run.log"
BASELINE_DIR = "baselines"
BASELINE_FILE = "baseline.json"
EXPERIMENTS_DIR = "experiments"
EVALUATORS_DIR = "evaluators"
ANALYSIS_FILE = "analysis.md"
DEFAULT_EXPERIMENT_DURATION = 300  # seconds (5 minutes)

RESULTS_HEADER = (
    "commit\tcomposite_score\tgate_passed\tstatus\telapsed_s\tdescription\n"
)
VALID_STATUSES = frozenset({"keep", "discard", "crash", "timeout", "guard_fail"})


# ---------------------------------------------------------------------------
# Helpers for status, verification, and harness integrity
# ---------------------------------------------------------------------------


def get_autoimprove_dir(repo_path: str | Path) -> Path:
    """Get the .autoimprove directory for a repo."""
    return Path(repo_path) / AUTOIMPROVE_DIR


def load_baseline(repo_path: str | Path) -> dict[str, Any] | None:
    """Load baseline.json if it exists, else None."""
    path = get_autoimprove_dir(repo_path) / BASELINE_DIR / BASELINE_FILE
    if not path.exists():
        return None
    try:
        with open(path) as f:
            data = json.loads(f.read())
            return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError):
        return None


def save_baseline(repo_path: str | Path, data: dict[str, Any]) -> Path:
    """Persist baseline.json under .autoimprove/baselines/."""
    path = get_autoimprove_dir(repo_path) / BASELINE_DIR / BASELINE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")
    return path


def load_config(repo_path: str | Path) -> dict[str, Any] | None:
    """Load config.yaml if it exists, else None.

    Returns a plain dict since the schema is agent-defined.
    """
    try:
        import yaml
    except ImportError:
        return None

    path = get_autoimprove_dir(repo_path) / CONFIG_FILE
    if not path.exists():
        return None
    try:
        with open(path) as f:
            data = yaml.safe_load(f)
            return data if isinstance(data, dict) else None
    except (OSError, Exception):
        return None


def _parse_optional_float(value: str | None) -> float | None:
    if value is None:
        return None
    text = value.strip()
    if not text or text.lower() in {"na", "n/a", "none", "-"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _parse_optional_bool(value: str | None) -> bool | None:
    if value is None:
        return None
    text = value.strip().lower()
    if text in {"true", "1", "yes", "pass"}:
        return True
    if text in {"false", "0", "no", "fail"}:
        return False
    return None


def load_results(repo_path: str | Path) -> list[dict[str, Any]]:
    """Load experiment rows from .autoimprove/results.tsv.

    Supports both the standardized 6-column schema
    (commit, composite_score, gate_passed, status, elapsed_s, description)
    and the legacy 4-column schema (experiment/commit, composite_score, status, description).
    """
    path = get_autoimprove_dir(repo_path) / RESULTS_FILE
    if not path.exists():
        return []

    try:
        text = path.read_text()
    except OSError:
        return []

    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) <= 1:
        return []

    rows = list(csv.reader(lines, delimiter="\t"))
    header = [col.strip().lower() for col in rows[0]]
    col_index = {name: idx for idx, name in enumerate(header)}

    parsed: list[dict[str, Any]] = []
    for raw in rows[1:]:
        if not raw:
            continue

        def _get(names: tuple[str, ...], fallback_idx: int | None = None) -> str:
            for name in names:
                if name in col_index and col_index[name] < len(raw):
                    return raw[col_index[name]].strip()
            if fallback_idx is not None and fallback_idx < len(raw):
                return raw[fallback_idx].strip()
            return ""

        commit = _get(("commit", "experiment"), 0)
        score = _parse_optional_float(_get(("composite_score", "score"), 1))

        if "gate_passed" in col_index:
            gate_passed = _parse_optional_bool(_get(("gate_passed",)))
            status = _get(("status",), 3).lower()
            elapsed_s = _parse_optional_float(_get(("elapsed_s",), 4))
            description = _get(("description",), 5)
        else:
            gate_passed = None
            status = _get(("status",), 2).lower()
            elapsed_s = _parse_optional_float(_get(("elapsed_s",)))
            description = _get(("description",), 3)

        parsed.append(
            {
                "commit": commit,
                "composite_score": score,
                "gate_passed": gate_passed,
                "status": status,
                "elapsed_s": elapsed_s,
                "description": description,
            }
        )

    return parsed


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_harness_hashes(repo_path: str | Path) -> dict[str, str]:
    """Compute SHA-256 digests for fixed evaluation artifacts inside .autoimprove/."""
    ai_dir = get_autoimprove_dir(repo_path)
    targets: list[Path] = []

    for filename in (EVAL_HARNESS_FILE, CONFIG_FILE):
        candidate = ai_dir / filename
        if candidate.is_file():
            targets.append(candidate)

    evaluators_dir = ai_dir / EVALUATORS_DIR
    if evaluators_dir.is_dir():
        for script in sorted(evaluators_dir.glob("*.py")):
            if script.is_file():
                targets.append(script)

    return {
        path.relative_to(ai_dir).as_posix(): _sha256_file(path) for path in targets
    }


def verify_harness_hashes(
    repo_path: str | Path, baseline: dict[str, Any] | None = None
) -> tuple[bool, list[str]]:
    """Verify current harness/evaluator files match baseline['harness_hashes'].

    Returns (is_valid, issues). When no hashes are recorded in baseline,
    returns (True, []).
    """
    data = baseline if baseline is not None else load_baseline(repo_path)
    if not data:
        return True, []

    expected = data.get("harness_hashes")
    if not isinstance(expected, dict) or not expected:
        return True, []

    actual = compute_harness_hashes(repo_path)
    issues: list[str] = []

    for rel_path, expected_hash in sorted(expected.items()):
        actual_hash = actual.get(rel_path)
        if actual_hash is None:
            issues.append(f"Missing locked harness file: .autoimprove/{rel_path}")
        elif actual_hash != expected_hash:
            issues.append(f"Modified locked harness file: .autoimprove/{rel_path}")

    for rel_path in sorted(set(actual) - set(expected)):
        issues.append(f"Unexpected added harness file: .autoimprove/{rel_path}")

    return len(issues) == 0, issues
