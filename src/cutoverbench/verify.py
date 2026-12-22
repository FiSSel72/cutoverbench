#!/usr/bin/env python3
"""CutoverBench verifier (runs in a separate verifier container).

Grades the agent's migrated database against a hidden ground truth using
deterministic reconciliation checks, then reruns the agent's migrate.py on a
hidden variant of the legacy data to confirm the pipeline generalizes rather
than hand-patching one dataset.

Writes /logs/verifier/reward.json. Python 3 standard library only.

Failure notes go to stdout, which Harbor keeps as the verifier log. They give counts and
the kind of mismatch, never an expected value from the answer key: the answer key never
leaves the verifier, and logs are not the verifier.

The rerun executes untrusted code next to the answer key. With --isolate (always, in the
verifier container) it runs as SANDBOX_UID, which cannot read --tests-dir; every process of
that user is killed before grading, and any reward file it planted is removed.
"""

import argparse
import builtins
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

# seconds the agent's script may run on the hidden extract; tests shorten it, nothing else sets it
RERUN_TIMEOUT = float(os.environ.get("CB_RERUN_TIMEOUT") or 180)

# the unprivileged user that runs the agent's script under --isolate; owns nothing else
SANDBOX_UID = 64001
# exit code when isolation is not in force: test.sh then writes no reward, so the run is an error
EXIT_NOT_ISOLATED = 3

REQUIRED = {
    "business_partner": {"bp_id", "name", "city", "country", "tax_id"},
    "bp_legacy_map": {"legacy_vendor_id", "bp_id"},
    "open_item": {"doc_id", "bp_id", "posting_date", "currency", "amount_minor", "dc"},
    "migration_exception": {"legacy_doc_id", "reason"},
}


class Grader:
    def __init__(self):
        self.checks = {}
        self.notes = []
        self.metrics = {}

    def check(self, name, ok, note=""):
        self.checks[name] = bool(ok)
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}" + (f": {note}" if note and not ok else ""))
        if note and not ok:
            self.notes.append(f"{name}: {note}")


def kinds(problems):
    """'2 name, 1 country': which fields were wrong and how often, without any values."""
    counts = Counter(problems)
    return ", ".join(f"{n} {k}" for k, n in sorted(counts.items())) or "none"


def grade_target(db_path, truth, g, prefix=""):
    """Run all data checks. Returns False if the database is unusable."""
    p = prefix
    if not Path(db_path).is_file():
        g.check(f"{p}schema", False, f"{db_path} not found")
        return False
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        cols = {}
        for t in REQUIRED:
            cols[t] = {r[1] for r in con.execute(f"PRAGMA table_info({t})")}
        missing = {t: sorted(REQUIRED[t] - c) for t, c in cols.items() if REQUIRED[t] - c}
        g.check(f"{p}schema", not missing, f"missing columns {missing}")
        if missing:
            return False

        bp_rows = con.execute("SELECT bp_id, name, city, country, tax_id FROM business_partner").fetchall()
        map_rows = con.execute("SELECT legacy_vendor_id, bp_id FROM bp_legacy_map").fetchall()
        item_rows = con.execute(
            "SELECT doc_id, bp_id, posting_date, currency, amount_minor, dc FROM open_item"
        ).fetchall()
        exc_rows = con.execute("SELECT legacy_doc_id, reason FROM migration_exception").fetchall()
    except sqlite3.Error as e:
        # the message can quote names the script chose, so only its kind is logged
        g.check(f"{p}schema", False, f"sqlite {type(e).__name__}")
        return False
    finally:
        con.close()

    # The target may lack the primary keys the instruction asks for, so a row can be there twice.
    # Keyed by id it would look correct: count the repeats and fail the table's check on them.
    bps, bmap, items, excs = (
        {r[0]: r for r in bp_rows},
        dict(map_rows),
        {r[0]: r for r in item_rows},
        dict(exc_rows),
    )
    bp_repeats, map_repeats = len(bp_rows) - len(bps), len(map_rows) - len(bmap)
    item_repeats, exc_repeats = len(item_rows) - len(items), len(exc_rows) - len(excs)

    l2v = truth["lifnr_to_vendor"]
    vendors = truth["vendors"]

    # --- mapping coverage and referential integrity
    missing_ids = set(l2v) - set(bmap)
    unknown_ids = set(bmap) - set(l2v)
    dangling = {b for b in bmap.values() if b not in bps}
    g.check(
        f"{p}mapping_complete",
        not (missing_ids or unknown_ids or dangling or map_repeats),
        f"{len(missing_ids)} legacy vendors unmapped, {len(unknown_ids)} unknown ids, "
        f"{len(dangling)} map rows point at missing partners, {map_repeats} repeated rows",
    )

    # --- duplicate resolution: partition of legacy ids must equal the truth
    bp_to_vendors = {}
    for lid, bp in bmap.items():
        if lid in l2v:
            bp_to_vendors.setdefault(bp, set()).add(l2v[lid])
    pred_pairs, true_pairs = set(), set()
    by_bp = {}
    for lid, bp in bmap.items():
        by_bp.setdefault(bp, []).append(lid)
    for ids in by_bp.values():
        ids = sorted(i for i in ids if i in l2v)
        pred_pairs |= {(a, b) for i, a in enumerate(ids) for b in ids[i + 1 :]}
    for v in vendors.values():
        ids = sorted(v["legacy_ids"])
        true_pairs |= {(a, b) for i, a in enumerate(ids) for b in ids[i + 1 :]}
    tp = len(pred_pairs & true_pairs)
    precision = tp / len(pred_pairs) if pred_pairs else 1.0
    recall = tp / len(true_pairs) if true_pairs else 1.0
    over = sum(1 for s in bp_to_vendors.values() if len(s) > 1)
    vendor_bps = {}
    for bp, s in bp_to_vendors.items():
        for vk in s:
            vendor_bps.setdefault(vk, set()).add(bp)
    under = sum(1 for s in vendor_bps.values() if len(s) > 1)
    g.metrics[f"{p}dedup_pair_precision"] = round(precision, 4)
    g.metrics[f"{p}dedup_pair_recall"] = round(recall, 4)
    g.check(
        f"{p}dedup_exact",
        over == 0 and under == 0 and not missing_ids,
        f"{over} partners merge distinct vendors, {under} vendors split across partners",
    )

    # --- partner attributes (only for partners that map to exactly one vendor)
    bad_attr = []
    for bp, s in bp_to_vendors.items():
        if len(s) != 1 or bp not in bps:
            continue
        v = vendors[next(iter(s))]
        _, name, city, country, tax = bps[bp]
        if name != v["name"]:
            bad_attr.append((bp, "name"))
        if city != v["city"]:
            bad_attr.append((bp, "city"))
        if country != v["country"]:
            bad_attr.append((bp, "country"))
        if (tax or None) != v["tax_id"]:
            bad_attr.append((bp, "tax_id"))
    extra_bps = [b for b in bps if b not in bp_to_vendors]
    g.check(
        f"{p}partner_attributes",
        not (bad_attr or extra_bps or bp_repeats),
        f"{len(bad_attr)} wrong attributes ({kinds(k for _, k in bad_attr)}), "
        f"{len(extra_bps)} partners with no legacy record, {bp_repeats} repeated rows",
    )

    # --- open items: exact set, amounts, currency, sign, date, partner
    t_items = truth["items"]
    missing_docs = set(t_items) - set(items)
    extra_docs = set(items) - set(t_items)
    wrong = []
    for doc_id, t in t_items.items():
        r = items.get(doc_id)
        if not r:
            continue
        _, bp, date, cur, amt, dc = r
        problems = []
        if bp_to_vendors.get(bp) != {t["vendor_key"]}:
            problems.append("partner")
        if date != t["posting_date"]:
            problems.append("date")
        if cur != t["currency"]:
            problems.append("currency")
        if not isinstance(amt, int) or amt != t["amount_minor"]:
            problems.append("amount")
        if dc != t["dc"]:
            problems.append("dc")
        if problems:
            wrong.append((doc_id, problems))
    correct = len(t_items) - len(missing_docs) - len(wrong)
    g.metrics[f"{p}item_accuracy"] = round(correct / max(len(t_items), 1), 4)
    g.check(
        f"{p}open_items_exact",
        not (missing_docs or extra_docs or wrong or item_repeats),
        f"{len(missing_docs)} missing, {len(extra_docs)} unexpected, {item_repeats} loaded more than once, "
        f"{len(wrong)} wrong ({kinds(k for _, ks in wrong for k in ks)})",
    )

    # --- exceptions quarantined with the right reason, not loaded
    g.check(
        f"{p}exceptions_exact",
        excs == truth["exceptions"] and not exc_repeats,
        f"expected {len(truth['exceptions'])} exceptions, got {len(excs)}; "
        f"{len(set(excs.items()) ^ set(truth['exceptions'].items()))} rows differ, {exc_repeats} repeated",
    )

    # --- control totals per currency and debit/credit (the cutover gate)
    totals = {}
    for r in item_rows:
        if isinstance(r[4], int) and r[5] in ("D", "C"):
            totals.setdefault(r[3], {"D": 0, "C": 0})[r[5]] += r[4]
    g.check(
        f"{p}control_totals",
        totals == truth["control_totals"],
        "totals differ in "
        + (
            ", ".join(sorted(c for c, t in truth["control_totals"].items() if totals.get(c) != t))
            or "no expected currency"
        )
        + f", {len(set(totals) - set(truth['control_totals']))} unexpected currencies",
    )
    return True


def grade_report(report_path, truth, g):
    try:
        report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        g.check("recon_report", False, f"unreadable report: {e}")
        return
    if not isinstance(report, dict):
        g.check("recon_report", False, f"report is a JSON {type(report).__name__}, not an object")
        return
    g.check(
        "recon_report",
        report == truth["report"],
        "report differs from the reconciliation in: "
        + ", ".join(
            sorted(k for k in set(report) | set(truth["report"]) if report.get(k) != truth["report"].get(k))
        ),
    )


class SandboxError(RuntimeError):
    pass


def _as_sandbox():
    return {"user": SANDBOX_UID, "group": SANDBOX_UID, "extra_groups": []}


def _sandbox_alive():
    """Is any process of the sandbox user still running? (Linux /proc)"""
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            text = (d / "status").read_text()
        except OSError:
            continue  # it ended while we looked
        status = dict(line.split(":", 1) for line in text.splitlines() if ":" in line)
        if str(SANDBOX_UID) not in status["Uid"].split():
            continue
        # a zombie is dead, unless only its main thread ended and others still run
        if status["State"].split()[0] not in "ZX" or int(status["Threads"]) > 1:
            return True
    return False


def kill_sandbox(timeout=10.0):
    """Kill every process of the sandbox user, including any that left the process group."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            # kill(-1) signals all of the user's processes at once, so none can fork away from it
            subprocess.run(
                [sys.executable, "-I", "-c", "import os; os.kill(-1, 9)"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                **_as_sandbox(),
            )
        except subprocess.TimeoutExpired:
            pass
        if not _sandbox_alive():
            return
        if time.monotonic() > deadline:
            raise SandboxError("processes of the agent's script could not be killed")
        time.sleep(0.02)


def isolation_problem(tests_dir):
    """Close tests_dir to the sandbox user, then prove it. Returns why isolation is not in force, or None."""
    if os.name != "posix" or os.geteuid() != 0:
        return "the verifier must run as root on Linux"
    os.chmod(tests_dir, 0o700)
    probe = (
        "import sys\n"
        "for p in sys.argv[1:]:\n"
        "    try: open(p, 'rb')\n"
        "    except PermissionError: continue\n"
        "    sys.exit(1)\n"
    )
    files = [str(Path(tests_dir) / f) for f in ("truth.json", "hidden/truth.json", "hidden/legacy.db")]
    r = subprocess.run([sys.executable, "-I", "-c", probe, *files], cwd="/", **_as_sandbox())
    return None if r.returncode == 0 else "the sandbox user can read the answer key"


def _exception_name(log):
    """The built-in exception a traceback ends with. Nothing else the script printed may be logged."""
    log.seek(max(0, log.seek(0, os.SEEK_END) - 4096))
    last = (log.read().decode(errors="replace").strip().splitlines() or [""])[-1]
    name = last.split(":", 1)[0].strip()
    kind = getattr(builtins, name, None)
    return f" ({name})" if isinstance(kind, type) and issubclass(kind, BaseException) else ""


def rerun_on_hidden(migrate_py, hidden_dir, g, isolate=False):
    if not Path(migrate_py).is_file():
        g.check("rerun_generalizes", False, f"{migrate_py} not found")
        return
    hidden_truth = json.loads((Path(hidden_dir) / "truth.json").read_text(encoding="utf-8"))
    outer = Path(tempfile.mkdtemp(prefix="cb_rerun_"))
    try:
        work = outer / "run"
        work.mkdir()
        _rerun_in(work, migrate_py, hidden_dir, hidden_truth, g, isolate)
    except SandboxError as e:
        g.check("rerun_generalizes", False, str(e))
    finally:
        # the work dir holds the hidden extract: never leave it behind
        shutil.rmtree(outer, ignore_errors=True)


def _rerun_in(work, migrate_py, hidden_dir, hidden_truth, g, isolate):
    shutil.copy(Path(hidden_dir) / "legacy.db", work / "legacy.db")
    script = work / "migrate.py"
    shutil.copy(migrate_py, script)
    kwargs = {"start_new_session": True} if os.name == "posix" else {}
    if isolate:
        # the script owns its work dir, not the parent, so it cannot swap the dir for a link
        os.chmod(work.parent, 0o711)
        for path in (work, work / "legacy.db", script):
            os.chown(path, SANDBOX_UID, SANDBOX_UID)
        kwargs.update(_as_sandbox())
    # output goes to a file: held in memory, a flood of it could take the verifier down
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(
            [
                sys.executable,
                str(script),
                "--source",
                str(work / "legacy.db"),
                "--target",
                str(work / "target.db"),
            ],
            cwd=work,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            env={"PATH": os.environ.get("PATH", ""), "HOME": str(work)},
            **kwargs,
        )
        try:
            code = proc.wait(timeout=RERUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            code = None
        finally:
            _stop(proc, isolate)
        failure = None
        if code is None:
            failure = f"timed out after {RERUN_TIMEOUT:g} s"
        elif code != 0:
            failure = f"exited {code}{_exception_name(log)}"
    if failure:
        g.check("rerun_generalizes", False, f"migrate.py {failure}")
        return
    if (work / "target.db").is_symlink():
        g.check("rerun_generalizes", False, "migrate.py made target.db a link")
        return
    sub = Grader()
    print("  -- rerun on hidden variant --")
    grade_target(work / "target.db", hidden_truth, sub, prefix="hidden.")
    failed = [k for k, ok in sub.checks.items() if not ok]
    g.metrics["hidden.item_accuracy"] = sub.metrics.get("hidden.item_accuracy", 0.0)
    g.check("rerun_generalizes", not failed, f"failed on hidden variant: {failed}")


def _stop(proc, isolate):
    """End the script and whatever it left running."""
    if isolate:
        kill_sandbox()
    elif os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    if proc.poll() is None:
        proc.kill()
    proc.wait()


def clear_rewards(logs):
    """Harbor also accepts reward.txt, so remove every reward file the script may have planted."""
    for path in logs.glob("reward*"):
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-dir", default="/app")
    ap.add_argument("--tests-dir", default="/tests")
    ap.add_argument("--logs-dir", default="/logs/verifier")
    ap.add_argument("--isolate", action="store_true", help="run migrate.py as an unprivileged user")
    ap.add_argument("--kill-sandbox", action="store_true", help="only end what the rerun left running")
    a = ap.parse_args()
    if a.kill_sandbox:
        kill_sandbox()
        return
    app, tests, logs = Path(a.app_dir), Path(a.tests_dir), Path(a.logs_dir)

    if a.isolate and (problem := isolation_problem(tests)):
        print(f"not graded: {problem}")
        sys.exit(EXIT_NOT_ISOLATED)

    truth = json.loads((tests / "truth.json").read_text(encoding="utf-8"))
    g = Grader()
    grade_target(app / "target.db", truth, g)
    grade_report(app / "recon_report.json", truth, g)
    rerun_on_hidden(app / "migrate.py", tests / "hidden", g, a.isolate)

    names = [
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
    results = {n: int(g.checks.get(n, False)) for n in names}
    passed = sum(results.values())
    reward = {
        "reward": int(passed == len(names)),
        "checks_passed": round(passed / len(names), 4),
        **results,
        **g.metrics,
    }
    # written last, after the agent's script has run and all its processes are dead
    logs.mkdir(parents=True, exist_ok=True)
    clear_rewards(logs)
    (logs / "reward.json").write_text(json.dumps(reward, indent=2), encoding="utf-8")
    print(json.dumps(reward, indent=2))


if __name__ == "__main__":
    main()
