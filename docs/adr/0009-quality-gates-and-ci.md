# ADR-0009: Quality gates in CI, sized to the project

Status: accepted · 2026-12-17

## Context

CI today: ruff (check and format), task build, the self-test, ESLint, `tsc`, Vitest, `next build` and a Playwright smoke test. There are no Python unit tests, no accessibility automation, no coverage gate, no size budget and no web formatter. CLAUDE.md requires WCAG AA, keyboard access, 375 px without page-level horizontal scroll and no raw hex. ab-test-dashboard's playbook added axe, coverage thresholds, an independent cross-check, build budgets and Lighthouse.

## Decision

| Gate | Where | New dev dependency |
|---|---|---|
| pytest for `rules`, `generate`, `verify`, `export`, `showcase`, `catalog` | Python job | `pytest` |
| `scripts/check_export.py` leak and contract check (ADR-0003) | Python job | — |
| `scripts/crosscheck.py --check` (ADR-0005) | Python job | — |
| Prettier check | web job | `prettier` |
| `lint:tokens` (no hex in components and routes) | web job | — |
| Vitest coverage on `src/lib`: 95% lines, statements, functions; 90% branches | web job | `@vitest/coverage-v8` |
| `web/scripts/check-build.mjs`: gzip budgets, no `results.json` content in client chunks, client-component count | web job | — (Node `zlib`) |
| Playwright on every route, desktop and Pixel 7: axe (WCAG 2.1 AA tags), one `h1`, legend, `scrollWidth ≤ 375` at 375 px, skip link, focusable scroll regions, drill-down and anchors | web job | `@axe-core/playwright` |
| Playwright `retries: 0` in CI | web job | — |
| Lighthouse CI on `/`, one task page and one run page, desktop preset, median of 3: performance ≥ 0.90, accessibility 1.0, best practices ≥ 0.95, CLS ≤ 0.02 | web job | `@lhci/cli` |

Not adopted: a Python coverage threshold (the self-test is the real gate for grading code; qa-auditor measures coverage when auditing), mutation testing in CI (qa-auditor runs it on demand), visual regression snapshots (the ui-designer reviews screenshots at 1280 and 375 at milestones).

## Alternatives

- **Skip Lighthouse.** axe already covers most accessibility rules, and the site is static. Kept because the phase plan promises a score and it catches regressions such as a render-blocking font; it costs one dev dependency and about a minute of CI.
- **Retries in CI.** Hide flakiness. The Windows prefetch bug does not affect Linux, so a flaky test on CI is a real bug.

## Consequences

- Four new web dev dependencies and one Python dev dependency; no runtime dependencies.
- CI time grows by about 3 minutes.
- Every CLAUDE.md design rule has an automated check except "oracle written only from `instruction.md`", which stays a review rule.
