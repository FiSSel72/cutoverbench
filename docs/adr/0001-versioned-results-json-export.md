# ADR-0001: A versioned, allowlisted `results.json` with the catalog inside it

Status: accepted · 2026-12-17

## Context

`cutoverbench export` turns Harbor job folders into the one file the site reads. Today it has no version, the site casts it without checking (`raw as unknown as Results`), check names and agent notes live in TypeScript (`labels.ts`) while defect labels live in Python, and calibration roles are hard-coded in components. Harbor's `result.json` also carries local paths (`trial_uri: file:///C:/Users/...`) and agent configuration that must never be published.

## Decision

- `results.json` carries `schema_version: 1` (integer major). Additive changes do not bump it; renames, removals, type changes and new required fields do, together with the parser and the committed fixture.
- The export is an **allowlist**: every output field is named in `export.py`; Harbor's `config` object is never copied.
- The domain vocabulary moves into a new `src/cutoverbench/catalog.py` and is exported as `catalog`: families (ordered checks, tiers, footing labels), checks (label, short label, detail, passes-when, related metrics), metrics, defects (label, targeting checks, looks-like, naive-does). The site holds UI copy only.
- `agents[]` is exported: key (URL-safe), Harbor name, model, display name (`nop` → "no-op"), role `calibration | compared`, calibration role `ceiling | partial | floor`, note. Unknown agents are `compared`.
- Runs keep raw facts (`reward`, `checks`, `metrics` with nulls, `error: {type, message}`, `task_checksum`); status is derived on the site.
- Task counts become generic `footings` (lines with sign and source, and a total), so any family's B-1 renders without new components. No line is exported as a remainder.
- `harness.version` comes from the job's `lock.json`; `selftest` from `scripts/selftest.py --json`.

## Alternatives

- **Keep v0 and add fields ad hoc.** Cheapest now, but the site cannot tell a stale file from a broken one, and every family adds TypeScript labels.
- **Labels stay in TypeScript.** Keeps the export lean, but a new check or defect then needs edits in two languages; the export is the natural owner of benchmark vocabulary.
- **JSON Schema file as the contract.** Language-neutral, but needs a validator dependency on at least one side and duplicates the TypeScript types. See ADR-0004.

## Consequences

- The web build can fail early and precisely on a mismatch (ADR-0004).
- Adding a check, defect or family is a catalog edit, not a site edit (ADR-0008).
- `results.json` grows by a few KB of catalog text; negligible.
- The current `web/data/results.json` must be regenerated from `jobs/` once; the jobs are still on disk.
