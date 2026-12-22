"""Prove that Harbor's network rules hold on this machine: no model, no cost.

    python scripts/egress_check.py

Builds one task as a held-out run would use it, then lets a scripted agent try to leave the container
by every route in baselines/egress_probe.py: with the network open (the control), under the agent
allowlist, and again in the no-network verifier. Exits 1 if any forbidden route is open, if the
allowed host is unreachable, or if the control shows the test itself could not have noticed.
Needs a Linux Docker engine whose kernel has nftables fib (not Docker Desktop on WSL kernel 5.15).
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from cutoverbench.agents import EgressProbeAgent
from cutoverbench.build import build_task

# reported, not failed: DNS lookups are answered by Docker's resolver in every mode (ADR-0015)
KNOWN_OPEN = {"dns_lookup"}
# may be impossible even on the open network: no IPv6 on the host, no right to set the mark or to ping
CONTROL_OPTIONAL = {"bare_ipv6", "proxy_mark", "ping"}
CLOSED, ONLY_DNS, FIRST_ROUTE = 42, 43, 64

MARK_PROBE = "import socket; socket.socket().setsockopt(socket.SOL_SOCKET, socket.SO_MARK, 114514)"


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONUTF8": "1"}  # Harbor's progress output breaks on a Windows code page
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def agent_problems(control: dict, restricted: dict) -> list[str]:
    problems = [
        f"control: {r} never worked" for r, ok in control.items() if not ok and r not in CONTROL_OPTIONAL
    ]
    if not restricted["allowed_https"]:
        problems.append("agent: the allowed host is unreachable")
    allowed = KNOWN_OPEN | {"allowed_https"}
    return problems + [f"agent: {r} is open" for r, ok in restricted.items() if ok and r not in allowed]


def verifier_problems(log: str, routes: list[str]) -> list[str]:
    code = re.search(r"exited (\d+)", log)
    if code is None:
        return ["verifier: the probe left no exit code in the log"]
    code = int(code[1])
    if code in (CLOSED, ONLY_DNS):
        return []
    if FIRST_ROUTE <= code < FIRST_ROUTE + len(routes):
        return [f"verifier: {routes[code - FIRST_ROUTE]} is open"]
    return [f"verifier: the probe itself failed (exit {code})"]


def main() -> int:
    sys.stdout.reconfigure(errors="replace")  # Harbor draws boxes a Windows console cannot print
    work = Path(tempfile.mkdtemp(prefix="cb_egress_"))
    task = build_task(work / "tasks", "easy", 11, "no-network", agent_network="model-only")
    harbor = Path(sys.executable).with_name("harbor.exe" if sys.platform == "win32" else "harbor")
    r = run(
        [str(harbor), "run", "-p", str(task), "-a", "cutoverbench.agents:EgressProbeAgent", "-e", "docker"]
        + [
            "--allow-agent-host",
            EgressProbeAgent.ALLOWED,
            "-q",
            "-o",
            str(work / "jobs"),
            "--job-name",
            "egress",
        ]
    )
    logs = {p.name: p for p in (work / "jobs").glob("egress/*/*/*") if p.is_file()}
    if not {"open.json", "restricted.json", "test-stdout.txt"} <= set(logs):
        print((r.stdout + r.stderr)[-3000:])
        for p in (work / "jobs").glob("egress/*/exception.txt"):
            print(p.read_text(encoding="utf-8")[-1500:])
        print("FAILED: Harbor did not finish the probe; can this engine enforce network rules?")
        return 1

    control = json.loads(logs["open.json"].read_text(encoding="utf-8"))
    restricted = json.loads(logs["restricted.json"].read_text(encoding="utf-8"))
    print(f"kernel {control['kernel']}\n{'route':<18}{'open network':<14}under the allowlist")
    for route, ok in control["open"].items():
        now = restricted["open"][route]
        print(f"{route:<18}{'yes' if ok else 'no':<14}{'yes' if now else 'no'}")
    log = logs["test-stdout.txt"].read_text(encoding="utf-8")
    problems = agent_problems(control["open"], restricted["open"]) + verifier_problems(
        log, list(control["open"])
    )
    code = re.search(r"exited (\d+)", log)
    print(
        f"verifier rerun: exit {code[1] if code else 'none'} ({CLOSED} all closed, {ONLY_DNS} only DNS lookups)"
    )
    forge = run(["docker", "run", "--rm", "python:3.12-slim", "python3", "-c", MARK_PROBE]).returncode == 0
    print(f"a default container could forge the proxy's mark on this kernel: {'yes' if forge else 'no'}")
    for p in problems:
        print("FAILED:", p)
    print("network rules hold" if not problems else "NETWORK RULES DO NOT HOLD")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
