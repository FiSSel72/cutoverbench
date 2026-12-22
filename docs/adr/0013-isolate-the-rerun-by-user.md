# ADR-0013: Rerun the agent's script as an unprivileged user

Status: accepted, 2026-12-22

## Context

`rerun_generalizes` executes the agent's `migrate.py` in the verifier container, which also holds both answer keys and the reward file. The script ran as root. Two attacks scored reward 1 in Harbor: building the target from `/tests/hidden/truth.json`, and a detached process that left the process group and rewrote `reward.json`. A third printed answer-key totals into the verifier log. The self-test ran `verify.py` as a plain local process, so it could not see any of this.

## Decision

- In the container `verify.py --isolate` runs the script as uid 64001, which owns only its work folder. `/tests` is mode 700 and owned by root.
- Before grading, the verifier tries to open the answer keys as that user. If it can, or the verifier is not root, it exits with code 3 and `test.sh` writes no reward: Harbor records an error, not a grade.
- After the script ends or times out, every process of that user is killed until none is left. The verifier then removes all `reward*` files and writes its own. Harbor makes the log folder world-writable, so file permissions cannot protect the reward.
- If the verifier itself dies, `test.sh` does the same kill and clean-up, then writes reward 0.
- The script's output goes to a file, and the log shows only its exit code and the name of a built-in exception.
- `scripts/selftest.py --docker` grades every strategy in the task's own verifier image, with the attacks `read_key`, `outlive` and `crash_grader`. CI runs it, and `--json` requires it.

## Alternatives

- **A second container for the rerun.** Stronger, but Harbor gives a task one verifier container, and starting another from inside needs the Docker socket.
- **PID or mount namespaces (`unshare`, `bwrap`).** Need privileges that Docker's default profile denies.

## Consequences

- Verifiers and the kernel are still shared: a container-escape or root exploit defeats this.
- `task_fingerprint` now covers the verifier's Dockerfile and `test.sh`, and the task digest changed, so calibration was rerun.
- The verifier image must run as root on Linux.
