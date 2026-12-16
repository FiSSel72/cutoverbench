import argparse
from pathlib import Path

from .build import build_all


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
    a = ap.parse_args()
    if a.cmd == "build":
        for d in build_all(Path(a.out), a.verifier_network):
            print(f"built {d}")


if __name__ == "__main__":
    main()
