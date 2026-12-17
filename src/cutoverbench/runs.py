"""Run manifests (ADR-0011): one committed TOML file per compared agent configuration.

    python -m cutoverbench plan runs/<key>.toml --tasks DIR --job NAME [--jobs jobs] [-k 3]

``plan`` checks the manifest, asks a self-hosted server what it is serving, and
writes two files next to the job: a Harbor JobConfig (``<job>.harbor.json``)
and a snapshot of the manifest and probe (``<job>.cutoverbench.json``) that
the export joins to the job's trials. It starts nothing itself; it prints the
``harbor run`` command. Manifests hold no secrets, only the name of the
environment variable that holds the key.

``[sampling]`` is a recorded fact, not something ``plan`` translates: each
agent takes sampling differently. Self-hosted models pin it on the server
(vLLM ``--generation-config vllm --override-generation-config``); otherwise
the agent's own ``[agent] kwargs`` set it.
"""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
import urllib.request
from pathlib import Path

KEY = re.compile(r"^[a-z0-9][a-z0-9\-]*[a-z0-9]$")
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
ACCESS = ("api", "self-hosted")
SAMPLING = ("temperature", "top_p", "top_k", "max_tokens", "reasoning")
SERVING_REQUIRED = (
    "engine",
    "engine_version",
    "image",
    "revision",
    "quantization",
    "max_model_len",
    "tool_call_parser",
    "hardware",
)


class ManifestError(ValueError):
    pass


def _need(cond: bool, path: Path, msg: str) -> None:
    if not cond:
        raise ManifestError(f"{path.name}: {msg}")


def load_manifest(path: Path) -> dict:
    """Read and check a manifest; returns it with ``sha256`` of the file added."""
    raw = path.read_bytes()
    m = tomllib.loads(raw.decode("utf-8"))
    _need(
        isinstance(m.get("key"), str) and bool(KEY.match(m["key"])), path, "key must be lower-case, URL-safe"
    )
    _need(path.stem == m["key"], path, f"file must be named {m.get('key')}.toml")
    _need(isinstance(m.get("display_name"), str) and m["display_name"], path, "display_name is required")

    agent, model = m.get("agent") or {}, m.get("model") or {}
    _need(
        bool(agent.get("name")) and bool(agent.get("version")),
        path,
        "[agent] needs name and a pinned version",
    )
    _need(isinstance(agent.get("kwargs", {}), dict), path, "[agent] kwargs must be a table")
    for k in ("id", "access", "provider", "api_format", "api_key_env", "served_name"):
        _need(isinstance(model.get(k), str) and model[k], path, f"[model] needs {k}")
    _need(model["access"] in ACCESS, path, f"[model] access must be one of {ACCESS}")
    _need(
        bool(ENV_NAME.match(model["api_key_env"])),
        path,
        "[model] api_key_env is the variable's name, not a key",
    )
    for k in model:
        _need(
            k in {"id", "access", "provider", "api_format", "api_key_env", "served_name", "base_url"},
            path,
            f"[model] has an unknown field {k!r} (keys never go in a manifest)",
        )
    if "base_url" in model:
        _need(
            re.match(r"^https?://[^/@\s]+(/\S*)?$", model["base_url"]) is not None,
            path,
            "base_url: no credentials",
        )

    sampling = m.get("sampling")
    _need(isinstance(sampling, dict), path, "[sampling] is required")
    _need(set(sampling) <= set(SAMPLING), path, f"[sampling] fields are {SAMPLING}")
    _need(
        "temperature" in sampling and "max_tokens" in sampling,
        path,
        "[sampling] needs temperature and max_tokens",
    )

    serving = m.get("serving")
    if model["access"] == "self-hosted":
        _need(isinstance(serving, dict), path, "[serving] is required for self-hosted models")
        missing = [k for k in SERVING_REQUIRED if serving.get(k) in (None, "")]
        _need(not missing, path, f"[serving] is missing {missing}")
        _need(
            len(str(serving["revision"])) == 40,
            path,
            "[serving] revision must be the full 40-character commit",
        )
        _need("@sha256:" in serving["image"], path, "[serving] image must be pinned by digest")
        hw = serving["hardware"]
        _need({"gpu", "count", "vram_gb"} <= set(hw), path, "[serving] hardware needs gpu, count, vram_gb")
        _need("base_url" in model, path, "[model] base_url is required for self-hosted models")
    else:
        _need(serving is None, path, "[serving] is only for self-hosted models")
        # Egress control cannot see tools a provider runs on its own side (web search).
        # The kwargs that turn them off are agent-specific; the grader-reviewer checks them.
        _need(
            agent.get("provider_web_tools") is False,
            path,
            "[agent] must declare provider_web_tools = false and turn them off in kwargs",
        )

    hosts = (m.get("egress") or {}).get("agent_hosts")
    _need(
        isinstance(hosts, list) and len(hosts) == 1,
        path,
        "[egress] agent_hosts must hold exactly the model host",
    )
    _need(
        not (m.get("egress") or {}).get("setup_hosts"), path, "[egress] setup_hosts must be empty (pre-bake)"
    )
    m["sha256"] = hashlib.sha256(raw).hexdigest()
    return m


def harbor_model_name(m: dict) -> str:
    return f"{m['model']['provider']}/{m['model']['served_name']}"


def serving_record(m: dict) -> dict:
    """What the dashboard may show about a configuration: no URLs, hosts or key names."""
    s = m.get("serving") or {}
    hw = s.get("hardware")
    return {
        "access": m["model"]["access"],
        "provider": m["model"]["provider"],
        "model_id": m["model"]["id"],
        "revision": s.get("revision"),
        "engine": s.get("engine"),
        "engine_version": s.get("engine_version"),
        "quantization": s.get("quantization"),
        "max_model_len": s.get("max_model_len"),
        "hardware": {"gpu": hw["gpu"], "count": hw["count"], "vram_gb": hw["vram_gb"]} if hw else None,
        "sampling": {k: m["sampling"].get(k) for k in SAMPLING},
        "manifest": f"runs/{m['key']}.toml",
        "manifest_sha256": m["sha256"],
    }


def _get(url: str, opener) -> dict:
    with opener(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def probe(m: dict, opener=urllib.request.urlopen) -> dict:
    """Ask a vLLM server what it serves; refuse if it is not what the manifest says."""
    base = m["model"]["base_url"].rstrip("/")
    root = base[: -len("/v1")] if base.endswith("/v1") else base
    version = _get(f"{root}/version", opener).get("version")
    models = {x["id"]: x for x in _get(f"{base}/models", opener).get("data", [])}
    s, served = m["serving"], m["model"]["served_name"]
    problems = []
    if version != s["engine_version"]:
        problems.append(f"engine version {version!r}, manifest says {s['engine_version']!r}")
    if served not in models:
        problems.append(f"served models {sorted(models)}, manifest says {served!r}")
    elif models[served].get("max_model_len") != s["max_model_len"]:
        problems.append(
            f"max_model_len {models[served].get('max_model_len')}, manifest says {s['max_model_len']}"
        )
    if problems:
        raise ManifestError(f"{m['key']}: the server differs from the manifest: " + "; ".join(problems))
    return {"engine_version": version, "served_name": served, "max_model_len": s["max_model_len"]}


def plan(manifest: Path, tasks: Path, job: str, jobs: Path, k: int = 3, opener=urllib.request.urlopen) -> str:
    m = load_manifest(manifest)
    probed = probe(m, opener) if m["model"]["access"] == "self-hosted" else None
    agent = {
        "name": m["agent"]["name"],
        "model_name": harbor_model_name(m),
        "model_api_key_name": m["model"]["api_key_env"],
        "model_api_format": m["model"]["api_format"],
        "extra_allowed_hosts": m["egress"]["agent_hosts"],
        "kwargs": m["agent"].get("kwargs", {}),
    }
    if "base_url" in m["model"]:
        agent["base_url"] = m["model"]["base_url"]
    config = {
        "job_name": job,
        "jobs_dir": str(jobs),
        "n_samples": k,
        "n_concurrent_trials": 1,
        "environment": {"type": "docker"},
        "agents": [agent],
        "datasets": [{"path": str(tasks)}],
    }
    snapshot = {
        "manifest": m,
        "probe": probed,
        "harbor_model_name": agent["model_name"],
        "agent_hosts": m["egress"]["agent_hosts"],
    }
    jobs.mkdir(parents=True, exist_ok=True)
    cfg = jobs / f"{job}.harbor.json"
    cfg.write_text(json.dumps(config, indent=1) + "\n", encoding="utf-8")
    (jobs / f"{job}.cutoverbench.json").write_text(json.dumps(snapshot, indent=1) + "\n", encoding="utf-8")
    return f"harbor run -c {cfg.as_posix()} --env-file .env"


def snapshot_for(jobs: Path, job: str) -> dict | None:
    p = jobs / f"{job}.cutoverbench.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
