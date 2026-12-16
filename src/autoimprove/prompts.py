"""The instruction documents for autoimprove.

This is the entire product. When `autoimprove init` runs, it writes
INSTRUCTIONS.md into .autoimprove/ (and optionally a SKILL.md for agent
discovery). A coding agent reads it, analyzes the repository, and creates
all the artifacts needed for autonomous self-improvement.

No templates, no heuristics, no LLM API calls. The agent IS the intelligence.
"""

SKILL_MD = """\
---
name: autoimprove
description: >
  Sets up and runs an autonomous keep-or-revert self-improvement loop for this
  repository using .autoimprove/INSTRUCTIONS.md and .autoimprove/program.md.
  Use when asked to initialize, configure, resume, or run autonomous
  improvement experiments on the project.
---

# autoimprove

1. If `.autoimprove/program.md` or `.autoimprove/baselines/baseline.json` does
   not exist yet, read `.autoimprove/INSTRUCTIONS.md` and execute Phases 1–5
   sequentially.
2. Run `autoimprove verify . --lock` after establishing the baseline so harness
   checksums and evaluator weights are validated and locked.
3. If setup is already complete, run `autoimprove verify .` and
   `autoimprove status .`, then read `.autoimprove/program.md` and
   `.autoimprove/results.tsv` and continue the autonomous experiment loop.
4. Respect all protected paths, correctness gates, and the `NEVER STOP` rule
   once the loop begins.
"""

INSTRUCTIONS_MD = """\
# autoimprove

You are setting up an autonomous self-improvement program for **{repo_name}**.

This document tells you how to analyze the repository, build an evaluation
system, write the improvement program, and run the loop. Follow it
sequentially — each phase produces artifacts the next phase depends on.

**Experiment time budget: {experiment_duration} seconds.**
Every evaluator that runs the project's core functionality (training, benchmarks,
integration tests, etc.) must complete within this budget. This makes experiments
comparable — just like autoresearch's fixed 5-minute training window.

---

## Phase 1 — Understand the Repository

Read these files (skip any that don't exist):

1. `README.md` / `README.rst` — what the project does, how to use it.
2. `AGENTS.md` / `CLAUDE.md` / `CURSORRULES` / `.github/copilot-instructions.md` — \
developer guidelines, architecture notes, conventions. These are gold — they tell you \
what the maintainers care about.
3. The main config file — `pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, \
`Gemfile`, `pom.xml`, `build.gradle`. This tells you the language, dependencies, \
build commands, and test setup.
4. Browse the source tree. For every source file, note its name and purpose in one line.

After reading, answer these questions (write the answers into `.autoimprove/analysis.md` \
so you can reference them later):

- **What does this project do?** One paragraph.
- **What is the project's primary success metric?** This is the single most important \
question. What does "better" mean for this specific project? Examples:
  - ML training repo → lower validation loss or higher benchmark accuracy
  - API server → faster response times, higher correctness rate
  - Compiler / interpreter → correctness on a test suite of programs, compilation speed
  - CLI tool → correctness of output, performance on representative inputs
  - Library / SDK → test pass rate, API coverage, documentation completeness
  - Game / simulation → score, framerate, convergence speed

  Be specific. "Better code quality" is not a primary metric. "val_bpb on the \
WikiText-103 validation set" is. "Percentage of TabArena benchmarks where the model \
beats XGBoost" is. The primary metric must be something you can **measure with a \
script** and express as a **float in [0.0, 1.0]** (higher = better).
- **File map**: every source file with a one-line description. Example:
  ```
  model.py        — Transformer architecture + sklearn-compatible wrappers
  train.py        — Training loop (offline HDF5 or online generation)
  generate_data.py — SCM-based synthetic data generation
  evaluate.py     — Evaluation: sklearn quick-eval + TabArena benchmark
  ```
- **Tech stack**: language, framework, package manager, test runner.
- **How to build**: exact shell command (e.g. `cargo build`, `npm run build`, or "N/A").
- **How to test**: exact shell command (e.g. `uv run pytest`, `npm test`).
- **How to smoke-check**: fast (<10s) syntax/import/unit command to catch broken edits \
before running the full evaluation budget.
- **How to run**: exact shell command if applicable.
- **How to evaluate the primary metric**: exact shell command and expected output format. \
If no evaluation script exists yet, describe what one would need to do.
- **Editable files**: which files contain the core logic the agent should improve. \
List them explicitly by name — not glob patterns. If there are many (>20), group by \
directory.
- **Fixed files**: which files must NOT be modified — CI, configs, lock files, \
`.autoimprove/` itself. Be explicit. Tests may be modified if they are incorrect or \
if changes are absolutely necessary, but should generally be treated with care.
- **Current quality issues**: what you observe — missing tests, type annotation gaps, \
lint violations, high complexity functions, dead code, poor error handling, etc.

---

## Phase 2 — Design the Evaluation System

You need two things: individual **evaluator scripts** and an **eval harness** that runs \
them all and computes a composite score + correctness gate status.

### 2a. The Primary Evaluator — What Actually Matters

**This is the most important evaluator.** It measures the project's primary success \
metric — the one you identified in Phase 1. Every other evaluator is supplementary.

Think of it like autoresearch's `prepare.py`: it runs the project's core functionality \
and produces a single number that captures whether the project got better or worse. \
The primary evaluator should:

1. **Run the project's actual workload** — train a model, serve requests, compile \
programs, process inputs — whatever the project *does*.
2. **Respect the time budget** — complete within {experiment_duration} seconds. If the \
full workload takes longer, run a representative subset (e.g., train for \
{experiment_duration}s instead of the full run, benchmark on 10 datasets instead of \
100, test on 50 programs instead of 500).
3. **Produce a score in [0.0, 1.0]** — higher is better. Normalize appropriately:
   - For loss metrics: `score = max(0, 1 - loss / baseline_loss)` or use a sigmoid.
   - For accuracy metrics: use directly if already in [0, 1].
   - For pass rates: `score = n_passed / n_total`.
   - For speed metrics: `score = min(1.0, target_time / actual_time)`.
4. **Have the highest weight** — typically 3.0–5.0, dominating the composite score.

**Examples by project type:**

| Project type | Primary evaluator | What it does | Score formula |
|---|---|---|---|
| ML training | `val_loss` | Trains for {experiment_duration}s, reports validation loss | `max(0, 1 - val_loss / baseline_val_loss)` |
| ML benchmark | `benchmark_score` | Runs eval suite with time cap | `mean_accuracy` across datasets |
| API server | `api_correctness` | Sends test requests, checks responses | `n_correct / n_total` |
| Compiler | `correctness` | Compiles + runs test programs | `n_passing / n_total` |
| CLI tool | `output_correctness` | Runs on reference inputs, diffs output | `n_matching / n_total` |
| Library | `test_pass_rate` | Runs the project's test suite | `n_passed / n_total` |
| Data pipeline | `output_quality` | Runs pipeline on sample data, checks output | domain-specific |

If this project is a library where the test suite IS the primary metric, that's fine — \
`test_suite` can be both the primary evaluator and the most heavily weighted one. But \
make that decision consciously after analyzing what the project does, not by default.

### 2b. Correctness Gates & Supplementary Evaluators

**Default: start with just the primary evaluator (plus a correctness gate if the primary \
metric is speed/loss/size rather than tests).** Do not add supplementary evaluators \
preemptively — every supplementary evaluator dilutes the primary signal and encourages \
reward hacking.

- **Correctness gates (`gate: true`)**: When optimizing performance, memory, or model loss, \
mark the project's test/build evaluator with `gate: true` and `min_score: 1.0` in \
`config.yaml`. If a gate fails, `eval_harness.py` sets `"gate_passed": false` and the \
experiment MUST be rejected (`guard_fail`), even if the composite score increased.
- **Anti-gaming in evaluators**: Have test evaluators record `total_tests` and `passed_tests` \
in `details` so shrinking or skipping tests is immediately visible.
- **Weight guidelines**: The primary evaluator must account for **at least 50%** of the \
composite score. If you add supplementary evaluators, keep their individual weights at \
0.5–2.0 and verify that `primary_weight / total_weight >= 0.5`.

### 2c. Evaluator Script Requirements

Create self-contained Python scripts in `.autoimprove/evaluators/`. Each one measures \
one dimension.

**Requirements for every evaluator script:**

```python
#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["<any-deps>"]
# ///
\"\"\"<What this evaluator measures>.\"\"\"

import json

# ... measurement logic ...

# MUST print exactly one JSON line to stdout:
print(json.dumps({{
    "name": "<evaluator_name>",
    "score": 0.0,  # float in [0.0, 1.0] — higher is better
    "details": {{   # arbitrary dict with diagnostic info
        "violations": 3,
        "files_checked": 12,
        # ... anything useful for the agent to understand the score
    }},
}}))
```

- Use [PEP 723](https://peps.python.org/pep-0723/) inline metadata so they run \
standalone via `uv run .autoimprove/evaluators/<name>.py`.
- Each script MUST be independent — no imports from the project, no shared state.
- Output exactly one JSON line. Nothing else on stdout.
- Exit 0 on success. Non-zero exit = score 0.0.
- **Progress logging**: Write meaningful progress updates to **stderr** so the agent \
(and human) can follow along in `run.log`. For long-running evaluators (training, \
benchmarks), print periodic status lines to stderr — e.g. step count, elapsed time, \
current loss, intermediate scores. Good progress output looks like:
  ```
  Step 100 | Loss: 2.3451 | Time: 12s/240s
  Step 200 | Loss: 1.8923 | Time: 24s/240s
  Evaluating on Iris... 0.6500
  Evaluating on Wine... 0.5200
  ```
  This output is captured in `.autoimprove/run.log` alongside the final JSON result, \
making it easy to diagnose why a score improved or regressed.
- **Time budget**: evaluators that run the project's core workload (training, benchmarks, \
integration tests) MUST complete within {experiment_duration} seconds. Use timeouts, \
iteration caps, or dataset subsampling to enforce this. Code quality evaluators (lint, \
type coverage) are typically fast and don't need explicit time caps.

### 2d. Eval Harness

Create `.autoimprove/eval_harness.py` — the master evaluation script. It:

1. Discovers all `*.py` files in `.autoimprove/evaluators/` (skip `_`-prefixed files).
2. Runs each via `uv run .autoimprove/evaluators/<name>.py` with strict timeout enforcement.
3. Parses and clamps the `[0.0, 1.0]` JSON score.
4. Computes a weighted-average composite score and checks all `gate: true` evaluators.
5. Prints the final result as JSON to stdout.

**Reference implementation** (adapt as needed):

```python
#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
\"\"\"
autoimprove eval harness — runs all evaluators, computes composite score.
DO NOT MODIFY after baseline is established.

Usage: uv run .autoimprove/eval_harness.py
\"\"\"

import json
import math
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path


def _terminate_process_group(proc: subprocess.Popen[str]) -> None:
    \"\"\"Terminate a subprocess and its process group cleanly.\"\"\"
    try:
        if hasattr(os, "killpg"):
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        else:
            proc.kill()
    except ProcessLookupError:
        pass


def run_evaluator(
    script: Path,
    cwd: Path,
    timeout: int = {experiment_duration},
    log_file=None,
) -> dict:
    \"\"\"Run an evaluator with real timeout enforcement, streaming stderr.\"\"\"
    t0 = time.monotonic()
    stderr_lines: list[str] = []

    try:
        popen_kwargs: dict = {{
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
            "cwd": str(cwd),
        }}
        if hasattr(os, "setsid"):
            popen_kwargs["start_new_session"] = True

        proc = subprocess.Popen(["uv", "run", str(script)], **popen_kwargs)

        stdout_chunks: list[str] = []

        def _drain_stdout() -> None:
            if proc.stdout is None:
                return
            stdout_chunks.append(proc.stdout.read())

        def _drain_stderr() -> None:
            if proc.stderr is None:
                return
            for line in proc.stderr:
                sys.stderr.write(line)
                sys.stderr.flush()
                stderr_lines.append(line)
                if log_file:
                    log_file.write(line)
                    log_file.flush()

        stdout_reader = threading.Thread(target=_drain_stdout, daemon=True)
        stderr_reader = threading.Thread(target=_drain_stderr, daemon=True)
        stdout_reader.start()
        stderr_reader.start()

        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _terminate_process_group(proc)
            proc.wait()
            stdout_reader.join(timeout=2)
            stderr_reader.join(timeout=2)
            return {{
                "name": script.stem,
                "score": 0.0,
                "status": "timeout",
                "elapsed_seconds": round(time.monotonic() - t0, 2),
                "details": {{
                    "error": f"timeout after {{timeout}}s",
                    "stderr": "".join(stderr_lines)[-2000:],
                }},
            }}

        stdout_reader.join(timeout=2)
        stderr_reader.join(timeout=2)
        stdout = "".join(stdout_chunks)
        elapsed = round(time.monotonic() - t0, 2)

        if proc.returncode != 0:
            return {{
                "name": script.stem,
                "score": 0.0,
                "status": "error",
                "elapsed_seconds": elapsed,
                "details": {{
                    "error": f"exit {{proc.returncode}}",
                    "stderr": "".join(stderr_lines)[-2000:],
                }},
            }}

        for line in reversed(stdout.strip().splitlines()):
            if line.strip().startswith("{{"):
                payload = json.loads(line)
                raw_score = float(payload.get("score", 0.0))
                if not math.isfinite(raw_score):
                    raise ValueError(f"Non-finite score: {{raw_score}}")
                payload["score"] = max(0.0, min(1.0, raw_score))
                payload.setdefault("name", script.stem)
                payload["status"] = "ok"
                payload["elapsed_seconds"] = elapsed
                return payload

        return {{
            "name": script.stem,
            "score": 0.0,
            "status": "error",
            "elapsed_seconds": elapsed,
            "details": {{"error": "no JSON output", "stdout": stdout[-500:]}},
        }}
    except Exception as e:
        return {{
            "name": script.stem,
            "score": 0.0,
            "status": "error",
            "elapsed_seconds": round(time.monotonic() - t0, 2),
            "details": {{"error": str(e)}},
        }}


def main() -> None:
    here = Path(__file__).resolve().parent
    repo = here.parent
    evaluators_dir = here / "evaluators"
    log_path = here / "run.log"

    config_path = here / "config.yaml"
    eval_cfg: dict[str, dict] = {{}}
    default_timeout = {experiment_duration}
    if config_path.exists():
        import yaml

        with open(config_path) as f:
            cfg = yaml.safe_load(f) or {{}}
        default_timeout = int(cfg.get("experiment_duration_seconds", default_timeout))
        for e in cfg.get("evaluators", []):
            eval_cfg[e["name"]] = e

    t0 = time.monotonic()
    results = []

    with open(log_path, "w") as log_file:
        for script in sorted(evaluators_dir.glob("*.py")):
            if script.name.startswith("_"):
                continue

            cfg_entry = eval_cfg.get(script.stem, {{}})
            timeout = int(cfg_entry.get("timeout", default_timeout))

            header = f"=== evaluator: {{script.name}} (timeout={{timeout}}s) ===\\n"
            print(header, end="", file=sys.stderr)
            log_file.write(header)
            log_file.flush()

            r = run_evaluator(script, repo, timeout=timeout, log_file=log_file)
            cfg_entry = eval_cfg.get(r["name"], cfg_entry)
            r["weight"] = float(cfg_entry.get("weight", 1.0))
            r["gate"] = bool(cfg_entry.get("gate", False))
            r["min_score"] = float(cfg_entry.get("min_score", 1.0)) if r["gate"] else None
            results.append(r)

            footer = (
                f"--- {{r['name']}}: score={{r['score']:.4f}} "
                f"status={{r['status']}} ({{r['elapsed_seconds']}}s) ---\\n\\n"
            )
            print(footer, end="", file=sys.stderr)
            log_file.write(footer)
            log_file.flush()

        total_w = sum(r["weight"] for r in results)
        composite = (
            sum(r["score"] * r["weight"] for r in results) / total_w if total_w else 0.0
        )
        gate_passed = all(
            r["status"] == "ok" and r["score"] >= (r["min_score"] or 1.0)
            for r in results
            if r["gate"]
        )

        output = json.dumps(
            {{
                "composite_score": round(composite, 6),
                "gate_passed": gate_passed,
                "elapsed_seconds": round(time.monotonic() - t0, 2),
                "evaluators": results,
            }},
            indent=2,
        )
        print(output)

        log_file.write("\\n=== result ===\\n")
        log_file.write(output + "\\n")


if __name__ == "__main__":
    main()
```

You may modify this reference implementation to fit the project before establishing the \
baseline.

**Logging**: The harness streams each evaluator's stderr to the terminal and to \
`.autoimprove/run.log`, so you can watch progress in real time and review it later. \
Evaluators should print meaningful progress to stderr — training steps, intermediate \
metrics, timing info. The final JSON result is appended at the end of `run.log`.

**Important:** Once you establish the baseline and run `autoimprove verify . --lock`, \
the eval harness, evaluators, and `config.yaml` become fixed — do not modify them during \
the improvement loop. They are the "ground truth" (like `prepare.py` in autoresearch). \
Modifying them invalidates all previous scores and will fail integrity verification.

---

## Phase 3 — Write `program.md`

Create `.autoimprove/program.md` — the document the agent reads at the start of each \
improvement session. This is the most important artifact. It must be **specific to this \
repository**, not generic.

### What makes a great program.md

Study this example from [karpathy/autoresearch](https://github.com/karpathy/autoresearch). \
Notice how every detail is concrete:

- Files are named explicitly: "Read `prepare.py` — fixed constants... `train.py` — \
the file you modify."
- Commands are exact: `uv run train.py > run.log 2>&1`
- Output format is shown verbatim: the `val_bpb: 0.997900` block
- Strategy is specific: "A 0.001 val_bpb improvement that adds 20 lines of hacky code? \
Probably not worth it."
- The TSV schema has real example rows with real-looking values.
- There is a **fixed time budget** — 5 minutes per experiment — making all runs comparable.

Your program.md must have this level of specificity. **Never use glob patterns when you \
can list files by name. Never use placeholder values when you can use real baseline \
numbers. Never describe a command abstractly when you can write the exact shell line.**

### Required sections

**1. Setup** — Step-by-step checklist for starting a new session:
- Verify a clean working tree (`git status --porcelain`)
- Create or switch to branch `autoimprove/<tag>` (tag = today's date, e.g. `jun15`)
- Read specific files (list them by name with one-line descriptions)
- Run `autoimprove verify .` to confirm harness integrity and baseline exist
- Confirm and go

**2. Scope** — What the agent can and cannot modify:
- "What you CAN do" — list the editable files by name. For each file, one line saying \
what it contains and what kind of changes are fair game.
- "What you CANNOT do" — list protected files/dirs. Explain why (configs control the \
build, `.autoimprove/eval_harness.py`, `evaluators/`, and `config.yaml` are checksum-locked). \
Tests may be modified if they are incorrect or if changes are absolutely necessary, never to \
game metrics.

**3. Evaluation** — How to run the eval and what the output looks like:
- The exact fast smoke-check command before full evaluation
- The exact command: `uv run .autoimprove/eval_harness.py`
- The exact output format (paste the actual baseline JSON, or a representative example)
- What each evaluator measures, its weight, whether it is a `gate`, and its baseline score
- **The primary metric**: which evaluator measures what actually matters, and why
- **Time budget**: each evaluation run completes within {experiment_duration} seconds
- A quick command to extract `composite_score` and `gate_passed` from `.autoimprove/run.log`

**4. The Experiment Loop** — The infinite loop, step by step (with safe git anchoring):
```
LOOP FOREVER:
1. Review .autoimprove/results.tsv to avoid repeating failed hypotheses
2. Record anchor: PREV_HEAD=$(git rev-parse HEAD)
3. Pick ONE focused improvement and edit only allowed files
4. Run fast smoke check (<10s). If broken, fix or revert immediately
5. Stage editable files explicitly (NOT `git add -A`) and commit:
   git commit -m "experiment: <description>"
6. Run: uv run .autoimprove/eval_harness.py
7. Read: cat .autoimprove/run.log (evaluator progress + final JSON)
8. Determine status:
   - Timed out -> timeout
   - Non-zero/JSON error -> crash
   - gate_passed is false -> guard_fail
   - composite_score > best_kept_score (and simplicity holds) -> keep
   - Otherwise -> discard
9. If keep: keep the commit, update best_kept_score
10. If NOT keep:
    - Optionally save `git diff "$PREV_HEAD"..HEAD > .autoimprove/experiments/<exp>.patch`
    - Revert safely: `git reset --hard "$PREV_HEAD"` and remove any newly created untracked code files
11. Append row to .autoimprove/results.tsv (AFTER any git reset so history is preserved!)
12. GOTO 1

Time budget: {experiment_duration} seconds per evaluation run.
Each experiment must be evaluable within this window.
```

**5. Logging** — The `results.tsv` format:
- Tab-separated, NOT comma-separated
- Columns: `commit`, `composite_score`, `gate_passed`, `status`, `elapsed_s`, `description`
- Allowed `status` values: `keep`, `discard`, `crash`, `timeout`, `guard_fail`
- Include 3-4 example rows with realistic values from this project's baseline

**6. Strategy & Anti-Gaming** — Prioritized improvement ideas based on the baseline:
- **Start with the primary metric.** Focus on changes with genuine impact rather than cosmetic churn.
- **Anti-gaming rule**: Never delete assertions, mock out real work, skip tests, or game proxies to inflate scores.
- **The simplicity criterion**: "All else equal, simpler is better. Removing code and getting equal or better results is a great outcome."
- **Retrospection trigger**: After 3 consecutive non-`keep` runs or a suspicious `>20%` jump, re-read `results.tsv` and source files to verify there is no proxy hacking or local-optimum loop before trying the next hypothesis.
- **Crash recovery**: "If it's a typo, fix and re-run. If the idea is broken, log `crash` and move on."

**7. NEVER STOP** — The autonomy doctrine:
```
Once the loop begins, do NOT pause to ask the human if you should continue.
Do NOT ask "should I keep going?" or "is this a good stopping point?".
The human might be asleep. You are autonomous. If you run out of ideas,
think harder — re-read the source code, try combining previous experiments,
try more radical approaches. The loop runs until the human interrupts you.
```

---

## Phase 4 — Write `config.yaml`

Create `.autoimprove/config.yaml` with the project metadata and evaluator configuration. \
The eval harness reads this for evaluator weights, timeouts, and correctness gates.

```yaml
version: "1.0"
repo: {repo_name}
summary: "<one-line project description>"
experiment_duration_seconds: {experiment_duration}

tech_stack:
  language: "<primary language>"
  framework: "<primary framework or 'none'>"
  package_manager: "<uv/npm/cargo/etc.>"
  test_command: "<exact test command>"
  smoke_command: "<fast syntax/smoke command>"
  build_command: "<exact build command or 'none'>"

editable_files:
  - "<file1.ext>  # one-line description"
  - "<file2.ext>  # one-line description"

protected_paths:
  - ".autoimprove/"
  - "<other protected paths>"

primary_metric:
  name: "<evaluator_name>"
  description: "<what the project's primary success metric is>"

evaluators:
  - name: "<primary_evaluator_name>"
    description: "<what it measures — the primary metric>"
    weight: <float — highest weight, typically 3.0-5.0>
    timeout: {experiment_duration}
    gate: false  # set true (with min_score: 1.0) for hard pass/fail requirements
  # Add supplementary evaluators only if genuinely needed
```

---

## Phase 5 — Establish Baseline and Begin

1. Run the evaluation:
   ```bash
   uv run .autoimprove/eval_harness.py
   ```
2. Save the output to `.autoimprove/baselines/baseline.json`.
3. Verify setup and lock evaluator checksums:
   ```bash
   autoimprove verify . --lock
   ```
4. Record the baseline in `.autoimprove/results.tsv`:
   ```
   baseline\\t<composite_score>\\ttrue\\tkeep\\t<elapsed_s>\\tbaseline — initial state
   ```
5. Go back to `program.md` and fill in the actual baseline scores everywhere you left \
placeholders.
6. Read your own `program.md` and start the improvement loop.

---

## Checklist

Before starting the improvement loop, verify:

- [ ] `.autoimprove/analysis.md` exists with your repo analysis
- [ ] `.autoimprove/analysis.md` identifies the **primary success metric** for this project
- [ ] `.autoimprove/evaluators/` has a **primary evaluator** that measures what actually \
matters
- [ ] Supplementary evaluators (if any) are genuinely necessary, not just cosmetic
- [ ] `.autoimprove/eval_harness.py` exists and runs successfully
- [ ] `.autoimprove/config.yaml` exists with evaluator weights (primary evaluator has \
highest weight and accounts for >= 50%% of composite score)
- [ ] `.autoimprove/program.md` exists with all sections filled in
- [ ] `.autoimprove/baselines/baseline.json` exists with real scores and locked `harness_hashes`
- [ ] `.autoimprove/results.tsv` has the header row and baseline entry
- [ ] `autoimprove verify .` exits 0
- [ ] `program.md` contains actual baseline numbers, not placeholders
- [ ] Primary evaluator completes within {experiment_duration} seconds

Everything ready? Read `program.md` and begin.
"""

