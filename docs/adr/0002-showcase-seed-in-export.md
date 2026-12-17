# ADR-0002: The showcase block is built by the export from a guarded, non-graded seed

Status: accepted · 2026-12-17 (the use of seed 907 was decided by the user)

## Context

The approved first screen shows real legacy rows next to what the answer key expects: one vendor in three spellings, a yen amount stored with two decimals, an orphan item, free-text countries, and a footing. Graded tasks' answer-key values must never reach the site, so the rows come from a showcase extract (tier `medium`, seed 907) that is not graded. The mockups read a hand-made sample file from `_workspace/`; the site needs a reproducible source.

## Decision

- New module `src/cutoverbench/showcase.py` with `SHOWCASE = ShowcaseSpec(tier="medium", seed=907)` and `build_showcase(spec) -> dict`. It calls `generate()` in-process (no task directory) and selects slices deterministically (lowest-`LIFNR` cluster with ≥ 3 records, first false-friend pair, first four bad-country records, first JPY and EUR items by doc id, first orphan by doc id). It marks `dirty` fields with the generator's own rules, so TypeScript never re-implements them.
- `cutoverbench export` includes the block; there is no separate command, so one export always produces one consistent file.
- **Three guards that the seed is never graded:**
  1. `build_showcase` raises `ShowcaseSeedError` if the seed is in `build.graded_seeds()` (every `RELEASE` seed and every seed + `HIDDEN_SEED_OFFSET`).
  2. `tests/test_showcase.py` asserts the same for `SHOWCASE`, and that every slice is found (a generator change fails the test, not the page).
  3. `parseResults` rejects a file whose `showcase.seed` equals any task's seed or whose `showcase.graded` is not `false`.
- The leak check (ADR-0003) scans everything **except** `showcase`, whose answer-key values are public by design.

## Alternatives

- **A separate `cutoverbench showcase --seed 907` step writing its own file.** Explicit, but two files can drift and the site would validate two contracts.
- **Commit the sample JSON.** Simple, but it is a copy that silently goes stale when the generator changes.
- **Show rows from a graded task.** Rejected by the user's decision.

## Consequences

- The home page's exhibit is reproducible from `cutoverbench export` alone.
- Changing the showcase seed is one constant; the guards make a graded choice impossible.
- The showcase is AP-family-specific; a second family does not get an exhibit automatically (ADR-0008).
