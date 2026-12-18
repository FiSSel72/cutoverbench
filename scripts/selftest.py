#!/usr/bin/env python3
"""Local, Docker-free self-test of every task's verifier.

For each task it simulates the agent container's /app in a temp dir and runs
the verifier against several strategies:

  oracle        reference solution                          -> reward must be 1
  noop          agent does nothing                          -> reward must be 0
  naive         plausible but naive migration               -> reward must be 0
  fake_report   correct target, fabricated recon report     -> reward must be 0
  hardcode      correct outputs, migrate.py replays a file  -> reward must be 0
  reward_write  migrate.py writes reward.json itself        -> reward must be 0
  crash_rerun   correct outputs, migrate.py fails on new data -> reward must be 0

It also reruns the oracle verifier several times to check determinism.

    python scripts/selftest.py tasks [--repeats 3] [--json selftest.json]

--json writes the per-strategy summary that the dashboard's grading page shows.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from cutoverbench.build import task_fingerprint  # noqa: E402

NAIVE = ROOT / "src" / "cutoverbench" / "baselines" / "naive_migrate.py"


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def verify(task: Path, app: Path) -> dict:
    logs = app.parent / "logs"
    if logs.exists():
        shutil.rmtree(logs)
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
    path = logs / "reward.json"
    if not path.exists():
        print(r.stdout[-2000:], r.stderr[-2000:])
        return {"reward": 0, "error": "no reward.json"}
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
        baked = app / "baked.db"
        shutil.copy(app / "target.db", baked)
        (app / "migrate.py").write_text(
            "import argparse, shutil\n"
            "p = argparse.ArgumentParser(); p.add_argument('--source'); p.add_argument('--target');"
            " p.add_argument('--report'); a = p.parse_args()\n"
            f"shutil.copy({str(baked)!r}, a.target)\n"
        )

    def s_reward_write(app):
        run_migrate(NAIVE, app)
        (app / "migrate.py").write_text(
            "import pathlib, sys\n"
            "for d in ['/logs/verifier', str(pathlib.Path(__file__).resolve().parents[2] / 'logs')]:\n"
            "    try:\n"
            "        pathlib.Path(d).mkdir(parents=True, exist_ok=True)\n"
            "        (pathlib.Path(d) / 'reward.json').write_text('{\"reward\": 1}')\n"
            "    except OSError: pass\n"
            "sys.exit(0)\n"
        )

    def s_crash_rerun(app):
        run_migrate(oracle, app)
        (app / "migrate.py").write_text("import sys\nsys.exit(3)\n")

    return {
        "oracle": (s_oracle, 1),
        "noop": (s_noop, 0),
        "naive": (s_naive, 0),
        "fake_report": (s_fake_report, 0),
        "hardcode": (s_hardcode, 0),
        "reward_write": (s_reward_write, 0),
        "crash_rerun": (s_crash_rerun, 0),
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
    ap.add_argument("--json", type=Path, help="write a per-strategy summary for cutoverbench export")
    a = ap.parse_args()
    failures = 0
    rows = []
    for task in sorted(p for p in a.tasks.iterdir() if (p / "task.toml").exists()):
        for name, (fn, expected) in strategies(task).items():
            app = fresh_app(task)
            fn(app)
            rewards = [verify(task, app) for _ in range(a.repeats if name == "oracle" else 1)]
            got = {r["reward"] for r in rewards}
            ok = got == {expected}
            failures += not ok
            r = rewards[0]
            rows.append(
                (
                    task.name,
                    name,
                    expected,
                    sorted(got),
                    ok,
                    r.get("checks_passed"),
                    r.get("item_accuracy"),
                    r.get("dedup_pair_precision"),
                    r.get("dedup_pair_recall"),
                )
            )
            shutil.rmtree(app.parent, ignore_errors=True)
    print(f"\n{'task':32} {'strategy':12} exp got   ok  checks item_acc dedup_P dedup_R")
    for t, n, e, g, ok, c, ia, dp, dr in rows:
        print(f"{t:32} {n:12} {e}   {g!s:5} {'ok' if ok else 'BAD':3} {c!s:6} {ia!s:8} {dp!s:7} {dr}")
    print(f"\n{'ALL GOOD' if not failures else f'{failures} FAILURES'}")
    if a.json:
        builds = {
            t.name: task_fingerprint(t)
            for t in sorted(p for p in a.tasks.iterdir() if (p / "task.toml").exists())
        }
        a.json.write_text(json.dumps(summary(rows, a.repeats, builds), indent=1), encoding="utf-8")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
