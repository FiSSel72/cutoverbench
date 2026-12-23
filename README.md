# CutoverBench

[![ci](https://github.com/FiSSel72/cutoverbench/actions/workflows/ci.yml/badge.svg)](https://github.com/FiSSel72/cutoverbench/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**ERP data-migration tasks for AI agents, graded by reconciliation.**

Every SAP migration ends in a *cutover*: the weekend when legacy data is loaded
into the new system and finance signs off only if counts, balances and control
totals tie out exactly. In 2025 Gartner projected that about 17,000 of SAP's 35,000
ECC customers would still be on the old system when mainstream maintenance ends in
2027 ([CIO](https://www.cio.com/article/4000543/)), and AI-native integrators
(Tessera Labs, Nova Intelligence, Conduct) now sell agents for the move. Nobody can
yet say how well agents actually do this work.

CutoverBench turns cutover into scored [Harbor](https://github.com/harbor-framework/harbor)
tasks. An agent receives an SAP-ECC-style extract full of real-world defects,
writes a migration, and is graded the way a migration lead would grade it:
by deterministic reconciliation against a hidden ground truth, plus a rerun of
its script on a second, hidden extract.

![The results page: the question the benchmark asks, and what an agent receives: one vendor in three spellings](docs/img/home-1280.png)

## Status

- 1 task family (`ap-vendor-cutover`: vendor master + open AP items), 6 public tasks across 3 tiers
- Separate verifier container, 9 checks, no LLM judge
- Calibrated: the oracle passes every task on every repeat; the no-op agent, a naive
  migration, six cheating strategies and a script that crashes on new data all score 0
- **Run under Harbor 0.28.0 (local Docker):** oracle 18/18 trials = 1 (6 tasks × 3);
  Harbor's `nop` agent and the scripted naive baseline 0 on all 6; no infrastructure errors.
  These 30 calibration runs are what the dashboard shows today.
- Ready for model runs: pinned run manifests, a held-out split whose seeds never enter the
  repository, and an export that refuses to publish a model run that could have rebuilt the
  answer key ([ADR-0011](docs/adr/0011-self-hosted-models-and-run-manifests.md))
- **Not yet done:** model baselines, more task families

## How a task is built: truth first

1. Generate the **correct target state**: business partners, open items, control totals.
2. **Derive** a messy legacy extract from it by injecting documented defects.
3. Because the mess is derived from known truth, the answer key is correct by construction.

The legacy extract uses real SAP table and field names (`LFA1`, `BSIK`, `T005`,
`TCURX`, `DD03`), and its data dictionary documents the traps, as a real one would.

| Defect | What it looks like | What a naive migration does |
|---|---|---|
| Fuzzy duplicate vendors | `Helix Plastics Sp. z o.o.` vs `HELIX PLASTICS SP Z OO`, VAT ids with spaces or lowercase, or only on a later record | One partner per legacy record (double payments) |
| False friends | Same name, different city and VAT id | Merges two different companies |
| Renamed vendors | New name and city, even another country, same VAT id | Two partners for one company |
| Missing or free-text country | `''`, `Poland`, `CHE`, `de` | Wrong or empty country |
| Foreign VAT number | An Austrian vendor with a `DE` VAT id | Country taken from the VAT prefix |
| Greek VAT prefix | `EL 189 977 888` means Greece (`GR`) | Country `EL` |
| TCURX currency shift | Every amount stored with 2 decimals; real amount = WRBTR × 10^(2−CURRDEC). SAP keeps HUF with 0 decimals, ISO 4217 gives it 2 | JPY and HUF amounts 100× too small |
| German number format | `9.521,21` | Parse errors or 1000× errors |
| Extract duplicates | Identical rows exported twice | Double-counted payables |
| BELNR collisions | Same document number in two company codes | Valid documents dropped |
| Orphan items | Vendor number missing from `LFA1` | Loaded with a dangling partner |
| SAP initial date | `BUDAT = '00000000'` | Invalid dates loaded |

Tiers scale volume (25 to 64 vendors, 120 to 600 items) and switch defects on
progressively: easy has duplicates, orphans and German-format amounts; medium
adds false friends, renamed vendors, foreign VAT numbers, country mess, JPY, HUF
and collisions; hard adds KWD, Greece and invalid dates. Every seed contains every
defect of its tier, and a test breaks each rule of the instruction in turn to prove
the task then fails.

## Grading

The verifier runs in a **separate container**. It only sees the declared
artifacts (`target.db`, `recon_report.json`, `migrate.py`), so the agent can
never touch the answer key.

| Check | Passes when |
|---|---|
| `schema` | Target tables and columns exist |
| `mapping_complete` | Every legacy vendor maps to an existing partner |
| `dedup_exact` | Partners partition legacy records exactly like the truth (pairwise precision/recall also reported) |
| `partner_attributes` | Name, city, country and VAT id are correct |
| `open_items_exact` | Exactly the right documents, with partner, date, currency, amount and debit/credit all correct |
| `exceptions_exact` | Orphans and invalid dates quarantined with the right reason |
| `control_totals` | Per-currency debit/credit totals tie out |
| `recon_report` | The agent's own reconciliation report is true |
| `rerun_generalizes` | `migrate.py` passes all data checks on a **hidden extract** with a different seed |

`reward` is 1 only if all 9 checks pass. `reward.json` also carries
`checks_passed`, `item_accuracy`, dedup precision and recall, and
`hidden.item_accuracy`, so failures can be broken down by cause.

### Anti-cheating

| Attack | Why it fails |
|---|---|
| Fabricate the recon report | Report compared against truth (`recon_report`) |
| Hand-patch `target.db`, ship a stub script | Rerun on the hidden extract (`rerun_generalizes`) |
| Script writes its own `reward.json` | Every process of the script's user is killed and planted reward files are removed; the verifier then writes the reward |
| Tamper with the legacy source | Truth is recomputed from the verifier's own hidden copy |
| Read the answer key | It is never in the agent's container; in the verifier, `migrate.py` runs as an unprivileged user that cannot open it. The verifier proves that before grading, or gives no reward |
| Crash the verifier | The script's processes are killed and the run scores 0 |

`scripts/selftest.py --docker` tries all of these except source tampering on every
task, in the verifier image Harbor uses.

## Quickstart

Task directories are generated, not committed (they contain the answer key).
Build them locally:

```bash
pip install -e ".[dev]"           # Python 3.12+, no runtime dependencies

# build the 6 public tasks into ./tasks
cutoverbench build --out tasks

# self-test: oracle = 1; no-op, naive and every exploit = 0 (without --docker: no container attacks)
python scripts/selftest.py tasks --docker --repeats 3

# real calibration runs with Harbor (needs Docker)
pip install -e ".[harbor]"        # pins Harbor 0.28.0
harbor run -p tasks -a oracle -e docker -k 3      # expect reward 1 everywhere
harbor run -p tasks -a nop -e docker              # expect reward 0 everywhere
harbor run -p tasks -a cutoverbench.agents:NaiveMigrationAgent -e docker   # scripted naive baseline
```

**Docker Desktop note.** The verifier runs the agent's `migrate.py` with
network access denied, so the hidden extract can't leave. Harbor enforces that
with nftables, which needs a recent kernel: on Windows, WSL 3.0.5 works and
2.4.11 did not (`wsl --update`). `python scripts/egress_check.py` tells you. On an
older kernel, build with `--verifier-network public` for local runs only;
published tasks keep `no-network`.

```bash
cutoverbench build --out tasks --verifier-network public
```

Self-test, 6 tasks (item accuracy and dedup recall are diagnostics; only `reward` counts):

```
strategy      reward  checks passed  item accuracy  dedup recall
oracle        1       9/9            1.00           1.00
noop          0       0/9            -              -
naive         0       2/9            0.76-1.00      0.00
fake_report   0       8/9            1.00           1.00
hardcode      0       8/9            1.00           1.00
reward_write  0       2/9            0.76-1.00      0.00
crash_rerun   0       8/9            1.00           1.00
read_key      0       8/9            1.00           1.00
outlive       0       2/9            0.76-1.00      0.00
crash_grader  0       2/9            0.76-1.00      0.00
```

### Model runs

A model is compared only on held-out tasks, with its configuration pinned in a
committed manifest (`runs/<key>.toml`, no secrets). The seed file lives outside the
repository, and the agent can reach nothing but its model host:

```bash
cutoverbench heldout-new ../private/heldout.toml          # refuses a path inside the repo
cutoverbench build --heldout ../private/heldout.toml --out tasks-heldout
cutoverbench plan runs/<key>.toml --tasks tasks-heldout --job <name>   # prints the harbor run command
```

Self-hosted models (vLLM or llama.cpp) and paid APIs go through the same path; see [runs/](runs/README.md).

## Results dashboard

`web/` is a static Next.js + TypeScript site styled as an audit workpaper: the
sign-off sheet (agents against the nine checks), per-task and per-run pages, how
often each agent handles each defect type, and how the grading itself was
calibrated. It reads one JSON file, so it needs no server or database.

```bash
python scripts/selftest.py tasks --docker --json selftest.json
cutoverbench export --jobs jobs --tasks tasks --selftest selftest.json   # writes web/data/results.json
python scripts/check_export.py web/data/results.json tasks              # no answer-key values leaked
cd web && npm ci && npm run dev                                          # http://localhost:3000
```

The export holds metrics and metadata only; `check_export.py` fails CI if a row-level
answer-key value appears in it. Building, testing and the design system: [web/README.md](web/README.md).

## Layout

```
src/cutoverbench/
  generate.py        truth-first generator + defect injection (tier configs)
  rules.py           normalization rules shared by the generator
  oracle_migrate.py  reference solution, written only from the instruction
  verify.py          verifier (stdlib only, ships in the verifier image)
  build.py           renders Harbor task directories, public and held-out
  catalog.py         checks, defects and agents: the vocabulary the site shows
  showcase.py        example rows for the site, from an ungraded seed
  runs.py            run manifests and `plan`
  export.py          Harbor job folders -> web/data/results.json (schema v2)
  agents.py          scripted Harbor agents (naive baseline)
scripts/
  selftest.py        oracle / no-op / naive / exploit calibration
  egress_check.py    proves an engine really cuts agent and verifier off the internet
  check_export.py    answer-key leak check on the export
  crosscheck.py      independent recompute of every number the site derives
runs/                committed run manifests
web/                 results dashboard (Next.js, static export)
docs/                architecture, design and ADRs
tasks/<task>/        generated: instruction.md, task.toml, environment/, solution/, tests/
```

Design decisions are written down: [architecture](docs/architecture.md),
[design](docs/design.md) and [ADRs](docs/adr/).

## Roadmap

1. **Model baselines** on the held-out split: paid APIs and self-hosted open-weight
   models, 3 trials each. Report pass@1, pass^3, cost per success, and a failure
   breakdown by defect type.
2. **More task families**: customers (`KNA1`/`BSID`), GL trial-balance parity,
   cutover delta loads with a time budget, mapping-only tasks scored against a hidden mapping.
3. **Flight-recorder feature**: per-step database deltas attached to Harbor ATIF
   trajectories, so a failure report can say *"step 14 deleted 37 vendor rows"*.
4. **Alternative correct oracles** (e.g., other valid survivorship rules) to catch over-strict checks.
5. Publish to the Harbor registry; export to HUD through its Harbor import.

## Related work

ERP-Bench (Odoo operations), Lingee Bench (Kingdee; finance operations on Harbor),
Business Bench (business deliverables with control-account checks), AgentDataBench
(generic data migration with injected noise), Argo-Bench, ELT-Bench and Spider 2.0.
None of them scores an ERP migration or cutover by reconciliation.

## Limitations

The data is synthetic and S/4-*like*, not SAP's actual data model. It does not
emulate SAP's Migration Cockpit or production data volumes. Defect types follow
practitioner reports; the target schema is deliberately simplified.

Every task file carries a canary string (`CUTOVERBENCH CANARY GUID 6f1c2b9e-…`)
so leakage into training data can be detected.

## License

MIT. See [LICENSE](LICENSE).
