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


def test_export_v2_shape_and_footings_tie(task_dir, tmp_path):
    data = export(_jobs(tmp_path, TRIAL), task_dir.parent, tmp_path / "r.json")
    assert data["schema_version"] == 2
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


MODEL_TRIAL = {
    **TRIAL,
    "id": "00000000-0000-0000-0000-000000000010",
    "trial_name": "ap-vendor-cutover-easy-11__vllm",
    "config": {"agent": {"name": "mini-swe-agent", "model_name": "vllm/qwen3-8b-awq"}},
    "agent_info": {"name": "mini-swe-agent", "version": "2.4.6", "model_info": {"name": "qwen3-8b-awq"}},
    "agent_result": {
        "cost_usd": 0.0,
        "n_input_tokens": 196531,
        "n_output_tokens": 6511,
        "model_usage": {"openai/qwen3-8b-awq": {"cost_usd": None}},
    },
    "verifier_result": {
        "rewards": {
            "reward": 0,
            "checks_passed": 0.2222,
            **dict.fromkeys(catalog.CHECK_ORDER, 0),
            "schema": 1,
        }
    },
}


def test_a_model_run_is_a_compared_agent_and_unpriced_cost_is_not_zero(task_dir, tmp_path):
    data = export(_jobs(tmp_path, TRIAL, MODEL_TRIAL), task_dir.parent, tmp_path / "r.json", preview=True)
    run = next(r for r in data["runs"] if r["agent"] == "mini-swe-agent")
    assert run["agent_key"] == "mini-swe-agent--qwen3-8b-awq"
    assert run["cost_usd"] is None  # Harbor's 0.0 means "no price known", not free
    assert (run["tokens_in"], run["tokens_out"]) == (196531, 6511)
    agent = next(a for a in data["agents"] if a["key"] == run["agent_key"])
    assert agent["role"] == "compared" and agent["calibration_role"] is None


def test_a_priced_run_keeps_its_cost(task_dir, tmp_path):
    priced = {
        **MODEL_TRIAL,
        "agent_result": {
            **MODEL_TRIAL["agent_result"],
            "cost_usd": 0.42,
            "model_usage": {"m": {"cost_usd": 0.42}},
        },
    }
    data = export(_jobs(tmp_path, priced), task_dir.parent, tmp_path / "r.json", preview=True)
    assert data["runs"][0]["cost_usd"] == 0.42


def test_a_run_with_no_verifier_result_and_no_exception_is_named(task_dir, tmp_path):
    silent = {**TRIAL, "verifier_result": None, "exception_info": None}
    data = export(_jobs(tmp_path, silent), task_dir.parent, tmp_path / "r.json")
    assert data["runs"][0]["reward"] is None
    assert data["runs"][0]["error"] == {"type": "NoVerifierResult", "message": None}


def test_jobs_on_different_harbor_versions_are_refused(task_dir, tmp_path):
    jobs = _jobs(tmp_path, TRIAL)
    other = jobs / "job2" / "trial0"
    other.mkdir(parents=True)
    (other / "result.json").write_text(json.dumps({**TRIAL, "id": "x2"}), encoding="utf-8")
    (jobs / "job" / "lock.json").write_text(json.dumps({"harbor": {"version": "0.28.0"}}), encoding="utf-8")
    (jobs / "job2" / "lock.json").write_text(json.dumps({"harbor": {"version": "0.29.0"}}), encoding="utf-8")
    with pytest.raises(ExportError, match="different Harbor versions"):
        export(jobs, task_dir.parent, tmp_path / "r.json")


def _selftest_file(tmp: Path, builds: dict) -> Path:
    p = tmp / "selftest.json"
    p.write_text(json.dumps({"repeats": 1, "builds": builds, "rows": []}), encoding="utf-8")
    return p


def test_selftest_summary_must_come_from_the_same_task_build(task_dir, tmp_path):
    from cutoverbench.build import task_fingerprint

    good = _selftest_file(tmp_path, {task_dir.name: task_fingerprint(task_dir)})
    data = export(_jobs(tmp_path, TRIAL), task_dir.parent, tmp_path / "r.json", good)
    assert data["selftest"] == {"repeats": 1, "rows": []}  # build hashes are checked, never published
    stale = _selftest_file(tmp_path, {task_dir.name: "0" * 64})
    with pytest.raises(ExportError, match="rerun scripts/selftest.py"):
        export(_jobs(tmp_path / "b", TRIAL), task_dir.parent, tmp_path / "r.json", stale)


def _planted(
    task_dir: Path, tmp_path: Path, mutate, trials=(TRIAL, {**TRIAL, "id": "x2"})
) -> subprocess.CompletedProcess:
    out = tmp_path / "r.json"
    data = export(_jobs(tmp_path, *trials), task_dir.parent, out)
    mutate(data)
    out.write_text(json.dumps(data), encoding="utf-8")
    return _check_export(out, task_dir.parent)


def test_leak_check_ignores_run_numbers_that_happen_to_equal_an_amount(task_dir, truth, tmp_path):
    amount = next(i["amount_minor"] for i in truth["items"].values() if i["amount_minor"] >= 1000)

    def same_as_amount(d):
        d["runs"][0]["tokens_in"] = amount
        d["runs"][0]["duration_sec"] = float(amount)

    assert _planted(task_dir, tmp_path, same_as_amount).returncode == 0


def test_leak_check_catches_an_amount_inside_a_string(task_dir, truth, tmp_path):
    amount = next(i["amount_minor"] for i in truth["items"].values() if i["amount_minor"] >= 1000)
    r = _planted(
        task_dir, tmp_path, lambda d: d["runs"][0].update(error={"type": "E", "message": f"total {amount}"})
    )
    assert r.returncode == 1 and "answer-key values" in r.stdout


@pytest.mark.parametrize(
    ("planted", "label"),
    [
        ("served from http://host.docker.internal:8000/v1", "URL"),
        ("could not reach localhost", "host name"),
        ("upstream 192.168.1.20 refused", "private IP address"),
        ("set VLLM_API_KEY first", "API-key variable name"),
    ],
)
def test_leak_check_catches_urls_hosts_and_key_names(task_dir, tmp_path, planted, label):
    r = _planted(task_dir, tmp_path, lambda d: d["runs"][1].update(error={"type": "E", "message": planted}))
    assert r.returncode == 1 and label in r.stdout


def test_leak_check_refuses_keys_outside_the_allowlist(task_dir, tmp_path):
    r = _planted(task_dir, tmp_path, lambda d: d["runs"][0].update(base_url="x"))
    assert r.returncode == 1 and "not on the allowlist" in r.stdout and "base_url" in r.stdout


def test_run_record_keeps_metrics_durations_and_checks_with_no_result(task_dir, tmp_path):
    rewards = {**dict.fromkeys(catalog.CHECK_ORDER, 1), "recon_report": None, "reward": 0}
    trial = {
        **TRIAL,
        "verifier_result": {"rewards": {**rewards, "checks_passed": 0.8889, "item_accuracy": 0.75}},
    }
    run = export(_jobs(tmp_path, trial), task_dir.parent, tmp_path / "r.json")["runs"][0]
    assert run["metrics"]["item_accuracy"] == 0.75
    assert run["checks"]["recon_report"] is None  # no result is not a fail mark (0)
    assert run["checks"]["schema"] == 1 and run["reward"] == 0
    # TRIAL runs 19:12:32 to 19:13:01 overall, its agent 19:12:36 to 19:12:38
    assert (run["duration_sec"], run["agent_sec"]) == (29.0, 2.0)


@pytest.mark.parametrize(
    ("usage", "cost", "exported"),
    [
        ({"m": {"cost_usd": None}}, 0.42, 0.42),  # a price without per-model detail is still a price
        ({"m": {"cost_usd": 0.0}}, 0.0, 0.0),  # priced at zero is free, not unpriced
        ({"m": {"cost_usd": None}}, 0.0, None),  # Harbor's 0.0 with no price known
    ],
)
def test_cost_is_unpriced_only_when_harbor_knows_no_price(task_dir, tmp_path, usage, cost, exported):
    trial = {
        **MODEL_TRIAL,
        "agent_result": {**MODEL_TRIAL["agent_result"], "cost_usd": cost, "model_usage": usage},
    }
    data = export(_jobs(tmp_path, trial), task_dir.parent, tmp_path / "r.json", preview=True)
    assert data["runs"][0]["cost_usd"] == exported


def test_jobs_on_one_harbor_version_export_it(task_dir, tmp_path):
    jobs = _jobs(tmp_path, TRIAL)
    (jobs / "job" / "lock.json").write_text(json.dumps({"harbor": {"version": "0.28.0"}}), encoding="utf-8")
    assert export(jobs, task_dir.parent, tmp_path / "r.json")["harness"]["version"] == "0.28.0"
