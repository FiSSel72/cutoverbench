import argparse
from pathlib import Path

from .build import build_all
from .export import export


def main() -> None:
    ap = argparse.ArgumentParser(prog="cutoverbench")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="render Harbor task directories")
    b.add_argument("--out", default="tasks")
    b.add_argument(
        "--verifier-network",
        choices=["no-network", "public"],
        default="no-network",
        help="use 'public' only on engines that cannot enforce no-network (Docker Desktop)",
    )
    e = sub.add_parser("export", help="export Harbor results to JSON for the dashboard")
    e.add_argument("--jobs", default="jobs")
    e.add_argument("--tasks", default="tasks")
    e.add_argument("--out", default="web/data/results.json")
    e.add_argument("--selftest", help="summary written by scripts/selftest.py --json")
    a = ap.parse_args()
    if a.cmd == "build":
        for d in build_all(Path(a.out), a.verifier_network):
            print(f"built {d}")
    elif a.cmd == "export":
        data = export(Path(a.jobs), Path(a.tasks), Path(a.out), Path(a.selftest) if a.selftest else None)
        print(f"exported {len(data['tasks'])} tasks, {len(data['runs'])} runs -> {a.out}")


if __name__ == "__main__":
    main()
