# Dashboard design

The results dashboard (`web/`) is a static site that shows how agents do on CutoverBench and why the grade can be trusted.

## Who it is for

- **Engineers building agents, sandboxes and evals.** They want to know whether the grader is rigorous, where agents fail, and how to reproduce a run.
- **Reviewers skimming the project.** They need to understand in about 30 seconds what an agent has to do and how it is graded.

Every page answers, in order: what is tested, why the grade can be trusted, which agent does best and how sure we are, where runs fail, and how to reproduce them.

## Concept: an audit workpaper

A migration is signed off at cutover when every count and total ties out to evidence. That is exactly what the verifier does, so the site borrows the auditor's workpaper:

- **Each page is a workpaper with a reference** (A results, B task, C run, D defects, G method). Its header says who prepared it (a deterministic verifier, no model judge), from what evidence (the runs and tasks) and as of when.
- **Content sits in schedules.** These are ruled tables with footed totals, not cards.
- **Every figure carries a tickmark** that says how it was verified:

| Mark | Meaning |
|---|---|
| ✓ (blue) | Agreed to the answer key |
| ⊗ (red) | Exception |
| ◐ | Passed on some runs only |
| ⚠ | Errored run |
| F | Footed: the rows above add up to the total |
| R | Recomputed by the verifier from its own copy |

  A legend appears on every page.
- **The first screen shows the task concretely.** Real rows from a showcase extract (one vendor spelled three ways, a yen amount stored with two decimals, an item for a missing vendor) sit next to what the answer key expects, and the row counts visibly tie out. The showcase extract comes from a separate seed that is not one of the graded tasks, so no graded answer key is ever published.

## Principles

1. **One rank.** Agents are ranked only by runs reconciled, meaning all nine checks passed. Partial-credit numbers are grouped as diagnostics that never change the rank.
2. **Calibration is a scale, not a competitor.**
   - The oracle (ceiling) sits above the compared agents.
   - The naive script (partial effort) and the no-op agent (floor) sit below them.
   - Together they show that the grader pays for the full job and nothing less.
3. **Uncertainty is stated.**
   - Runs reconciled are shown as k/n with the task count.
   - A 95% Wilson interval is labelled "runs treated as independent".
   - pass^3 counts tasks where all three trials pass.
4. **Failure is the interesting part.** Two matrices show it:
   - checks × agents, with each check naming the defects it targets;
   - defects × agents.

   Run pages explain each failed check using only that run's checks and metrics and the task's defects.
5. **Honest gaps.**
   - Until a model agent has run, the results table says "Awaiting first model run" and gives the exact commands, in the place where its row will land.
   - Errored runs count as failures and are labelled.
   - Missing metrics read "n/a".
6. **Restraint.** One typeface, a graphite-and-paper palette, and colour reserved for tickmarks. The memorable part is the footing itself: numbers that visibly add up.

## Visual system

- **Tokens.** `web/src/styles/tokens/` holds Sass maps emitted as `--cb-*` custom properties: colours (the only place a colour value may appear), type scale, 4 px spacing, radius. The few sizes the design sets per device (page title, lede, page gutters) are fluid between 360 and 1200 px. Breakpoints are used only through the `min-*`/`max-*` mixins.
- **Primitives.** One SCSS partial per primitive under `web/src/styles/components/` and `layout/`:
  - workpaper frame and header;
  - schedule tables with reference, group and total rows;
  - tickmarks, drawn as CSS masks, so the markup is only text;
  - the nine-block gate strip;
  - stacked mobile rows;
  - scroll containers with a sticky first column;
  - legend and banner.
- **Type.** Public Sans, one variable family, with tabular lining figures throughout.
- **Colour.**

| Role | Colour |
|---|---|
| Paper | `#ffffff` |
| Backdrop | `#f3f6f9` |
| Graphite ink | `#262a31` |
| Pencil grey | `#59626e` |
| Pass (blue pencil) | `#1e4fc2` |
| Fail (red pencil) | `#be2a22` |
| Partial (brown pencil) | `#8a5300` |

  Pass and fail are blue against red rather than green against red, so they stay distinct under red–green colour blindness. Each also has its own glyph shape and text.
- **Theme.** Light only: a workpaper reads as paper.

## Accessibility

- WCAG AA contrast for every text and background pair. The lowest text pair is red pencil on the highlight row, at 4.99:1. Ratios are computed from `tokens/_color.scss`.
- Colour is never the only signal: glyph shape plus text for every state, a legend, and screen-reader text for counts.
- Keyboard: a visible focus ring, a skip link, and focusable scroll regions.
- 375 px wide with no page-level horizontal scroll:
  - result tables stack into labelled rows;
  - matrices scroll inside their container with a sticky first column.
- Reduced motion is respected (there is no motion). Forced-colours mode keeps the tickmark glyphs visible, and pages print cleanly.
- Static HTML and CSS only, rendered at build time, with no client-side chart library.
