# ADR-0011: Self-hosted models through vLLM, run manifests and publication conditions

Status: accepted · 2026-12-17 (open questions answered in architecture §15a) · §7 amended 2026-12-22 by [ADR-0015](0015-prove-the-network-rules.md)

## Context

Phase 2 adds model baselines. Besides paid APIs, the user wants open-weight models served by vLLM. A spike (`_workspace/items/03_vllm-spike/report.md`) ran Qwen3-8B-AWQ on vLLM 0.35.0 (Docker Desktop, RTX 5080 16 GB) through Harbor 0.28 and mini-swe-agent with `--base-url http://host.docker.internal:8000/v1 --api-format openai_chat_completions`. The pipeline worked; the model scored 0. The spike surfaced facts the export and the publication rule (architecture §15) do not yet handle:

- Harbor's `result.json` names the model by the **served alias** (`model_info.name = "qwen3-8b-awq"`, `provider = "vllm"`). The alias is chosen on the command line; it says nothing about repository, revision or quantization. The export reads only the name, so two servings of one alias share an agent key.
- Harbor reports `agent_result.cost_usd = 0.0` for the vLLM run (the per-model `cost_usd` is `null`). The current export would publish `$0.00`.
- Sampling was not pinned: the model's `generation_config` set temperature 0.6, top_p 0.95, top_k 20.
- The agent install fetched uv and mini-swe-agent from the internet (PyPI, astral.sh; the uv installer also downloads from GitHub releases) during setup.
- Docker Desktop's VM kernel lacks nftables `fib inet`. Harbor then rejects `no-network` and `allowlist` policies, so neither the verifier isolation nor the agent egress allowlist can be enforced on this machine.
- 16 GB of VRAM holds about 8B–14B parameters at 4-bit with a 32k context. Larger open models need a rented GPU.

Harbor 0.28 already has what the allowlist needs: a task's `[environment]` network baseline (setup), an `[agent]` phase policy (`network_mode = "allowlist"`, `allowed_hosts`) that applies during `agent.run()` only, run-specific `--allow-agent-host` (agent `extra_allowed_hosts`), and `-c` to run from a JobConfig JSON file. Environments that cannot enforce a policy refuse to start the trial.

## Decision

### 1. Every model run starts from a committed run manifest

`runs/<key>.toml` in the repository, read with stdlib `tomllib`. One file per compared agent configuration; no secrets (only the name of the key's environment variable).

```toml
key = "mini-swe-agent--qwen3-14b-awq--vllm-rtx5080"   # agent key, URL-safe, stable
display_name = "mini-swe-agent · Qwen3-14B (AWQ 4-bit, self-hosted)"

[agent]
name = "mini-swe-agent"
version = "2.4.6"                    # pinned; also checked against agent_info.version
kwargs = { }                         # passed as --ak

[model]
id = "Qwen/Qwen3-14B-AWQ"            # canonical id, shown on the site
access = "self-hosted"               # "api" | "self-hosted"
provider = "vllm"                    # "anthropic", "openai", "vllm", ...
api_format = "openai_chat_completions"
api_key_env = "VLLM_API_KEY"
base_url = "http://172.30.0.10:8000/v1"   # vLLM on a dedicated Docker network; never exported
served_name = "qwen3-14b-awq"

[sampling]                           # required; the run is refused without it
temperature = 0.6
top_p = 0.95
top_k = 20
max_tokens = 8192
reasoning = false

[serving]                            # self-hosted only
engine = "vllm"
engine_version = "0.35.0"
image = "vllm/vllm-openai@sha256:626d4b15…"
revision = "<40-char commit of the model repo>"
quantization = "awq-4bit"
kv_cache_dtype = "fp8"
max_model_len = 32768
tool_call_parser = "hermes"
hardware = { gpu = "RTX 5080", count = 1, vram_gb = 16 }

[egress]
agent_hosts = ["172.30.0.10"]               # model host only, during agent.run()
setup_hosts = []                             # empty when the agent is pre-baked
```

`cutoverbench plan runs/<key>.toml --tasks <dir> --job <name>` (new, stdlib) validates the manifest, and for self-hosted models queries the server (`GET /version`, `GET /v1/models`) and refuses to continue if the engine version, served name or `max_model_len` differ from the manifest. It writes two files next to the job: `jobs/<job>.harbor.json` (a Harbor JobConfig: agent, model, base URL, API format, sampling kwargs, `extra_allowed_hosts`) and `jobs/<job>.cutoverbench.json` (the manifest snapshot plus the probe results and a hash of the manifest file). It prints one command, `harbor run -c jobs/<job>.harbor.json`. The package never starts Docker, vLLM or Harbor itself.

Sampling is pinned for self-hosted models (vLLM `--generation-config vllm` plus the manifest's values passed through the agent's model kwargs) and recorded for paid models as whatever the agent sends. Runs are not bit-reproducible on either path; reproducibility means the same manifest, k ≥ 3 trials and an interval.

### 2. Model identity comes from the manifest, not from Harbor's alias

The export joins each job to its snapshot. A model run without a snapshot is exported with `serving: null` and can never be published (rule 4). The agent key and display name come from the manifest. The same weights at another quantization, engine or GPU are a different agent key, because they are a different system under test.

### 3. Additive and breaking schema changes (schema v2)

| Where | Field | Meaning |
|---|---|---|
| `Agent` | `serving: Serving \| null` | `null` for scripted agents. `Serving = { access: "api" \| "self-hosted", provider, model_id, revision \| null, engine \| null, engine_version \| null, quantization \| null, max_model_len \| null, hardware: {gpu, count, vram_gb} \| null, sampling: {temperature, top_p, top_k, max_tokens, reasoning} \| null, manifest: "runs/<key>.toml", manifest_sha256 }` |
| `Run` | `agent_version: string \| null` | Harbor's `agent_info.version` |
| `Run` | `tokens_cached: number \| null` | Harbor's `n_cache_tokens` |
| `Run` | `conditions: { agent_egress: "model-only" \| "open" \| null, verifier_network: "no-network" \| "public" \| null }` | read from the task's `task.toml` and the trial's agent config, not from the manifest |
| `Task` | `split: "public" \| "heldout"` | |
| `Task` | `seed: number \| null`, `seed_sha256: string \| null` | held-out tasks publish no seed, only `sha256(f"{tier}:{seed}:{salt}")`, so the seed can be revealed and checked when the set is retired |

`seed` becoming nullable is a type change, so this is **schema v2**: the parser, types and fixture change in the same commit (architecture §4.3). Everything else is additive.

Cost: for `access: "self-hosted"` the export writes `cost_usd: null` whatever Harbor reports, and the site shows "self-hosted, not priced" with tokens and agent time. A paid run whose Harbor total is `0.0` while every per-model cost is `null` is also exported as `null` (unknown price, not free). Rented-GPU cost is not apportioned to runs (§15a.9).

### 4. Publication conditions, the same for paid and self-hosted runs

A run of a compared agent may appear in the committed `web/data/results.json` only if all of these hold. The export refuses otherwise unless `--preview` is given, and `--preview` refuses to write inside `web/`.

1. `task.split === "heldout"`.
2. `conditions.verifier_network === "no-network"`.
3. `conditions.agent_egress === "model-only"`: the task was built with `[agent] network_mode = "allowlist"` and an empty list, and the trial's `extra_allowed_hosts` equal the manifest's `agent_hosts`, which hold only the model host.
4. `agent.serving` is complete: model id, access, sampling; for self-hosted also revision, engine version, quantization, hardware.
5. For paid agents, server-side tools that fetch the web on the provider's side (for example web search) are disabled in the manifest's agent kwargs. Egress control cannot see them.

Agent install: setup-phase hosts (PyPI, astral.sh, GitHub releases) are allowed only in the environment baseline and only while Harbor installs the agent; the agent phase narrows to the model host. Preferred: pre-bake the agent into a derived environment image (`skip_install`), so `setup_hosts` is empty and GitHub, which serves this repository, is never reachable from a trial.

Self-hosted model host: allowlist the vLLM container's address on a dedicated Docker network rather than the Docker host gateway, which would expose every port on the workstation.

### 5. Held-out tasks

`cutoverbench build --heldout FILE --out DIR` reads a TOML file kept outside both repositories, listing `(tier, seed, hidden_seed, salt)` with seeds drawn from `secrets.randbits(63)` (not `seed + HIDDEN_SEED_OFFSET`, which is public). Task ids are opaque (`ap-vendor-cutover-hard-h1`). `graded_seeds()` takes the held-out file into account when it is given, so the showcase guard still holds. The public `RELEASE` seeds stay for local runs, CI calibration and practice.

Calibration agents run on the held-out tasks too, so the ceiling and floor rows on the leaderboard are measured on the same tasks. `selftest.py` and `check_export.py` run locally against the held-out build before the export is committed; CI cannot, because it never sees the held-out answer keys.

### 6. Roles and the leaderboard

Self-hosted models are `compared` agents, ranked with paid ones by the §5 rules over held-out tasks. The row names the serving (open weights, quantization, GPU) so a 4-bit 8B model on a desktop card is never read as the vendor's full-precision model. Calibration stays scripted (`model === null`). Spike-style runs (open egress, public seeds) are practice: they may be exported with `--preview` to `_workspace/`, never committed.

### 7. Where runs execute

Docker Desktop cannot enforce the policies, so publishable trials (paid or self-hosted) run on a Linux Docker engine whose kernel passes Harbor's egress probe: a Linux GPU machine (rented, or a native Linux install) for self-hosted models, any Linux host or a Harbor cloud environment that supports `allowlist` for paid APIs. The Windows workstation stays the place for practice runs with `--verifier-network public`. Local self-hosting is limited to about 14B at 4-bit; 30B-class models need a 24–48 GB card, rented with the user's approval.

**Amended 2026-12-22 ([ADR-0015](0015-prove-the-network-rules.md)).** With WSL 3.0.5 (kernel 6.18) Docker Desktop enforces the policies and passes `scripts/egress_check.py`, so held-out runs made on the workstation count. A 35B mixture-of-experts model also runs there at 4-bit, partly in main memory.

## What CI can and cannot verify

| CI can | CI cannot |
|---|---|
| Manifests parse and are complete (`runs/*.toml`, pytest) | That the server really served the manifest's weights (the `plan` probe is local evidence, recorded in the snapshot) |
| Every compared run in the committed file meets rules 1–4 as recorded (`check_export.py`, parser) | That the recorded conditions are true; this rests on Harbor refusing unenforceable policies |
| No URL, host name, path or key name in the committed file | The held-out leak scan and held-out self-test (held-out keys never reach CI) |
| `manifest_sha256` matches the committed manifest | That a run was not cherry-picked: mitigated by exporting every trial of a job, errored ones included |

## Alternatives

- **CLI flags only, documented in the README.** Nothing ties a published row to its configuration; the alias problem stays.
- **Harbor JobConfig YAML committed as the manifest.** One file fewer, but YAML needs a non-stdlib parser and JobConfig has no place for serving facts. The JobConfig is generated from the manifest instead.
- **A separate leaderboard for open models.** Easier to read for some, but it hides the comparison the track exists for; a serving tag on one board is enough.
- **Estimate self-hosted cost from GPU-hours.** Looks comparable to API cost but depends on idle time, batching and whose electricity; misleading per run.
- **Keep seeds public and rely on egress alone.** One misconfigured allowlist, or a model that memorised the repository, would silently invalidate every result.

## Consequences

- One small new module (`runs.py` for manifests and `plan`), changes to `build.py` (held-out file, agent network policy), `export.py`, `check_export.py`, the parser (schema v2) and §5 (cost rule, held-out leaderboard). No runtime dependency; `requires-python` moves to 3.12 as CLAUDE.md already states (`tomllib` needs 3.11).
- Published model results need an engine that enforces the network rules (§7, as amended).
- The answer-key rule (CLAUDE.md) is met by construction for committed files, and CI checks what it can see.
