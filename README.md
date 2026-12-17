# autoimprove

[![CI](https://github.com/snedelkoski/autoimprove/actions/workflows/ci.yml/badge.svg)](https://github.com/snedelkoski/autoimprove/actions/workflows/ci.yml)

Autonomous self-improvement for any software repo.

Inspired by [karpathy/autoresearch](https://github.com/karpathy/autoresearch), generalized to work with any repository.

autoimprove doesn't call an LLM itself. It scaffolds a `.autoimprove/` directory with instructions, then hands control to whatever coding agent you already use. The agent analyzes your repo, writes evaluators, establishes a baseline, and runs an autonomous improvement loop — experimenting, evaluating, keeping what works, reverting what doesn't.

## Requirements

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) — evaluators and the eval harness run via `uv run`
- A git repository (each kept experiment is a commit)

## Install

```bash
uv tool install autoimprove
```

## Quick start

```bash
# 1. Initialize your repo
autoimprove init ./my-project

# 2. Open a coding agent (Claude Code, OpenCode, Copilot, Cursor, ...)
# 3. Tell it:
```

> Read `.autoimprove/INSTRUCTIONS.md` and execute all phases.

The agent analyzes your repo, writes evaluators, establishes a baseline, and starts an autonomous improvement loop — experimenting, evaluating, keeping what works, reverting what doesn't.

You can optionally review `program.md` after the agent writes it (Phase 3) to check the improvement plan before it starts running experiments.

```bash
# Check setup & harness integrity
autoimprove verify ./my-project

# Lock evaluator/harness hashes once the baseline is in place
autoimprove verify ./my-project --lock

# Check progress anytime
autoimprove status ./my-project
autoimprove status ./my-project --json
```

## How it works

`autoimprove init` only writes the scaffold — the agent does all the thinking. It figures out your tech stack, decides what "better" means for your project, writes evaluation scripts, and runs the loop.

```
autoimprove init ./my-repo
  └── .autoimprove/
        ├── INSTRUCTIONS.md     # what the agent reads
        ├── .gitignore
        ├── results.tsv         # experiment log (header only)
        ├── evaluators/         # agent writes evaluator scripts here
        ├── baselines/          # agent writes baseline.json here
        └── experiments/        # scratch space for patch archives

agent reads INSTRUCTIONS.md
  ├── Phase 1: analyzes repo, picks a primary metric
  ├── Phase 2: writes evaluators + eval_harness.py (timeouts & correctness gates)
  ├── Phase 3: writes program.md
  ├── Phase 4: writes config.yaml (weights, gates, protected paths)
  ├── Phase 5: establishes baseline, locks harness checksums
  └── runs the experiment loop forever
        smoke check → experiment → evaluate → gate & keep/revert → log → repeat
```

After setup, `.autoimprove/` also contains the agent-written `analysis.md`, `program.md`, `config.yaml`, `eval_harness.py`, `evaluators/*.py`, and `baselines/baseline.json`.

Each kept experiment is a git commit. Every attempt is logged to `.autoimprove/results.tsv`:

| Column            | Meaning                                                     |
| ----------------- | ----------------------------------------------------------- |
| `commit`          | Git commit (or short ID) for the experiment                 |
| `composite_score` | Weighted score across evaluators                            |
| `gate_passed`     | `true` if all correctness gates passed                      |
| `status`          | `keep`, `discard`, `crash`, `timeout`, or `guard_fail`      |
| `elapsed_s`       | Evaluation wall-clock time in seconds                       |
| `description`     | Short human-readable summary of the change                  |

## Guardrails

- **Correctness gates** — evaluators marked `gate: true` in `config.yaml` (with `min_score`) must pass. A failed gate forces `guard_fail` even if the composite score improved.
- **Timeouts** — every evaluator runs under a strict timeout; overruns are logged as `timeout`.
- **Smoke check** — the agent runs a fast (<10s) syntax/import/test command before a full evaluation.
- **Harness locking** — `autoimprove verify --lock` records SHA-256 hashes of `eval_harness.py`, `config.yaml`, and evaluators in `baselines/baseline.json`. `verify` and `status` then flag any later modification, so the agent can't game its own scoring.
- **Protected paths** — `config.yaml` lists files the agent may not touch.

## Commands

### `autoimprove init <path>`

Creates `.autoimprove/` with `INSTRUCTIONS.md`, an empty `results.tsv`, and the `evaluators/`, `baselines/`, and `experiments/` directories.

```bash
autoimprove init ./my-repo
autoimprove init ./my-repo --duration 600   # time budget per experiment in seconds (default: 300)
autoimprove init ./my-repo --with-skill     # also scaffold .agents/skills/autoimprove/SKILL.md
autoimprove init ./my-repo --force          # overwrite existing .autoimprove/
```

### `autoimprove verify <path>`

Validates the setup: required artifacts exist, evaluator scripts parse and have PEP 723 headers, `config.yaml` is well-formed, and the primary evaluator carries at least 50% of total weight. Also checks locked harness hashes unless `--lock` is passed.

```bash
autoimprove verify ./my-repo
autoimprove verify ./my-repo --lock   # validate and record harness SHA-256 hashes
```

### `autoimprove status <path>`

Shows setup state, baseline scores per evaluator, harness integrity, experiment counts, recent experiments, and improvement versus baseline.

```bash
autoimprove status ./my-repo
autoimprove status ./my-repo --json   # machine-readable output
```

## Development

```bash
# from a local checkout
uv sync
uv run pytest
```

CI quality gates run on every pull request and push to `main`: the test suite on Python 3.10–3.13 and a package build/smoke test. Both the `test` and `package` jobs are quality gates that must pass before a PR is merged — mark them as required status checks in branch protection.

## License

MIT
