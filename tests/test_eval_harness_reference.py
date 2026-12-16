"""Tests that extract and execute the reference eval_harness.py from INSTRUCTIONS_MD."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from autoimprove.prompts import INSTRUCTIONS_MD


def _extract_reference_harness(experiment_duration: int = 2) -> str:
    rendered = INSTRUCTIONS_MD.format(
        repo_name="sample-repo",
        experiment_duration=experiment_duration,
    )
    match = re.search(
        r"\*\*Reference implementation\*\*.*?```python\n(.*?)\n```",
        rendered,
        re.DOTALL,
    )
    assert match is not None, "Could not find reference eval_harness.py block"
    return match.group(1)


def _install_uv_shim(bin_dir: Path) -> dict[str, str]:
    """Create a tiny `uv` shim that forwards `uv run <script>` to current Python."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    shim = bin_dir / "uv"
    shim.write_text(
        f"#!{sys.executable}\n"
        "import os, sys\n"
        "if len(sys.argv) >= 3 and sys.argv[1] == 'run':\n"
        "    os.execv(sys.executable, [sys.executable] + sys.argv[2:])\n"
        "sys.exit(1)\n"
    )
    shim.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    return env


class TestReferenceEvalHarness:
    def test_reference_harness_valid_python_and_pep723(self):
        source = _extract_reference_harness()
        ast.parse(source)
        assert "# /// script" in source
        assert 'dependencies = ["pyyaml"]' in source

    def test_reference_harness_runs_streams_logs_and_checks_gates(self, tmp_path):
        ai_dir = tmp_path / ".autoimprove"
        eval_dir = ai_dir / "evaluators"
        eval_dir.mkdir(parents=True)

        (ai_dir / "eval_harness.py").write_text(
            _extract_reference_harness(experiment_duration=5)
        )
        (ai_dir / "config.yaml").write_text(
            "version: '1.0'\n"
            "experiment_duration_seconds: 5\n"
            "evaluators:\n"
            "  - name: primary\n"
            "    weight: 3.0\n"
            "    gate: false\n"
            "  - name: tests\n"
            "    weight: 1.0\n"
            "    gate: true\n"
            "    min_score: 1.0\n"
        )
        (eval_dir / "primary.py").write_text(
            "import json, sys\n"
            "print('progress step 1', file=sys.stderr)\n"
            "print(json.dumps({'name': 'primary', 'score': 1.5}))\n"  # clamped to 1.0
        )
        (eval_dir / "tests.py").write_text(
            "import json, sys\n"
            "print('running tests', file=sys.stderr)\n"
            "print(json.dumps({'name': 'tests', 'score': 0.5}))\n"  # fails gate < 1.0
        )
        (eval_dir / "_helper.py").write_text("raise RuntimeError('must be skipped')\n")

        env = _install_uv_shim(tmp_path / "bin")
        proc = subprocess.run(
            [sys.executable, str(ai_dir / "eval_harness.py")],
            cwd=str(tmp_path),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert proc.returncode == 0, proc.stderr

        result = json.loads(proc.stdout)
        # (1.0 * 3.0 + 0.5 * 1.0) / 4.0 = 0.875
        assert result["composite_score"] == 0.875
        assert result["gate_passed"] is False
        assert len(result["evaluators"]) == 2
        assert "progress step 1" in (ai_dir / "run.log").read_text()

    def test_reference_harness_enforces_timeout(self, tmp_path):
        ai_dir = tmp_path / ".autoimprove"
        eval_dir = ai_dir / "evaluators"
        eval_dir.mkdir(parents=True)

        (ai_dir / "eval_harness.py").write_text(
            _extract_reference_harness(experiment_duration=1)
        )
        (ai_dir / "config.yaml").write_text(
            "version: '1.0'\n"
            "experiment_duration_seconds: 1\n"
            "evaluators:\n"
            "  - name: sleeper\n"
            "    weight: 3.0\n"
            "    timeout: 1\n"
            "    gate: true\n"
        )
        (eval_dir / "sleeper.py").write_text(
            "import sys, time\n"
            "print('starting long job', file=sys.stderr, flush=True)\n"
            "time.sleep(30)\n"
        )

        env = _install_uv_shim(tmp_path / "bin")
        proc = subprocess.run(
            [sys.executable, str(ai_dir / "eval_harness.py")],
            cwd=str(tmp_path),
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert proc.returncode == 0
        result = json.loads(proc.stdout)
        assert result["composite_score"] == 0.0
        assert result["gate_passed"] is False
        assert result["evaluators"][0]["status"] == "timeout"
        assert "timeout after 1s" in result["evaluators"][0]["details"]["error"]
