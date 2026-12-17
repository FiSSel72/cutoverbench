# ADR-0004: Validate `results.json` at build time with a hand-written typed parser

Status: accepted · 2026-12-17

## Context

The site is a static export: every page is rendered by `next build` from `web/data/results.json`. A malformed or stale file should fail the build with a precise message, not render wrong numbers. The phase plan mentioned Zod. The agreed stack has no runtime dependencies beyond Next and React, and new dependencies need an ADR.

## Decision

- `web/src/lib/schema.ts` exports `parseResults(raw: unknown): Results` and `ResultsError` (with a JSON `path`). About 200 lines of small guards (`obj`, `str`, `int`, `oneOf`, `nullable`, `arrayOf`) that build the typed object field by field.
- Beyond shapes it checks the cross-file invariants listed in `architecture.md` §4.3: references resolve, `run.checks` keys equal the family's checks, `reward === 1` implies all checks pass, shares are in [0, 1], footings tie, the showcase seed is not graded, a ceiling agent exists.
- `lib/data.ts` calls it once at module load; any page import therefore fails `next build` on a bad file. `data.ts` is server-only (imported only by server components), so neither the JSON nor the parser reaches client bundles; `check-build.mjs` verifies this.
- Unknown keys are ignored (additive changes need no bump, ADR-0001); `schema_version` other than 1 is rejected.
- Tests: the real file and `results.synthetic.json` parse; a table of mutated copies each fails with the expected path.

## Alternatives

- **Zod (or Valibot).** Concise and well known; adds a dependency for one file of moderate size, and cross-reference invariants still need hand-written refinements. Reasonable if the schema doubles in size.
- **JSON Schema + Ajv.** Language-neutral contract, but two definitions to keep in step with the TypeScript types and a heavier dependency.
- **Type assertion only (today).** No protection; a renamed key renders "undefined" or a wrong zero.

## Consequences

- No new dependency; the parser is plain TypeScript a reviewer can read top to bottom.
- Its types and the parser can drift only together, since the parser constructs the typed value.
- Slightly more code than a Zod schema; covered by the coverage gate on `src/lib` (ADR-0009).
