"""Export Harbor job results and task metadata to one JSON file for the dashboard.

    cutoverbench export --jobs jobs --tasks tasks --out web/data/results.json

Reads every trial's ``result.json`` under ``--jobs`` and every task's
``tests/truth.json`` under ``--tasks``. The output holds only metadata and
metrics; it never includes the ground truth itself.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .generate import TIERS

CHECKS = [
    "schema",
    "mapping_complete",
    "dedup_exact",
    "partner_attributes",
    "open_items_exact",
    "exceptions_exact",
    "control_totals",
    "recon_report",
    "rerun_generalizes",
]
METRICS = [
    "checks_passed",
    "dedup_pair_precision",
    "dedup_pair_recall",
    "item_accuracy",
    "hidden.item_accuracy",
]

# Defect catalogue: key -> (label, checks that catch it)
DEFECTS = {
    "fuzzy_duplicates": ("Fuzzy duplicate vendors", ["dedup_exact", "mapping_complete"]),
    "false_friends": ("Same name, different company", ["dedup_exact"]),
    "country_mess": ("Blank or free-text country", ["partner_attributes"]),
    "greek_vat": ("Greek VAT prefix EL", ["partner_attributes"]),
    "tcurx_shift": ("TCURX decimal shift (JPY, KWD)", ["open_items_exact", "control_totals"]),
    "german_numbers": ("German number format", ["open_items_exact", "control_totals"]),
    "extract_duplicates": ("Rows exported twice", ["open_items_exact", "recon_report"]),
    "belnr_collisions": ("Document number reused across company codes", ["open_items_exact"]),
    "orphans": ("Items for missing vendors", ["exceptions_exact", "open_items_exact"]),
    "initial_dates": ("SAP empty date 00000000", ["exceptions_exact"]),
}


def _active_defects(tier: str) -> list[str]:
    c = TIERS[tier]
    active = {
        "fuzzy_duplicates": c.dup_rate > 0,
        "false_friends": c.false_friend_pairs > 0,
        "country_mess": c.bad_country_rate > 0,
        "greek_vat": "GR" in c.countries,
        "tcurx_shift": bool({"JP", "KW"} & set(c.countries)),
        "german_numbers": True,
        "extract_duplicates": c.extract_dup_rate > 0,
        "belnr_collisions": c.belnr_collisions > 0,
        "orphans": c.orphan_rate > 0,
        "initial_dates": c.invalid_date_rate > 0,
    }
    return [k for k, on in active.items() if on]


def _task_record(task_dir: Path) -> dict:
    truth = json.loads((task_dir / "tests" / "truth.json").read_text(encoding="utf-8"))
    rep = truth["report"]
    return {
        "id": task_dir.name,
        "family": "ap-vendor-cutover",
        "tier": truth["tier"],
        "seed": truth["seed"],
        "counts": {
            "legacy_vendors": rep["vendors"]["legacy_records"],
            "partners": rep["vendors"]["business_partners"],
            "legacy_rows": rep["open_items"]["legacy_rows"],
            "items": rep["open_items"]["loaded"],
            "exceptions": rep["open_items"]["exceptions"],
        },
        "currencies": sorted(truth["control_totals"]),
        "defects": _active_defects(truth["tier"]),
    }


def _seconds(span: dict | None) -> float | None:
    if not span or not span.get("started_at") or not span.get("finished_at"):
        return None
    a = datetime.fromisoformat(span["started_at"].replace("Z", "+00:00"))
    b = datetime.fromisoformat(span["finished_at"].replace("Z", "+00:00"))
    return round((b - a).total_seconds(), 2)


def _run_record(result_path: Path) -> dict:
    r = json.loads(result_path.read_text(encoding="utf-8"))
    rewards = (r.get("verifier_result") or {}).get("rewards") or {}
    agent = r.get("agent_info") or {}
    model = (agent.get("model_info") or {}).get("name") or (r["config"]["agent"].get("model_name"))
    ar = r.get("agent_result") or {}
    exc = r.get("exception_info")
    return {
        "id": r["id"],
        "trial": r["trial_name"],
        "job": result_path.parent.parent.name,
        "task": r["task_name"].split("/")[-1],
        "agent": agent.get("name") or r["config"]["agent"]["name"],
        "model": model,
        "reward": rewards.get("reward"),
        "checks": {c: rewards.get(c) for c in CHECKS},
        "metrics": {m: rewards.get(m) for m in METRICS},
        "cost_usd": ar.get("cost_usd"),
        "tokens_in": ar.get("n_input_tokens"),
        "tokens_out": ar.get("n_output_tokens"),
        "duration_sec": _seconds(r),
        "agent_sec": _seconds(r.get("agent_execution")),
        "started_at": r.get("started_at"),
        "error": (exc or {}).get("exception_type") if isinstance(exc, dict) else (str(exc) if exc else None),
    }


def export(jobs_dir: Path, tasks_dir: Path, out: Path) -> dict:
    tasks = [_task_record(d) for d in sorted(tasks_dir.iterdir()) if (d / "tests" / "truth.json").is_file()]
    runs = sorted(
        (_run_record(p) for p in jobs_dir.glob("*/*/result.json")),
        key=lambda x: (x["task"], x["agent"], x["started_at"] or ""),
    )
    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "checks": CHECKS,
        "defects": [{"key": k, "label": lbl, "checks": chk} for k, (lbl, chk) in DEFECTS.items()],
        "tasks": tasks,
        "runs": runs,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return data
