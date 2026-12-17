"""Shared fixtures: one small graded task built once per test session."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from cutoverbench.build import build_task
from cutoverbench.oracle_migrate import migrate

ROOT = Path(__file__).resolve().parents[1]
NAIVE = ROOT / "src" / "cutoverbench" / "baselines" / "naive_migrate.py"


@pytest.fixture(scope="session")
def task_dir(tmp_path_factory) -> Path:
    """The easy-11 release task, built from scratch (no Docker needed)."""
    return build_task(tmp_path_factory.mktemp("tasks"), "easy", 11)


@pytest.fixture(scope="session")
def truth(task_dir) -> dict:
    return json.loads((task_dir / "tests" / "truth.json").read_text(encoding="utf-8"))


def make_app(tmp: Path, task_dir: Path, strategy: str) -> Path:
    """Lay out /app the way an agent would leave it, using a known strategy."""
    app = tmp / f"app-{strategy}"
    app.mkdir()
    legacy = task_dir / "environment" / "legacy.db"
    (app / "legacy.db").write_bytes(legacy.read_bytes())
    if strategy == "oracle":
        script = task_dir / "solution" / "migrate.py"
        (app / "migrate.py").write_bytes(script.read_bytes())
        migrate(str(app / "legacy.db"), str(app / "target.db"), str(app / "recon_report.json"))
    elif strategy == "naive":
        (app / "migrate.py").write_bytes(NAIVE.read_bytes())
        subprocess.run(
            [
                sys.executable,
                str(NAIVE),
                "--source",
                str(app / "legacy.db"),
                "--target",
                str(app / "target.db"),
                "--report",
                str(app / "recon_report.json"),
            ],
            check=True,
        )
    elif strategy != "empty":
        raise ValueError(strategy)
    return app


def run_verifier(task_dir: Path, app: Path, logs: Path) -> dict:
    """Run the shipped verify.py exactly as the verifier container does."""
    subprocess.run(
        [
            sys.executable,
            str(task_dir / "tests" / "verify.py"),
            "--app-dir",
            str(app),
            "--tests-dir",
            str(task_dir / "tests"),
            "--logs-dir",
            str(logs),
        ],
        check=True,
        capture_output=True,
    )
    return json.loads((logs / "reward.json").read_text(encoding="utf-8"))
