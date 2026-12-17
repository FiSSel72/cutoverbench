#!/usr/bin/env python3
"""Synthetic dashboard data with every awkward case, for the derivation cross-check (ADR-0005).

    python -I scripts/cbdata.py            # writes web/tests/fixtures/results.synthetic.json

Starts from the committed web/data/results.json (catalog, showcase, calibration
runs) and adds what real data does not have yet: held-out tasks, a second task
family with fewer checks, compared agents (self-hosted, priced, unpriced),
errored runs, missing metrics, uneven trials and tied ranks. Deterministic.
Every figure in it is made up; nothing here is a model result.
"""

from __future__ import annotations

import copy
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "web" / "data" / "results.json"
OUT = ROOT / "web" / "tests" / "fixtures" / "results.synthetic.json"

LITE = {
    "key": "ap-lite",
    "label": "AP open items only (synthetic)",
    "checks": ["schema", "mapping_complete", "open_items_exact", "control_totals", "recon_report"],
}


def _serving(access: str, model_id: str, key: str) -> dict:
    hosted = access == "self-hosted"
    return {
        "access": access,
        "provider": "vllm" if hosted else "example",
        "model_id": model_id,
        "revision": "0" * 40 if hosted else None,
        "engine": "vllm" if hosted else None,
        "engine_version": "0.35.0" if hosted else None,
        "quantization": "awq-4bit" if hosted else None,
        "max_model_len": 32768 if hosted else None,
        "hardware": {"gpu": "Example GPU", "count": 1, "vram_gb": 16} if hosted else None,
        "sampling": {
            "temperature": 0.6,
            "top_p": 0.95,
            "top_k": None,
            "max_tokens": 8192,
            "reasoning": False,
        },
        "manifest": f"runs/{key}.toml",
        "manifest_sha256": "f" * 64,
    }


def _agent(key: str, agent: str, model: str, name: str, access: str) -> dict:
    return {
        "key": key,
        "agent": agent,
        "model": model,
        "display_name": name,
        "role": "compared",
        "calibration_role": None,
        "note": None,
        "serving": _serving(access, model, key),
    }


def build() -> dict:
    rng = random.Random(20261217)
    d = json.loads(BASE.read_text(encoding="utf-8"))
    d["generated_at"] = "2026-12-17T00:00:00+00:00"
    families = d["catalog"]["families"]
    full = families[0]
    families.append({**LITE, "tiers": copy.deepcopy(full["tiers"])})
    metric_keys = [m["key"] for m in d["catalog"]["metrics"]]

    template = d["tasks"][0]
    heldout = []
    for i, (fam, tier, defects) in enumerate(
        [
            (full, "medium", ["fuzzy_duplicates", "tcurx_shift", "orphans", "greek_vat"]),
            (full, "hard", [x["key"] for x in d["catalog"]["defects"]]),
            # the small family only carries defects all of whose checks it has (architecture §5)
            (LITE, "easy", ["tcurx_shift", "german_numbers"]),
            (LITE, "hard", ["tcurx_shift", "extract_duplicates", "belnr_collisions"]),
        ],
        start=1,
    ):
        t = copy.deepcopy(template)
        t.update(
            id=f"ap-synthetic-{tier}-h{i}",
            short=f"{tier}-h{i}",
            family=fam["key"],
            tier=tier,
            split="heldout",
            seed=None,
            seed_sha256=f"{i:x}" * 64,
            defects=defects,
        )
        heldout.append(t)
    d["tasks"] += heldout

    d["agents"] += [
        _agent(
            "tool-a--open-8b", "tool-a", "Example/Open-8B", "Tool A, Open-8B (self-hosted)", "self-hosted"
        ),
        _agent("tool-b--paid-large", "tool-b", "example-large", "Tool B, Example Large", "api"),
        _agent("tool-c--paid-small", "tool-c", "example-small", "Tool C, Example Small", "api"),
        _agent("tool-d--paid-tie", "tool-d", "example-tie", "Tool D, Example Tie", "api"),
        _agent("tool-e--never-run", "tool-e", "example-unrun", "Tool E, never run", "api"),
    ]

    by_key = {a["key"]: a for a in d["agents"]}
    fam_of = {f["key"]: f["checks"] for f in families}
    n = 0

    def run(agent_key: str, task: dict, outcome: str, cost: float | None = None) -> dict:
        nonlocal n
        n += 1
        checks = fam_of[task["family"]]
        a = by_key[agent_key]
        if outcome in ("pass", "error-pass"):
            marks = dict.fromkeys(checks, 1)
        elif outcome == "error":
            marks = dict.fromkeys(checks, None)
        elif outcome == "nop":
            marks = dict.fromkeys(checks, 0)
        elif outcome == "naive":  # fixed: schema and mapping pass, nothing else
            marks = {c: int(c in ("schema", "mapping_complete")) for c in checks}
        else:
            marks = {c: rng.choice([0, 1]) for c in checks}
            marks[rng.choice(checks)] = 0
        passed = sum(v == 1 for v in marks.values())
        metrics = {
            k: None if outcome == "error" or rng.random() < 0.25 else round(rng.random(), 4)
            for k in metric_keys
        }
        metrics["checks_passed"] = None if outcome == "error" else passed / len(checks)
        if outcome in ("nop", "naive"):
            metrics = {k: 0.0 for k in metric_keys} | {"checks_passed": passed / len(checks)}
        if outcome in ("pass", "error-pass"):
            metrics.update({k: 1.0 for k in metric_keys if k != "checks_passed"})
        return {
            "id": f"synthetic-{n:03d}",
            "trial": f"{task['id']}__s{n}",
            "job": f"synthetic-{agent_key}",
            "task": task["id"],
            "agent_key": agent_key,
            "agent": a["agent"],
            "agent_version": None if a["model"] is None else "1.0.0",
            "model": a["model"],
            "reward": None if outcome == "error" else int(outcome in ("pass", "error-pass")),
            "checks": marks,
            "metrics": metrics,
            "cost_usd": cost,
            "tokens_in": None if a["model"] is None else rng.randint(10_000, 400_000),
            "tokens_out": None if a["model"] is None else rng.randint(1_000, 20_000),
            "tokens_cached": None,
            "duration_sec": round(rng.uniform(30, 900), 2),
            "agent_sec": round(rng.uniform(20, 800), 2),
            "started_at": f"2026-12-17T{n % 24:02d}:00:00Z",
            "task_checksum": f"sum-{task['id']}",
            # error-pass: the agent timed out, yet the verifier still passed what it left behind
            "error": {"type": "AgentTimeoutError", "message": "Agent timed out after 1800.0 seconds"}
            if outcome in ("error", "error-pass")
            else None,
            "conditions": {
                "agent_egress": "model-only" if task["split"] == "heldout" else "open",
                "verifier_network": "no-network" if task["split"] == "heldout" else "public",
            },
        }

    runs = []
    for t in heldout:
        runs += [run("oracle", t, "pass") for _ in range(3)]
        runs += [run("nop", t, "nop") for _ in range(3)]
        runs += [run("naive-baseline", t, "naive") for _ in range(3)]
    plan = {
        # self-hosted: 3 trials per task, one errored run, never priced
        "tool-a--open-8b": [
            ["pass", "fail", "error"],
            ["fail", "error-pass", "fail"],
            ["pass"] * 3,
            ["fail", "fail", "pass"],
        ],
        # priced: uneven trials (3, 3, 2, 3)
        "tool-b--paid-large": [["pass"] * 3, ["pass", "pass", "fail"], ["pass", "fail"], ["pass"] * 3],
        # unpriced: 1 trial per task
        "tool-c--paid-small": [["pass"], ["fail"], ["error"], ["fail"]],
        # same rate as tool-c over more runs: ranked above it by the Wilson lower bound
        "tool-d--paid-tie": [["pass", "pass"], ["fail", "fail"], ["fail", "fail"], ["fail", "fail"]],
    }
    for key, per_task in plan.items():
        for t, outcomes in zip(heldout, per_task, strict=True):
            for o in outcomes:
                price = None
                if key == "tool-b--paid-large" and o != "error":
                    price = round(rng.uniform(0.05, 2.5), 4)
                runs.append(run(key, t, o, price))
    # tool-c / tool-d tie on rate 1/4 vs 2/8; a fifth compared agent ties tool-c exactly
    d["agents"].append(_agent("tool-f--paid-twin", "tool-f", "example-twin", "Tool F, Example Twin", "api"))
    by_key["tool-f--paid-twin"] = d["agents"][-1]
    # a twin whose name differs only in case: ranking must not depend on the locale
    d["agents"].append(_agent("tool-g--paid-case", "tool-g", "example-case", "tool f, Example Twin", "api"))
    by_key["tool-g--paid-case"] = d["agents"][-1]
    for key in ("tool-f--paid-twin", "tool-g--paid-case"):
        for t, o in zip(heldout, ["fail", "pass", "fail", "fail"], strict=True):
            runs.append(run(key, t, o))
    d["runs"] += runs
    return d


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv[1:]:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run python -I scripts/cbdata.py")
            return 1
        print(f"{OUT.relative_to(ROOT)} is current")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
