# ADR-0006: Routes, `/grading/` instead of `/about/`, and server-only rendering

Status: accepted · 2026-12-17 (deferring `/agents/[key]/` and collapsing leaderboards over 20 agents were decided by the user)

## Context

The spec's page inventory lists `/`, `/tasks/`, `/tasks/[id]/`, `/runs/[id]/`, `/defects/`, `/about/` (titled "How grading works", workpaper G) and a later `/agents/[key]/`. Next 16.5's static export supports dynamic routes only with `generateStaticParams` and `dynamicParams = false`, and does not support redirects, rewrites or headers. The drafts render everything on the server except the nav.

## Decision

- Routes: `/`, `/tasks/`, `/tasks/[id]/`, `/runs/[id]/`, `/defects/`, `/grading/`, plus `app/not-found.tsx` (`out/404.html`). `/agents/[key]/` is not built until model runs exist; agent keys are already URL-safe in the export.
- **`/grading/` replaces `/about/` with no redirect.** It matches the nav label and the workpaper. The site has never been deployed and nothing links to `/about/`, so there is nothing to redirect. If a redirect is ever needed after deploy, use a static page with `<meta http-equiv="refresh">` and a canonical link, or the host's redirect rules.
- Every page is a server component; data access goes through server-only `lib/data.ts`. Client code is limited to `WpNav` (`usePathname` for `aria-current`) and `MoreRows`, the "Show all" toggle that exists only when more than 20 compared agents are present (top 10 visible, reference rows always visible, all rows shown under `<noscript>`).
- Run URLs use the Harbor trial UUID; task URLs use the full task id; anchors follow the spec (`#a3`…`#a6`, `#{defect_key}`).

## Alternatives

- **Keep `/about/`.** No change needed, but the URL disagrees with the page title and nav.
- **A `<details>` disclosure for "Show all".** No JavaScript, but `<details>` is not valid inside a table body and breaks the stacked mobile layout.
- **Server-render the full list, hide with CSS only (`:has()` checkbox).** Works without JS, but a checkbox hack is harder to make accessible than a button with `aria-expanded`.

## Consequences

- At most two small client components; the rest of the JS is the framework floor (budget in ADR-0009).
- The e2e suite and nav change from `/about/` to `/grading/` in one commit.
- Adding the agent page later is a new route plus `generateStaticParams` over `results.agents`; no data change.
