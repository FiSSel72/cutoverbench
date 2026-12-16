# CutoverBench dashboard

Static Next.js + TypeScript site for CutoverBench results. Every page is
prerendered at build time from `data/results.json`, which
`cutoverbench export` writes from Harbor job folders.

```bash
npm ci
npm run dev        # http://localhost:3000
npm run build      # static site in out/
npm test           # Vitest unit tests for the scoring helpers
npm run test:e2e   # Playwright tests against out/ (build first)
```

Deploy `out/` to any static host. On Vercel, set the project root to `web/`.

Note: on Windows, Next 16.5 writes some prefetch files under the wrong name, so
hover prefetch logs 404s in a local preview, and the Playwright tests that click
between pages can fail at random. Pages still load. Builds on Linux, including
CI and Vercel, are not affected; to check locally, run the tests in the
`mcr.microsoft.com/playwright` Docker image.
