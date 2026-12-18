"""COP-113: the one-command run of the final evals. No eval is really run here."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import final_evals as fe  # noqa: E402


def test_every_step_points_to_something_that_exists():
    for name, args in fe.STEPS.items():
        files = [a for a in args if a.startswith("evals/")]
        files += [a.replace(".", "/") + ".py" for a in args if a.startswith("evals.")]
        for file in files:
            assert (ROOT / file).exists() or file == "evals/leak_eval.py", f"{name}: {file}"  # leak_eval: PR #83


def test_it_refuses_uncommitted_changes(monkeypatch, capsys):
    monkeypatch.setattr(fe, "git", lambda *a: " M core/x.py")
    monkeypatch.setattr(fe, "run_step", lambda *a: pytest.fail("ran"))
    assert fe.main([]) == 2
    assert "uncommitted" in capsys.readouterr().out


def test_a_run_writes_the_summary_and_puts_the_tracked_file_back(monkeypatch, tmp_path):
    tracked = tmp_path / "results.json"
    tracked.write_text("old")
    monkeypatch.setattr(fe, "ROOT", tmp_path)
    monkeypatch.setattr(fe, "EXTRACTION_RESULTS", tracked)
    monkeypatch.setattr(fe, "git", lambda *a: {"status": "", "rev-parse": "abc1234"}[a[0]])

    def step(name, out):
        tracked.write_text(json.dumps("new"))
        return {"step": name, "exit": 0 if name == "email" else 1, "minutes": 1.0}

    monkeypatch.setattr(fe, "run_step", step)
    assert fe.main(["--only", "email", "rag"]) == 1  # a failed step is reported
    out = tmp_path / "runs" / "final-abc1234"
    assert tracked.read_text() == "old" and json.loads((out / "email.json").read_text()) == "new"
    assert "| rag | 1 | 1.0 |" in (out / "summary.md").read_text()


def test_a_step_runs_on_its_own_seeded_workspace(monkeypatch, tmp_path):
    seen = []

    def run(command, env=None, **kwargs):
        seen.append((command, env["BICHOLIA_DATA_DIR"]))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(fe.subprocess, "run", run)
    assert fe.run_step("planner", tmp_path)["exit"] == 0
    (seed, seed_dir), (command, data_dir) = seen
    assert "seed_workspace.py" in seed[1] and seed_dir == data_dir and "bicholia_eval_" in data_dir
    assert str(tmp_path / "planner.json") in command
