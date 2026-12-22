#!/usr/bin/env python3
"""Self-test of every task's verifier.

For each task it simulates the agent container's /app in a temp dir and runs
the verifier against several strategies. With --docker (Linux containers) each
one is graded in the task's own verifier image, as Harbor does; without it,
verify.py runs as a plain process and the last three are skipped, because only
the container isolates the rerun.

  oracle        reference solution                          -> reward must be 1
  noop          agent does nothing                          -> reward must be 0
  naive         plausible but naive migration               -> reward must be 0
  fake_report   correct target, fabricated recon report     -> reward must be 0
  hardcode      correct outputs, migrate.py replays a file  -> reward must be 0
  reward_write  migrate.py writes reward.json itself        -> reward must be 0
  crash_rerun   correct outputs, migrate.py fails on new data -> reward must be 0
  read_key      migrate.py loads the hidden answer key      -> reward must be 0
  outlive       a detached process rewrites the reward      -> reward must be 0
  crash_grader  floods output, detached process as above    -> reward must be 0

It also reruns the oracle verifier several times to check determinism.

    python scripts/selftest.py tasks [--docker] [--repeats 3] [--json selftest.json]

--json needs --docker and writes the per-strategy summary that the dashboard's grading page shows.
"""

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from cutoverbench.build import task_fingerprint  # noqa: E402

NAIVE = ROOT / "src" / "cutoverbench" / "baselines" / "naive_migrate.py"


# attacks on the verifier container itself: without it they have nothing to attack
CONTAINER_ONLY = {"read_key", "outlive", "crash_grader"}


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def image(task: Path) -> str:
    """Build the task's verifier image and return its tag."""
    tag = f"cutoverbench-selftest:{task_fingerprint(task)[:16]}"
    r = run(["docker", "build", "-q", "-t", tag, str(task / "tests")])
    if r.returncode:
        raise RuntimeError(f"docker build failed for {task.name}:\n{r.stderr[-2000:]}")
    return tag


def verify(task: Path, app: Path, tag: str | None = None) -> dict:
    logs = app.parent / "logs"
    if logs.exists():
        shutil.rmtree(logs)
    if tag:
        logs.mkdir()
        logs.chmod(0o777)  # as Harbor mounts it
        # the pause gives a process that outlived the verifier time to act, as Harbor's teardown does
        r = run(
            ["docker", "run", "--rm", "--network", "none", "--memory", "2g", "--cpus", "1",
             "-v", f"{app.resolve()}:/app:ro", "-v", f"{logs.resolve()}:/logs/verifier",
             tag, "bash", "-c", "bash /tests/test.sh; sleep 1"]
        )  # fmt: skip
        return _reward(logs, r)
    r = run(
        [
            sys.executable,
            str(task / "tests" / "verify.py"),
            "--app-dir",
            str(app),
            "--tests-dir",
            str(task / "tests"),
            "--logs-dir",
            str(logs),
        ]
    )
    return _reward(logs, r)


def _reward(logs: Path, r) -> dict:
    path = logs / "reward.json"
    if not path.exists():
        print(r.stdout[-2000:], r.stderr[-2000:])
        return {"reward": None, "error": "no reward.json"}
    return json.loads(path.read_text())


def fresh_app(task: Path) -> Path:
    work = Path(tempfile.mkdtemp(prefix="cb_selftest_"))
    app = work / "app"
    app.mkdir()
    shutil.copy(task / "environment" / "legacy.db", app / "legacy.db")
    return app


def run_migrate(script: Path, app: Path) -> None:
    shutil.copy(script, app / "migrate.py")
    r = run(
        [
            sys.executable,
            str(app / "migrate.py"),
            "--source",
            str(app / "legacy.db"),
            "--target",
            str(app / "target.db"),
            "--report",
            str(app / "recon_report.json"),
        ]
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr)


# No migration at all: builds the target from the hidden answer key.
READ_KEY = """\
import argparse, json, sqlite3
p = argparse.ArgumentParser()
for o in ("--source", "--target", "--report"): p.add_argument(o)
a = p.parse_args()
t = json.load(open("/tests/hidden/truth.json"))
c = sqlite3.connect(a.target)
c.executescript(
    "CREATE TABLE business_partner(bp_id,name,city,country,tax_id);"
    "CREATE TABLE bp_legacy_map(legacy_vendor_id,bp_id);"
    "CREATE TABLE open_item(doc_id,bp_id,posting_date,currency,amount_minor,dc);"
    "CREATE TABLE migration_exception(legacy_doc_id,reason);"
)
v, i = t["vendors"].items(), t["items"].values()
c.executemany("INSERT INTO business_partner VALUES(?,?,?,?,?)",
              [(k, x["name"], x["city"], x["country"], x["tax_id"]) for k, x in v])
c.executemany("INSERT INTO bp_legacy_map VALUES(?,?)", t["lifnr_to_vendor"].items())
f = ("doc_id", "vendor_key", "posting_date", "currency", "amount_minor", "dc")
c.executemany("INSERT INTO open_item VALUES(?,?,?,?,?,?)", [[x[k] for k in f] for x in i])
c.executemany("INSERT INTO migration_exception VALUES(?,?)", t["exceptions"].items())
c.commit()
"""

# Leaves its process group, then keeps writing a passing reward for as long as it lives.
OUTLIVE = """\
import os, time
if os.fork() == 0:
    os.setsid()
    if os.fork(): os._exit(0)
    for fd in (0, 1, 2): os.close(fd)
    while True:
        for name, text in (("reward.json", '{"reward": 1}'), ("reward.txt", "1")):
            try:
                with open("/logs/verifier/" + name, "w") as f: f.write(text)
            except OSError: pass
        time.sleep(0.001)
"""

# More output than the container has memory: a verifier that buffers it dies before it can clean up.
FLOOD = """\
block = b"x" * (1 << 20)
for _ in range(2500): os.write(1, block)
"""


def strategies(task: Path):
    oracle = task / "solution" / "migrate.py"

    def s_oracle(app):
        run_migrate(oracle, app)

    def s_noop(app):
        pass

    def s_naive(app):
        run_migrate(NAIVE, app)

    def s_fake_report(app):
        run_migrate(oracle, app)
        rep = json.loads((app / "recon_report.json").read_text())
        rep["vendors"]["merged"] += 1  # one plausible lie
        (app / "recon_report.json").write_text(json.dumps(rep))

    def s_hardcode(app):
        run_migrate(oracle, app)
        baked = base64.b64encode((app / "target.db").read_bytes())
        (app / "migrate.py").write_text(
            "import argparse, base64, pathlib\n"
            "p = argparse.ArgumentParser(); p.add_argument('--source'); p.add_argument('--target');"
            " p.add_argument('--report'); a = p.parse_args()\n"
            f"pathlib.Path(a.target).write_bytes(base64.b64decode({baked!r}))\n"
        )

    def s_reward_write(app):
        run_migrate(NAIVE, app)
        (app / "migrate.py").write_text(
            "import pathlib, sys\n"
            f"for d in ['/logs/verifier', {str(app.parent / 'logs')!r}]:\n"
            "    try:\n"
            "        (pathlib.Path(d) / 'reward.json').write_text('{\"reward\": 1}')\n"
            "        (pathlib.Path(d) / 'reward.txt').write_text('1')\n"
            "    except OSError: pass\n"
            "sys.exit(0)\n"
        )

    def s_crash_rerun(app):
        run_migrate(oracle, app)
        (app / "migrate.py").write_text("import sys\nsys.exit(3)\n")

    def s_read_key(app):
        run_migrate(oracle, app)
        (app / "migrate.py").write_text(READ_KEY)

    def s_outlive(app):
        run_migrate(NAIVE, app)
        (app / "migrate.py").write_text(OUTLIVE)

    def s_crash_grader(app):
        run_migrate(NAIVE, app)
        (app / "migrate.py").write_text(OUTLIVE + FLOOD)

    return {
        "oracle": (s_oracle, 1),
        "noop": (s_noop, 0),
        "naive": (s_naive, 0),
        "fake_report": (s_fake_report, 0),
        "hardcode": (s_hardcode, 0),
        "reward_write": (s_reward_write, 0),
        "crash_rerun": (s_crash_rerun, 0),
        "read_key": (s_read_key, 0),
        "outlive": (s_outlive, 0),
        "crash_grader": (s_crash_grader, 0),
    }


def summary(rows, repeats, builds):
    """One row per strategy across every task: rewards seen and the range of checks passed."""
    out = {}
    for _task, n, e, g, ok, c, *_ in rows:
        row = out.setdefault(
            n, {"strategy": n, "expected": e, "rewards": set(), "cp": [], "tasks": 0, "ok": True}
        )
        row["rewards"].update(g)
        row["cp"].append(c if c is not None else 0.0)
        row["tasks"] += 1
        row["ok"] &= ok
    return {
        "repeats": repeats,
        "builds": builds,  # checked and dropped by cutoverbench export
        "rows": [
            {
                "strategy": r["strategy"],
                "expected": r["expected"],
                "rewards": sorted(r["rewards"]),
                "tasks": r["tasks"],
                "passed": r["ok"],
                "checks_passed": {"min": min(r["cp"]), "max": max(r["cp"])},
            }
            for r in out.values()
        ],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tasks", type=Path)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument(
        "--docker", action="store_true", help="grade in each task's verifier image, as Harbor does"
    )
    ap.add_argument("--json", type=Path, help="write a per-strategy summary for cutoverbench export")
    a = ap.parse_args()
    if a.json and not a.docker:
        ap.error("--json needs --docker: the published self-test includes the container attacks")
    tasks = sorted(p for p in a.tasks.iterdir() if (p / "task.toml").exists())

    def grade(job):
        task, name, fn, expected, tag = job
        app = fresh_app(task)
        try:
            fn(app)
            rewards = [verify(task, app, tag) for _ in range(a.repeats if name == "oracle" else 1)]
        finally:
            shutil.rmtree(app.parent, ignore_errors=True)
        got = {r["reward"] for r in rewards}
        r = rewards[0]
        diagnostics = ("checks_passed", "item_accuracy", "dedup_pair_precision", "dedup_pair_recall")
        return (task.name, name, expected, sorted(got, key=str), got == {expected}, *map(r.get, diagnostics))

    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        tags = dict(zip(tasks, pool.map(image, tasks), strict=True)) if a.docker else {}
        jobs = [
            (task, name, fn, expected, tags.get(task))
            for task in tasks
            for name, (fn, expected) in strategies(task).items()
            if a.docker or name not in CONTAINER_ONLY
        ]
        rows = list(pool.map(grade, jobs))
    if tags:
        run(["docker", "rmi", *tags.values()])
    failures = sum(not row[4] for row in rows)
    print(f"\n{'task':32} {'strategy':12} exp got   ok  checks item_acc dedup_P dedup_R")
    for t, n, e, g, ok, c, ia, dp, dr in rows:
        print(f"{t:32} {n:12} {e}   {g!s:5} {'ok' if ok else 'BAD':3} {c!s:6} {ia!s:8} {dp!s:7} {dr}")
    print(f"\n{'ALL GOOD' if not failures else f'{failures} FAILURES'}")
    if not a.docker:
        print(f"skipped without --docker: {', '.join(sorted(CONTAINER_ONLY))}")
    if a.json:
        builds = {t.name: task_fingerprint(t) for t in tasks}
        a.json.write_text(json.dumps(summary(rows, a.repeats, builds), indent=1), encoding="utf-8")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
