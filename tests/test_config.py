"""Tests for autoimprove config module."""

import json
from pathlib import Path


from autoimprove.config import (
    AUTOIMPROVE_DIR,
    CONFIG_FILE,
    INSTRUCTIONS_FILE,
    PROGRAM_FILE,
    RESULTS_FILE,
    RESULTS_HEADER,
    compute_harness_hashes,
    get_autoimprove_dir,
    load_baseline,
    load_config,
    load_results,
    save_baseline,
    verify_harness_hashes,
)


class TestConstants:
    def test_autoimprove_dir(self):
        assert AUTOIMPROVE_DIR == ".autoimprove"

    def test_instructions_file(self):
        assert INSTRUCTIONS_FILE == "INSTRUCTIONS.md"

    def test_config_file(self):
        assert CONFIG_FILE == "config.yaml"

    def test_program_file(self):
        assert PROGRAM_FILE == "program.md"

    def test_results_file(self):
        assert RESULTS_FILE == "results.tsv"


class TestGetAutoimproveDir:
    def test_from_string(self):
        result = get_autoimprove_dir("/some/repo")
        assert result == Path("/some/repo/.autoimprove")

    def test_from_path(self):
        result = get_autoimprove_dir(Path("/some/repo"))
        assert result == Path("/some/repo/.autoimprove")


class TestLoadBaseline:
    def test_missing_returns_none(self, tmp_path):
        assert load_baseline(tmp_path) is None

    def test_valid_json(self, tmp_path):
        baseline_dir = tmp_path / ".autoimprove" / "baselines"
        baseline_dir.mkdir(parents=True)
        data = {"composite_score": 0.85, "evaluators": []}
        (baseline_dir / "baseline.json").write_text(json.dumps(data))

        result = load_baseline(tmp_path)
        assert result is not None
        assert result["composite_score"] == 0.85

    def test_invalid_json_returns_none(self, tmp_path):
        baseline_dir = tmp_path / ".autoimprove" / "baselines"
        baseline_dir.mkdir(parents=True)
        (baseline_dir / "baseline.json").write_text("not json")

        assert load_baseline(tmp_path) is None


class TestLoadConfig:
    def test_missing_returns_none(self, tmp_path):
        assert load_config(tmp_path) is None

    def test_valid_yaml(self, tmp_path):
        config_dir = tmp_path / ".autoimprove"
        config_dir.mkdir(parents=True)
        (config_dir / "config.yaml").write_text(
            "version: '1.0'\nrepo: test\nsummary: a test project\n"
        )

        result = load_config(tmp_path)
        assert result is not None
        assert result["version"] == "1.0"
        assert result["repo"] == "test"


class TestLoadResults:
    def test_missing_returns_empty(self, tmp_path):
        assert load_results(tmp_path) == []

    def test_parses_standard_six_column_tsv(self, tmp_path):
        ai_dir = tmp_path / ".autoimprove"
        ai_dir.mkdir(parents=True)
        (ai_dir / "results.tsv").write_text(
            RESULTS_HEADER
            + "abc123\t0.800000\ttrue\tkeep\t12.4\tbaseline\n"
            + "def456\t0.900000\tfalse\tguard_fail\t8.2\tbroke tests\n"
        )
        rows = load_results(tmp_path)
        assert len(rows) == 2
        assert rows[0]["commit"] == "abc123"
        assert rows[0]["composite_score"] == 0.8
        assert rows[0]["gate_passed"] is True
        assert rows[0]["status"] == "keep"
        assert rows[0]["elapsed_s"] == 12.4
        assert rows[1]["status"] == "guard_fail"
        assert rows[1]["gate_passed"] is False

    def test_parses_legacy_four_column_tsv(self, tmp_path):
        ai_dir = tmp_path / ".autoimprove"
        ai_dir.mkdir(parents=True)
        (ai_dir / "results.tsv").write_text(
            "experiment\tcomposite_score\tstatus\tdescription\n"
            "exp1\t0.75\tkeep\tfirst run\n"
        )
        rows = load_results(tmp_path)
        assert len(rows) == 1
        assert rows[0]["commit"] == "exp1"
        assert rows[0]["composite_score"] == 0.75
        assert rows[0]["gate_passed"] is None
        assert rows[0]["status"] == "keep"


class TestHarnessHashes:
    def test_compute_and_verify_roundtrip(self, tmp_path):
        ai_dir = tmp_path / ".autoimprove"
        (ai_dir / "evaluators").mkdir(parents=True)
        (ai_dir / "eval_harness.py").write_text("print('ok')\n")
        (ai_dir / "config.yaml").write_text("version: '1.0'\n")
        (ai_dir / "evaluators" / "primary.py").write_text("print('eval')\n")

        hashes = compute_harness_hashes(tmp_path)
        assert set(hashes.keys()) == {
            "eval_harness.py",
            "config.yaml",
            "evaluators/primary.py",
        }
        save_baseline(tmp_path, {"composite_score": 0.5, "harness_hashes": hashes})

        ok, issues = verify_harness_hashes(tmp_path)
        assert ok is True
        assert issues == []

        # Tamper with evaluator
        (ai_dir / "evaluators" / "primary.py").write_text("print('tampered')\n")
        ok, issues = verify_harness_hashes(tmp_path)
        assert ok is False
        assert any("Modified locked harness file" in issue for issue in issues)

    def test_detects_unexpected_and_missing_files(self, tmp_path):
        ai_dir = tmp_path / ".autoimprove"
        (ai_dir / "evaluators").mkdir(parents=True)
        (ai_dir / "eval_harness.py").write_text("print('ok')\n")
        hashes = compute_harness_hashes(tmp_path)
        save_baseline(tmp_path, {"composite_score": 0.5, "harness_hashes": hashes})

        (ai_dir / "eval_harness.py").unlink()
        (ai_dir / "evaluators" / "extra.py").write_text("print('extra')\n")

        ok, issues = verify_harness_hashes(tmp_path)
        assert ok is False
        assert any("Missing locked harness file" in i for i in issues)
        assert any("Unexpected added harness file" in i for i in issues)
