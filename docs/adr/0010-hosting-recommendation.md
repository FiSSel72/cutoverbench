# ADR-0010: Host the static export on Vercel with root `web/` (recommendation)

Status: accepted · 2026-12-17 · deploy postponed by the user; nothing to do until then

## Context

The site is a static export (`web/out/`) with no server. The phase plan names Vercel; ab-test-dashboard used Cloudflare Workers static assets. Static exports ignore `next.config` headers, so cache and security headers must come from the host. On Windows, Next 16.5 writes some prefetch files under the wrong name, so an `out/` built on Windows must not be deployed.

## Decision

- **Vercel**, project root `web/`, framework preset Next.js; the build runs on Vercel's Linux builders; preview deployments per pull request.
- Headers in `web/vercel.json`:

  | Path | Cache-Control |
  |---|---|
  | `/_next/static/(.*)` | `public, max-age=31536000, immutable` |
  | everything else (HTML, RSC `.txt` payloads) | `public, max-age=0, must-revalidate` |

  plus the CSP, `nosniff` and referrer policy in `architecture.md` §12.
- Deploys only from the host's build, never by uploading a local `out/`.

## Alternatives

- **Cloudflare Workers static assets** (`wrangler.jsonc`, `public/_headers`, `not_found_handling: "404-page"`). Equivalent for a static site, configuration in the repo, already familiar from ab-test-dashboard. Choose it if one host for all portfolio projects matters more than Next-native previews.
- **GitHub Pages.** No custom headers, so no CSP or per-path caching.
- **Netlify.** Equivalent; no reason to add a third host.

## Consequences

- Data changes ship with a commit of `web/data/results.json` and a rebuild; there is no runtime data path.
- Hashed assets are cached forever; HTML is revalidated, so a new export is visible on the next load.
