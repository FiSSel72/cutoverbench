---
name: test-audit
description: Method for judging CutoverBench's test suites (Python generator/verifier and the web dashboard) — coverage, mutation score, what each test is worth, and which tests are obsolete, repeated, tautological or too weak to catch a bug. Use when auditing, pruning or adding tests, or before release.
---

# Test audit — is each test worth keeping?

A test is worth keeping if it **fails when the code is wrong in a way that matters**. Line coverage shows only that code ran. Measure, in order of trust:

1. **Mutation score** — inject small bugs and rerun; a surviving mutant is a bug the suite would ship.
2. **Per-test value** — which tests kill which mutants; which are the only one to catch something; which catch nothing.
3. **Coverage** — only to find code no test runs.

## Tooling

| Suite | Exists today | Missing (propose the smallest setup) |
| --- | --- | --- |
| Python calibration | `python scripts/selftest.py tasks [--repeats N]`: oracle = 1, no-op/naive/exploits = 0 | — |
| Python unit tests | none | `pytest` for `rules.py`, `verify.py` checks, `export.py`; `coverage.py`; mutation with `mutmut` on `rules.py`, `verify.py`, `generate.py` |
| Web unit | `npm test` (Vitest) in `web/` | `@vitest/coverage-v8` thresholds; Stryker over `web/src/lib` |
| Web e2e | `npm run test:e2e` (Playwright, desktop + mobile) against `web/out` | `@axe-core/playwright` |

The calibration self-test is the strongest test the repo has: it is a mutation test of the *grader* (each exploit strategy is a deliberate wrong solution). Judge new verifier checks by whether a new self-test strategy proves they bite.

## How important is the code under test?

1. **Critical — wrong reward.** `verify.py` checks, `rules.py` normalisation, `generate.py` truth and defect injection, `build.py` isolation settings (network, artifacts, reward written last). A bug here mis-scores every agent.
2. **High — misleading the reader.** `export.py` (dropped runs, wrong agent grouping), `web/src/lib/stats.ts` (rank, solve rate, defect catch), dashboard labels that overclaim.
3. **Medium — rejecting or mangling input.** Export of errored or partial Harbor results, schema drift in `results.json`.
4. **Low.** Formatting helpers, layout.

A surviving mutant in tier 1 is a blocker; in tier 4 a nit.

## Taxonomy of tests not worth their keep

| Kind | How to spot it | Action |
| --- | --- | --- |
| Kills nothing | `toBeDefined`, `length > 0`, assert on a value no mutant changes | strengthen to the exact value, or delete |
| Subsumed | another test kills every mutant it kills | delete or merge with `it.each`/`parametrize` — unless it is the named guard for a CLAUDE.md rule |
| Tautological | expected value computed by the code under test or copied from its output (e.g. from the oracle's output) | replace with a value from the generator's truth or a hand-checked number |
| Obsolete | names, ids, copy or behaviour that no longer exist | grep the source; delete or rewrite |
| Implementation-coupled | private structure, call order, whole-object snapshots | assert observable output |
| Copy pinned without reason | exact sentence equality where intent is "mentions X" | `toContain` / regex |
| Duplicated across layers | e2e re-checking what a unit test pins | keep e2e for wiring, routing, anchors, keyboard, axe, layout |
| Flaky | timers, order dependence; Windows-only Next export prefetch bug | wait on state; judge e2e on Linux |

## What the suites must keep, whatever the numbers say

One clear guard per CLAUDE.md rule: oracle = 1 and every exploit = 0; answer key absent from `results.json`; errored runs counted as failures; reconciled requires all nine checks; calibration agents labelled.

## Report

Numbered findings: severity (blocker / should-fix / nit), tier, `file:line`, kind, evidence, one action (delete / merge / strengthen / rewrite / add). Then before/after numbers if changes were made.
