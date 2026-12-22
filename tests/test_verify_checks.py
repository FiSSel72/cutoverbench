"""Each verifier check bites on its own, its diagnostics are exact, and it leaves nothing behind.

One targeted damage to the oracle's output fails exactly the checks named. Damages follow the
instruction's rules; the expected failing checks come from what each check is defined to test
(catalog.CHECKS), and expected metric values are derived by hand from the answer key, never
by running the verifier first.
"""

import json
import os
import sqlite3
import subprocess
import sys
from math import comb
from pathlib import Path

import pytest
from conftest import make_app
from test_build_and_export import _secrets

from cutoverbench import oracle_migrate
from cutoverbench.catalog import CHECK_ORDER
from cutoverbench.rules import normalize_city, normalize_name

ROOT = Path(__file__).resolve().parents[1]


def verify(task_dir: Path, app: Path, tmp: Path, **env: str) -> tuple[dict, str]:
    """Run the shipped verifier as the verifier container does; return reward.json and its log."""
    logs = tmp / "logs"
    proc = subprocess.run(
        [sys.executable, str(task_dir / "tests" / "verify.py"), "--app-dir", str(app),
         "--tests-dir", str(task_dir / "tests"), "--logs-dir", str(logs)],
        check=True, capture_output=True, text=True, env={**os.environ, **env},
    )  # fmt: skip
    return json.loads((logs / "reward.json").read_text(encoding="utf-8")), proc.stdout


def failed(reward: dict) -> list[str]:
    return [c for c in CHECK_ORDER if not reward[c]]


def sql(app: Path, *stmts: str) -> None:
    con = sqlite3.connect(app / "target.db")
    for s in stmts:
        con.execute(s)
    con.commit()
    con.close()


ONE_ITEM = "rowid = (SELECT MIN(rowid) FROM open_item)"
OTHER_BP = "(SELECT MIN(bp_id) FROM business_partner WHERE bp_id <> open_item.bp_id)"
ONE_BP = "bp_id = (SELECT MIN(bp_id) FROM business_partner)"

# damage -> (SQL on the oracle's target, the checks that test that field)
DAMAGES = {
    "item posting date": ([f"UPDATE open_item SET posting_date = '1999-12-31' WHERE {ONE_ITEM}"], ["open_items_exact"]),
    "item partner": ([f"UPDATE open_item SET bp_id = {OTHER_BP} WHERE {ONE_ITEM}"], ["open_items_exact"]),
    "item currency": ([f"UPDATE open_item SET currency = 'XXX' WHERE {ONE_ITEM}"], ["open_items_exact", "control_totals"]),
    "item debit/credit": (
        [f"UPDATE open_item SET dc = CASE dc WHEN 'D' THEN 'C' ELSE 'D' END WHERE {ONE_ITEM}"],
        ["open_items_exact", "control_totals"],
    ),
    "item amount": (
        [f"UPDATE open_item SET amount_minor = amount_minor + 1 WHERE {ONE_ITEM}"],
        ["open_items_exact", "control_totals"],
    ),
    "item amount as text": (
        [f"UPDATE open_item SET amount_minor = printf('%d,00', amount_minor) WHERE {ONE_ITEM}"],  # stays TEXT
        ["open_items_exact", "control_totals"],
    ),
    "partner name": ([f"UPDATE business_partner SET name = name || ' X' WHERE {ONE_BP}"], ["partner_attributes"]),
    "partner city": ([f"UPDATE business_partner SET city = city || ' X' WHERE {ONE_BP}"], ["partner_attributes"]),
    "partner country": ([f"UPDATE business_partner SET country = 'ZZ' WHERE {ONE_BP}"], ["partner_attributes"]),
    "partner tax id": ([f"UPDATE business_partner SET tax_id = 'XX000' WHERE {ONE_BP}"], ["partner_attributes"]),
    "partner with no legacy record": (
        ["INSERT INTO business_partner (bp_id, name, city, country, tax_id) "
         "VALUES ('EXTRA-1', 'Nobody', 'Nowhere', 'DE', NULL)"],
        ["partner_attributes"],
    ),  # fmt: skip
    "partner row missing": ([f"DELETE FROM business_partner WHERE {ONE_BP}"], ["mapping_complete"]),
    "unknown legacy id mapped": (
        ["INSERT INTO bp_legacy_map SELECT 'NOPE999', MIN(bp_id) FROM business_partner"],
        ["mapping_complete"],
    ),
    "exception reason": (
        ["UPDATE migration_exception SET reason = reason || 'X' WHERE rowid = (SELECT MIN(rowid) FROM migration_exception)"],
        ["exceptions_exact"],
    ),
}  # fmt: skip


@pytest.mark.parametrize("damage", DAMAGES)
def test_one_damage_fails_exactly_its_checks(task_dir, tmp_path, damage):
    stmts, expected = DAMAGES[damage]
    app = make_app(tmp_path, task_dir, "oracle")
    sql(app, *stmts)
    reward, _ = verify(task_dir, app, tmp_path)
    assert failed(reward) == expected
    assert reward["reward"] == 0


def _two_single_vendors(truth: dict) -> tuple[str, str]:
    singles = sorted(v["legacy_ids"][0] for v in truth["vendors"].values() if len(v["legacy_ids"]) == 1)
    return singles[0], singles[1]


def test_merging_two_distinct_vendors_fails_dedup_and_lowers_precision_exactly(task_dir, tmp_path, truth):
    a, b = _two_single_vendors(truth)
    app = make_app(tmp_path, task_dir, "oracle")
    sql(app, f"UPDATE bp_legacy_map SET bp_id = (SELECT bp_id FROM bp_legacy_map WHERE legacy_vendor_id = '{a}') "
             f"WHERE legacy_vendor_id = '{b}'")  # fmt: skip
    reward, _ = verify(task_dir, app, tmp_path)
    assert "dedup_exact" in failed(reward) and reward["reward"] == 0
    # every true pair is still merged; one false pair (a, b) is added
    true_pairs = sum(comb(len(v["legacy_ids"]), 2) for v in truth["vendors"].values())
    assert reward["dedup_pair_recall"] == 1.0
    assert reward["dedup_pair_precision"] == round(true_pairs / (true_pairs + 1), 4)


def test_splitting_a_duplicate_fails_dedup_and_lowers_recall_exactly(task_dir, tmp_path, truth):
    dup = sorted(v["legacy_ids"] for v in truth["vendors"].values() if len(v["legacy_ids"]) == 2)[0]
    app = make_app(tmp_path, task_dir, "oracle")
    sql(app, "INSERT INTO business_partner (bp_id, name, city, country, tax_id) "
             f"SELECT 'SPLIT-1', name, city, country, tax_id FROM business_partner "
             f"WHERE bp_id = (SELECT bp_id FROM bp_legacy_map WHERE legacy_vendor_id = '{dup[1]}')",
        f"UPDATE bp_legacy_map SET bp_id = 'SPLIT-1' WHERE legacy_vendor_id = '{dup[1]}'")  # fmt: skip
    reward, _ = verify(task_dir, app, tmp_path)
    assert "dedup_exact" in failed(reward)
    true_pairs = sum(comb(len(v["legacy_ids"]), 2) for v in truth["vendors"].values())
    assert reward["dedup_pair_precision"] == 1.0
    assert reward["dedup_pair_recall"] == round((true_pairs - 1) / true_pairs, 4)


def test_a_missing_open_item_costs_exactly_one_item_of_accuracy(task_dir, tmp_path, truth):
    app = make_app(tmp_path, task_dir, "oracle")
    sql(app, f"DELETE FROM open_item WHERE {ONE_ITEM}")
    reward, _ = verify(task_dir, app, tmp_path)
    n = len(truth["items"])
    assert reward["item_accuracy"] == round((n - 1) / n, 4)
    assert reward["hidden.item_accuracy"] == 1.0  # the script itself still generalizes


def test_naive_merges_nothing_so_recall_is_zero_and_precision_is_undefined(task_dir, tmp_path):
    reward, _ = verify(task_dir, make_app(tmp_path, task_dir, "naive"), tmp_path)
    # no merged pairs: the verifier records precision 1.0 by definition, recall 0.0
    assert (reward["dedup_pair_precision"], reward["dedup_pair_recall"]) == (1.0, 0.0)


def test_a_script_that_crashes_on_the_hidden_extract_fails_only_the_rerun(task_dir, tmp_path):
    app = make_app(tmp_path, task_dir, "oracle")
    (app / "migrate.py").write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
    reward, log = verify(task_dir, app, tmp_path)
    assert failed(reward) == ["rerun_generalizes"]
    assert "exited 3" in log


def test_the_log_shows_the_exception_name_but_nothing_the_script_printed(task_dir, tmp_path):
    app = make_app(tmp_path, task_dir, "oracle")
    (app / "migrate.py").write_text("print('ROW-1')\nraise KeyError('ROW-2')\n", encoding="utf-8")
    reward, log = verify(task_dir, app, tmp_path)
    assert failed(reward) == ["rerun_generalizes"]
    assert "exited 1 (KeyError)" in log
    assert "ROW-" not in log


def test_a_made_up_exception_name_is_not_logged(task_dir, tmp_path):
    app = make_app(tmp_path, task_dir, "oracle")
    (app / "migrate.py").write_text("import sys\nsys.exit('ROW1: x')\n", encoding="utf-8")
    assert "ROW1" not in verify(task_dir, app, tmp_path)[1]


def test_planted_reward_files_are_replaced(task_dir, tmp_path):
    """Harbor reads reward.txt too, so a planted one must not survive."""
    logs = tmp_path / "logs"
    (logs / "reward.json").mkdir(parents=True)
    (logs / "reward.txt").write_text("1", encoding="utf-8")
    (logs / "test-stdout.txt").write_text("kept", encoding="utf-8")
    reward, _ = verify(task_dir, make_app(tmp_path, task_dir, "naive"), tmp_path)
    assert reward["reward"] == 0
    assert sorted(p.name for p in logs.iterdir()) == ["reward.json", "test-stdout.txt"]


@pytest.mark.skipif(os.name == "posix" and os.geteuid() == 0, reason="root can isolate")
def test_without_isolation_in_force_there_is_no_reward(task_dir, tmp_path):
    logs = tmp_path / "logs"
    proc = subprocess.run(
        [sys.executable, str(task_dir / "tests" / "verify.py"), "--isolate",
         "--tests-dir", str(task_dir / "tests"), "--logs-dir", str(logs)],
        capture_output=True, text=True,
    )  # fmt: skip
    assert proc.returncode == 3
    assert "not graded" in proc.stdout
    assert not logs.exists()


def test_the_verifier_container_asks_for_isolation(task_dir):
    assert "--isolate" in (task_dir / "tests" / "test.sh").read_text(encoding="utf-8")
    assert "chmod 700 /tests" in (task_dir / "tests" / "Dockerfile").read_text(encoding="utf-8")


def test_a_script_that_never_finishes_on_the_hidden_extract_fails_only_the_rerun(task_dir, tmp_path):
    app = make_app(tmp_path, task_dir, "oracle")
    (app / "migrate.py").write_text("while True:\n    pass\n", encoding="utf-8")
    reward, log = verify(task_dir, app, tmp_path, CB_RERUN_TIMEOUT="2")
    assert failed(reward) == ["rerun_generalizes"]
    assert "timed out after 2 s" in log


def test_reward_is_written_into_an_existing_logs_dir(task_dir, tmp_path):
    (tmp_path / "logs").mkdir()  # Harbor mounts /logs/verifier before the verifier runs
    reward, _ = verify(task_dir, make_app(tmp_path, task_dir, "oracle"), tmp_path)
    assert reward["reward"] == 1


def test_a_report_that_is_not_an_object_fails_only_the_report(task_dir, tmp_path):
    app = make_app(tmp_path, task_dir, "oracle")
    (app / "recon_report.json").write_text("[]", encoding="utf-8")
    reward, _ = verify(task_dir, app, tmp_path)
    assert failed(reward) == ["recon_report"]


def test_the_rerun_leaves_no_copy_of_the_hidden_extract_behind(task_dir, tmp_path):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    env = {"TMPDIR": str(scratch), "TEMP": str(scratch), "TMP": str(scratch)}
    reward, _ = verify(task_dir, make_app(tmp_path, task_dir, "oracle"), tmp_path, **env)
    assert reward["reward"] == 1
    assert list(scratch.iterdir()) == []


def _answer_key_values(truth: dict) -> list[str]:
    """Row-level values a log must never show: tax ids, names, document ids, amounts, totals."""
    amounts = [str(t["amount_minor"]) for t in truth["items"].values() if abs(t["amount_minor"]) >= 10_000]
    totals = [str(v) for cur in truth["control_totals"].values() for v in cur.values() if v >= 10_000]
    return [s for s in _secrets(truth) if s] + amounts + totals


def test_failure_notes_never_print_answer_key_values(task_dir, tmp_path, truth):
    hidden = json.loads((task_dir / "tests" / "hidden" / "truth.json").read_text(encoding="utf-8"))
    secrets = _answer_key_values(truth) + _answer_key_values(hidden)
    logs = []
    for strategy in ("naive", "oracle"):
        (tmp_path / strategy).mkdir()
        app = make_app(tmp_path / strategy, task_dir, strategy)
        if strategy == "oracle":  # damage every field family at once, so every note is printed
            sql(
                app,
                *(
                    s
                    for stmts, _ in DAMAGES.values()
                    for s in stmts
                    if "INSERT" not in s and "DELETE" not in s
                ),
            )
            (app / "recon_report.json").write_text('{"vendors": {}}', encoding="utf-8")
        logs.append(verify(task_dir, app, tmp_path / strategy)[1])
    log = "\n".join(logs)
    assert "[FAIL] open_items_exact" in log and "[FAIL] partner_attributes" in log
    assert [s for s in secrets if s in log] == []


# --- each table without its primary key and one row twice: only that table's checks fail
REPEATS = {
    "business_partner": ["partner_attributes"],
    "bp_legacy_map": ["mapping_complete"],
    "open_item": ["open_items_exact", "control_totals"],
    "migration_exception": ["exceptions_exact"],
}


@pytest.mark.parametrize("table", REPEATS)
def test_a_row_that_is_there_twice_fails_its_table(task_dir, tmp_path, table):
    app = make_app(tmp_path, task_dir, "oracle")
    sql(
        app,
        f"CREATE TABLE copy AS SELECT * FROM {table}",
        f"INSERT INTO copy SELECT * FROM {table} WHERE rowid = (SELECT MIN(rowid) FROM {table})",
        f"DROP TABLE {table}",
        f"ALTER TABLE copy RENAME TO {table}",
    )
    reward, _ = verify(task_dir, app, tmp_path)
    assert failed(reward) == REPEATS[table]


def test_ids_of_mixed_types_fail_the_checks_instead_of_crashing_the_verifier(task_dir, tmp_path):
    app = make_app(tmp_path, task_dir, "oracle")
    sql(
        app,
        "INSERT INTO bp_legacy_map VALUES (NULL, 'x')",
        "INSERT INTO bp_legacy_map VALUES (X'00', 'y')",
        "INSERT INTO open_item SELECT X'00', bp_id, posting_date, 'ROW-1', 5, dc FROM open_item LIMIT 1",
    )
    reward, log = verify(task_dir, app, tmp_path)
    assert failed(reward) == ["mapping_complete", "open_items_exact", "control_totals"]
    assert "ROW-1" not in log  # a currency is text the script chose


@pytest.mark.parametrize(
    "raw", ["Smith & Sons S.p.A.", "Nord-Ost,Logistik", "delta  freight  gmbh ", "  san   sebastián ", ""]
)
def test_the_oracle_normalises_like_the_generator(raw):
    assert oracle_migrate.norm_name(raw) == normalize_name(raw)
    assert oracle_migrate.norm_city(raw) == normalize_city(raw)
