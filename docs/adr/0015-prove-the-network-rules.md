# ADR-0015: Prove the network rules before trusting them

Status: accepted, 2026-12-22

## Context

A model result counts only if the agent could reach nothing but its model (ADR-0011 §4). Harbor enforces that with a proxy next to the container, and until now the build setting alone was taken as proof. Reading and testing the proxy showed:

- It exempts its own packets by a fixed mark. A process allowed to set that mark walks past the allowlist: shown on a local copy of the proxy. Newer kernels let any process with `NET_RAW`, a Docker default, set it: confirmed on kernel 7.0 (GitHub runner, 2026-12-22), not possible on 5.15. `egress_check.py` reports which kind the kernel at hand is.
- A false TLS or HTTP host name gains nothing: the proxy connects to the claimed host.
- DNS lookups are answered in every mode, including `no-network`.

## Decision

- Tasks built with a model-only agent network drop `NET_RAW` from the agent container (`environment/docker-compose.yaml`). The export treats a run on a task without it as not model-only, so it cannot be published.
- `scripts/egress_check.py` runs a scripted agent through Harbor that tries every known way out: with the network open as a control, under the allowlist, and from the no-network verifier. It must pass on any engine before model runs there count.
- A self-hosted model server sits on its own Docker network, and Harbor's proxy joins it (`[egress] docker_network` in the manifest; `plan` writes the compose overlay). Allowing the Docker host's address instead would open every port of the workstation.
- `plan` also raises that proxy's read timeout from 15 s to an hour. The default drops a plain-HTTP request that has no reply after 15 s and the agent's client retries, so a slow model loses its long answers without any error in the result. HTTPS connections, which paid APIs use, are not affected (both measured).
- It has its own workflow (`egress.yml`), because it depends on outside servers.

## Consequences

- First real pass: GitHub's `ubuntu-latest`, 2026-12-22. Every route closed except DNS lookups, for the agent and the verifier. IPv6 was not available there, so that route is untested.
- An engine that cannot enforce the rules, such as Docker Desktop on WSL kernel 5.15, fails the check. After an update to WSL 3.0.5 (kernel 6.18) the same workstation passes.
- DNS remains a narrow channel. Using it needs a server set up to answer, which no public copy of this repository provides; the check reports it and does not fail on it.
- The publication conditions do not record that the check passed on the engine used; that stays a manual step for now.
