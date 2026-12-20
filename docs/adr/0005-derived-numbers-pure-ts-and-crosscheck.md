# ADR-0005: Derived numbers are pure TypeScript, checked against an independent Python cross-check

Status: accepted · 2026-12-17 (Wilson interval, its label and the task count beside k/n were decided by the user)

## Context

The site's claim is that its numbers can be trusted. Every figure beyond a raw run field is derived: reconciled k/n, the 95% Wilson interval, pass^k, rank, diagnostic means, check × agent, defect × agent and agent × task matrices, footings and run notes. Tests whose expected values are computed by the code under test, or copied from its output, prove nothing. The design phase already has an independent implementation of most of these figures in `_workspace/items/01_dashboard-design/tools/cbdata.py`.

## Decision

- All derivations live in `web/src/lib` (`stats`, `matrices`, `footing`, `notes`, `marks`, `format`) as pure functions of the parsed `Results`. Components only format and lay out.
- The definitions are written once, in `architecture.md` §5 (errored run counts as a failure; Wilson with z = 1.959963984540054 clamped to [0, 1]; pass^k only for uniform trials ≥ 2; rank by rate, then Wilson lower bound, then name; calibration agents never ranked; check cell n = runs on tasks whose family has the check; defect cell needs every targeting check; footing never derives a line).
- `scripts/crosscheck.py` (stdlib, `python -I`) implements them **from that table**, shares no code with `web/src/lib`, and writes full-precision figures for `web/data/results.json` and `web/tests/fixtures/results.synthetic.json` into `web/tests/fixtures/expected.json`. Vitest compares at 1e-9 relative. CI runs `crosscheck.py --check`, which fails if the committed `expected.json` is stale.
- `cbdata.py` seeds `crosscheck.py`; it moves into the repo because CI runs it, as in ab-test-dashboard.
- Copy-level checks (rounding, "n/a", "1 trial per task") are separate Vitest cases with literal expected strings.

## Alternatives

- **Vitest with hand-computed expectations only.** Fine for small cases (kept), but does not cover the real file or a 21-agent fixture.
- **Compute the figures in Python and export them.** One implementation, but then the site cannot render a new grouping without a schema change, and the export would mix facts with presentation.
- **No cross-check; trust review.** The grader-reviewer would recompute by hand each time results change.

## Consequences

- Two implementations to keep in step; a definition change touches the table, the TypeScript and the Python, and the cross-check fails until all three agree. That friction is intended.
- About 200 lines of Python in `scripts/`, run in the Python CI job.
- The grader-reviewer can audit one table instead of reading TypeScript.
