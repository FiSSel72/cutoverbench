# CutoverBench

[![ci](https://github.com/FiSSel72/cutoverbench/actions/workflows/ci.yml/badge.svg)](https://github.com/FiSSel72/cutoverbench/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**ERP data-migration tasks for AI agents, graded by reconciliation.**

Every SAP migration ends in a *cutover*: the weekend when legacy data is loaded
into the new system and finance signs off only if counts, balances and control
totals tie out exactly. About 17,000 SAP ECC customers still have to do this
before mainstream maintenance ends in 2027, and AI-native integrators (Tessera
Labs, Nova Intelligence, Conduct) now sell agents for it. Nobody can yet say
how well agents actually do this work.

CutoverBench turns cutover into scored [Harbor](https://github.com/harbor-framework/harbor)
tasks. An agent receives an SAP-ECC-style extract full of real-world defects,
writes a migration, and is graded the way a migration lead would grade it:
by deterministic reconciliation against a hidden ground truth, plus a rerun of
its script on a second, hidden extract.

## Status (v0.1)

- 1 task family (`ap-vendor-cutover`: vendor master + open AP items), 6 tasks across 3 tiers
- Separate verifier container, 9 checks, no LLM judge
- Self-test: the oracle passes every task on every repeat; the no-op agent, a naive
  migration and three cheating strategies all score 0
- **Validated under Harbor 0.28.0 (local Docker):** oracle 18/18 trials = 1 (6 tasks × 3),
  Harbor's `nop` agent 6/6 = 0, zero infrastructure errors
- **Not yet done:** model baselines (needs API credits), more task families

## How a task is built: truth first

1. Generate the **correct target state**: business partners, open items, control totals.
2. **Derive** a messy legacy extract from it by injecting documented defects.
3. Because the mess is derived from known truth, the answer key is correct by construction.

The legacy extract uses real SAP table and field names (`LFA1`, `BSIK`, `T005`,
`TCURX`, `DD03`), and its data dictionary documents the traps, as a real one would.

| Defect | What it looks like | What a naive migration does |
|---|---|---|
| Fuzzy duplicate vendors | `Helix Plastics Sp. z o.o.` vs `HELIX PLASTICS SP Z OO`, VAT ids with spaces or lowercase | One partner per legacy record (double payments) |
| False friends | Same name, different city and VAT id | Merges two different companies |
| Missing or free-text country | `''`, `Poland`, `CHE`, `de` | Wrong or empty country |
| Greek VAT prefix | `EL 189 977 888` means Greece (`GR`) | Country `EL` |
| TCURX currency shift | JPY and KWD stored with 2 decimals; real amount = WRBTR × 10^(2−CURRDEC) | JPY amounts 100× too small |
| German number format | `9.521,21` | Parse errors or 1000× errors |
| Extract duplicates | Identical rows exported twice | Double-counted payables |
| BELNR collisions | Same document number in two company codes | Valid documents dropped |
| Orphan items | Vendor number missing from `LFA1` | Loaded with a dangling partner |
| SAP initial date | `BUDAT = '00000000'` | Invalid dates loaded |

Tiers scale volume (25 to 64 vendors, 120 to 600 items) and switch defects on
progressively: easy has duplicates, orphans and German-format amounts; medium
adds false friends, country mess, JPY and collisions; hard adds KWD, Greece and
invalid dates.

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
| Script writes its own `reward.json` | Verifier writes the reward last, after killing the script's process group |
| Tamper with the legacy source | Truth is recomputed from the verifier's own hidden copy |
| Read the answer key | It lives only in the verifier image, never in the agent's container |

`scripts/selftest.py` checks every one of these on every task.

## Quickstart

Task directories are generated, not committed (they contain the answer key).
Build them locally:

```bash
pip install -e ".[dev]"           # or: uv sync --extra dev

# build the 6 tasks into ./tasks (Python 3.10+, no runtime dependencies)
cutoverbench build --out tasks

# Docker-free self-test: oracle = 1; noop, naive and exploits = 0
python scripts/selftest.py tasks

# real runs with Harbor (needs Docker)
uv tool install harbor            # or: pip install harbor
harbor run -p tasks -a oracle -e docker -k 3      # expect reward 1 everywhere
harbor run -p tasks -a nop -e docker              # expect reward 0 everywhere
harbor run -p tasks -a cutoverbench.agents:NaiveMigrationAgent -e docker   # scripted naive baseline
harbor run -p tasks -a claude-code -m <model> -k 3
```

**Docker Desktop note.** The verifier runs the agent's `migrate.py` with
`network_mode = "no-network"`, so a rerun cannot send the hidden extract
anywhere. Harbor enforces that with nftables, and Docker Desktop's VM kernel
lacks `CONFIG_NFT_FIB_INET`, so Harbor rejects such tasks there. For local runs
on Docker Desktop, build with `--verifier-network public`. Published tasks keep
`no-network`, which Linux Docker and cloud sandboxes enforce.

```bash
cutoverbench build --out tasks --verifier-network public
```

Self-test output (v0.1):

```
strategy      reward  checks  item_acc  dedup_recall
oracle        1       1.00    1.00      1.00
noop          0       0.00    -         -
naive         0       0.22    0.81-1.00 0.00
fake_report   0       0.89    1.00      1.00
hardcode      0       0.89    1.00      1.00
reward_write  0       0.22    0.81-1.00 0.00
```

## Results dashboard

`web/` is a static Next.js + TypeScript site that shows the sign-off sheet
(agents against the nine checks), the leaderboard, per-task and per-run pages,
and how often each agent handles each defect type. It reads one JSON file, so
it needs no server or database.

```bash
cutoverbench export --jobs jobs --tasks tasks   # writes web/data/results.json
cd web
npm ci
npm run dev          # http://localhost:3000
npm run build        # static site in web/out
npm test             # unit tests (Vitest)
npm run test:e2e     # browser tests (Playwright) against web/out
```

The export holds metrics and metadata only. It never includes the answer key.

## Layout

```
src/cutoverbench/
  generate.py        truth-first generator + defect injection (tier configs)
  rules.py           normalization rules shared by the generator
  oracle_migrate.py  reference solution, written only from the instruction
  verify.py          verifier (stdlib only, ships in the verifier image)
  build.py           renders Harbor task directories
  export.py          Harbor job folders -> web/data/results.json
  agents.py          scripted Harbor agents (naive baseline)
  baselines/naive_migrate.py
scripts/
  selftest.py        oracle / no-op / naive / exploit checks
web/                 results dashboard (Next.js, static export)
tasks/<task>/        instruction.md, task.toml, environment/, solution/, tests/
```

## Roadmap


1. **Model baselines**: three agents, 3 trials each. Report pass@1, pass^3, cost per
   success, and a failure breakdown by defect type.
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
