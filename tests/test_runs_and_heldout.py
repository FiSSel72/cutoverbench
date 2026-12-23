"""Run manifests, held-out builds and the publication conditions (ADR-0011)."""

import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from cutoverbench import catalog
from cutoverbench.build import (
    REPO,
    HeldOutError,
    build_heldout,
    graded_seeds,
    new_heldout,
    read_heldout,
    seed_sha256,
    task_digest,
)
from cutoverbench.export import ExportError, export
from cutoverbench.runs import ManifestError, load_manifest, plan, serving_record


def _harbor(module: str):
    """Harbor's own models check our files. Skipped locally without Harbor; on CI a skip would hide the check."""
    if os.environ.get("CI"):
        return importlib.import_module(module)
    return pytest.importorskip(module)


ROOT = Path(__file__).resolve().parents[1]
KEY = "mini-swe-agent--qwen3-8b-awq--vllm-rtx5080"
SELF_HOSTED = f'''
key = "{KEY}"
display_name = "mini-swe-agent, Qwen3-8B (AWQ 4-bit, self-hosted)"

[agent]
name = "mini-swe-agent"
version = "2.4.6"

[model]
id = "Qwen/Qwen3-8B-AWQ"
access = "self-hosted"
provider = "vllm"
api_format = "openai_chat_completions"
api_key_env = "VLLM_API_KEY"
base_url = "http://172.30.0.10:8000/v1"
served_name = "qwen3-8b-awq"

[sampling]
temperature = 0.6
top_p = 0.95
top_k = 20
max_tokens = 8192
reasoning = false

[serving]
engine = "vllm"
engine_version = "0.35.0"
image = "vllm/vllm-openai@sha256:{"a" * 64}"
revision = "{"4" * 40}"
quantization = "awq-4bit"
max_model_len = 32768
tool_call_parser = "hermes"
hardware = {{ gpu = "RTX 5080", count = 1, vram_gb = 16 }}

[egress]
agent_hosts = ["172.30.0.10"]
setup_hosts = []
'''


def _manifest(tmp: Path, text: str = SELF_HOSTED, name: str = KEY) -> Path:
    p = tmp / "runs" / f"{name}.toml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


class FakeServer:
    """Stands in for vLLM's /version and /v1/models."""

    def __init__(self, version="0.35.0", served="qwen3-8b-awq", max_len=32768):
        self.replies = {
            "/version": {"version": version},
            "/v1/models": {"data": [{"id": served, "max_model_len": max_len}]},
        }

    def __call__(self, request, timeout):
        path = "/" + request.full_url.split("/", 3)[3]
        return io.BytesIO(json.dumps(self.replies[path]).encode())


# --- manifests -----------------------------------------------------------------


def test_plan_joins_the_model_network_pins_the_agent_and_probes_the_local_address(tmp_path):
    pytest.importorskip("harbor")
    text = SELF_HOSTED + 'docker_network = "cb-model"\n'
    asked = []

    def server(request, timeout):
        asked.append(request.full_url)
        return FakeServer()(request, timeout)

    jobs = tmp_path / "jobs"
    plan(_manifest(tmp_path, text), tmp_path, "j", jobs, opener=server, probe_url="http://127.0.0.1:8000/v1")
    assert asked and all(u.startswith("http://127.0.0.1:8000/") for u in asked)
    cfg = json.loads((jobs / "j.harbor.json").read_text(encoding="utf-8"))
    assert cfg["agents"][0]["base_url"] == "http://172.30.0.10:8000/v1"
    assert cfg["agents"][0]["kwargs"]["version"] == "2.4.6"
    [overlay] = cfg["environment"]["extra_docker_compose"]
    assert "name: cb-model" in Path(overlay).read_text(encoding="utf-8")
    # without this Harbor's proxy cuts off every answer that takes longer than 15 s
    proxy = (jobs / "j.gost.yaml").read_text(encoding="utf-8")
    assert "readTimeout: 3600s" in proxy and "bypass: allowlist" in proxy


@pytest.mark.parametrize(("n_ctx", "ok"), [(32768, True), (4096, False)])
def test_plan_checks_a_llama_cpp_server_too(tmp_path, n_ctx, ok):
    text = SELF_HOSTED.replace('engine = "vllm"', 'engine = "llama.cpp"').replace('"0.35.0"', '"b1-abc"')
    server = FakeServer()
    server.replies = {
        "/props": {"build_info": "b1-abc"},
        "/v1/models": {"data": [{"id": "qwen3-8b-awq", "meta": {"n_ctx": n_ctx}}]},
    }
    if ok:
        plan(_manifest(tmp_path, text), tmp_path, "j", tmp_path / "jobs", opener=server)
    else:
        with pytest.raises(ManifestError, match="max_model_len 4096"):
            plan(_manifest(tmp_path, text), tmp_path, "j", tmp_path / "jobs", opener=server)


def test_a_complete_self_hosted_manifest_loads(tmp_path):
    m = load_manifest(_manifest(tmp_path))
    assert m["key"] == KEY and len(m["sha256"]) == 64
    s = serving_record(m)
    assert s["model_id"] == "Qwen/Qwen3-8B-AWQ" and s["manifest"] == f"runs/{KEY}.toml"
    assert "172.30" not in json.dumps(s) and "VLLM_API_KEY" not in json.dumps(s)  # no hosts or key names


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda t: t.replace("[sampling]\ntemperature = 0.6\n", "[sampling]\n"), "temperature"),
        (lambda t: t.replace('revision = "' + "4" * 40, 'revision = "4da05a8e'), "40-character"),
        (lambda t: t.replace("@sha256:" + "a" * 64, ":latest"), "digest"),
        (lambda t: t + 'docker_network = "x: {}"\n', "docker_network"),
        (
            lambda t: t.replace('version = "2.4.6"', 'version = "2.4.6"\nkwargs = { version = "9" }'),
            "another version",
        ),
        (lambda t: t.replace('quantization = "awq-4bit"\n', ""), "quantization"),
        (
            lambda t: t.replace('api_key_env = "VLLM_API_KEY"', 'api_key_env = "sk-live-123"'),
            "variable's name",
        ),
        (
            lambda t: t.replace('served_name = "qwen3-8b-awq"', 'served_name = "q"\napi_key = "x"'),
            "unknown field",
        ),
        (lambda t: t.replace("http://172.30", "http://user:pw@172.30"), "credentials"),
        (lambda t: t.replace('["172.30.0.10"]', '["172.30.0.10", "pypi.org"]'), "exactly the model host"),
        (lambda t: t.replace("setup_hosts = []", 'setup_hosts = ["pypi.org"]'), "pre-bake"),
    ],
)
def test_incomplete_or_secret_bearing_manifests_are_refused(tmp_path, change, message):
    with pytest.raises(ManifestError, match=message):
        load_manifest(_manifest(tmp_path, change(SELF_HOSTED)))


def test_a_manifest_file_is_named_by_its_key(tmp_path):
    with pytest.raises(ManifestError, match="must be named"):
        load_manifest(_manifest(tmp_path, name="other-name"))


def test_a_paid_api_manifest_must_turn_off_provider_web_tools(tmp_path):
    api = (
        SELF_HOSTED.split("[serving]")[0]
        .replace('access = "self-hosted"', 'access = "api"')
        .replace('provider = "vllm"', 'provider = "anthropic"')
    ) + '\n[egress]\nagent_hosts = ["api.anthropic.com"]\n'
    with pytest.raises(ManifestError, match="provider_web_tools"):
        load_manifest(_manifest(tmp_path, api))
    ok = api.replace('version = "2.4.6"', 'version = "2.4.6"\nprovider_web_tools = false')
    assert load_manifest(_manifest(tmp_path, ok))["model"]["access"] == "api"


def test_committed_manifests_are_complete():
    for path in sorted((ROOT / "runs").glob("*.toml")):
        load_manifest(path)


# --- plan ------------------------------------------------------------------------


def test_plan_writes_a_harbor_config_and_a_snapshot(task_dir, tmp_path):
    jobs = tmp_path / "jobs"
    cmd = plan(_manifest(tmp_path), task_dir.parent, "qwen-practice", jobs, k=3, opener=FakeServer())
    assert cmd.startswith("harbor run -c ") and cmd.endswith("--env-file .env")
    cfg = json.loads((jobs / "qwen-practice.harbor.json").read_text(encoding="utf-8"))
    agent = cfg["agents"][0]
    assert agent["model_name"] == "vllm/qwen3-8b-awq" and agent["extra_allowed_hosts"] == ["172.30.0.10"]
    assert agent["model_api_key_name"] == "VLLM_API_KEY" and cfg["n_samples"] == 3
    snap = json.loads((jobs / "qwen-practice.cutoverbench.json").read_text(encoding="utf-8"))
    assert snap["probe"]["engine_version"] == "0.35.0" and snap["manifest"]["key"] == KEY


def test_plan_config_is_a_valid_harbor_job_config(task_dir, tmp_path):
    job_config = _harbor("harbor.models.job.config")
    plan(_manifest(tmp_path), task_dir.parent, "j", tmp_path / "jobs", opener=FakeServer())
    job_config.JobConfig.model_validate_json(
        (tmp_path / "jobs" / "j.harbor.json").read_text(encoding="utf-8")
    )


@pytest.mark.parametrize(
    ("server", "message"),
    [
        (FakeServer(version="0.34.1"), "engine version"),
        (FakeServer(served="qwen3-14b-awq"), "served models"),
        (FakeServer(max_len=16384), "max_model_len"),
    ],
)
def test_plan_refuses_a_server_that_differs_from_the_manifest(task_dir, tmp_path, server, message):
    with pytest.raises(ManifestError, match=message):
        plan(_manifest(tmp_path), task_dir.parent, "j", tmp_path / "jobs", opener=server)
    assert not (tmp_path / "jobs" / "j.harbor.json").exists()


# --- held-out builds -------------------------------------------------------------------


@pytest.fixture(scope="module")
def heldout(tmp_path_factory):
    path = tmp_path_factory.mktemp("private") / "heldout.toml"
    new_heldout(path, per_tier=1)
    data = read_heldout(path)
    data["tasks"] = data["tasks"][:1]  # one easy task keeps the build fast
    lines = [f'salt = "{data["salt"]}"'] + [
        f'[[tasks]]\nid = "{t["id"]}"\ntier = "{t["tier"]}"\nseed = {t["seed"]}\nhidden_seed = {t["hidden_seed"]}'
        for t in data["tasks"]
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = tmp_path_factory.mktemp("heldout-tasks")
    build_heldout(path, out)
    return path, out, data


def test_new_heldout_seeds_are_random_63_bit_and_written_once(heldout, tmp_path):
    path, _, data = heldout
    p = tmp_path / "h.toml"
    seeds = [s for t in new_heldout(p)["tasks"] for s in (t["seed"], t["hidden_seed"])]
    assert len(set(seeds)) == 12 and all(0 <= s < 2**63 for s in seeds)
    with pytest.raises(HeldOutError, match="exists"):
        new_heldout(p)


def test_heldout_seeds_may_not_live_in_the_repository():
    with pytest.raises(HeldOutError, match="inside the repository"):
        new_heldout(REPO / "_workspace" / "heldout.toml")


def test_git_ignores_api_keys_and_heldout_files():
    """Following the README and then running `git add .` must not stage a key, a seed or an answer."""
    paths = [
        ".env",
        ".env.local",
        "private/heldout.toml",
        "tasks-heldout/t/tests/truth.json",
        "jobs-heldout/t/result.json",
    ]
    out = subprocess.run(["git", "check-ignore", *paths], cwd=REPO, capture_output=True, text=True)
    assert out.stdout.split() == paths


def test_a_heldout_task_has_an_opaque_name_a_seed_hash_and_a_closed_agent_network(heldout):
    _, out, data = heldout
    t = data["tasks"][0]
    d = out / f"ap-vendor-cutover-{t['tier']}-{t['id']}"
    toml = tomllib.loads((d / "task.toml").read_text(encoding="utf-8"))
    assert toml["metadata"]["split"] == "heldout"
    assert toml["metadata"]["seed_sha256"] == seed_sha256(t["tier"], t["seed"], data["salt"])
    assert toml["agent"]["network_mode"] == "allowlist" and toml["agent"]["allowed_hosts"] == []
    assert "NET_RAW" in (d / "environment" / "docker-compose.yaml").read_text(encoding="utf-8")
    assert toml["verifier"]["environment"]["network_mode"] == "no-network"
    truth = json.loads((d / "tests" / "hidden" / "truth.json").read_text(encoding="utf-8"))
    assert truth["seed"] == t["hidden_seed"]
    assert str(t["seed"]) not in (d / "instruction.md").read_text(encoding="utf-8")


def test_graded_seeds_include_the_heldout_file(heldout):
    path, _, data = heldout
    t = data["tasks"][0]
    assert {t["seed"], t["hidden_seed"]} <= graded_seeds(path)


def test_task_toml_is_valid_for_harbor(heldout, task_dir):
    task_config = _harbor("harbor.models.task.config")
    _, out, _ = heldout
    for d in [*out.iterdir(), task_dir]:
        task_config.TaskConfig.model_validate(tomllib.loads((d / "task.toml").read_text(encoding="utf-8")))


# --- export: held-out tasks, manifests and the publication conditions -------------------


def _trial(task: str, i: int, agent="mini-swe-agent", model="vllm/qwen3-8b-awq", version="2.4.6", hosts=None):
    return {
        "id": f"00000000-0000-0000-0000-00000000010{i}",
        "trial_name": f"{task}__{i}",
        "task_name": f"cutoverbench/{task}",
        "config": {
            "agent": {
                "name": agent,
                "model_name": model,
                "base_url": "http://172.30.0.10:8000/v1",
                "model_api_key_name": "VLLM_API_KEY",
                "extra_allowed_hosts": ["172.30.0.10"] if hosts is None else hosts,
            }
        },
        "agent_info": {
            "name": agent,
            "version": version,
            "model_info": {"name": "qwen3-8b-awq", "provider": "vllm"},
        },
        "agent_result": {
            "cost_usd": 0.0,
            "n_input_tokens": 1000,
            "n_output_tokens": 50,
            "n_cache_tokens": 900,
        },
        "task_checksum": "c",
        "verifier_result": {"rewards": {"reward": 0, **dict.fromkeys(catalog.CHECK_ORDER, 0)}},
        "exception_info": None,
        "started_at": "2026-12-17T10:00:00Z",
        "finished_at": "2026-12-17T10:02:00Z",
    }


def _job(tmp: Path, tasks: Path, *trials, manifest=True) -> Path:
    jobs = tmp / "jobs"
    for i, t in enumerate(trials):
        d = jobs / "qwen" / f"trial{i}"
        d.mkdir(parents=True)
        (d / "result.json").write_text(json.dumps(t), encoding="utf-8")
        task = tasks / t["task_name"].split("/")[-1]
        if task.is_dir():
            lock = {"task": {"name": task.name, "digest": task_digest(task)}}
            (d / "lock.json").write_text(json.dumps(lock), encoding="utf-8")
    if manifest:
        plan(_manifest(tmp), tasks, "qwen", jobs, opener=FakeServer())
    return jobs


def _heldout_task(heldout) -> str:
    t = heldout[2]["tasks"][0]
    return f"ap-vendor-cutover-{t['tier']}-{t['id']}"


def test_a_heldout_model_run_with_a_manifest_is_published(heldout, tmp_path):
    _, out, data = heldout
    task = _heldout_task(heldout)
    result = export(_job(tmp_path, out, _trial(task, 1)), out, tmp_path / "r.json")
    t = next(x for x in result["tasks"] if x["id"] == task)
    assert t["split"] == "heldout" and t["seed"] is None and len(t["seed_sha256"]) == 64
    assert t["short"] == f"{data['tasks'][0]['tier']}-{data['tasks'][0]['id']}"
    run = result["runs"][0]
    assert run["agent_key"] == KEY and run["model"] == "Qwen/Qwen3-8B-AWQ"
    assert run["conditions"] == {"agent_egress": "model-only", "verifier_network": "no-network"}
    assert (run["agent_version"], run["tokens_cached"], run["cost_usd"]) == ("2.4.6", 900, None)
    agent = next(a for a in result["agents"] if a["key"] == KEY)
    assert agent["display_name"].startswith("mini-swe-agent, Qwen3-8B") and agent["serving"]["quantization"]
    text = (tmp_path / "r.json").read_text(encoding="utf-8")
    assert "172.30" not in text and "VLLM_API_KEY" not in text and "vllm/qwen3-8b-awq" not in text
    assert all(str(s) not in text for s in (data["tasks"][0]["seed"], data["tasks"][0]["hidden_seed"]))


def test_a_run_on_a_task_that_could_forge_the_proxy_mark_is_refused(heldout, tmp_path):
    _, out, _ = heldout
    tasks = tmp_path / "tasks"
    shutil.copytree(out, tasks)
    task = _heldout_task(heldout)
    (tasks / task / "environment" / "docker-compose.yaml").unlink()
    with pytest.raises(ExportError, match="egress"):
        export(_job(tmp_path, tasks, _trial(task, 1)), tasks, tmp_path / "r.json")


@pytest.mark.parametrize(
    ("make", "reason"),
    [
        (lambda task: [_trial(task, 1, hosts=["172.30.0.10", "pypi.org"])], "egress"),
        (lambda task: [_trial("ap-vendor-cutover-easy-11", 1)], "public task"),
    ],
)
def test_runs_that_break_the_publication_conditions_are_refused(heldout, task_dir, tmp_path, make, reason):
    _, out, _ = heldout
    tasks = tmp_path / "tasks"
    tasks.mkdir()
    for d in (*out.iterdir(), task_dir):
        shutil.copytree(d, tasks / d.name)
    with pytest.raises(ExportError, match=reason):
        export(_job(tmp_path, tasks, *make(_heldout_task(heldout))), tasks, tmp_path / "r.json")


def test_a_model_run_without_a_manifest_is_refused(heldout, tmp_path):
    _, out, _ = heldout
    with pytest.raises(ExportError, match="no run manifest"):
        export(
            _job(tmp_path, out, _trial(_heldout_task(heldout), 1), manifest=False), out, tmp_path / "r.json"
        )


def test_an_agent_version_other_than_the_pinned_one_is_refused(heldout, tmp_path):
    _, out, _ = heldout
    with pytest.raises(ExportError, match="pins 2.4.6"):
        export(
            _job(tmp_path, out, _trial(_heldout_task(heldout), 1, version="2.5.0")), out, tmp_path / "r.json"
        )


def test_preview_allows_practice_runs_but_never_writes_into_web(heldout, task_dir, tmp_path):
    jobs = _job(tmp_path, task_dir.parent, _trial("ap-vendor-cutover-easy-11", 1), manifest=False)
    data = export(jobs, task_dir.parent, tmp_path / "practice.json", preview=True)
    assert data["runs"][0]["conditions"]["agent_egress"] == "open"
    with pytest.raises(ExportError, match="outside web/"):
        export(jobs, task_dir.parent, ROOT / "web" / "data" / "practice.json", preview=True)


# --- leak check on the new fields -------------------------------------------------------


def _check(results: Path, tasks: Path, runs: Path) -> subprocess.CompletedProcess:
    script = ROOT / "scripts" / "check_export.py"
    return subprocess.run(
        [sys.executable, "-I", str(script), str(results), str(tasks), "--runs", str(runs)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_leak_check_accepts_a_published_model_run_and_its_manifest(heldout, tmp_path):
    _, out, _ = heldout
    r = tmp_path / "r.json"
    export(_job(tmp_path, out, _trial(_heldout_task(heldout), 1)), out, r)
    res = _check(r, out, tmp_path / "runs")
    assert res.returncode == 0, res.stdout


def test_leak_check_catches_a_heldout_seed_and_an_edited_manifest(heldout, tmp_path):
    _, out, data = heldout
    r = tmp_path / "r.json"
    result = export(_job(tmp_path, out, _trial(_heldout_task(heldout), 1)), out, r)
    result["runs"][0]["tokens_in"] = data["tasks"][0]["hidden_seed"]
    r.write_text(json.dumps(result), encoding="utf-8")
    (tmp_path / "runs" / f"{KEY}.toml").write_text(SELF_HOSTED + "\n# edited\n", encoding="utf-8")
    res = _check(r, out, tmp_path / "runs")
    assert res.returncode == 1
    assert "held-out seeds" in res.stdout and "manifest_sha256 differs" in res.stdout


def test_leak_check_catches_a_compared_run_that_breaks_the_conditions(heldout, tmp_path):
    _, out, _ = heldout
    r = tmp_path / "r.json"
    result = export(_job(tmp_path, out, _trial(_heldout_task(heldout), 1)), out, r)
    result["runs"][0]["conditions"]["verifier_network"] = "public"
    r.write_text(json.dumps(result), encoding="utf-8")
    res = _check(r, out, tmp_path / "runs")
    assert res.returncode == 1 and "verifier not isolated" in res.stdout


def test_a_run_made_on_another_build_of_the_task_is_refused(heldout, tmp_path):
    _, out, _ = heldout
    jobs = _job(tmp_path, out, _trial(_heldout_task(heldout), 1))
    lock = jobs / "qwen" / "trial0" / "lock.json"
    lock.write_text(json.dumps({"task": {"digest": "sha256:" + "0" * 64}}), encoding="utf-8")
    with pytest.raises(ExportError, match="another build"):
        export(jobs, out, tmp_path / "r.json")


def test_a_run_without_a_trial_lock_has_unknown_conditions(task_dir, tmp_path):
    scripted = _trial("ap-vendor-cutover-easy-11", 1, agent="oracle", model=None, version=None, hosts=[])
    scripted["agent_info"]["model_info"] = None
    jobs = _job(tmp_path, task_dir.parent, scripted, manifest=False)
    (jobs / "qwen" / "trial0" / "lock.json").unlink()
    data = export(jobs, task_dir.parent, tmp_path / "r.json")
    assert data["runs"][0]["agent_key"] == "oracle"
    assert data["runs"][0]["conditions"] == {"agent_egress": None, "verifier_network": None}


def test_task_digest_matches_harbors(task_dir):
    packager = _harbor("harbor.publisher.packager")
    assert task_digest(task_dir) == "sha256:" + packager.Packager.compute_content_hash(task_dir)[0]


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (('network_mode = "no-network"', 'network_mode = "public"'), "verifier not isolated"),
        (("allowed_hosts = []", 'allowed_hosts = ["pypi.org"]'), "egress"),
    ],
)
def test_a_heldout_task_built_without_the_isolation_is_refused(heldout, tmp_path, edit, reason):
    """The task build itself, not only the run, must keep the verifier offline and the agent on its model host."""
    _, out, _ = heldout
    tasks = tmp_path / "tasks"
    shutil.copytree(out, tasks)
    toml = tasks / _heldout_task(heldout) / "task.toml"
    text = toml.read_text(encoding="utf-8")
    assert text.count(edit[0]) == 1
    toml.write_text(text.replace(*edit), encoding="utf-8")
    with pytest.raises(ExportError, match=reason):
        export(_job(tmp_path, tasks, _trial(_heldout_task(heldout), 1)), tasks, tmp_path / "r.json")


def test_a_self_hosted_run_is_never_priced_even_if_harbor_reports_a_cost(heldout, tmp_path):
    _, out, _ = heldout
    trial = _trial(_heldout_task(heldout), 1)
    trial["agent_result"] = {
        **trial["agent_result"],
        "cost_usd": 1.23,
        "model_usage": {"m": {"cost_usd": 1.23}},
    }
    result = export(_job(tmp_path, out, trial), out, tmp_path / "r.json")
    assert result["runs"][0]["cost_usd"] is None  # a GPU the user owns has no per-run price
