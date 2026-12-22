"""Export Harbor job results and task metadata to results.json (schema v2) for the dashboard.

    cutoverbench export --jobs jobs --tasks tasks --out web/data/results.json [--selftest selftest.json]
                        [--preview]

Every output field is named here (an allowlist): Harbor's ``config``, URLs,
hosts and paths are never copied. Per graded task only the aggregate counts
allowed by ADR-0003 are published; example rows come from the showcase seed.

A run of a compared agent is written only if it meets the publication
conditions of ADR-0011 §4 (held-out task, no-network verifier, model-only
agent egress, a run manifest). ``--preview`` lifts that for practice runs and
refuses to write inside ``web/``.
"""

from __future__ import annotations

import json
import re
import tomllib
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from . import catalog
from . import runs as manifests
from .build import AGENT_COMPOSE, task_digest, task_fingerprint
from .showcase import SHOWCASE, build_showcase

SCHEMA_VERSION = 2
WEB = Path(__file__).resolve().parents[2] / "web"
METRIC_KEYS = [m["key"] for m in catalog.METRICS]
DEFECT_KEYS = [d["key"] for d in catalog.DEFECTS]
CALIBRATION_ORDER = {"ceiling": 0, "partial": 1, "floor": 2}


class ExportError(ValueError):
    pass


def _task_toml(task_dir: Path) -> dict:
    return tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))


def _conditions_of_task(task_dir: Path) -> dict:
    """What the task build enforces: the verifier's network and the agent phase's own allowlist."""
    toml = _task_toml(task_dir)
    agent = toml.get("agent") or {}
    compose = task_dir / "environment" / "docker-compose.yaml"
    # the allowlist holds only if the container cannot forge the proxy's packet mark (ADR-0015)
    hardened = compose.is_file() and compose.read_text(encoding="utf-8") == AGENT_COMPOSE
    model_only = agent.get("network_mode") == "allowlist" and agent.get("allowed_hosts") == [] and hardened
    return {
        "verifier_network": ((toml.get("verifier") or {}).get("environment") or {}).get("network_mode"),
        "agent_model_only": model_only,
    }


def _task_record(task_dir: Path) -> dict:
    truth = json.loads((task_dir / "tests" / "truth.json").read_text(encoding="utf-8"))
    injected = truth.get("injected")
    if injected is None:
        raise ExportError(f"{task_dir.name}: truth has no 'injected' counts; rebuild the tasks")
    meta = _task_toml(task_dir).get("metadata") or {}
    heldout = meta.get("split") == "heldout"
    if heldout and not re.fullmatch(r"[0-9a-f]{64}", str(meta.get("seed_sha256"))):
        raise ExportError(f"{task_dir.name}: held-out task without a seed hash; rebuild it with --heldout")
    return {
        "id": task_dir.name,
        "short": f"{truth['tier']}-{task_dir.name.rsplit('-', 1)[-1]}",
        "family": catalog.FAMILY,
        "tier": truth["tier"],
        "split": "heldout" if heldout else "public",
        "seed": None if heldout else truth["seed"],
        "seed_sha256": meta["seed_sha256"] if heldout else None,
        "currencies": sorted(truth["control_totals"]),
        "defects": [k for k in DEFECT_KEYS if injected.get(k, 0) > 0],
        "footings": catalog.footings(truth["report"]),
    }


def _seconds(span: dict | None) -> float | None:
    if not span or not span.get("started_at") or not span.get("finished_at"):
        return None
    a = datetime.fromisoformat(span["started_at"].replace("Z", "+00:00"))
    b = datetime.fromisoformat(span["finished_at"].replace("Z", "+00:00"))
    return round((b - a).total_seconds(), 2)


_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|file://|/(?:home|Users|tmp|var|app|logs|tests|root|mnt)/)\S*")
_TOKEN = re.compile(r"\b(?:sk-[A-Za-z0-9_\-]{8,}|[A-Za-z0-9_\-]{32,})\b")


def scrub(message: str | None) -> str | None:
    """First line only, without paths or token-like strings, at most 200 characters."""
    if not message:
        return None
    line = message.strip().splitlines()[0] if message.strip() else ""
    line = _TOKEN.sub("[redacted]", _PATH.sub("[path]", line)).strip()
    return (line[:199] + "…") if len(line) > 200 else (line or None)


def _error(exc) -> dict | None:
    if not exc:
        return None
    if isinstance(exc, dict):
        return {
            "type": str(exc.get("exception_type") or "Error"),
            "message": scrub(exc.get("exception_message")),
        }
    return {"type": "Error", "message": scrub(str(exc))}


def _cost(agent_result: dict) -> float | None:
    """Harbor reports 0.0 when no price is known (self-hosted models, unpriced APIs): that is "not priced", not free."""
    cost = agent_result.get("cost_usd")
    usage = agent_result.get("model_usage") or {}
    if cost == 0 and all((u or {}).get("cost_usd") is None for u in usage.values()):
        return None
    return cost


def _binary(v) -> int | None:
    return None if v is None else int(bool(v))


def _share(v) -> float | None:
    return None if v is None else float(v)


def _run_record(result_path: Path, snapshot: dict | None) -> dict:
    """One trial. With a run-manifest snapshot, the agent's identity comes from the manifest."""
    r = json.loads(result_path.read_text(encoding="utf-8"))
    rewards = (r.get("verifier_result") or {}).get("rewards") or {}
    info = r.get("agent_info") or {}
    cfg_agent = (r.get("config") or {}).get("agent") or {}
    agent = info.get("name") or cfg_agent.get("name")
    model = (info.get("model_info") or {}).get("name") or cfg_agent.get("model_name")
    agent_version = info.get("version")
    ar = r.get("agent_result") or {}
    key = catalog.agent_key(agent, model)
    cost = _cost(ar)
    if snapshot is not None:
        m = snapshot["manifest"]
        where = f"{result_path.parent.name}"
        if cfg_agent.get("model_name") != snapshot["harbor_model_name"] or agent != m["agent"]["name"]:
            raise ExportError(f"{where}: agent or model differ from the job's run manifest {m['key']}")
        if agent_version != m["agent"]["version"]:
            raise ExportError(
                f"{where}: agent version {agent_version}, manifest {m['key']} pins {m['agent']['version']}"
            )
        key, model = m["key"], m["model"]["id"]
        if m["model"]["access"] == "self-hosted":
            cost = None
    return {
        "id": r["id"],
        "trial": r["trial_name"],
        "job": result_path.parent.parent.name,
        "task": r["task_name"].split("/")[-1],
        "agent_key": key,
        "agent": agent,
        "agent_version": agent_version,
        "model": model,
        "reward": _binary(rewards.get("reward")) if rewards else None,
        "checks": {c: _binary(rewards.get(c)) for c in catalog.CHECK_ORDER},
        "metrics": {m: _share(rewards.get(m)) for m in METRIC_KEYS},
        "cost_usd": cost,
        "tokens_in": ar.get("n_input_tokens"),
        "tokens_out": ar.get("n_output_tokens"),
        "tokens_cached": ar.get("n_cache_tokens"),
        "duration_sec": _seconds(r),
        "agent_sec": _seconds(r.get("agent_execution")),
        "started_at": r.get("started_at"),
        "task_checksum": r.get("task_checksum"),
        "error": _error(r.get("exception_info"))
        or (None if rewards else {"type": "NoVerifierResult", "message": None}),
        # filled in by _conditions once the task build is known
        "conditions": {"agent_egress": None, "verifier_network": None},
        "_extra_hosts": sorted(cfg_agent.get("extra_allowed_hosts") or []),
        "_manifest_hosts": sorted(snapshot["agent_hosts"]) if snapshot else None,
        "_digest": _lock_digest(result_path.parent / "lock.json"),
    }


def _lock_digest(lock: Path) -> str | None:
    """The digest of the task build the trial ran on, from Harbor's trial lock."""
    if not lock.is_file():
        return None
    return ((json.loads(lock.read_text(encoding="utf-8")).get("task") or {}).get("digest")) or None


def _conditions(run: dict, task: dict) -> dict:
    """Agent egress is model-only when the task gives the agent phase nothing and the
    run adds at most its manifest's model host; a scripted agent adds nothing.
    Read from the task build, so only for a run proven to have used that build."""
    extra, allowed, digest = run.pop("_extra_hosts"), run.pop("_manifest_hosts"), run.pop("_digest")
    if digest is None:
        return {"agent_egress": None, "verifier_network": None}  # unknown build: never publishable
    if digest != task["digest"]:
        raise ExportError(
            f"run {run['id']} was made on another build of {run['task']}; pass the --tasks folder the runs used"
        )
    if not task["agent_model_only"]:
        egress = "open"
    elif extra == [] or (allowed is not None and extra == allowed):
        egress = "model-only"
    else:
        egress = None
    net = task["verifier_network"]
    return {"agent_egress": egress, "verifier_network": net if net in ("no-network", "public") else None}


def _harness_version(jobs_dir: Path) -> str | None:
    seen = set()
    for lock in jobs_dir.glob("*/lock.json"):
        v = (json.loads(lock.read_text(encoding="utf-8")).get("harbor") or {}).get("version")
        if v:
            seen.add(v)
    if len(seen) > 1:
        raise ExportError(f"jobs ran on different Harbor versions: {sorted(seen)}")
    return next(iter(seen), None)


def _agents(runs: list[dict], snapshots: dict[str, dict]) -> list[dict]:
    by_key: dict[str, dict] = {}
    for name in catalog.CALIBRATION:
        by_key[catalog.agent_key(name, None)] = {**catalog.agent_record(name, None), "serving": None}
    for r in runs:
        if r["agent_key"] in by_key:
            continue
        snap = snapshots.get(r["job"])
        if snap is not None:
            m = snap["manifest"]
            by_key[r["agent_key"]] = {
                **catalog.agent_record(r["agent"], r["model"]),
                "key": m["key"],
                "display_name": m["display_name"],
                "serving": manifests.serving_record(m),
            }
        else:
            by_key[r["agent_key"]] = {**catalog.agent_record(r["agent"], r["model"]), "serving": None}
    agents = list(by_key.values())
    return sorted(
        agents,
        key=lambda a: (
            a["role"] != "calibration",
            CALIBRATION_ORDER.get(a["calibration_role"], 9),
            a["display_name"].lower(),
        ),
    )


def _check_runs(runs: list[dict], task_ids: set[str]) -> None:
    by_task: dict[str, set] = {}
    for r in runs:
        if r["task"] not in task_ids:
            raise ExportError(
                f"run {r['id']} is for unknown task {r['task']}; build or pass the right --tasks"
            )
        if r["task_checksum"]:
            by_task.setdefault(r["task"], set()).add(r["task_checksum"])
    mixed = sorted(t for t, sums in by_task.items() if len(sums) > 1)
    if mixed:
        raise ExportError(f"runs of {mixed} were made on different task builds; rerun them on one build")


def _version() -> str:
    try:
        return version("cutoverbench")
    except PackageNotFoundError:
        return "0.0.0"


def _selftest(path: Path | None, task_dirs: list[Path]) -> dict | None:
    """The self-test summary, only if it was made on this exact task build."""
    if path is None:
        return None
    summary = json.loads(path.read_text(encoding="utf-8"))
    builds = summary.pop("builds", None)
    expected = {d.name: task_fingerprint(d) for d in task_dirs}
    if builds != expected:
        raise ExportError(
            f"{path} was not made on the tasks in this --tasks folder; rerun scripts/selftest.py --json"
        )
    return summary


def unpublishable(run: dict, task: dict, agent: dict) -> list[str]:
    """ADR-0011 §4: why a compared agent's run may not be published (empty when it may)."""
    if agent["role"] != "compared":
        return []
    reasons = []
    if task["split"] != "heldout":
        reasons.append("public task")
    if run["conditions"]["verifier_network"] != "no-network":
        reasons.append("verifier not isolated")
    if run["conditions"]["agent_egress"] != "model-only":
        reasons.append("agent egress not limited to the model host")
    if agent["serving"] is None:
        reasons.append("no run manifest")
    return reasons


def export(
    jobs_dir: Path, tasks_dir: Path, out: Path, selftest: Path | None = None, *, preview: bool = False
) -> dict:
    if preview and out.resolve().is_relative_to(WEB):
        raise ExportError("--preview output is practice data; write it outside web/ (e.g. _workspace/)")
    task_dirs = [d for d in sorted(tasks_dir.iterdir()) if (d / "tests" / "truth.json").is_file()]
    tasks = [_task_record(d) for d in task_dirs]
    built = {d.name: {**_conditions_of_task(d), "digest": task_digest(d)} for d in task_dirs}
    snapshots = {
        j.name: s
        for j in jobs_dir.iterdir()
        if j.is_dir() and (s := manifests.snapshot_for(jobs_dir, j.name))
    }
    runs = sorted(
        (_run_record(p, snapshots.get(p.parent.parent.name)) for p in jobs_dir.glob("*/*/result.json")),
        key=lambda x: (x["task"], x["agent_key"], x["started_at"] or "", x["id"]),
    )
    _check_runs(runs, {t["id"] for t in tasks})
    for r in runs:
        r["conditions"] = _conditions(r, built[r["task"]])
    task_seeds = {
        json.loads((d / "tests" / "truth.json").read_text(encoding="utf-8"))["seed"] for d in task_dirs
    }
    if SHOWCASE.seed in task_seeds:
        raise ExportError(f"showcase seed {SHOWCASE.seed} is a task seed")
    agents = _agents(runs, snapshots)
    if not preview:
        task_by_id, agent_by_key = {t["id"]: t for t in tasks}, {a["key"]: a for a in agents}
        refused = sorted(
            {
                f"{r['agent_key']} on {r['task']}: {', '.join(why)}"
                for r in runs
                if (why := unpublishable(r, task_by_id[r["task"]], agent_by_key[r["agent_key"]]))
            }
        )
        if refused:
            raise ExportError(
                "runs that may not be published (ADR-0011 §4); use --preview for practice data:\n  "
                + "\n  ".join(refused)
            )
    data = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "benchmark": {"name": "cutoverbench", "version": _version()},
        "harness": {"name": "harbor", "version": _harness_version(jobs_dir)},
        "catalog": catalog.catalog(),
        "agents": agents,
        "tasks": tasks,
        "runs": runs,
        "showcase": build_showcase(SHOWCASE),
        "selftest": _selftest(selftest, task_dirs),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return data
