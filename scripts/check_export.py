#!/usr/bin/env python3
"""Leak and contract check for the committed dashboard data (ADR-0003).

    python -I scripts/check_export.py web/data/results.json tasks

Builds nothing itself: it reads the answer keys of the task directories given
(graded and hidden) and fails if any row-level answer-key value appears in
results.json outside the showcase block, or if the file holds local paths or
token-like strings anywhere. Run it on freshly built tasks.
"""

import json
import re
import sys
from pathlib import Path

ALLOWED_TASK_KEYS = {"id", "short", "family", "tier", "seed", "currencies", "defects", "footings"}
ALLOWED_FOOTING_VALUES = {
    "loaded",
    "exceptions",
    "duplicates_dropped",
    "legacy_rows",
    "legacy_records",
    "merged",
    "business_partners",
}
PATHS = re.compile(r"[A-Za-z]:\\\\|[A-Za-z]:/|file://|/(?:home|Users|tmp|mnt|root)/")
TOKENS = re.compile(r"sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{20,}|(?i:bearer\s+[A-Za-z0-9._\-]{16,})")


def secrets(truth: dict) -> set[str]:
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


def strings_and_numbers(node, out: set[str]) -> set[str]:
    if isinstance(node, dict):
        for v in node.values():
            strings_and_numbers(v, out)
        names = {node.get("name"), node.get("city")}
        if None not in names:
            out.add(f"{node['name']}|{node['city']}")
    elif isinstance(node, list):
        for v in node:
            strings_and_numbers(v, out)
    elif isinstance(node, bool) or node is None:
        pass
    elif isinstance(node, (int, float, str)):
        out.add(str(node))
        if isinstance(node, str):
            out.update(re.findall(r"[A-Za-z0-9\-]+", node))
            out.add(node.replace(" ", "").upper())
    return out


def main() -> int:
    results_path, tasks_dir = Path(sys.argv[1]), Path(sys.argv[2])
    text = results_path.read_text(encoding="utf-8")
    data = json.loads(text)
    problems = []

    if PATHS.search(text):
        problems.append(f"local path: {PATHS.search(text).group(0)!r}")
    if TOKENS.search(text):
        problems.append("token-like string")

    for t in data["tasks"]:
        extra = set(t) - ALLOWED_TASK_KEYS
        if extra:
            problems.append(f"task {t['id']}: unexpected keys {sorted(extra)}")
        for f in t["footings"]:
            keys = {line["key"] for line in f["lines"]} | {f["total"]["key"]}
            if keys - ALLOWED_FOOTING_VALUES:
                problems.append(
                    f"task {t['id']}: footing values outside the allowlist {sorted(keys - ALLOWED_FOOTING_VALUES)}"
                )

    public = {k: v for k, v in data.items() if k != "showcase"}
    seen = strings_and_numbers(public, set())
    truths = sorted(tasks_dir.glob("*/tests/truth.json")) + sorted(
        tasks_dir.glob("*/tests/hidden/truth.json")
    )
    if not truths:
        problems.append(f"no answer keys under {tasks_dir}; build the tasks first")
    for path in truths:
        leaked = secrets(json.loads(path.read_text(encoding="utf-8"))) & seen
        if leaked:
            problems.append(
                f"{path.relative_to(tasks_dir)}: {len(leaked)} answer-key values, e.g. {sorted(leaked)[:3]}"
            )

    graded = {json.loads(p.read_text(encoding="utf-8"))["seed"] for p in truths}
    if data["showcase"]["seed"] in graded or data["showcase"].get("graded") is not False:
        problems.append("showcase uses a graded seed")

    for p in problems:
        print(f"FAIL {p}")
    print(f"checked {len(truths)} answer keys: {'no leaks' if not problems else f'{len(problems)} problems'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
