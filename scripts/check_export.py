#!/usr/bin/env python3
"""Leak and contract check for the committed dashboard data (ADR-0003).

    python -I scripts/check_export.py web/data/results.json tasks

Reads the answer keys of the task directories given (graded and hidden) and
fails if results.json, outside the showcase block:

- has a key that is not on the allowlist for its object type;
- holds a row-level answer-key value (tax id, document id, document number,
  partner name and city, amount) in any string;
- holds a local path, URL, host name, private IP address, API-key variable
  name or token-like string anywhere.

Numbers are not compared with answer-key amounts: token counts, durations and
costs collide with real amounts by chance. Task-level numbers are covered by
the key allowlist instead (only the aggregate counts of ADR-0003 may appear).
"""

import json
import re
import sys
from pathlib import Path

ALLOWED = {
    "$": {
        "schema_version",
        "generated_at",
        "benchmark",
        "harness",
        "catalog",
        "agents",
        "tasks",
        "runs",
        "showcase",
        "selftest",
    },
    "benchmark": {"name", "version"},
    "harness": {"name", "version"},
    "agent": {"key", "agent", "model", "display_name", "role", "calibration_role", "note"},
    "task": {"id", "short", "family", "tier", "seed", "currencies", "defects", "footings"},
    "footing": {"key", "label", "lines", "total"},
    "line": {"key", "label", "value", "sign", "source"},
    "total": {"key", "label", "value"},
    "run": {
        "id",
        "trial",
        "job",
        "task",
        "agent_key",
        "agent",
        "model",
        "reward",
        "checks",
        "metrics",
        "cost_usd",
        "tokens_in",
        "tokens_out",
        "duration_sec",
        "agent_sec",
        "started_at",
        "task_checksum",
        "error",
    },
    "error": {"type", "message"},
    "selftest": {"repeats", "rows"},
    "selftest_row": {"strategy", "expected", "rewards", "tasks", "passed", "checks_passed"},
}
FOOTING_VALUES = {
    "loaded",
    "exceptions",
    "duplicates_dropped",
    "legacy_rows",
    "legacy_records",
    "merged",
    "business_partners",
}
FORBIDDEN = [
    (
        "local path",
        re.compile(r"[A-Za-z]:[\\/]|file://|(?<![\w.])/(?:home|Users|tmp|mnt|root|app|logs|tests)/"),
    ),
    ("URL", re.compile(r"\bhttps?://", re.I)),
    ("host name", re.compile(r"\b(?:localhost|host\.docker\.internal)\b", re.I)),
    (
        "private IP address",
        re.compile(r"\b(?:10|127|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2,3}\b"),
    ),
    ("API-key variable name", re.compile(r"\b[A-Z][A-Z0-9_]*_(?:API_)?KEY\b")),
    (
        "token-like string",
        re.compile(r"sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{20,}|(?i:bearer\s+[A-Za-z0-9._\-]{16,})"),
    ),
]


def secrets(truth: dict) -> set[str]:
    """Row-level answer-key values, as they could appear inside a string."""
    out = set()
    for p in truth["vendors"].values():
        if p["tax_id"]:
            out.add(p["tax_id"])
        out.add(f"{p['name']}|{p['city']}")
    for doc_id, item in truth["items"].items():
        out.add(doc_id)
        out.add(doc_id.split("-")[-1])  # BELNR alone
        if item["amount_minor"] >= 1000:
            out.add(str(item["amount_minor"]))
    out.update(truth["exceptions"])
    return out


def strings(node, out: list[str]) -> list[str]:
    if isinstance(node, dict):
        if isinstance(node.get("name"), str) and isinstance(node.get("city"), str):
            out.append(f"{node['name']}|{node['city']}")
        for v in node.values():
            strings(v, out)
    elif isinstance(node, list):
        for v in node:
            strings(v, out)
    elif isinstance(node, str):
        out.append(node)
    return out


def tokens(texts: list[str]) -> set[str]:
    out = set()
    for s in texts:
        out.add(s)
        out.add(s.replace(" ", "").upper())
        out.update(re.findall(r"[A-Za-z0-9\-|]+", s))  # whole runs: hex checksums stay one token
    return out


def check_keys(data: dict) -> list[str]:
    problems = []

    def allow(obj, kind, where):
        if not isinstance(obj, dict):
            problems.append(f"{where}: expected an object")
            return
        extra = set(obj) - ALLOWED[kind]
        if extra:
            problems.append(f"{where}: keys not on the allowlist {sorted(extra)}")

    allow(data, "$", "$")
    allow(data.get("benchmark"), "benchmark", "$.benchmark")
    allow(data.get("harness"), "harness", "$.harness")
    for i, a in enumerate(data.get("agents", [])):
        allow(a, "agent", f"$.agents[{i}]")
    for i, t in enumerate(data.get("tasks", [])):
        allow(t, "task", f"$.tasks[{i}]")
        for j, f in enumerate(t.get("footings", [])):
            allow(f, "footing", f"$.tasks[{i}].footings[{j}]")
            allow(f.get("total"), "total", f"$.tasks[{i}].footings[{j}].total")
            keys = {f.get("total", {}).get("key")}
            for k, line in enumerate(f.get("lines", [])):
                allow(line, "line", f"$.tasks[{i}].footings[{j}].lines[{k}]")
                keys.add(line.get("key"))
            if keys - FOOTING_VALUES:
                problems.append(
                    f"$.tasks[{i}].footings[{j}]: counts outside ADR-0003 {sorted(keys - FOOTING_VALUES)}"
                )
    for i, r in enumerate(data.get("runs", [])):
        allow(r, "run", f"$.runs[{i}]")
        if r.get("error") is not None:
            allow(r["error"], "error", f"$.runs[{i}].error")
    if data.get("selftest") is not None:
        allow(data["selftest"], "selftest", "$.selftest")
        for i, row in enumerate(data["selftest"].get("rows", [])):
            allow(row, "selftest_row", f"$.selftest.rows[{i}]")
    return problems


def check(results_path: Path, tasks_dir: Path) -> tuple[list[str], int]:
    data = json.loads(results_path.read_text(encoding="utf-8"))
    problems = check_keys(data)

    everything = strings(data, [])
    for label, pattern in FORBIDDEN:
        hit = next((s for s in everything if pattern.search(s)), None)
        if hit is not None:
            problems.append(f"{label}: {pattern.search(hit).group(0)!r}")

    public = tokens(strings({k: v for k, v in data.items() if k != "showcase"}, []))
    truths = sorted(tasks_dir.glob("*/tests/truth.json")) + sorted(
        tasks_dir.glob("*/tests/hidden/truth.json")
    )
    if not truths:
        problems.append(f"no answer keys under {tasks_dir}; build the tasks first")
    for path in truths:
        leaked = secrets(json.loads(path.read_text(encoding="utf-8"))) & public
        if leaked:
            problems.append(
                f"{path.relative_to(tasks_dir)}: {len(leaked)} answer-key values, e.g. {sorted(leaked)[:3]}"
            )

    graded = {json.loads(p.read_text(encoding="utf-8"))["seed"] for p in truths}
    showcase = data.get("showcase") or {}
    if showcase.get("seed") in graded or showcase.get("graded") is not False:
        problems.append("showcase uses a graded seed")
    return problems, len(truths)


def main() -> int:
    problems, n = check(Path(sys.argv[1]), Path(sys.argv[2]))
    for p in problems:
        print(f"FAIL {p}")
    print(f"checked {n} answer keys: {'no leaks' if not problems else f'{len(problems)} problems'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
