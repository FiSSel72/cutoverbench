# CutoverBench dashboard

Static Next.js 16 + TypeScript site for CutoverBench results, styled as an audit
workpaper. Every page is prerendered at build time from one file,
`data/results.json`, which `cutoverbench export` writes from Harbor job folders. No
server, no database, two client components.

| Route                     | Shows                                                                                                                 |
| ------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| `/`                       | the sign-off sheet: every agent against the nine checks, reconciled k/n with a 95% Wilson interval, failure diagnosis |
| `/tasks/`, `/tasks/[id]/` | each task's tier, seeded defects and footings (how the legacy rows reconcile to the target)                           |
| `/runs/[id]/`             | one trial: verdict, every check, diagnostics, cost and duration                                                       |
| `/defects/`               | how often each agent handles each defect type                                                                         |
| `/grading/`               | how the grader was calibrated: self-test strategies and their scores                                                  |

## Commands

```bash
npm ci
npm run dev            # http://localhost:3000
npm run build          # static site in out/
npm run lint           # ESLint + the design-token lint
npm run format:check   # Prettier
npm run typecheck      # tsc, strict
npm test               # Vitest with coverage gates on src/lib (95/90/95/95)
npm run check:build    # page budgets and a scan for data leaking into client JS
npm run test:e2e       # Playwright + axe on out/ (build first)
npm run lighthouse     # Lighthouse CI on out/
```

CI runs all of these on Linux, with Playwright retries off so flakiness shows.

## How the numbers stay trustworthy

- **Validated at build time.** `src/lib/schema.ts` parses `results.json` against
  schema v2 with a hand-written parser; a wrong type, a check that doesn't exist or a
  footing that doesn't tie out fails the build ([ADR-0004](../docs/adr/0004-build-time-validation-hand-written-parser.md)).
- **Derived in pure functions, checked twice.** Rates, intervals, pass^k, ranks and
  matrices live in `src/lib/` and are unit-tested. `scripts/crosscheck.py` recomputes
  the same figures independently in Python, and the tests compare both
  ([ADR-0005](../docs/adr/0005-derived-numbers-pure-ts-and-crosscheck.md)).
- **Honest labels.** Calibration agents are marked as such, errored runs count as
  failures, and no model is ranked without runs.

## Budgets

`npm run check:build` fails the build if any page ships more than 190 KB of JavaScript,
the CSS exceeds 20 KB or fonts 80 KB, the home page's HTML exceeds 40 KB (20 KB for
other pages), or more than two client components exist. Lighthouse must score 1.0 on
accessibility and at least 0.9 on performance.

## Design system

SCSS partials under `src/styles/`, compiled from `main.scss`
([ADR-0012](../docs/adr/0012-scss-design-system-without-tailwind.md)):

```
tokens/      colour, type, space, shape; emitted as --cb-* custom properties
abstracts/   rem(), fluid-size(), the min-*/max-* breakpoint mixins
base/        reset, typography, accessibility helpers
layout/      the workpaper frame and columns
components/  one partial per primitive (schedule, matrix, tick marks, verdict, ...)
```

- Colours exist only in `tokens/_color.scss`; `npm run lint:tokens` fails on a colour
  anywhere else.
- Breakpoints only through the mixins (360, 576, 768, 1024, 1200, 1440 px); sizes
  that vary by device use `fluid-size()`, a rem `clamp()` so text still zooms.
- WCAG 2.1 AA, checked by axe on every route; usable at 375 px without page-level
  horizontal scroll; keyboard navigable; reduced motion respected.

The design rationale is in [docs/design.md](../docs/design.md).

## Windows

Next 16.5 on Windows writes some prefetch files under the wrong name: hover prefetch
logs 404s in a local preview, and Playwright tests that click between pages can fail
at random. Pages still load. Linux builds are not affected, so run the browser tests
in the Playwright image:

```bash
docker run --rm -e CI=1 -v "$PWD:/src:ro" mcr.microsoft.com/playwright:v1.66.0-noble bash -c \
  "mkdir /w && cd /src && tar --exclude=node_modules --exclude=.next --exclude=out -cf - . | tar -xf - -C /w \
   && cd /w && npm ci && npm run build && npx playwright test"
```

**Deploy only an `out/` built on Linux** (CI or the host's own build), never one built
on Windows. On Vercel, set the project root to `web/`.
