"""Answer-key isolation: what ships to the agent, and what the dashboard export may contain."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from cutoverbench import catalog
from cutoverbench.export import ExportError, export, scrub

ROOT = Path(__file__).resolve().parents[1]

TRIAL = {
    "id": "00000000-0000-0000-0000-000000000001",
    "trial_name": "ap-vendor-cutover-easy-11__abc",
    "task_name": "cutoverbench/ap-vendor-cutover-easy-11",
    "trial_uri": "file:///C:/Users/someone/jobs/x/ap-vendor-cutover-easy-11__abc",
    "config": {"agent": {"name": "oracle", "model_name": None}, "trials_dir": "C:\\Users\\someone\\jobs"},
    "agent_info": {"name": "oracle", "model_info": None},
    "agent_result": {"cost_usd": None, "n_input_tokens": None, "n_output_tokens": None},
    "task_checksum": "abc123",
    "verifier_result": {
        "rewards": {"reward": 1, "checks_passed": 1.0, **dict.fromkeys(catalog.CHECK_ORDER, 1)}
    },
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
    data = export(_jobs(tmp_path, TRIAL), task_dir.parent, out)
    # the showcase is a different, ungraded seed; its rows are public by design (ADR-0002)
    public = json.dumps({k: v for k, v in data.items() if k != "showcase"}, ensure_ascii=False)
    assert not [s for s in _secrets(truth) if s in public]
    text = out.read_text(encoding="utf-8")
    assert "file://" not in text and "C:\\\\Users" not in text and "trial_uri" not in text


def test_errored_run_is_exported_as_a_failure_not_dropped(task_dir, tmp_path):
    errored = {
        **TRIAL,
        "id": "00000000-0000-0000-0000-000000000002",
        "verifier_result": None,
        "exception_info": {
            "exception_type": "AgentTimeoutError",
            "exception_message": "Agent timed out after 900s in C:\\Users\\someone\\jobs\\x\nTraceback ...",
        },
    }
    data = export(_jobs(tmp_path, TRIAL, errored), task_dir.parent, tmp_path / "r.json")
    assert len(data["runs"]) == 2
    bad = next(r for r in data["runs"] if r["error"])
    assert bad["reward"] is None
    assert bad["error"] == {"type": "AgentTimeoutError", "message": "Agent timed out after 900s in [path]"}


def test_export_v1_shape_and_footings_tie(task_dir, tmp_path):
    data = export(_jobs(tmp_path, TRIAL), task_dir.parent, tmp_path / "r.json")
    assert data["schema_version"] == 1
    assert [a["key"] for a in data["agents"]][:3] == ["oracle", "naive-baseline", "nop"]
    (task,) = data["tasks"]
    for f in task["footings"]:
        assert sum(line["sign"] * line["value"] for line in f["lines"]) == f["total"]["value"]
    assert data["runs"][0]["agent_key"] == "oracle"
    assert set(data["runs"][0]["checks"]) == set(catalog.CHECK_ORDER)


def test_task_defects_come_from_what_the_generator_injected(task_dir, truth, tmp_path):
    data = export(_jobs(tmp_path, TRIAL), task_dir.parent, tmp_path / "r.json")
    expected = [k for k, n in truth["injected"].items() if n > 0]
    assert sorted(data["tasks"][0]["defects"]) == sorted(expected)
    assert "greek_vat" not in data["tasks"][0]["defects"]  # easy tier has no Greek vendors


def test_runs_from_two_builds_of_one_task_are_refused(task_dir, tmp_path):
    other = {**TRIAL, "id": "00000000-0000-0000-0000-000000000003", "task_checksum": "def456"}
    with pytest.raises(ExportError, match="different task builds"):
        export(_jobs(tmp_path, TRIAL, other), task_dir.parent, tmp_path / "r.json")


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("boom", "boom"),
        ("failed reading /app/target.db: no such table", "failed reading [path] no such table"),
        ("key sk-ant-abcdefghijklmnop rejected", "key [redacted] rejected"),
        ("line one\nline two", "line one"),
        (None, None),
    ],
)
def test_error_messages_are_scrubbed(raw, clean):
    assert scrub(raw) == clean


def test_error_messages_are_capped_at_200_characters():
    assert len(scrub("x " * 500)) == 200


def _check_export(results: Path, tasks: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", str(ROOT / "scripts" / "check_export.py"), str(results), str(tasks)],
        capture_output=True,
        text=True,
    )


def test_leak_check_passes_a_clean_export_and_catches_a_planted_tax_id(task_dir, truth, tmp_path):
    out = tmp_path / "r.json"
    export(_jobs(tmp_path, TRIAL), task_dir.parent, out)
    assert _check_export(out, task_dir.parent).returncode == 0

    data = json.loads(out.read_text(encoding="utf-8"))
    tax_id = next(p["tax_id"] for p in truth["vendors"].values() if p["tax_id"])
    data["runs"][0]["error"] = {"type": "Error", "message": f"vendor {tax_id} failed"}
    out.write_text(json.dumps(data), encoding="utf-8")
    r = _check_export(out, task_dir.parent)
    assert r.returncode == 1 and "answer-key values" in r.stdout


def test_leak_check_catches_a_local_path(task_dir, tmp_path):
    out = tmp_path / "r.json"
    data = export(_jobs(tmp_path, TRIAL), task_dir.parent, out)
    data["runs"][0]["job"] = "C:\\Users\\someone\\jobs"
    out.write_text(json.dumps(data), encoding="utf-8")
    assert "local path" in _check_export(out, task_dir.parent).stdout
