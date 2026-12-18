# ADR-0007: `tokens.css` and `base.css` are the design code; Tailwind v4 without preflight

Status: superseded by [ADR-0012](0012-scss-design-system-without-tailwind.md) · was accepted 2026-12-17 (direction C, light only, Public Sans and the blue/red/brown pencil colours were decided by the user)

## Context

The approved design ships as two plain CSS files: `web/src/styles/tokens.css` (`--cb-` custom properties) and `web/src/styles/base.css` (workpaper, schedules, tickmarks as CSS masks, gate strip, stacked rows, sticky scroll regions). The final mockups use exactly these files with no Tailwind and no preflight, and their 375 px and contrast results were measured that way. Spec §9 maps the tokens into Tailwind with `@theme inline`. Tailwind v4 puts its layers in `theme, base, components, utilities`; unlayered CSS beats every layer, and preflight resets lists, headings and tables that `base.css` relies on.

## Decision

`web/src/app/globals.css`:

```css
@layer theme, base, components, utilities;
@import "tailwindcss/theme.css" layer(theme);
@import "tailwindcss/utilities.css" layer(utilities);
@import "../styles/tokens.css";
@import "../styles/base.css" layer(components);

@theme {
  --color-*: initial;   /* no default palette: raw colours cannot be used */
}
@theme inline {
  --color-surface: var(--cb-surface);
  /* … the rest of spec §9 … */
  --font-sans: var(--cb-font-sans);
}
html { --cb-font-sans: var(--font-public-sans), ui-sans-serif, system-ui, sans-serif; }
```

- **No preflight:** `base.css` is the reset, so pages render as the mockups did.
- **`base.css` in the `components` layer:** utilities can still adjust spacing or layout where a component needs it.
- **Public Sans via `next/font/google`**, variable weight, roman, `subsets: ["latin"]`, `variable: "--font-public-sans"`. next/font renames the family, so the literal `"Public Sans"` in `tokens.css` is overridden on `html`.
- Components use `base.css` classes first, Tailwind utilities for small layout, never hex. `npm run lint:tokens` fails on a hex colour in `src/components` or `src/app`.
- The draft's green-bar `@theme`, Recursive font, `.ledger`/`.figure`/`.pen` classes, `Marks.tsx` and `SignOffSheet.tsx` are deleted.

## Alternatives

- **Spec §9 as written (`@import "tailwindcss"` with preflight, `base.css` unlayered).** Preflight would change list markers, heading sizes and table defaults relative to the approved mockups, and unlayered `base.css` would silently beat every utility.
- **Rewrite `base.css` as Tailwind classes in components.** Loses the single source the designer owns and the mockups link to.
- **`next/font/local` with a committed woff2.** Builds offline; adds a binary to the repo. Fallback if Google Fonts is unreachable in CI.

## Consequences

- The mockups and the site share one stylesheet, so a design fix lands in one place.
- `bg-red-500` and friends do not exist; only semantic utilities (`bg-paper`, `text-muted`).
- `next build` needs network access to fetch the font once; CI and Vercel have it.
- This refines spec §9's import block; the token mapping itself is unchanged.
