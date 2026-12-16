"""CLI entry point for autoimprove.

Usage:
    autoimprove init <path>     Scaffold .autoimprove/ with INSTRUCTIONS.md
    autoimprove verify <path>   Validate setup, weights, and harness integrity
    autoimprove status <path>   Show improvement progress
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import Any

import click

from autoimprove import __version__
from autoimprove.config import (
    ANALYSIS_FILE,
    AUTOIMPROVE_DIR,
    BASELINE_DIR,
    BASELINE_FILE,
    CONFIG_FILE,
    DEFAULT_EXPERIMENT_DURATION,
    EVAL_HARNESS_FILE,
    EVALUATORS_DIR,
    INSTRUCTIONS_FILE,
    PROGRAM_FILE,
    RESULTS_FILE,
    compute_harness_hashes,
    load_baseline,
    load_config,
    load_results,
    save_baseline,
    verify_harness_hashes,
)


@click.group()
@click.version_option(version=__version__, prog_name="autoimprove")
def main():
    """Autonomous self-improvement for any software repo.

    \b
    Usage:
      1. autoimprove init ./my-repo
      2. Open your coding agent (Claude Code, Copilot, OpenCode, ...)
      3. Tell it: "read .autoimprove/INSTRUCTIONS.md and execute all phases"
      4. Verify baseline & lock harness: autoimprove verify ./my-repo --lock
      5. The agent runs the improvement loop until you stop it

    \b
    Check progress:
      autoimprove status ./my-repo
    """
    pass


@main.command()
@click.argument("path", type=click.Path(exists=True, file_okay=False, dir_okay=True))
@click.option(
    "--force", is_flag=True, help="Overwrite existing .autoimprove/ directory"
)
@click.option(
    "--duration",
    type=int,
    default=DEFAULT_EXPERIMENT_DURATION,
    show_default=True,
    help="Experiment time budget in seconds. Evaluators that run the project's core "
    "workload (training, benchmarks, etc.) must complete within this window.",
)
@click.option(
    "--with-skill",
    is_flag=True,
    help="Also scaffold .agents/skills/autoimprove/SKILL.md for agent discovery.",
)
def init(path: str, force: bool, duration: int, with_skill: bool):
    """Initialize a repository for autonomous self-improvement.

    \b
    Creates .autoimprove/ with INSTRUCTIONS.md — a detailed guide
    for your coding agent to analyze the repo, design evaluators,
    write program.md, and run the improvement loop.

    \b
    Examples:
      autoimprove init ./my-project
      autoimprove init /path/to/repo --force
      autoimprove init ./ml-repo --duration 600 --with-skill
    """
    repo_path = Path(path).resolve()

    try:
        from autoimprove.initializer import initialize_repo

        initialize_repo(repo_path, force=force, duration=duration, with_skill=with_skill)
    except FileExistsError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


def _format_row_line(row: dict[str, Any]) -> str:
    score = row["composite_score"]
    score_str = f"{score:.6f}" if score is not None else "-"
    gate_str = (
        "pass"
        if row["gate_passed"] is True
        else "fail"
        if row["gate_passed"] is False
        else "-"
    )
    elapsed_str = f"{row['elapsed_s']:.1f}s" if row["elapsed_s"] is not None else "-"
    return (
        f"{row['commit'] or '-'}\t{score_str}\t{gate_str}\t"
        f"{row['status'] or '-'}\t{elapsed_str}\t{row['description']}"
    )


@main.command()
@click.argument("path", type=click.Path(exists=True, file_okay=False, dir_okay=True))
@click.option("--json", "as_json", is_flag=True, help="Output status as JSON.")
def status(path: str, as_json: bool):
    """Show current improvement status for a repo.

    \b
    Reads results.tsv, baseline, and config to display progress.

    \b
    Examples:
      autoimprove status ./my-project
      autoimprove status ./my-project --json
    """
    repo_path = Path(path).resolve()
    ai_dir = repo_path / AUTOIMPROVE_DIR

    if not ai_dir.exists():
        click.echo(f"Not initialized. Run 'autoimprove init {repo_path}' first.")
        sys.exit(1)

    has_instructions = (ai_dir / INSTRUCTIONS_FILE).exists()
    has_analysis = (ai_dir / ANALYSIS_FILE).exists()
    has_program = (ai_dir / PROGRAM_FILE).exists()
    has_config = (ai_dir / CONFIG_FILE).exists()
    has_harness = (ai_dir / EVAL_HARNESS_FILE).exists()
    evaluators_dir = ai_dir / EVALUATORS_DIR
    has_evaluators = evaluators_dir.exists() and any(
        p for p in evaluators_dir.glob("*.py") if not p.name.startswith("_")
    )

    config = load_config(repo_path)
    baseline = load_baseline(repo_path)
    experiments = load_results(repo_path)
    hashes_ok, hash_issues = verify_harness_hashes(repo_path, baseline)
    hashes_locked = bool(baseline and baseline.get("harness_hashes"))

    counts = {
        "keep": sum(1 for e in experiments if e["status"] == "keep"),
        "discard": sum(1 for e in experiments if e["status"] == "discard"),
        "crash": sum(1 for e in experiments if e["status"] == "crash"),
        "timeout": sum(1 for e in experiments if e["status"] == "timeout"),
        "guard_fail": sum(1 for e in experiments if e["status"] == "guard_fail"),
    }

    kept_scores = [
        e["composite_score"]
        for e in experiments
        if e["status"] == "keep" and e["composite_score"] is not None
    ]
    best_score = max(kept_scores) if kept_scores else None
    baseline_score = baseline.get("composite_score") if baseline else None

    if as_json:
        payload = {
            "repository": str(repo_path),
            "setup": {
                "instructions": has_instructions,
                "analysis": has_analysis,
                "program": has_program,
                "config": has_config,
                "eval_harness": has_harness,
                "evaluators": has_evaluators,
            },
            "config": config,
            "baseline": baseline,
            "harness_integrity": {
                "locked": hashes_locked,
                "valid": hashes_ok,
                "issues": hash_issues,
            },
            "experiments_total": len(experiments),
            "counts": counts,
            "best_kept_score": best_score,
            "recent_experiments": experiments[-10:],
        }
        click.echo(json.dumps(payload, indent=2))
        return

    click.echo(f"Repository: {repo_path}")
    click.echo()

    click.echo("Setup:")
    click.echo(f"  INSTRUCTIONS.md: {'yes' if has_instructions else 'no'}")
    click.echo(f"  analysis.md:     {'yes' if has_analysis else 'not yet'}")
    click.echo(f"  program.md:      {'yes' if has_program else 'not yet'}")
    click.echo(f"  config.yaml:     {'yes' if has_config else 'not yet'}")
    click.echo(f"  eval_harness.py: {'yes' if has_harness else 'not yet'}")
    click.echo(f"  evaluators:      {'yes' if has_evaluators else 'not yet'}")

    if config:
        summary = config.get("summary", "")
        tech = config.get("tech_stack", {})
        lang = tech.get("language", "") if isinstance(tech, dict) else ""
        primary = config.get("primary_metric", {})
        primary_name = primary.get("name", "") if isinstance(primary, dict) else ""
        if summary:
            click.echo(f"\n  Summary: {summary}")
        if lang:
            click.echo(f"  Language: {lang}")
        if primary_name:
            click.echo(f"  Primary metric: {primary_name}")

    click.echo()

    if baseline:
        click.echo(f"Baseline score: {baseline.get('composite_score', 0):.6f}")
        for ev in baseline.get("evaluators", []):
            name = ev.get("name", "?")
            score = ev.get("score", 0)
            weight = ev.get("weight", 1.0)
            gate_tag = " [gate]" if ev.get("gate") else ""
            click.echo(f"  {name}: {score:.4f} (weight={weight}){gate_tag}")
    else:
        click.echo("Baseline: not yet established")

    if hashes_locked:
        integrity_label = "locked (ok)" if hashes_ok else f"FAILED ({len(hash_issues)} issue(s))"
    else:
        integrity_label = "unlocked"
    click.echo(f"Harness integrity: {integrity_label}")
    for issue in hash_issues:
        click.echo(f"  ! {issue}")

    click.echo(
        f"\nExperiments: {len(experiments)} total "
        f"({counts['keep']} kept, {counts['discard']} discarded, "
        f"{counts['crash']} crashed, {counts['timeout']} timed out, "
        f"{counts['guard_fail']} guard failed)"
    )

    if experiments:
        click.echo("\nRecent experiments:")
        for exp in experiments[-10:]:
            click.echo(f"  {_format_row_line(exp)}")

    if best_score is not None and baseline_score is not None:
        if baseline_score > 0:
            improvement = ((best_score - baseline_score) / baseline_score) * 100
            click.echo(
                f"\nBest kept score: {best_score:.6f} ({improvement:+.1f}% vs baseline)"
            )
        else:
            delta = best_score - baseline_score
            click.echo(
                f"\nBest kept score: {best_score:.6f} ({delta:+.6f} vs baseline)"
            )


def _check_python_script(script_path: Path, require_pep723: bool = True) -> list[str]:
    issues: list[str] = []
    try:
        source = script_path.read_text()
    except OSError as e:
        return [f"Cannot read {script_path.name}: {e}"]

    try:
        ast.parse(source, filename=str(script_path))
    except SyntaxError as e:
        issues.append(f"Syntax error in {script_path.name} line {e.lineno}: {e.msg}")

    if require_pep723 and "# /// script" not in source:
        issues.append(f"Missing PEP 723 '# /// script' header in {script_path.name}")

    return issues


@main.command()
@click.argument("path", type=click.Path(exists=True, file_okay=False, dir_okay=True))
@click.option(
    "--lock",
    is_flag=True,
    help="Compute and save SHA-256 harness hashes into baselines/baseline.json.",
)
def verify(path: str, lock: bool):
    """Validate .autoimprove setup, evaluator weights, and harness integrity.

    \b
    Checks required artifacts, config.yaml primary-weight ratio (>= 50%),
    evaluator Python syntax + PEP 723 headers, and locked SHA-256 hashes.

    \b
    Examples:
      autoimprove verify ./my-project
      autoimprove verify ./my-project --lock
    """
    repo_path = Path(path).resolve()
    ai_dir = repo_path / AUTOIMPROVE_DIR

    if not ai_dir.exists():
        click.echo(f"Not initialized. Run 'autoimprove init {repo_path}' first.", err=True)
        sys.exit(1)

    errors: list[str] = []

    required_files = [
        ai_dir / INSTRUCTIONS_FILE,
        ai_dir / ANALYSIS_FILE,
        ai_dir / PROGRAM_FILE,
        ai_dir / CONFIG_FILE,
        ai_dir / EVAL_HARNESS_FILE,
        ai_dir / RESULTS_FILE,
        ai_dir / BASELINE_DIR / BASELINE_FILE,
    ]
    for req in required_files:
        if not req.is_file():
            errors.append(f"Missing required file: {req.relative_to(repo_path)}")

    evaluators_dir = ai_dir / EVALUATORS_DIR
    evaluator_scripts = (
        sorted(p for p in evaluators_dir.glob("*.py") if not p.name.startswith("_"))
        if evaluators_dir.is_dir()
        else []
    )
    if not evaluator_scripts:
        errors.append("No evaluator scripts found in .autoimprove/evaluators/")

    harness_path = ai_dir / EVAL_HARNESS_FILE
    if harness_path.is_file():
        errors.extend(_check_python_script(harness_path, require_pep723=True))

    for script in evaluator_scripts:
        errors.extend(_check_python_script(script, require_pep723=True))

    config = load_config(repo_path)
    if (ai_dir / CONFIG_FILE).is_file() and config is None:
        errors.append("Invalid YAML in .autoimprove/config.yaml")
    elif config is not None:
        primary_metric = config.get("primary_metric")
        primary_name = (
            primary_metric.get("name") if isinstance(primary_metric, dict) else None
        )
        evaluators = config.get("evaluators")
        if not primary_name:
            errors.append("config.yaml missing primary_metric.name")
        if not isinstance(evaluators, list) or not evaluators:
            errors.append("config.yaml missing non-empty evaluators list")
        else:
            weights_by_name: dict[str, float] = {}
            total_weight = 0.0
            for entry in evaluators:
                if not isinstance(entry, dict) or "name" not in entry:
                    errors.append("config.yaml evaluator entry missing 'name'")
                    continue
                try:
                    w = float(entry.get("weight", 1.0))
                except (TypeError, ValueError):
                    errors.append(
                        f"Invalid weight for evaluator '{entry['name']}' in config.yaml"
                    )
                    continue
                if w <= 0:
                    errors.append(
                        f"Evaluator '{entry['name']}' weight must be positive, got {w}"
                    )
                weights_by_name[str(entry["name"])] = w
                total_weight += w

            if primary_name:
                if primary_name not in weights_by_name:
                    errors.append(
                        f"primary_metric.name '{primary_name}' not found in evaluators"
                    )
                elif total_weight > 0:
                    ratio = weights_by_name[primary_name] / total_weight
                    if ratio < 0.5:
                        errors.append(
                            f"Primary evaluator '{primary_name}' accounts for "
                            f"{ratio:.1%} of total weight (must be >= 50%)"
                        )

    baseline = load_baseline(repo_path)
    if (ai_dir / BASELINE_DIR / BASELINE_FILE).is_file() and baseline is None:
        errors.append("Invalid JSON in .autoimprove/baselines/baseline.json")

    if not lock and baseline is not None:
        hashes_ok, hash_issues = verify_harness_hashes(repo_path, baseline)
        if not hashes_ok:
            errors.extend(hash_issues)

    if errors:
        click.echo("Verification failed:", err=True)
        for err in errors:
            click.echo(f"  - {err}", err=True)
        sys.exit(1)

    if lock and baseline is not None:
        hashes = compute_harness_hashes(repo_path)
        baseline["harness_hashes"] = hashes
        save_baseline(repo_path, baseline)
        click.echo(f"Verified and locked {len(hashes)} harness file(s) in baseline.json.")
    else:
        click.echo("Verification passed.")


if __name__ == "__main__":
    main()
