import argparse
from pathlib import Path

from .build import build_all, build_heldout, new_heldout
from .export import export
from .runs import plan


def main() -> None:
    ap = argparse.ArgumentParser(prog="cutoverbench")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="render Harbor task directories")
    b.add_argument("--out", default="tasks")
    b.add_argument(
        "--verifier-network",
        choices=["no-network", "public"],
        default="no-network",
        help="use 'public' only on engines that cannot enforce no-network (see egress_check.py)",
    )
    b.add_argument("--heldout", help="held-out seed file (outside the repository); builds the held-out split")
    b.add_argument(
        "--agent-network",
        choices=["open", "model-only"],
        help="agent phase network; default model-only for --heldout, open otherwise",
    )
    h = sub.add_parser("heldout-new", help="draw held-out seeds into a new file outside the repository")
    h.add_argument("file")
    h.add_argument("--per-tier", type=int, default=2)
    p = sub.add_parser("plan", help="check a run manifest and write the Harbor job config")
    p.add_argument("manifest")
    p.add_argument("--tasks", required=True)
    p.add_argument("--job", required=True)
    p.add_argument("--jobs", default="jobs")
    p.add_argument("-k", type=int, default=3, help="trials per task")
    p.add_argument(
        "--probe-url", help="the model server as this machine sees it, if base_url is container-only"
    )
    e = sub.add_parser("export", help="export Harbor results to JSON for the dashboard")
    e.add_argument("--jobs", default="jobs")
    e.add_argument("--tasks", default="tasks")
    e.add_argument("--out", default="web/data/results.json")
    e.add_argument("--selftest", help="summary written by scripts/selftest.py --json")
    e.add_argument("--preview", action="store_true", help="allow unpublishable runs; never under web/")
    a = ap.parse_args()
    if a.cmd == "build":
        if a.heldout:
            dirs = build_heldout(
                Path(a.heldout), Path(a.out), a.verifier_network, a.agent_network or "model-only"
            )
        else:
            dirs = build_all(Path(a.out), a.verifier_network, a.agent_network or "open")
        for d in dirs:
            print(f"built {d}")
    elif a.cmd == "heldout-new":
        data = new_heldout(Path(a.file), a.per_tier)
        print(f"wrote {len(data['tasks'])} held-out seeds to {a.file}; back it up privately, never commit it")
    elif a.cmd == "plan":
        print(plan(Path(a.manifest), Path(a.tasks), a.job, Path(a.jobs), a.k, probe_url=a.probe_url))
    elif a.cmd == "export":
        data = export(
            Path(a.jobs),
            Path(a.tasks),
            Path(a.out),
            Path(a.selftest) if a.selftest else None,
            preview=a.preview,
        )
        print(f"exported {len(data['tasks'])} tasks, {len(data['runs'])} runs -> {a.out}")


if __name__ == "__main__":
    main()
