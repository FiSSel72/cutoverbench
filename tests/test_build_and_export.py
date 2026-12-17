"""Answer-key isolation: what ships to the agent, and what the dashboard export may contain."""

import json
from pathlib import Path

from cutoverbench.export import export

TRIAL = {
    "id": "00000000-0000-0000-0000-000000000001",
    "trial_name": "ap-vendor-cutover-easy-11__abc",
    "task_name": "cutoverbench/ap-vendor-cutover-easy-11",
    "trial_uri": "file:///C:/Users/someone/jobs/x/ap-vendor-cutover-easy-11__abc",
    "config": {"agent": {"name": "oracle", "model_name": None}, "trials_dir": "C:\\Users\\someone\\jobs"},
    "agent_info": {"name": "oracle", "model_info": None},
    "agent_result": {"cost_usd": None, "n_input_tokens": None, "n_output_tokens": None},
    "verifier_result": {"rewards": {"reward": 1, "checks_passed": 1.0, "schema": 1}},
    "exception_info": None,
    "started_at": "2026-12-16T19:12:32Z",
    "finished_at": "2026-12-16T19:13:01Z",
    "agent_execution": {"started_at": "2026-12-16T19:12:36Z", "finished_at": "2026-12-16T19:12:38Z"},
}


def _secrets(truth: dict) -> list[str]:
    vendors = truth["vendors"].values()
    return [v["tax_id"] for v in vendors] + [v["name"] for v in vendors] + list(truth["items"])


def test_answer_key_ships_only_to_the_verifier(task_dir, truth):
    for f in task_dir.rglob("truth.json"):
        assert f.relative_to(task_dir).parts[0] == "tests"
    agent_visible = [task_dir / "instruction.md", *(task_dir / "environment").rglob("*")]
    text = "\n".join(
        p.read_text(encoding="utf-8") for p in agent_visible if p.suffix in {".md", ""} and p.is_file()
    )
    assert not [s for s in _secrets(truth) if s in text]


def test_published_tasks_isolate_the_verifier_network(task_dir):
    toml = (task_dir / "task.toml").read_text(encoding="utf-8")
    verifier = toml.split("[verifier", 1)[1]
    assert 'network_mode = "no-network"' in verifier


def _jobs(tmp: Path, *trials: dict) -> Path:
    for i, t in enumerate(trials):
        d = tmp / "jobs" / "job" / f"trial{i}"
        d.mkdir(parents=True)
        (d / "result.json").write_text(json.dumps(t), encoding="utf-8")
    return tmp / "jobs"


def test_export_contains_no_answer_key_values_or_local_paths(task_dir, truth, tmp_path):
    out = tmp_path / "results.json"
    export(_jobs(tmp_path, TRIAL), task_dir.parent, out)
    text = out.read_text(encoding="utf-8")
    assert not [s for s in _secrets(truth) if s in text]
    assert "file://" not in text and "C:\\\\Users" not in text and "trial_uri" not in text


def test_errored_run_is_exported_as_a_failure_not_dropped(task_dir, tmp_path):
    errored = {
        **TRIAL,
        "id": "00000000-0000-0000-0000-000000000002",
        "verifier_result": None,
        "exception_info": {"exception_type": "AgentTimeoutError"},
    }
    data = export(_jobs(tmp_path, TRIAL, errored), task_dir.parent, tmp_path / "r.json")
    assert len(data["runs"]) == 2
    bad = next(r for r in data["runs"] if r["error"])
    assert bad["reward"] is None and bad["error"] == "AgentTimeoutError"
