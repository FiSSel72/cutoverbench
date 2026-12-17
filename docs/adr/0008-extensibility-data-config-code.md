# ADR-0008: Families, checks, defects and agents are data; the site renders N of each

Status: accepted · 2026-12-17

## Context

Planned growth: model agents (Phase 2), customers `KNA1`/`BSID`, GL trial balance and delta-load families (Phase 4), possibly more checks and defects. Today check names live in `labels.ts`, defects in `export.py`, "nine checks" and "six tasks" in copy, calibration roles in components, and "defects in a task" is inferred from tier rates.

## Decision

- **Data, exported:** families with their ordered checks, tiers and footing labels; checks; metrics; defects with targeting checks; agents with roles; per task the injected defects (the generator records `truth["injected"]`) and footings. Components read only these.
- **Config, in Python:** `RELEASE` (tier, seed) pairs, `TIERS` rates, `catalog.CALIBRATION` (Harbor agent name → role, note), `catalog.AGENT_DISPLAY` (optional display names).
- **Code, by necessity:** a new family's generator, oracle, verifier checks and instruction template; a new defect's injection; a new check's implementation in `verify.py`; optional bespoke run-note sentences in `web/src/lib/notes.ts` (a generic sentence from `check.metrics` is the default).
- Counts in copy are computed (`numberWord(family.checks.length)`, task and run totals).
- `verify.py` keeps its own check list because it ships alone into the verifier image; `tests/test_verify.py` pins it to the catalog.
- **Deferred:** a `families/<key>/` package with a small `Family` record, introduced with the second family, not before.
- **Not generic by design:** the home page's showcase exhibit (A-1, A-2) stays AP-specific.

## Alternatives

- **A plugin registry or entry points for families now.** Machinery for one family; the interface would be guessed.
- **Per-family pages and components.** Fast for the second family, a rewrite by the fourth.
- **Infer defects from tier rates (today).** Can claim a defect that the generator never injected for a given seed.

## Consequences

- A new model agent, check or defect needs no site change; a new family needs Python work and catalog entries, no site work.
- `results.json` holds the vocabulary, so wording changes are Python edits reviewed alongside the grader.
- Copy that names a fixed number must be written as a template; the ui-designer should know.
