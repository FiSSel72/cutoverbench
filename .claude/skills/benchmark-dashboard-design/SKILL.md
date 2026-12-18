---
name: benchmark-dashboard-design
description: Design principles and review checklist for the CutoverBench results dashboard — eval-leaderboard UX, failure diagnosis, data-viz rules, accessibility, tokens, and Next.js static-export feasibility. Use when designing, mocking up, restyling or reviewing any page of the dashboard.
---

# Benchmark dashboard design — principles & checklist

The product: a public results site for an agent benchmark in which AI agents migrate a legacy ERP extract and are graded by reconciliation. Two readers:

1. **Engineers at AI-agent and eval startups** — want to know if the benchmark is rigorous, where agents fail, and how to run it.
2. **Hiring managers** skimming a portfolio — want to understand what it is and why it is good in 30 seconds.

Every page answers, in order: _What is being tested? → Can I trust the grader? → Which agent does best, and how sure are we? → Where and why do agents fail? → How do I reproduce it?_

Ground truth for numbers: `web/data/results.json` (from `cutoverbench export`). Never invent figures in the reference rendering.

## 1. Benchmark UX

- **The task is concrete.** Show a real slice of the dirty extract next to the clean target (a duplicate vendor pair, a yen amount with the TCURX shift, an orphan item). People trust what they can see.
- **Pass is binary; diagnostics are not.** "Reconciled" (all nine checks) is the headline. Checks passed, item accuracy and dedup precision/recall are diagnostics, visually secondary, never mixed into the rank.
- **Uncertainty is shown.** With k trials per task: pass@1 with its spread or interval, pass^k (all k succeed). Small n is stated ("6 tasks × 3 trials").
- **Calibration is visible.** Oracle (ceiling) and no-op (floor) appear as reference rows, styled as instruments, not competitors. The naive baseline shows what partial effort earns.
- **Failure is the interesting part.** Per agent: which checks fail, which defects are missed, a heatmap of agent × defect. A run page explains a failure in plain words ("loaded 12 orphan items into the ledger instead of exceptions").
- **Honest gaps.** No model runs yet → say so and show the empty state as an invitation ("Run an agent with Harbor, then export"). Errors count as failures and are labelled. No cost shown for scripted agents.
- **Cost and time matter** for agent builders: cost per reconciled task, wall time, tokens — once model runs exist.
- **Reproduce in one place:** commands, Harbor version, task checksum, commit.

## 2. Data-viz rules

- Tables are the primary instrument; charts support. Right-align numbers, tabular figures, consistent decimals (rates 0–1 dp %, currency 2 dp).
- Check/defect matrices: colour **and** shape/text per state (pass, fail, partial); never colour alone.
- Bars start at zero; no 3D, no pies, no dual axes; direct labels over legends.
- Agent palette is categorical and colour-blind safe; pass/fail semantics are separate from agent colours.
- Everything is static SVG/HTML rendered at build time; no client-side chart library unless an ADR justifies it.

## 3. Layout & interaction

- Desktop: header/nav → what it is (one sentence + concrete example) → leaderboard → check/defect diagnosis → tasks → how grading works → reproduce.
- Mobile 375 px: no page-level horizontal scroll; wide matrices scroll **inside their container** with a sticky first column, or become stacked cards.
- Deep links: every task, run, agent and defect has a URL; anchors for defect rows.
- States: no model runs yet, single agent, many agents (10+), errored runs, missing metrics.

## 4. Visual system

- Tokens as `--cb-*` custom properties emitted from `web/src/styles/tokens/`: surface, text, muted, rule, pass, fail, partial; type scale (fixed, plus fluid roles via `fluid-size()`); spacing (4 px base); radius. Breakpoints only through the `min-*`/`max-*` mixins in `abstracts/`.
- WCAG AA: text ≥ 4.5:1, large text and UI ≥ 3:1, in every theme offered.
- One web font family maximum (variable font OK). Inline SVG icons, no icon fonts.
- Restraint: one bold element per page; hierarchy by size/weight before colour.

## 5. Review checklist

- [ ] A newcomer understands what an agent has to do from the first screen.
- [ ] Reconciled vs diagnostics clearly separated; rank uses only reconciled.
- [ ] Oracle/no-op/naive shown as calibration, not as competitors.
- [ ] Every number matches `results.json`; n and trials stated.
- [ ] Failure diagnosis per check and per defect, colour never the only signal.
- [ ] Empty state for "no model runs yet" is honest and actionable.
- [ ] Works for 3 agents and for 15; for 6 tasks and for 60.
- [ ] 375 px: no page-level horizontal scroll; matrices usable.
- [ ] AA contrast, focus visible, keyboard reachable, reduced motion.
- [ ] Feasible as a Next.js static export with SCSS partials and inline SVG.
