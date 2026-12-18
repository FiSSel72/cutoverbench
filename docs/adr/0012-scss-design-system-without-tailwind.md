# ADR-0012: SCSS partials are the design code; fluid sizes; Tailwind removed

Status: accepted · 2026-12-18 (SCSS, the breakpoint set and the fluid-size formula were chosen by the user). Supersedes [ADR-0007](0007-styling-tokens-base-css-tailwind.md).

## Context

ADR-0007 kept the approved design as two plain files, `tokens.css` and `base.css` (836 lines), and loaded Tailwind v4 without preflight for layout utilities. In practice no component uses a Tailwind class: every class comes from `base.css`, and `lint:tokens` already stops raw colours. The single stylesheet had grown past what one person can scan, its two breakpoints (900 and 640 px) were written as literals, and type and spacing jumped at those widths instead of scaling. Tailwind v4's documentation says it is not designed to be combined with Sass; Next 16 compiles SCSS once `sass` is installed.

## Decision

- **SCSS partials in `web/src/styles/`**, one entry, `main.scss`, imported by `app/layout.tsx`:
  - `abstracts/`: functions and mixins only, no CSS output. `rem()`, `fluid-size()` and the breakpoint mixins.
  - `tokens/`: `_color.scss`, `_type.scss`, `_space.scss`, `_shape.scss` as Sass maps, emitted on `:root` as the same `--cb-*` custom properties as before. Components and partials read the properties, never the maps, so forced-colours and print keep working at run time.
  - `base/` (reset, typography, accessibility), `layout/` (workpaper, columns), `components/` (one partial per primitive), `utilities/`.
  - A component's responsive, forced-colours and print rules live in its own partial.
- **Breakpoints:** `sm` 360, `ms` 576, `md` 768, `lg` 1024, `xl` 1200, `2xl` 1440, used only through `min-*` and `max-*` mixins, written in range syntax: `min-lg` is `width >= 1024px`, `max-lg` is `width < 1024px`. The usual `max-width: 1023.99px` overlaps: Chromium measures widths in 1/64 px steps, so it still matches at exactly 1024 px and both rules apply there (measured; this is why Bootstrap uses `.98`). Lightning CSS compiles the range to `not (min-width: 1024px)`, which older browsers read too. The old 900 px rules map to `max-lg`, the 640 px rules to `max-md`. The mixins are `screen` only; layouts that should also apply on paper say so with `@media print`.
- **Fluid sizes:** `fluid-size($min, $max, $min-vw: 360px, $max-vw: 1200px)` grows linearly between the two widths and is clamped outside them. Inputs are px; the output is rem, so text follows the reader's browser font-size setting (WCAG 1.4.4). Only sizes the design sets per device are fluid: page title 28→38 px, lede 16→18, workpaper reference 21→28, page gutter 16→40, bottom padding 24→32, exhibit padding 12→20. Table text and the 4 px spacing scale stay fixed, so the schedules keep their rhythm.
- **Tailwind removed** (`tailwindcss`, `@tailwindcss/turbopack`, the Turbopack loader rule, `globals.css`). With no utilities, there are no layers and no preflight question.
- **`npm run lint:tokens`** now scans `src/components`, `src/app` and `src/styles`, and allows colour values only in `tokens/_color.scss`.

## Alternatives

- **Keep Tailwind next to SCSS.** Unused, and its build step is not meant to run on Sass output.
- **CSS Modules (`*.module.scss`) per component.** Scopes class names, but the classes are a shared vocabulary (a schedule is used by six components), and the mockups and screenshots refer to them by name.
- **Plain CSS split into files with `clamp()` written by hand.** No preprocessor, but the breakpoints and the fluid formula would be repeated as literals.

## Consequences

- One dev dependency (`sass`, held at 1.x: Next 16.5 declares `sass@^1` as its peer) replaces two.
- At 360 px and below, and at 1200 px and above, pages render as before; in between, title, lede, reference block and gutters scale smoothly. Layout switches move from 900 to 1024 px (columns stack, header fields go to two per row, legend to two columns) and from 640 to 768 px (stacked table rows, frameless page).
- The mockups in `_workspace` still link the old `base.css`; they are history, not the source.
