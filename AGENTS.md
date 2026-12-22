# CutoverBench

A Harbor-format benchmark where AI agents migrate an SAP-ECC-style extract (vendors + open AP items) into an S/4-style schema, graded by deterministic reconciliation against a hidden answer key plus a rerun of the agent's script on an unseen extract. `web/` is the static results dashboard.

## Stack

Python 3.12 package `src/cutoverbench/` (stdlib only at runtime; ruff) · Harbor 0.28 + Docker for real runs · `web/`: Next.js 16 (static export) · TypeScript strict · SCSS (Sass 1.x) · Vitest · Playwright. CI: `.github/workflows/ci.yml`. Read `web/AGENTS.md` before writing Next.js code: this Next version differs from training data; its docs are in `web/node_modules/next/dist/docs/`.

## Non-negotiable rules

These stay in the entry file on purpose (ICM's entry file normally only routes): they must load in every session, and a link can go unread.

- **The answer key never leaves the verifier.** No row-level answer-key values (partners, tax ids, document ids, amounts, control totals) in `web/data/`, the agent container, task instructions or logs. Graded tasks may publish only the aggregate counts allowlisted in ADR-0003; `scripts/check_export.py` enforces it. Example rows on the site come from the showcase seed, never a graded or hidden seed.
- **No model results are published until agents cannot rebuild the answer key:** agent egress limited to the model API, and published results graded on held-out seeds that are not in the repo (architecture §15).
- **Truth first.** The generator creates the correct answer, then damages a copy. Never derive expected values from the dirty extract or from the oracle's output.
- **The grader is deterministic and model-free.** No LLM judges. Reward is all-or-nothing over the nine checks; partial-credit numbers are diagnostics only.
- **Calibration holds.** `scripts/selftest.py --docker`: oracle = 1 on every task and repeat; no-op, naive and every exploit strategy = 0. Any change to generator, rules, oracle or verifier reruns it.
- **The oracle is written only from `instruction.md`.** If the oracle needs knowledge the instruction doesn't give, the instruction is wrong.
- **Be honest in the UI.** Calibration agents are labelled as such; no model claims without runs; errored runs count as failures, never dropped.
- **Design code:** dashboard components use the `--cb-*` tokens and the primitives in the SCSS partials under `web/src/styles/` (entry `main.scss`, ADR-0012): colours only in `tokens/_color.scss`, breakpoints only through the `min-*`/`max-*` mixins, per-device sizes through `fluid-size()`. WCAG AA, colour never the only signal, keyboard navigable, 375 px without page-level horizontal scroll, reduced motion respected.

## Agents

Definitions in `.claude/agents/`; each writes its report into the current work item's folder in `_workspace/items/`.

- `ui-designer` — design directions, mockups, design spec, tokens, visual/UX critique of the running dashboard; preloads `benchmark-dashboard-design`, `frontend-design`, `ui-ux-pro-max`, `dataviz`.
- `architect` — architecture of the package, task format, export contract and dashboard; writes `docs/architecture.md` and `docs/adr/`.
- `grader-reviewer` — audits task realism, defect design, verifier checks, reward hacking and metric wording; recomputes numbers independently.
- `qa-auditor` — audits both test suites (Python and web): coverage, mutation score, worthless or missing tests; preloads `test-audit`.

## Repository hygiene

This repo is the showcase: source, tests, config and concise reviewer-facing docs only. Explorations, mockups, screenshots, plans, working notes, reviews and scratch scripts go in `_workspace/` — a separate, git-ignored repo, organised as one folder per work item; its `AGENTS.md` routes it. Generated `tasks/` and Harbor `jobs/` are never committed (they hold the answer key and local paths). The held-out seed file lives outside both repositories (`cutoverbench heldout-new` refuses a path inside them); never copy it in. Never commit or push: stage changes and propose a one-line Conventional Commits message.

## Layout

- `src/cutoverbench/` — `generate.py` (truth + defects), `rules.py`, `oracle_migrate.py`, `verify.py`, `build.py` (Harbor tasks), `catalog.py` (vocabulary), `showcase.py` (public example rows, seed 907), `export.py` (results.json schema v2), `runs.py` (run manifests, `plan`), `agents.py` (scripted Harbor agents), `baselines/`
- `scripts/selftest.py` — calibration; `--docker` grades in the verifier image and adds the container attacks (`--json`, which feeds the export, needs it); `scripts/check_export.py` — answer-key leak check (CI)
- `runs/` — committed run manifests, one per compared agent configuration (no secrets)
- `web/` — dashboard: `src/lib/` (types, data, pure stats + tests), `src/components/`, `src/app/` (routes), `tests/e2e/`
- `docs/` — design, architecture, ADRs (created by the agents)
