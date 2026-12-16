"""Initializer for autoimprove.

Creates the .autoimprove/ directory scaffold and writes INSTRUCTIONS.md.
That's it. The coding agent does the rest.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from autoimprove.config import (
    AUTOIMPROVE_DIR,
    BASELINE_DIR,
    DEFAULT_EXPERIMENT_DURATION,
    EVALUATORS_DIR,
    EXPERIMENTS_DIR,
    INSTRUCTIONS_FILE,
    RESULTS_FILE,
    RESULTS_HEADER,
)
from autoimprove.prompts import INSTRUCTIONS_MD, SKILL_MD

logger = logging.getLogger(__name__)

AUTOIMPROVE_GITIGNORE = """\
run.log
__pycache__/
*.py[cod]
experiments/
"""


def initialize_repo(
    repo_path: Path,
    force: bool = False,
    duration: int = DEFAULT_EXPERIMENT_DURATION,
    with_skill: bool = False,
) -> None:
    """Initialize a repository for autoimprove.

    Creates the .autoimprove/ directory with:
    - INSTRUCTIONS.md — the agent reads this to set everything up
    - .gitignore — keeps run.log, bytecode, and scratch patches untracked
    - evaluators/ — empty, agent populates
    - baselines/ — empty, agent populates
    - experiments/ — empty workspace for optional patch archives
    - results.tsv — header row only

    Args:
        repo_path: Path to the target repository root.
        force: If True, overwrite existing .autoimprove/ directory.
        duration: Experiment time budget in seconds (default 300 = 5 minutes).
        with_skill: If True, also scaffold .agents/skills/autoimprove/SKILL.md.
    """
    if duration <= 0:
        raise ValueError(f"Duration must be positive, got {duration}")

    repo_path = repo_path.resolve()
    ai_dir = repo_path / AUTOIMPROVE_DIR

    if ai_dir.exists() and not force:
        raise FileExistsError(f"{ai_dir} already exists. Use --force to overwrite.")

    if not repo_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {repo_path}")

    # Wipe old directory completely when --force is used
    if ai_dir.exists() and force:
        shutil.rmtree(ai_dir)

    # Create directory structure
    for subdir in [EVALUATORS_DIR, EXPERIMENTS_DIR, BASELINE_DIR]:
        (ai_dir / subdir).mkdir(parents=True, exist_ok=True)

    # Write .autoimprove/.gitignore so run.log and scratch artifacts stay untracked
    (ai_dir / ".gitignore").write_text(AUTOIMPROVE_GITIGNORE)

    # Write INSTRUCTIONS.md
    instructions = INSTRUCTIONS_MD.format(
        repo_name=repo_path.name,
        experiment_duration=duration,
    )
    (ai_dir / INSTRUCTIONS_FILE).write_text(instructions)

    # Write standardized results.tsv header
    (ai_dir / RESULTS_FILE).write_text(RESULTS_HEADER)

    if with_skill:
        skill_path = repo_path / ".agents" / "skills" / "autoimprove" / "SKILL.md"
        skill_path.parent.mkdir(parents=True, exist_ok=True)
        skill_path.write_text(SKILL_MD)

    print(f"\nCreated {ai_dir}/")
    if with_skill:
        print(f"Created {repo_path / '.agents' / 'skills' / 'autoimprove' / 'SKILL.md'}")
    print(
        f"\nNext step: tell your coding agent to read "
        f".autoimprove/{INSTRUCTIONS_FILE} and set up the improvement program."
    )
