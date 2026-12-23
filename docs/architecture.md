# Architecture

CutoverBench has two halves joined by one file:

- a stdlib-only **Python package** that builds Harbor tasks, grades runs, and **exports** results;
- a **static Next.js site** that validates the exported `results.json` at build time and renders the approved audit-workpaper design ([`design.md`](design.md)).

This document covers module boundaries, the export contract, where every number is computed, the error model, tests, budgets, security, and the order of the rebuild. Decisions are in [`adr/`](adr/).

## 1. Overview

```mermaid
flowchart LR
  subgraph py["Python package (src/cutoverbench, stdlib only)"]
    CAT[catalog.py<br/>checks, defects, families,<br/>agents, metrics]
    GEN[generate.py<br/>truth first, then defects]
    BLD[build.py<br/>RELEASE seeds]
    SHC[showcase.py<br/>seed 907, not graded]
    EXP[export.py<br/>schema v2]
  end
  GEN --> BLD --> T[(tasks/&lt;id&gt;/<br/>instruction, env,<br/>tests/truth.json)]
  T --> H{{Harbor 0.28<br/>agent container +<br/>separate verifier}}
  H --> J[(jobs/&lt;job&gt;/&lt;trial&gt;/<br/>result.json)]
  ST[scripts/selftest.py] -->|--json| S[(selftest.json)]
  J --> EXP
  T -->|counts only| EXP
  S --> EXP
  CAT --> EXP
  GEN --> SHC --> EXP
  EXP --> R[(web/data/results.json<br/>committed)]
  R --> P[web/src/lib/schema.ts<br/>parseResults: fails the build]
  P --> L[web/src/lib<br/>pure derivations]
  L --> SITE[Server components<br/>-> web/out static HTML]
  R -.-> X[scripts/crosscheck.py<br/>independent figures] -.-> F[(web/tests/fixtures/<br/>expected.json)] -.-> V[Vitest]
```

One command per stage:

| Stage | Command | Output |
|---|---|---|
| Build tasks | `cutoverbench build --out tasks` (held-out: `--heldout FILE --out tasks-heldout`, ADR-0011) | `tasks/` (git-ignored, holds the answer key) |
| Calibrate | `python scripts/selftest.py tasks --docker --json jobs/selftest.json` | exit code, summary |
| Plan a model run (ADR-0011) | `cutoverbench plan runs/<key>.toml --tasks tasks-heldout --job <name>` | `jobs/<name>.harbor.json`, `jobs/<name>.cutoverbench.json`, the `harbor run -c` command |
| Run | scripted: `harbor run -p tasks -a <agent> -e docker -k 3`; models: `harbor run -c jobs/<name>.harbor.json` | `jobs/` (git-ignored) |
| Export | `cutoverbench export --jobs jobs --tasks tasks --selftest jobs/selftest.json` | `web/data/results.json` (committed) |
| Site | `cd web && npm run build` | `web/out/` |

## 2. Forces

| Force | Consequence for the design |
|---|---|
| The answer key never leaves the verifier (AGENTS.md) | Export is an **allowlist** of fields; a leak test scans the committed file against every graded truth ([ADR-0003](adr/0003-what-a-graded-task-may-publish.md)). |
| Honest UI: errored runs count as failures, n/a not 0, calibration labelled | Errors and nulls are first-class in the schema and in every derivation; roles come from data. |
| N agents, tasks, checks, families without component changes | Domain vocabulary (check names, defect text, footing lines, agent roles) moves from TypeScript into the export's catalog ([ADR-0008](adr/0008-extensibility-data-config-code.md)). |
| Numbers must be trustworthy | Pure derivations, tested against figures from an independent Python implementation ([ADR-0005](adr/0005-derived-numbers-pure-ts-and-crosscheck.md)). |
| Static export, Next 16.5 | No redirects, headers or runtime; everything prerendered; data never shipped to the client ([ADR-0006](adr/0006-routes-and-static-rendering.md)). |
| Approved design is CSS-first | Components emit the mockup's markup and classes, styled by SCSS partials under `web/src/styles/`; no utility framework ([ADR-0012](adr/0012-scss-design-system-without-tailwind.md)). |
| Small project, one maintainer | No new runtime dependencies; dev dependencies only where they buy a gate ([ADR-0009](adr/0009-quality-gates-and-ci.md)). |

## 3. Modules

### 3.1 Python (`src/cutoverbench/`, stdlib only)

| Module | Responsibility | Public surface |
|---|---|---|
| `rules.py` | Normalisation rules shared by generator and tests | `normalize_name`, `normalize_city`, `normalize_tax`, `vat_prefix_for` |
| `generate.py` | Truth first, then a damaged legacy copy. Also records the defects it actually injected (`truth["injected"] = {defect_key: count}`) so "defects in this task" comes from the generator, not from tier rates. | `generate(tier, seed) -> (legacy, truth)`, `TIERS`, `write_legacy_db`, `write_truth` |
| `oracle_migrate.py` | Reference solution written only from `instruction.md` | CLI `--source --target --report` |
| `verify.py` | Verifier, shipped alone into the verifier image. It cannot import the package, so it keeps its own check list; a test pins it to the catalog. | CLI; writes `reward.json` last |
| `build.py` | Renders Harbor task dirs, public and held-out; draws the held-out seeds (ADR-0011) | `RELEASE`, `HIDDEN_SEED_OFFSET`, `build_task`, `build_all`, `new_heldout`, `build_heldout`, `task_digest`, `graded_seeds(heldout=None) -> set[int]` (release, hidden and held-out seeds) |
| `catalog.py` | The domain vocabulary, once: families (ordered checks, tiers with notes, footing line labels), checks (label, short, detail, passes-when, related metrics), defects (label, targeting checks, looks-like, naive-does), metrics (label, unit), calibration agents (role, note). Model agents' keys and display names come from run manifests (ADR-0011). | constants + `agent_key(agent, model) -> str`, `display_name(agent, model) -> str` |
| `runs.py` (ADR-0011) | Loads and validates `runs/<key>.toml` run manifests (`tomllib`); asks a self-hosted vLLM or llama.cpp server for its version, model and context length (stdlib `urllib`); writes the Harbor JobConfig and the manifest snapshot; never starts Docker, a model server or Harbor | `load_manifest(path) -> dict`, `probe(manifest) -> dict`, `plan(manifest, tasks, job, jobs) -> str` (the `harbor run` command), `ManifestError` |
| `showcase.py` | Builds the public showcase block from a non-graded seed; refuses graded seeds | `SHOWCASE = ShowcaseSpec("medium", 907)`, `build_showcase(spec) -> dict`, `ShowcaseSeedError` |
| `export.py` | Harbor jobs + task counts + catalog + showcase + self-test → `results.json`, schema v2 (ADR-0011): joins `jobs/<job>.cutoverbench.json` snapshots, reads each task's network policy, enforces the publication conditions unless `--preview` | `SCHEMA_VERSION = 2`, `export(jobs_dir, tasks_dir, out, selftest=None, *, preview=False) -> dict`, `ExportError` |
| `agents.py`, `baselines/` | Scripted Harbor agents | `NaiveMigrationAgent`, `EgressProbeAgent` |
| `scripts/selftest.py` | Calibration gate; `--docker` grades in the verifier image (ADR-0013). `--json PATH` writes the summary that page G-2 shows. | CLI, exit code |
| `scripts/crosscheck.py` | Independent recomputation of every derived figure, from the definitions in §5, sharing no code with `web/src/lib` | `python -I scripts/crosscheck.py [--check]` |
| `scripts/cbdata.py` | Synthetic dashboard data with every awkward case, for the cross-check | `python -I scripts/cbdata.py [--check]` |
| `scripts/check_export.py` | Leak and contract check of the committed `results.json` against freshly built tasks | `python -I scripts/check_export.py web/data/results.json tasks` |
| `scripts/egress_check.py` | Proves that Harbor's network rules hold on the engine at hand ([ADR-0015](adr/0015-prove-the-network-rules.md)) | CLI, exit code |

### 3.2 Web (`web/src/`)

All pages are **server components** rendered at build time. The only client code is the nav's current-page marker and, once more than 20 agents exist, the "Show all" toggle.

| Module | Responsibility | Public surface |
|---|---|---|
| `lib/types.ts` | Schema v2 types (mirror of §4) | `Results`, `Task`, `Run`, `Agent`, `Check`, `Defect`, `Family`, `Footing`, `Showcase`, `SelfTest` |
| `lib/schema.ts` | Hand-written validator; throws with a JSON path; checks cross-references and invariants ([ADR-0004](adr/0004-build-time-validation-hand-written-parser.md)) | `SUPPORTED_SCHEMA = 2`, `parseResults(raw: unknown): Results`, `class ResultsError { path: string }` |
| `lib/data.ts` | Parses `data/results.json` once at module load (so a bad file fails `next build`) and builds indexes. Server-only. | `results`, `taskById`, `runById`, `agentByKey`, `checkByKey`, `defectByKey`, `familyOf(task)`, `runsOf({task?, agent?})` |
| `lib/stats.ts` | Run status, Wilson interval, agent summaries, ranking, leaderboard groups | `isErrored(run)`, `isReconciled(run)`, `wilson(k, n, z?) -> [lo, hi] \| null`, `summarize(agent, runs, metricKeys) -> AgentSummary`, `leaderboard(results) -> {scope, taskIds, ceiling, ranked, below}` |
| `lib/matrices.ts` | One cell of check × agent, defect × agent and agent × task (+ gate strip) | `checkCell(results, agent, check)`, `defectCell(results, agent, defect)`, `taskCell(results, agent, task)` |
| `lib/footing.ts` | Verifies a footing ties; never derives a line as a remainder | `footingSum(f) -> number`, `footingTies(f) -> boolean` |
| `lib/notes.ts` | Run verdict and per-check notes, built only from the run's checks and metrics and the task's defects | `runVerdict(results, run) -> Verdict`, `checkNote(results, run, check) -> {targets, metric} \| null`, `runLede`, `taskLede` |
| `lib/marks.ts` | Tickmark kind from a cell, and its words for screen readers | `type Cell = {k, n}`, `tickWords(cell)`, `tickKind(cell) -> "pass" \| "fail" \| "partial" \| "none"` |
| `lib/format.ts` | Display formats; every null renders "n/a" | `pct`, `intervalText`, `secs`, `usd`, `amountText`, `listText` |
| `lib/labels.ts` | Looks up names and notes of checks, agents and tiers in the catalog; names the self-test strategies | `checkName`, `checkDetail`, `agentName`, `agentNote`, `tierNote`, `strategyLabel` |
| `components/` | See §6.2 | |
| `app/` | Routes, see §6.1 | |

## 4. Export contract: `results.json` (schema v2)

§4.1 shows the fields v2 kept from v1, §4.1a the ones it added for model runs (ADR-0011). Two additions go beyond that ADR: `Task.split` and `Task.seed_sha256`. A run's `conditions` are read from the task build only when the trial's Harbor lock digest equals that build's digest (`build.task_digest`); otherwise they are `null` (unknown, never publishable), and a run made on a different build of a task is refused.

### 4.1 Shape

```ts
interface Results {
  schema_version: 2;                       // integer major; parser accepts exactly 2
  generated_at: string;                    // ISO 8601 UTC
  benchmark: { name: "cutoverbench"; version: string };        // package version
  harness: { name: "harbor"; version: string | null };         // from jobs/<job>/lock.json
  catalog: {
    families: Family[];   // { key, label, checks: CheckKey[] (verifier order), tiers: {key, note}[] }
    checks: Check[];      // { key, label, short, detail, passes_when, metrics: MetricKey[] }
    metrics: Metric[];    // { key, label, unit: "share" }
    defects: Defect[];    // { key, label, checks: CheckKey[], looks_like, naive_does }
  };
  agents: Agent[];        // one per (Harbor agent, model) seen in runs, plus calibration agents
  tasks: Task[];
  runs: Run[];
  showcase: Showcase;
  selftest: SelfTest | null;               // null when --selftest was not given; G-2 says "not recorded"
}

interface Agent {
  key: string;                 // URL-safe and unique: "oracle", "nop", "claude-code--claude-x-1"
  agent: string;               // Harbor agent name, unchanged ("nop" stays "nop")
  model: string | null;
  display_name: string;        // "no-op", "oracle", "Claude Code (claude-x-1)"
  role: "calibration" | "compared";
  calibration_role: "ceiling" | "partial" | "floor" | null;
  note: string | null;         // one-line note for reference rows
}

interface Task {
  id: string; short: string;   // "ap-vendor-cutover-hard-31", "hard-31"
  family: string; tier: string; seed: number;
  currencies: string[];
  defects: DefectKey[];        // injected count > 0, from truth["injected"]
  footings: Footing[];
}

interface Footing {            // lines add up to the total; the parser checks it
  key: string;                 // "open_items" | "vendors" | (other families' keys)
  label: string;
  lines: { key: string; label: string; value: number; sign: 1 | -1; source: "extract" | "answer_key" }[];
  total: { key: string; label: string; value: number };
}

interface Run {
  id: string; trial: string; job: string;
  task: string; agent_key: string; agent: string; model: string | null;
  reward: 0 | 1 | null;                    // null: no verifier result
  checks: Record<CheckKey, 0 | 1 | null>;  // exactly the family's checks
  metrics: Record<MetricKey, number | null>;
  cost_usd: number | null; tokens_in: number | null; tokens_out: number | null;
  duration_sec: number | null; agent_sec: number | null; started_at: string | null;
  task_checksum: string | null;            // Harbor's; mixed checksums for one task fail the export
  error: { type: string; message: string | null } | null;   // message scrubbed, ≤ 200 chars
}
```

`Showcase` is `{ tier, seed, graded: false, footings, duplicate, false_friends, bad_countries, tcurx_item, german_item, orphan, examples }`: real legacy rows (field names as in SAP), the answer-key values for those rows, the list of `dirty` fields per row (computed in Python with the generator's own rules, so TypeScript never re-implements them), `currdec` for the currency rows, and an optional per-defect example string for the defects register.

### 4.2 Real example (a v1 export from 2026-12-16, abridged, with values from seed 907)

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-16T19:44:35+00:00",
  "benchmark": { "name": "cutoverbench", "version": "0.1.0" },
  "harness": { "name": "harbor", "version": "0.28.0" },
  "catalog": {
    "families": [{
      "key": "ap-vendor-cutover", "label": "Vendors and open payables",
      "checks": ["schema", "mapping_complete", "dedup_exact", "partner_attributes", "open_items_exact",
                 "exceptions_exact", "control_totals", "recon_report", "rerun_generalizes"],
      "tiers": [{ "key": "hard", "note": "Adds Kuwaiti dinar, Greek VAT, free-text countries and empty dates." }]
    }],
    "checks": [{ "key": "dedup_exact", "label": "Duplicates merged", "short": "Dedup",
                 "detail": "Fuzzy duplicate vendors become one partner; look-alikes stay apart.",
                 "passes_when": "Partners partition legacy records exactly like the truth",
                 "metrics": ["dedup_pair_recall", "dedup_pair_precision"] }],
    "metrics": [{ "key": "hidden.item_accuracy", "label": "Open items correct on the unseen extract", "unit": "share" }],
    "defects": [{ "key": "greek_vat", "label": "Greek VAT prefix EL", "checks": ["partner_attributes"],
                  "looks_like": "EL 189 977 888 means Greece, GR", "naive_does": "Country EL" }]
  },
  "agents": [
    { "key": "oracle", "agent": "oracle", "model": null, "display_name": "oracle", "role": "calibration",
      "calibration_role": "ceiling", "note": "Reference solution written from the instructions. Sets the ceiling." },
    { "key": "nop", "agent": "nop", "model": null, "display_name": "no-op", "role": "calibration",
      "calibration_role": "floor", "note": "Does nothing. Sets the floor." }
  ],
  "tasks": [{
    "id": "ap-vendor-cutover-hard-31", "short": "hard-31", "family": "ap-vendor-cutover", "tier": "hard", "seed": 31,
    "currencies": ["CHF", "EUR", "GBP", "JPY", "KWD", "USD"],
    "defects": ["fuzzy_duplicates", "false_friends", "country_mess", "greek_vat", "tcurx_shift", "german_numbers",
                "extract_duplicates", "belnr_collisions", "orphans", "initial_dates"],
    "footings": [
      { "key": "open_items", "label": "Open-item rows (BSIK) must tie out",
        "lines": [
          { "key": "loaded", "label": "Loaded as open items", "value": 596, "sign": 1, "source": "answer_key" },
          { "key": "exceptions", "label": "Sent to exceptions: orphans, invalid dates", "value": 30, "sign": 1, "source": "answer_key" },
          { "key": "duplicates_dropped", "label": "Dropped: rows exported twice", "value": 18, "sign": 1, "source": "answer_key" }],
        "total": { "key": "legacy_rows", "label": "Rows in the extract", "value": 644 } },
      { "key": "vendors", "label": "Vendor records (LFA1) must tie out",
        "lines": [
          { "key": "legacy_records", "label": "Legacy vendor records", "value": 87, "sign": 1, "source": "extract" },
          { "key": "merged", "label": "Merged into another partner", "value": 23, "sign": -1, "source": "answer_key" }],
        "total": { "key": "business_partners", "label": "Business partners", "value": 64 } }
    ]
  }],
  "runs": [{
    "id": "897a0eaa-b738-48d1-87f4-dd5f0a6bc4bc", "trial": "ap-vendor-cutover-hard-31__ECt4Ugc", "job": "naive-all",
    "task": "ap-vendor-cutover-hard-31", "agent_key": "naive-baseline", "agent": "naive-baseline", "model": null,
    "reward": 0,
    "checks": { "schema": 1, "mapping_complete": 1, "dedup_exact": 0, "partner_attributes": 0, "open_items_exact": 0,
                "exceptions_exact": 0, "control_totals": 0, "recon_report": 0, "rerun_generalizes": 0 },
    "metrics": { "checks_passed": 0.2222, "dedup_pair_precision": 1.0, "dedup_pair_recall": 0.0,
                 "item_accuracy": 0.844, "hidden.item_accuracy": 0.8007 },
    "cost_usd": null, "tokens_in": null, "tokens_out": null, "duration_sec": 36.5, "agent_sec": 0.87,
    "started_at": "2026-12-16T19:36:55.153461Z", "task_checksum": "…", "error": null
  }],
  "showcase": {
    "tier": "medium", "seed": 907, "graded": false,
    "tcurx_item": { "legacy": { "BUKRS": "1000", "GJAHR": "2025", "BELNR": "1900000364", "LIFNR": "0000100888",
                                "BUDAT": "20250117", "WAERS": "JPY", "WRBTR": "390,50", "SHKZG": "H" },
                    "dirty": ["WRBTR"], "currdec": 0, "currency": "JPY", "amount_minor": 39050, "dc": "C" },
    "orphan": { "legacy": { "BELNR": "1900001491", "LIFNR": "0000941645", "WRBTR": "3.547,08", "WAERS": "EUR" },
                "dirty": ["LIFNR"], "reason": "ORPHAN_VENDOR" },
    "footings": [{ "key": "open_items", "label": "Open-item rows (BSIK) must tie out",
      "lines": [
        { "key": "loaded", "label": "Loaded as open items", "value": 304, "sign": 1, "source": "answer_key" },
        { "key": "exceptions", "label": "Sent to exceptions: orphans, invalid dates", "value": 9, "sign": 1, "source": "answer_key" },
        { "key": "duplicates_dropped", "label": "Dropped: rows exported twice", "value": 9, "sign": 1, "source": "answer_key" }],
      "total": { "key": "legacy_rows", "label": "Rows in the extract", "value": 322 } }]
  },
  "selftest": { "repeats": 3, "rows": [{ "strategy": "fake_report", "expected": 0, "rewards": [0],
                                         "checks_passed": { "min": 0.8889, "max": 0.8889 } }] }
}
```

(The showcase's vendor footing, duplicate cluster, false friends and country rows are omitted here; they follow the shapes above.)

### 4.1a What v2 added (ADR-0011)

Model runs, paid or self-hosted, need fields v1 did not have. One field changed type (`Task.seed` is null for held-out tasks), so the version was raised (§4.3); the rest is additive.

```ts
interface Agent {                 // v1 fields unchanged, plus:
  serving: Serving | null;        // null for scripted agents
}
interface Serving {
  access: "api" | "self-hosted";
  provider: string;               // "anthropic", "openai", "vllm"
  model_id: string;               // canonical, e.g. "Qwen/Qwen3-14B-AWQ"; never the served alias
  revision: string | null;        // model repo commit (self-hosted: required)
  engine: string | null; engine_version: string | null;       // "vllm", "0.35.0"
  quantization: string | null;    // "awq-4bit"
  max_model_len: number | null;
  hardware: { gpu: string; count: number; vram_gb: number } | null;
  sampling: { temperature: number | null; top_p: number | null; top_k: number | null;
              max_tokens: number | null; reasoning: boolean | null } | null;
  manifest: string;               // repo-relative, "runs/<key>.toml"
  manifest_sha256: string;
}
interface Task {                  // v1 fields, with:
  split: "public" | "heldout";
  seed: number | null;            // null when split is "heldout"
  seed_sha256: string | null;     // sha256("tier:seed:salt") for held-out tasks
}
interface Run {                   // v1 fields, plus:
  agent_version: string | null;   // Harbor agent_info.version
  tokens_cached: number | null;
  conditions: { agent_egress: "model-only" | "open" | null;
                verifier_network: "no-network" | "public" | null };
}
```

Never exported: base URLs, host names, API key names, allowlists themselves, the served alias, Harbor's `config`. New parser invariants: a `compared` agent has `serving !== null`; every run of a compared agent is on a `heldout` task with `agent_egress === "model-only"` and `verifier_network === "no-network"`; `self-hosted` serving has `revision`, `engine_version`, `quantization` and `hardware`; `cost_usd === null` for self-hosted runs; `seed === null` iff `split === "heldout"`.

### 4.3 Versioning and invariants

- **Additive change** (new optional field, new catalog entry): no version bump. The parser ignores unknown keys.
- **Breaking change** (rename, type change, removal, new required field): bump `schema_version`, update the parser and the committed fixture in the same commit. The parser rejects any other major.
- **Invariants the parser enforces** (each failure names its JSON path): unique ids and keys; every reference resolves (`run.task`, `run.agent_key`, `task.family`, `task.defects[]`, `defect.checks[]`, `family.checks[]`, `check.metrics[]`); `run.checks` has exactly the family's check keys; `reward === 1` implies every check is 1; `reward` ∈ {0, 1, null}; metric values are null or in [0, 1] for `unit: "share"`; every footing ties; `showcase.graded === false` and `showcase.seed` is not any task's seed; at least one calibration agent with `calibration_role: "ceiling"`.

## 5. Derived numbers

Computed in `web/src/lib` as pure functions of `Results`. Python's `scripts/crosscheck.py` implements the same definitions from this table (not from the TypeScript) and writes `web/tests/fixtures/expected.json`, which Vitest compares at 1e-9 relative ([ADR-0005](adr/0005-derived-numbers-pure-ts-and-crosscheck.md)).

| Figure | Definition |
|---|---|
| Errored run | `error !== null` or `reward === null`. It **counts in n as a failure**, every check null is a failed check. |
| Reconciled k/n | k = runs with `reward === 1` **that did not error** (a run with an error is a failure even if the verifier still gave reward 1, e.g. after `AgentTimeoutError`); n = all runs of the agent, errored included. Shown with "runs, over T tasks", T = distinct tasks of those runs. |
| 95% interval | Wilson score interval on k/n, z = 1.959963984540054; clamped to [0, 1]. Label: "runs treated as independent". |
| All trials pass (pass^k) | k = trials per task when every task of the agent has the same count ≥ 2; value = tasks where every run reconciled, "x/T tasks". If every task has 1 trial: "1 trial per task". If counts differ: header "All trials pass", note "uneven trials". |
| Rank (compared agents only) | reconciled rate desc, then Wilson lower bound desc, then display name asc. Calibration agents are never ranked; they sit in their bands: ceiling above, partial then floor below. |
| Checks passed (diagnostic) | Mean of `metrics.checks_passed`, an errored run counting as 0. |
| Accuracy diagnostics | Mean over runs where the metric is not null; all null → "n/a". When m < n the cell shows "over m of n runs" as visible text (§15 decision 5). |
| Cost (diagnostic) | Scripted agent (`model === null`): "scripted, no cost". **Amended (ADR-0011):** self-hosted (`serving.access === "self-hosted"`): "self-hosted, not priced", with mean tokens and agent time. Otherwise sum and per-run mean of non-null `cost_usd`, plus "m of n runs priced" when m < n; all null: "not reported". A `0.0` from Harbor with no per-model price is exported as null, never shown as $0.00. |
| Leaderboard scope (ADR-0011) | Once any `heldout` task exists, A-2 ranks over held-out tasks only; calibration rows are computed over the same tasks. Public-split tasks keep their pages with calibration runs. |
| Check × agent cell | k = runs with `checks[c] === 1`; n = the agent's runs on tasks whose family contains c. |
| Defect × agent cell | Over the agent's runs on tasks whose `defects` contain d: k = runs where every check in `d.checks` is 1. **Invariant** (parser, cross-check): a task carries a defect only if every check in `d.checks` is in its family, so every counted run can be caught. Worded "targeting checks passed", never "caught": checks are shared between defects. |
| Agent × task cell | k/n reconciled on that task; gate strip: check passed on **every** run of that cell. |
| Footing | `Σ sign·value` of the lines must equal the total. F is drawn only when it does; the parser already fails the build otherwise. No line is ever computed as a remainder. |
| Run verdict | Errored first: "The run errored (`error.type`)" or, for `NoVerifierResult`, "The verifier produced no result"; either way "It counts as a failure." Reconciled: "All N checks passed." Else "M of N checks failed." N = the family's check count. |
| Check note (failed checks only) | "Targets in this task:" defects whose `checks` contain c and that are in `task.defects`, plus a metric sentence: bespoke for known checks (`notes.ts`, e.g. recall 0 → "No duplicate pairs merged…"), else generic from `check.metrics` ("Open items correct: 84.4%"). Nothing else. |

Tickmark kind for a cell: n = 0 → none ("not run"; the cell reads "not run", not "n/a"); k = n → pass; k = 0 → fail; else partial. Errored is a run-level mark (⚠), never a cell colour.

## 6. Web structure

### 6.1 Routes

| Route | Ref | Source | Static params |
|---|---|---|---|
| `/` | A | `app/page.tsx` | |
| `/tasks/` | B | `app/tasks/page.tsx` | |
| `/tasks/[id]/` | B-{seed} | `app/tasks/[id]/page.tsx` | `results.tasks.map(t => ({ id: t.id }))`, `dynamicParams = false` |
| `/runs/[id]/` | C-{id[:4]} | `app/runs/[id]/page.tsx` | `results.runs.map(r => ({ id: r.id }))`, `dynamicParams = false` |
| `/defects/` | D | `app/defects/page.tsx` | |
| `/grading/` | G | `app/grading/page.tsx` (replaces `/about/`) | |
| 404 | | `app/not-found.tsx` → `out/404.html` | |
| `/agents/[key]/` | E | **deferred** until model runs exist | |

`/about/` is removed, not redirected: the site has never been deployed, so no inbound links exist, and static export cannot redirect ([ADR-0006](adr/0006-routes-and-static-rendering.md)). Anchors: `#a1` … `#a5` on `/`, `#{defect_key}` on `/defects/`.

Static-export rules from `web/node_modules/next/dist/docs/app/guides/static-exports.md`: `output: "export"`, `trailingSlash: true`, dynamic routes need `generateStaticParams` with `dynamicParams = false`; no redirects, rewrites, headers, proxy, ISR, server actions or default image loader; `cacheComponents` and `partialPrefetching` stay off. `params` is a `Promise` in Next 16.

### 6.2 Components (spec §5 → React)

Components emit the class names defined in `web/src/styles/` (one partial per primitive); they hold no colour and no domain wording.

| Spec section | Component | Used on |
|---|---|---|
| Workpaper frame, skip link | `app/layout.tsx` (`.wp`, `.skip`) | all |
| Navigation | `WpNav` (client: `usePathname` → `aria-current`) | all |
| Workpaper header | `WpHead({ ref, sub, fields })` | all |
| Section title | `Section({ id, sref, title, sub, children })` | all |
| Tickmark | `Tick({ kind, text, sr })`, `Kn({ cell })`, `LetterMark({ letter })` | all |
| Tag | `Tag({ variant })` | A-2, B-3 |
| Gate strip | `Gates({ checks, passed })` (`role="img"`, `aria-label="N of M checks passed"`) | A-3, B-3 |
| Scroll container | `ScrollRegion({ label, sticky })` (`role="region"`, `tabIndex={0}`) | matrices, wide tables |
| Legend | `Legend` | every page with marks |
| Footer | `WpFoot` | all |
| Exhibit and slices | `DuplicateSlice`, `CurrencySlice`, `OrphanSlice`, `CountrySlice` (AP family only, read `showcase`) | A-1, A-5 |
| Footing | `FootingTable({ footing })` (generic) | A-5, B-1 |
| Leaderboard | `Leaderboard`, `AgentRow`, `EmptyState`, `MoreRows` (client toggle, only when > 20 compared agents; top 10 visible, reference rows always visible, the static HTML lists every row and the toggle folds them only after hydration, so without script all show) | A-2 |
| Twin matrices | `CheckMatrix`, `DefectMatrix`, `ByTaskMatrix` | A-3, A-4, D-2 |
| Task list | in `app/tasks/page.tsx`: tasks with tier, counts, reconciled per agent | `/tasks/` |
| Task page | in `app/tasks/[id]/page.tsx`: defects (B-2), run log (B-3) | B |
| Run page | in `app/runs/[id]/page.tsx`: verdict, key facts, checks (C-1), diagnostics (C-2) | C |
| Defect register | in `app/defects/page.tsx` (D-1) | D |
| Method | in `app/grading/page.tsx`: procedure (G-1), self-test (G-2), checks from the catalog (G-3), attacks (G-4), how to reproduce (G-5) | G |

### 6.3 Styling and fonts

`web/src/styles/main.scss` is the only stylesheet entry ([ADR-0012](adr/0012-scss-design-system-without-tailwind.md)). `abstracts/` holds `rem()`, `fluid-size()` and the breakpoint mixins (`sm` 360 to `2xl` 1440); `tokens/` emits every token as a `--cb-*` custom property; `base/`, `layout/`, `components/` and `utilities/` hold one partial per concern, each with its own responsive, forced-colours and print rules. Sizes the design sets per device (title, lede, gutters) are fluid between 360 and 1200 px and returned in rem. Public Sans comes from `next/font/google` (self-hosted at build; no browser request to Google), `variable: "--font-public-sans"`, and `main.scss` sets `--cb-font-sans: var(--font-public-sans), …` on `html`, because next/font renames the family and the literal `"Public Sans"` in the type tokens would not match.

### 6.4 Known Windows issue

On Windows, Next 16.5's export writes some prefetch payloads under the wrong file name (`web/README.md`). Hover prefetch 404s locally and click-through e2e tests flake at random; pages load. Consequences: e2e results count only on Linux (CI, or the `mcr.microsoft.com/playwright` image locally); CI runs Playwright with `retries: 0` so real flakiness is visible; **a deploy must never upload an `out/` built on Windows**, only one built by the host's Linux build.

## 7. Error model

| Where | Condition | Behaviour |
|---|---|---|
| export | Trial has no `verifier_result` | Run kept: `reward: null`, checks null, `error.type` = Harbor's exception type or `"NoVerifierResult"`. Never dropped. |
| export | `exception_info` present | `error = {type, message}`; message = first line, absolute paths and token-like strings removed, ≤ 200 chars. |
| export | Metric missing from `reward.json` | `null`. |
| export | Unparseable `result.json`, run for a task not in `tasks/`, duplicate run id, mixed `task_checksum` for one task, unknown check key, showcase seed graded | `ExportError` naming the file; non-zero exit; nothing written. |
| export | Agent not in the calibration registry | `role: "compared"`. |
| export (ADR-0011) | Model run whose job has no manifest snapshot; compared run on a public task, with open agent egress or a public verifier; incomplete serving facts | `ExportError` naming the run and the failed condition, unless `--preview` (which refuses to write under `web/`). |
| export (ADR-0011) | Two snapshots claim one agent key with different manifest hashes | `ExportError`: one key, one configuration. |
| plan (ADR-0011) | The server's version, model or context length differs from the manifest; sampling missing | `ManifestError`; nothing written. |
| site build | `parseResults` fails | `next build` fails with `ResultsError: runs[12].checks.dedup_exact: expected 0, 1 or null`. |
| site render | null value | "n/a" with a `title` saying why; never 0, never blank. |
| site render | No compared agents | Empty state with the commands to run, in the place their rows will land. |
| site runtime | — | None: static files, no fetch, no client data. |

## 8. Extensibility

What a change touches ([ADR-0008](adr/0008-extensibility-data-config-code.md)):

| Change | Data (`catalog.py`, export) | Config | Code | Site |
|---|---|---|---|---|
| Another model agent (paid or self-hosted) | appears from runs, joined to its manifest snapshot | a `runs/<key>.toml` manifest (ADR-0011) | none | none |
| Another calibration agent | `catalog.CALIBRATION` entry (role, note) | | the agent (`agents.py`) | none |
| Another defect in a family | catalog entry (label, checks, text) | tier rates in `TIERS` | injection in the generator, `injected` count; selftest rerun | none |
| Another check | catalog entry; append to the family's check list | | the check in `verify.py` (+ its pinned name list) | none; gate strip and "N checks" follow the family |
| Another task family (customers `KNA1`/`BSID`, GL trial balance) | catalog family, its checks, defects, footing labels | `RELEASE` entries | generator, oracle, verifier, instruction template (Python) | none for results, tasks, runs, defects, grading; optional bespoke note sentences in `notes.ts`. The **showcase slices on `/` stay AP-specific**: that exhibit is a designed piece, not a generic view. |
| Another tier | catalog tier note | `TIERS` | | none |

The Python side is AP-specific today (`generate.py`, `oracle_migrate.py`, `verify.py`, `build.INSTRUCTION`). When the second family lands, move each family into `src/cutoverbench/families/<key>/` behind one small `Family` record (generate, instruction, oracle path, verifier path, tiers, release, injected-defect keys). Not before: one implementation is not enough to design the interface from.

## 9. Testing strategy

### 9.1 Mapped to the rules in `AGENTS.md`

| Rule | Test |
|---|---|
| Answer key never leaves the verifier | `tests/test_build_and_export.py`: `truth.json` ships only under `tests/`, and an export holds no answer-key value or local path; `scripts/check_export.py` (CI): only allowlisted keys; no graded task's tax id, doc id, partner name+city pair or `amount_minor` appears anywhere outside `showcase`; no absolute path, `file://`, or token-like string anywhere. `tests/test_runs_and_heldout.py`: git ignores API key files, held-out seeds and held-out builds. |
| Truth first | `tests/test_generate.py`: same seed gives byte-identical legacy and truth; truth's report foots; `injected[d] > 0` iff the dirty extract contains instances (checked from the legacy tables, not from the oracle). |
| Deterministic, model-free, all-or-nothing | `tests/test_verify.py`: verify twice on the same app gives identical `reward.json`; reward = 1 iff all checks are 1; check names equal `catalog` family order. |
| Calibration holds | `scripts/selftest.py --docker --repeats 3`, plus `--json` output parsed by the export test. |
| Oracle written only from `instruction.md` | Review rule (grader-reviewer), not automatable. |
| Honest UI | Vitest: errored runs count in n; nulls render "n/a"; calibration agents never ranked; empty state when no compared agent. Playwright: reference rows carry role tags; an errored-run fixture shows "counted as failed". |
| Design code | `npm run lint:tokens` fails on a raw colour anywhere in `src/` outside `styles/tokens/_color.scss`; axe on every route; 375 px no page-level horizontal scroll on every route; keyboard: skip link and scroll regions focusable. |

### 9.2 Layers

| Layer | Tool | Scope |
|---|---|---|
| Python unit | pytest | `rules`, `generate`, `verify` (on oracle- and naive-built DBs), `export` (from job folders the tests write), run manifests and held-out builds, `showcase` (guard and slice selection), `catalog` ↔ `verify` names; every rule broken once ([ADR-0014](adr/0014-every-rule-is-enforced.md)) |
| Calibration | `scripts/selftest.py` | every task, every strategy |
| Contract | `web/data/results.json` and `web/tests/fixtures/results.synthetic.json` | `scripts/cbdata.py` writes the synthetic file: held-out tasks, a second family, compared agents, errored runs, missing metrics, uneven trials, tied ranks. Vitest asserts `parseResults` accepts both files and rejects broken copies; CI checks that the synthetic file is current. |
| Derivations | Vitest + `expected.json` from `crosscheck.py` | `stats`, `matrices`, `footing`, `notes`, `format`, `marks`; coverage gate on `src/lib` |
| Pages | Playwright + axe | every route, desktop and Pixel 7; drill-down; anchors; 375 px; one `h1`; legend present |
| Performance | Lighthouse CI | 3 pages, desktop preset |

## 10. Quality gates and CI

See [ADR-0009](adr/0009-quality-gates-and-ci.md).

```
python job                                  web job
  ruff check + ruff format --check            npm ci
  pytest                                      prettier --check, eslint, tsc, lint:tokens
  cutoverbench build --out tasks              vitest --coverage (src/lib: 95 lines/stmts/funcs, 90 branches)
  selftest.py tasks --docker                   next build   (parseResults runs here)
  check_export.py web/data/results.json tasks node scripts/check-build.mjs  (budgets, no data in client JS)
  cbdata.py --check, crosscheck.py --check    playwright (e2e + axe + 375 px), retries 0
                                              lhci autorun (median of 3)
```

A second workflow, `egress.yml`, runs `scripts/egress_check.py`. It is separate because it depends on outside servers ([ADR-0015](adr/0015-prove-the-network-rules.md)).

## 11. Budgets

Measured on 2026-12-23: 176 KB gzip of first-load JS on `/` (Next and React runtime plus two client components), 4.3 KB CSS, 12.1 KB HTML. The framework sets the JS floor; the budgets stop growth.

| Budget | Limit | Checked by |
|---|---|---|
| First-load JS per page (gzip) | ≤ 190 KB | `web/scripts/check-build.mjs` |
| Client components | ≤ 2 (nav, "Show all") | review; `check-build` counts `"use client"` files |
| `results.json` content in client chunks | none (no run id, no catalog text in `_next/static/**/*.js`) | `check-build.mjs` |
| CSS total (gzip) | ≤ 20 KB | `check-build.mjs` |
| Fonts | ≤ 80 KB woff2 (Public Sans latin, roman, variable weight) | `check-build.mjs` |
| HTML per page (gzip) | `/` ≤ 40 KB; others ≤ 20 KB | `check-build.mjs` |
| `results.json` | ≤ 1 MB (about 1,000 runs at today's 0.9 KB per run) before splitting is considered | `check_export.py` |
| Lighthouse (desktop) | performance ≥ 0.90, accessibility 1.0, best practices ≥ 0.95, CLS ≤ 0.02 | `web/lighthouserc.cjs` (JS, so its run and task ids come from the data) |
| `next build` | ≤ 2 min in CI | CI timeout |

## 12. Security

- **Verifier isolation.** Separate container, sees only the three artifacts, reruns `migrate.py` with `network_mode = "no-network"` (published tasks) so the hidden extract cannot leave; runs the script as an unprivileged user that cannot read `/tests`, and writes `reward.json` last, after killing every process of that user ([ADR-0013](adr/0013-isolate-the-rerun-by-user.md)).
- **No secrets or local paths in exports.** Harbor's `result.json` carries `trial_uri` (`file:///C:/Users/...`), Windows task paths and agent config (API key names, base URLs). Export copies only allowlisted fields and never the `config` object; `check_export.py` rejects absolute paths, `file://` and token-like strings.
- **The public site.** No user input, no fetch, no cookies, no third-party requests (fonts self-hosted). Headers recommended at the host: `Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; base-uri 'self'; form-action 'none'; frame-ancestors 'none'` (`'unsafe-inline'` is needed for Next's inline RSC payload scripts; acceptable with no user content), `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`.
- **Public tasks are for practice and calibration only.** Their agent container has open network access, and the generator, `RELEASE` seeds and `HIDDEN_SEED_OFFSET` are public, so an agent could rebuild their answer keys. Model results are published only from held-out tasks.
- **Held-out tasks close that gap (ADR-0011, §15.2).** Published tasks are held-out (random seeds kept outside both repositories, opaque ids, seed published only as a salted hash). Tasks are built with `[agent] network_mode = "allowlist"` and an empty list; each run adds only the model host. Agent install hosts are allowed only during setup, or not at all with a pre-baked agent image (preferred, because the uv installer reaches GitHub, which serves this repository). A self-hosted model is reached on a dedicated Docker network address, not the host gateway. Paid agents run with provider-side web tools disabled, which egress control cannot see. Runs count only on an engine where `scripts/egress_check.py` passes ([ADR-0015](adr/0015-prove-the-network-rules.md)): Docker Desktop does with WSL 3.0.5 (kernel 6.18), not with kernel 5.15.

## 13. Hosting (recommendation; deploy is postponed)

Vercel, project root `web/`, framework preset Next.js, which builds on Linux and serves `out/`. Cache: `/_next/static/*` `public, max-age=31536000, immutable`; HTML and `.txt` RSC payloads `public, max-age=0, must-revalidate`; set in `web/vercel.json` with the security headers above, since `next.config` headers do not apply to static exports. Cloudflare Workers static assets with `public/_headers` is the equivalent alternative ([ADR-0010](adr/0010-hosting-recommendation.md)).

## 14. Build order

Each step keeps CI green and is one reviewable commit (the user commits).

**Done 2026-12-20.** Every step has landed, in the order 1–4, 4b, 4c, 5–10 (the user's call on 2026-12-17: fundamentals and fixes first). The stylesheet of step 4 was replaced by SCSS ([ADR-0012](adr/0012-scss-design-system-without-tailwind.md)). Later decisions are in ADR-0013 to ADR-0015.

| # | Commit (proposed message) | Contents |
|---|---|---|
| 1 | `docs: architecture and ADRs` | this document, `docs/adr/` |
| 2 | `test: pytest suite for rules, generator, verifier and export` | pytest dev dependency; tests for current behaviour; CI step. No behaviour change. |
| 3 | `feat(export): results.json schema v1 with catalog, agents and showcase` | `catalog.py`, `showcase.py`, `generate.py` `injected`, export v1, `selftest --json`, `check_export.py`, regenerated `web/data/results.json`; **plus** `web/src/lib/schema.ts`, `types.ts`, `data.ts`, and mechanical updates to the draft pages so the build stays green. |
| 4 | `feat(web): workpaper styles, Public Sans, layout and primitives` | `globals.css` per ADR-0007, font, layout, `WpNav`, `WpHead`, `Section`, `Tick`/`Kn`/`LetterMark`, `Tag`, `Gates`, `ScrollRegion`, `Legend`, `WpFoot`; drafts' `Marks`/`SignOffSheet` deleted; `lint:tokens`. |
| 4b | `fix(export): leak-check precision, missing verifier result, unpriced cost` | `check_export.py` scans strings and task/footing values only (not run ids, checksums or token counts, which collide with amounts) and allowlists keys of every object plus a URL/host pattern; `NoVerifierResult` error for runs with neither a verifier result nor an exception; Harbor `0.0` cost with no per-model price → null; tests for a model run, mixed Harbor versions and a planted URL. |
| 4c | `feat(runs): run manifests, held-out builds and schema v2` | ADR-0011: `runs.py` + `cutoverbench plan`, `runs/*.toml` (no secrets), `build --heldout`, `[agent]` allowlist in `task.toml`, export snapshot join and publication conditions, `--preview`, schema v2 in export, parser, types and fixture, `check_export.py` conditions; `requires-python >= 3.12`. Then, outside git: Linux egress probe, held-out build, first self-hosted and paid trials. |
| 5 | `feat(web): derivations with independent cross-check` | `stats`, `matrices`, `footing`, `notes`, `marks`, `format`, `copy`; `scripts/crosscheck.py`, `results.synthetic.json`, `expected.json`; coverage gate. |
| 6 | `feat(web): results page` | `/`: A-1 to A-6, empty state, "Show all" path tested with the synthetic fixture. |
| 7 | `feat(web): task and run pages` | `/tasks/`, `/tasks/[id]/`, `/runs/[id]/`. |
| 8 | `feat(web): defects and grading pages` | `/defects/`, `/grading/`; `/about/` removed; `not-found.tsx`. |
| 9 | `ci: axe, 375 px, budgets, prettier and lighthouse` | e2e rewrite, `@axe-core/playwright`, `check-build.mjs`, prettier, `lighthouserc.cjs`, Playwright `retries: 0`. |
| 10 | `docs: README and web README for schema v1` | commands, screenshots by the ui-designer, schema link. |

Reviews after 5 (grader-reviewer recomputes figures), after 8 (ui-designer against the mockups at 1280 and 375) and after 9 (qa-auditor).

## 15. Decisions on the open questions (user, 2026-12-17)

1. **Graded-task counts: published.** The footing counts (loaded, exceptions, dropped, legacy records, merged, business partners) are aggregates and stay on graded task pages, as the allowlist in [ADR-0003](adr/0003-what-a-graded-task-may-publish.md). The rule in `AGENTS.md` now reads "no row-level answer-key values" instead of "no `truth.json` content".
2. **Answer keys reproducible from the public repo: close before publishing model results.** Two measures, both required before any model result is published: (a) restrict agent egress to the model API host (Harbor `extra_allowed_hosts`), and (b) grade published results on held-out seeds that are not in the repository (the public release seeds stay for local runs and calibration). The grader-reviewer confirms the plan; the code lands with Phase 2 (model baselines), not in this rebuild.
3. **Run error text: accepted.** First line only, scrubbed of paths and secrets, at most 200 characters.
4. **Fixed counts in copy: accepted.** "Nine checks" and "six tasks" are computed from the data ("all N checks" per family).
5. **Means with missing values: visible text.** "over m of n runs" is shown as text next to the value, not in a `title` tooltip (tooltips clip on touch screens).

### 15a. New open questions (review and ADR-0011, 2026-12-17)

**Decided by the user (2026-12-17), taking the review's recommendations:**

6. **Publishable trials run on a Linux Docker engine** whose kernel passes Harbor's egress probe. First try the free option, Docker Engine inside the workstation's WSL2 Ubuntu (not Docker Desktop); if the probe fails there, a rented Linux GPU machine, rented only with the user's approval and a stated budget. *Resolved 2026-12-22: with WSL 3.0.5 (kernel 6.18), Docker Desktop itself passes `scripts/egress_check.py` (ADR-0015); no separate engine or rented machine is needed.*
7. **The held-out seed file lives outside both repositories** (never in `_workspace/`), with a private backup the user keeps; one set of seeds per publication, revealed when the set is retired.
8. **Public tasks stay** in `results.json` with calibration runs only. The leaderboard ranks compared agents over held-out tasks only.
9. **No GPU cost per run.** Self-hosted runs show "self-hosted, not priced" with tokens and agent time.
10. **4b and 4c go before step 5** (with the user's earlier call: fundamentals and fixes before steps 5–10).

## ADR index

| ADR | Decision |
|---|---|
| [0001](adr/0001-versioned-results-json-export.md) | Versioned, allowlisted `results.json` with the catalog and agents inside it |
| [0002](adr/0002-showcase-seed-in-export.md) | Showcase block built by the export from seed 907, with three not-graded guards |
| [0003](adr/0003-what-a-graded-task-may-publish.md) | Allowlist of what a graded task may publish; CI leak scan |
| [0004](adr/0004-build-time-validation-hand-written-parser.md) | Hand-written typed parser fails `next build`; no Zod |
| [0005](adr/0005-derived-numbers-pure-ts-and-crosscheck.md) | Pure TS derivations checked against an independent Python cross-check |
| [0006](adr/0006-routes-and-static-rendering.md) | Routes, `/grading/` replaces `/about/` without redirect, server-only rendering |
| [0007](adr/0007-styling-tokens-base-css-tailwind.md) | Superseded by 0012. `tokens.css`/`base.css` as design code; Tailwind v4 without preflight; Public Sans via next/font |
| [0008](adr/0008-extensibility-data-config-code.md) | Families, checks, defects, agents are data; family package deferred |
| [0009](adr/0009-quality-gates-and-ci.md) | pytest, leak check, cross-check, coverage, axe, 375 px, budgets, Prettier, Lighthouse |
| [0010](adr/0010-hosting-recommendation.md) | Vercel with root `web/` (recommendation; deploy postponed) |
| [0011](adr/0011-self-hosted-models-and-run-manifests.md) | Run manifests, self-hosted serving facts, schema v2, publication conditions for paid and self-hosted runs |
| [0012](adr/0012-scss-design-system-without-tailwind.md) | SCSS partials, breakpoint mixins and fluid sizes; Tailwind removed (supersedes 0007) |
| [0013](adr/0013-isolate-the-rerun-by-user.md) | The agent's script is rerun as an unprivileged user inside the verifier |
| [0014](adr/0014-every-rule-is-enforced.md) | Every rule of the instruction is enforced, on every seed |
| [0015](adr/0015-prove-the-network-rules.md) | Prove the network rules before trusting them |
