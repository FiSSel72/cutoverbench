#!/usr/bin/env python3
"""Leak and contract check for the committed dashboard data (ADR-0003).

    python -I scripts/check_export.py web/data/results.json tasks [--runs runs]

Reads the answer keys of the task directories given (graded and hidden) and
fails if results.json, outside the showcase block:

- has a key that is not on the allowlist for its object type;
- holds a row-level answer-key value (tax id, document id, document number,
  partner name and city, amount) in any string;
- holds a local path, URL, host name, private IP address, API-key variable
  name or token-like string anywhere;
- holds the seed of a held-out task anywhere;
- has a compared agent's run that breaks the publication conditions of
  ADR-0011 §4, or a serving record whose manifest hash differs from the
  committed ``runs/<key>.toml``.

Numbers are not compared with answer-key amounts: token counts, durations and
costs collide with real amounts by chance. Task-level numbers are covered by
the key allowlist instead (only the aggregate counts of ADR-0003 may appear).
"""

import hashlib
import json
import re
import sys
import tomllib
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
    "agent": {"key", "agent", "model", "display_name", "role", "calibration_role", "note", "serving"},
    "serving": {
        "access",
        "provider",
        "model_id",
        "revision",
        "engine",
        "engine_version",
        "quantization",
        "max_model_len",
        "hardware",
        "sampling",
        "manifest",
        "manifest_sha256",
    },
    "hardware": {"gpu", "count", "vram_gb"},
    "sampling": {"temperature", "top_p", "top_k", "max_tokens", "reasoning"},
    "task": {
        "id",
        "short",
        "family",
        "tier",
        "split",
        "seed",
        "seed_sha256",
        "currencies",
        "defects",
        "footings",
    },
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
        "agent_version",
        "model",
        "reward",
        "checks",
        "metrics",
        "cost_usd",
        "tokens_in",
        "tokens_out",
        "tokens_cached",
        "duration_sec",
        "agent_sec",
        "started_at",
        "task_checksum",
        "error",
        "conditions",
    },
    "conditions": {"agent_egress", "verifier_network"},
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
        if a.get("serving") is not None:
            allow(a["serving"], "serving", f"$.agents[{i}].serving")
            for kind in ("hardware", "sampling"):
                if a["serving"].get(kind) is not None:
                    allow(a["serving"][kind], kind, f"$.agents[{i}].serving.{kind}")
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
        allow(r.get("conditions"), "conditions", f"$.runs[{i}].conditions")
        if r.get("error") is not None:
            allow(r["error"], "error", f"$.runs[{i}].error")
    if data.get("selftest") is not None:
        allow(data["selftest"], "selftest", "$.selftest")
        for i, row in enumerate(data["selftest"].get("rows", [])):
            allow(row, "selftest_row", f"$.selftest.rows[{i}]")
    return problems


def check_publication(data: dict, runs_dir: Path) -> list[str]:
    """ADR-0011 §4 as recorded in the file, and every serving record tied to a committed manifest."""
    problems = []
    tasks = {t.get("id"): t for t in data.get("tasks", [])}
    agents = {a.get("key"): a for a in data.get("agents", [])}
    for r in data.get("runs", []):
        a, t, c = (
            agents.get(r.get("agent_key")) or {},
            tasks.get(r.get("task")) or {},
            r.get("conditions") or {},
        )
        if a.get("role") != "compared":
            continue
        why = [
            w
            for w, bad in (
                ("public task", t.get("split") != "heldout"),
                ("verifier not isolated", c.get("verifier_network") != "no-network"),
                ("agent egress not model-only", c.get("agent_egress") != "model-only"),
                ("no run manifest", a.get("serving") is None),
            )
            if bad
        ]
        if why:
            problems.append(
                f"run {r.get('id')} of {r.get('agent_key')} may not be published: {', '.join(why)}"
            )
    for a in data.get("agents", []):
        s = a.get("serving")
        if s is None:
            continue
        path = runs_dir / f"{a['key']}.toml"
        if not path.is_file():
            problems.append(f"agent {a['key']}: no committed manifest {path.name}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != s.get("manifest_sha256"):
            problems.append(f"agent {a['key']}: manifest_sha256 differs from {path.name}")
    return problems


def heldout_seeds(tasks_dir: Path) -> set[str]:
    out = set()
    for toml in tasks_dir.glob("*/task.toml"):
        if (tomllib.loads(toml.read_text(encoding="utf-8")).get("metadata") or {}).get("split") == "heldout":
            for rel in ("tests/truth.json", "tests/hidden/truth.json"):
                out.add(str(json.loads((toml.parent / rel).read_text(encoding="utf-8"))["seed"]))
    return out


def numbers(node, out: set[str]) -> set[str]:
    if isinstance(node, dict):
        for v in node.values():
            numbers(v, out)
    elif isinstance(node, list):
        for v in node:
            numbers(v, out)
    elif isinstance(node, int | float) and not isinstance(node, bool):
        out.add(str(node))
    return out


def check(results_path: Path, tasks_dir: Path, runs_dir: Path | None = None) -> tuple[list[str], int]:
    data = json.loads(results_path.read_text(encoding="utf-8"))
    problems = check_keys(data)
    problems += check_publication(data, runs_dir or Path(__file__).resolve().parent.parent / "runs")

    everything = strings(data, [])
    for label, pattern in FORBIDDEN:
        hit = next((s for s in everything if pattern.search(s)), None)
        if hit is not None:
            problems.append(f"{label}: {pattern.search(hit).group(0)!r}")

    public = tokens(strings({k: v for k, v in data.items() if k != "showcase"}, []))
    seeds = heldout_seeds(tasks_dir) & (public | numbers(data, set()))
    if seeds:
        problems.append(f"{len(seeds)} held-out seeds appear in the file")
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
    args = sys.argv[1:]
    runs_dir = None
    if "--runs" in args:
        i = args.index("--runs")
        runs_dir = Path(args[i + 1])
        del args[i : i + 2]
    problems, n = check(Path(args[0]), Path(args[1]), runs_dir)
    for p in problems:
        print(f"FAIL {p}")
    print(f"checked {n} answer keys: {'no leaks' if not problems else f'{len(problems)} problems'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
