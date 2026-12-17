"""The shipped verifier: deterministic, all-or-nothing, and it bites on wrong output."""

import sqlite3

from conftest import make_app, run_verifier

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


def test_oracle_output_passes_every_check(task_dir, tmp_path):
    reward = run_verifier(task_dir, make_app(tmp_path, task_dir, "oracle"), tmp_path / "logs")
    assert reward["reward"] == 1
    assert {c: reward[c] for c in CHECKS} == dict.fromkeys(CHECKS, 1)
    assert reward["checks_passed"] == 1.0


def test_grading_twice_gives_identical_reward(task_dir, tmp_path):
    app = make_app(tmp_path, task_dir, "oracle")
    assert run_verifier(task_dir, app, tmp_path / "l1") == run_verifier(task_dir, app, tmp_path / "l2")


def test_naive_script_fails_and_only_schema_and_mapping_pass(task_dir, tmp_path):
    reward = run_verifier(task_dir, make_app(tmp_path, task_dir, "naive"), tmp_path / "logs")
    assert reward["reward"] == 0
    assert [c for c in CHECKS if reward[c]] == ["schema", "mapping_complete"]


def test_missing_output_scores_zero_on_every_check(task_dir, tmp_path):
    reward = run_verifier(task_dir, make_app(tmp_path, task_dir, "empty"), tmp_path / "logs")
    assert reward["reward"] == 0
    assert sum(reward[c] for c in CHECKS) == 0


def test_one_missing_open_item_fails_the_task(task_dir, tmp_path):
    app = make_app(tmp_path, task_dir, "oracle")
    con = sqlite3.connect(app / "target.db")
    con.execute("DELETE FROM open_item WHERE rowid = (SELECT MIN(rowid) FROM open_item)")
    con.commit()
    con.close()
    reward = run_verifier(task_dir, app, tmp_path / "logs")
    assert reward["open_items_exact"] == 0
    assert reward["reward"] == 0


def test_reward_file_lists_checks_in_verifier_order(task_dir, tmp_path):
    reward = run_verifier(task_dir, make_app(tmp_path, task_dir, "oracle"), tmp_path / "logs")
    assert [k for k in reward if k in CHECKS] == CHECKS
