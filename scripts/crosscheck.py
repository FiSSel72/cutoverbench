#!/usr/bin/env python3
"""Recompute every dashboard figure from the definitions in architecture §5 (ADR-0005).

    python -I scripts/crosscheck.py           # writes web/tests/fixtures/expected.json
    python -I scripts/crosscheck.py --check   # CI: fails if the committed file is stale

Written from the §5 table, not from web/src/lib; shares no code with it. Vitest
computes the same figures in TypeScript and compares them with this file at
1e-9 relative, for the committed results.json and the synthetic fixture.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = {
    "results": ROOT / "web" / "data" / "results.json",
    "synthetic": ROOT / "web" / "tests" / "fixtures" / "results.synthetic.json",
}
OUT = ROOT / "web" / "tests" / "fixtures" / "expected.json"
Z = 1.959963984540054


def errored(run: dict) -> bool:
    return run["error"] is not None or run["reward"] is None


def reconciled(run: dict) -> bool:
    return run["reward"] == 1 and not errored(run)


def wilson(k: int, n: int) -> list[float] | None:
    if n == 0:
        return None
    p = k / n
    denom = 1 + Z * Z / n
    centre = (p + Z * Z / (2 * n)) / denom
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / denom
    return [max(0.0, centre - half), min(1.0, centre + half)]


def mean_present(values: list) -> dict:
    present = [v for v in values if v is not None]
    return {"mean": sum(present) / len(present) if present else None, "m": len(present), "n": len(values)}


def all_trials_pass(runs: list[dict]) -> dict:
    if not runs:
        return {"kind": "none"}
    per_task: dict[str, list[dict]] = {}
    for r in runs:
        per_task.setdefault(r["task"], []).append(r)
    sizes = {len(v) for v in per_task.values()}
    if len(sizes) != 1:
        return {"kind": "uneven"}
    (trials,) = sizes
    if trials < 2:
        return {"kind": "single"}
    passed = sum(all(reconciled(r) for r in v) for v in per_task.values())
    return {"kind": "value", "trials": trials, "tasks": len(per_task), "passed": passed}


def cost(agent: dict, runs: list[dict]) -> dict:
    if agent["model"] is None:
        return {"kind": "scripted"}
    if (agent.get("serving") or {}).get("access") == "self-hosted":
        return {
            "kind": "self-hosted",
            "tokensIn": mean_present([r["tokens_in"] for r in runs])["mean"],
            "agentSec": mean_present([r["agent_sec"] for r in runs])["mean"],
        }
    priced = [r["cost_usd"] for r in runs if r["cost_usd"] is not None]
    if not priced:
        return {"kind": "not-reported"}
    return {
        "kind": "priced",
        "total": sum(priced),
        "perRun": sum(priced) / len(priced),
        "m": len(priced),
        "n": len(runs),
    }


def row(agent: dict, runs: list[dict], metric_keys: list[str]) -> dict:
    k, n = sum(reconciled(r) for r in runs), len(runs)
    return {
        "runs": n,
        "reconciled": k,
        "errored": sum(errored(r) for r in runs),
        "tasks": len({r["task"] for r in runs}),
        "rate": k / n if n else 0,
        "interval": wilson(k, n),
        "allTrialsPass": all_trials_pass(runs),
        "checksPassed": sum(0 if errored(r) else (r["metrics"].get("checks_passed") or 0) for r in runs) / n
        if n
        else 0,
        "metrics": {
            m: mean_present([r["metrics"].get(m) for r in runs]) for m in metric_keys if m != "checks_passed"
        },
        "cost": cost(agent, runs),
    }


def figures(d: dict) -> dict:
    metric_keys = [m["key"] for m in d["catalog"]["metrics"]]
    family = {f["key"]: f["checks"] for f in d["catalog"]["families"]}
    task = {t["id"]: t for t in d["tasks"]}
    defect_checks = {df["key"]: df["checks"] for df in d["catalog"]["defects"]}
    for t in d["tasks"]:
        for df in t["defects"]:
            missing = set(defect_checks[df]) - set(family[t["family"]])
            if missing:
                raise SystemExit(f"{t['id']} carries {df}, but its family lacks {sorted(missing)}")
    heldout = [t["id"] for t in d["tasks"] if t["split"] == "heldout"]
    scope = heldout or [t["id"] for t in d["tasks"]]
    in_scope = set(scope)

    rows = {}
    for a in d["agents"]:
        runs = [r for r in d["runs"] if r["agent_key"] == a["key"] and r["task"] in in_scope]
        if runs:
            rows[a["key"]] = (a, row(a, runs, metric_keys))

    def band(role):
        return sorted(
            (k for k, (a, _) in rows.items() if a["calibration_role"] == role),
            key=lambda k: rows[k][0]["display_name"],
        )

    compared = [k for k, (a, _) in rows.items() if a["role"] == "compared"]
    ranked = sorted(
        compared,
        key=lambda k: (-rows[k][1]["rate"], -(rows[k][1]["interval"] or [0])[0], rows[k][0]["display_name"]),
    )
    order = band("ceiling") + ranked + band("partial") + band("floor")

    checks_in_order = list(dict.fromkeys(c for f in d["catalog"]["families"] for c in f["checks"]))
    check_cells, defect_cells = {}, {}
    for key in order:
        mine = [r for r in d["runs"] if r["agent_key"] == key and r["task"] in in_scope]
        check_cells[key] = {}
        for c in checks_in_order:
            eligible = [r for r in mine if c in family[task[r["task"]]["family"]]]
            check_cells[key][c] = [sum(r["checks"].get(c) == 1 for r in eligible), len(eligible)]
        defect_cells[key] = {}
        for df in d["catalog"]["defects"]:
            seeded = [r for r in mine if df["key"] in task[r["task"]]["defects"]]
            caught = sum(all(r["checks"].get(c) == 1 for c in df["checks"]) for r in seeded)
            defect_cells[key][df["key"]] = [caught, len(seeded)]

    task_cells = {}
    for a in d["agents"]:
        task_cells[a["key"]] = {}
        for t in d["tasks"]:
            cell_runs = [r for r in d["runs"] if r["agent_key"] == a["key"] and r["task"] == t["id"]]
            task_cells[a["key"]][t["id"]] = {
                "k": sum(reconciled(r) for r in cell_runs),
                "n": len(cell_runs),
                "gates": [
                    bool(cell_runs) and all(r["checks"].get(c) == 1 for r in cell_runs)
                    for c in family[t["family"]]
                ],
            }

    verdicts = {}
    for r in d["runs"]:
        checks = family[task[r["task"]]["family"]]
        if errored(r):
            verdicts[r["id"]] = {"kind": "errored", "total": len(checks)}
        elif r["reward"] == 1:
            verdicts[r["id"]] = {"kind": "reconciled", "total": len(checks)}
        else:
            failed = sum(r["checks"].get(c) != 1 for c in checks)
            verdicts[r["id"]] = {"kind": "failed", "total": len(checks), "failed": failed}

    # failed checks: the task's defects that each one targets, in catalog (register) order
    notes = {}
    for r in d["runs"]:
        t = task[r["task"]]
        failed = [c for c in family[t["family"]] if r["checks"].get(c) != 1]
        notes[r["id"]] = {
            c: [df for df in defect_checks if df in t["defects"] and c in defect_checks[df]] for c in failed
        }

    footings = {
        t["id"]: {
            f["key"]: [sum(x["sign"] * x["value"] for x in f["lines"]), f["total"]["value"]]
            for f in t["footings"]
        }
        for t in d["tasks"]
    }

    return {
        "footings": footings,
        "checkNotes": notes,
        "leaderboard": {
            "scope": "heldout" if heldout else "all",
            "taskIds": scope,
            "order": order,
            "rows": {k: rows[k][1] for k in order},
        },
        "checkCells": check_cells,
        "defectCells": defect_cells,
        "taskCells": task_cells,
        "verdicts": verdicts,
    }


def main() -> int:
    data = {name: figures(json.loads(p.read_text(encoding="utf-8"))) for name, p in FIXTURES.items()}
    text = json.dumps(data, indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv[1:]:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run python -I scripts/crosscheck.py")
            return 1
        print(f"{OUT.relative_to(ROOT)} is current")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
