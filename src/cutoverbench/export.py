"""Export Harbor job results and task metadata to results.json (schema v1) for the dashboard.

    cutoverbench export --jobs jobs --tasks tasks --out web/data/results.json [--selftest selftest.json]

Every output field is named here (an allowlist): Harbor's ``config`` and paths
are never copied. Per graded task only the aggregate counts allowed by
ADR-0003 are published; example rows come from the showcase seed.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from . import catalog
from .build import task_fingerprint
from .showcase import SHOWCASE, build_showcase

SCHEMA_VERSION = 1
METRIC_KEYS = [m["key"] for m in catalog.METRICS]
DEFECT_KEYS = [d["key"] for d in catalog.DEFECTS]
CALIBRATION_ORDER = {"ceiling": 0, "partial": 1, "floor": 2}


class ExportError(ValueError):
    pass


def _task_record(task_dir: Path) -> dict:
    truth = json.loads((task_dir / "tests" / "truth.json").read_text(encoding="utf-8"))
    injected = truth.get("injected")
    if injected is None:
        raise ExportError(f"{task_dir.name}: truth has no 'injected' counts; rebuild the tasks")
    return {
        "id": task_dir.name,
        "short": f"{truth['tier']}-{truth['seed']}",
        "family": catalog.FAMILY,
        "tier": truth["tier"],
        "seed": truth["seed"],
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


def _run_record(result_path: Path) -> dict:
    r = json.loads(result_path.read_text(encoding="utf-8"))
    rewards = (r.get("verifier_result") or {}).get("rewards") or {}
    info = r.get("agent_info") or {}
    cfg_agent = (r.get("config") or {}).get("agent") or {}
    agent = info.get("name") or cfg_agent.get("name")
    model = (info.get("model_info") or {}).get("name") or cfg_agent.get("model_name")
    ar = r.get("agent_result") or {}
    return {
        "id": r["id"],
        "trial": r["trial_name"],
        "job": result_path.parent.parent.name,
        "task": r["task_name"].split("/")[-1],
        "agent_key": catalog.agent_key(agent, model),
        "agent": agent,
        "model": model,
        "reward": _binary(rewards.get("reward")) if rewards else None,
        "checks": {c: _binary(rewards.get(c)) for c in catalog.CHECK_ORDER},
        "metrics": {m: _share(rewards.get(m)) for m in METRIC_KEYS},
        "cost_usd": _cost(ar),
        "tokens_in": ar.get("n_input_tokens"),
        "tokens_out": ar.get("n_output_tokens"),
        "duration_sec": _seconds(r),
        "agent_sec": _seconds(r.get("agent_execution")),
        "started_at": r.get("started_at"),
        "task_checksum": r.get("task_checksum"),
        "error": _error(r.get("exception_info"))
        or (None if rewards else {"type": "NoVerifierResult", "message": None}),
    }


def _harness_version(jobs_dir: Path) -> str | None:
    seen = set()
    for lock in jobs_dir.glob("*/lock.json"):
        v = (json.loads(lock.read_text(encoding="utf-8")).get("harbor") or {}).get("version")
        if v:
            seen.add(v)
    if len(seen) > 1:
        raise ExportError(f"jobs ran on different Harbor versions: {sorted(seen)}")
    return next(iter(seen), None)


def _agents(runs: list[dict]) -> list[dict]:
    seen = {(r["agent"], r["model"]) for r in runs}
    seen |= {(name, None) for name in catalog.CALIBRATION}
    agents = [catalog.agent_record(a, m) for a, m in seen]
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


def export(jobs_dir: Path, tasks_dir: Path, out: Path, selftest: Path | None = None) -> dict:
    task_dirs = [d for d in sorted(tasks_dir.iterdir()) if (d / "tests" / "truth.json").is_file()]
    tasks = [_task_record(d) for d in task_dirs]
    runs = sorted(
        (_run_record(p) for p in jobs_dir.glob("*/*/result.json")),
        key=lambda x: (x["task"], x["agent_key"], x["started_at"] or "", x["id"]),
    )
    _check_runs(runs, {t["id"] for t in tasks})
    if SHOWCASE.seed in {t["seed"] for t in tasks}:
        raise ExportError(f"showcase seed {SHOWCASE.seed} is a task seed")
    data = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "benchmark": {"name": "cutoverbench", "version": _version()},
        "harness": {"name": "harbor", "version": _harness_version(jobs_dir)},
        "catalog": catalog.catalog(),
        "agents": _agents(runs),
        "tasks": tasks,
        "runs": runs,
        "showcase": build_showcase(SHOWCASE),
        "selftest": _selftest(selftest, task_dirs),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return data
