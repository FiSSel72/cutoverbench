// Lighthouse CI (architecture §11, ADR-0009): the home page, one task page and one run page,
// desktop preset, median of 3 runs. Ids come from the data, so this is JS rather than JSON.
// Run after `next build`: npx lhci autorun --config=lighthouserc.cjs
const { chromium } = require("@playwright/test");
const results = require("./data/results.json");

const run = results.runs.find((r) => r.agent_key.startsWith("naive")) ?? results.runs[0];
const BASE = "http://localhost:3200";

module.exports = {
  ci: {
    collect: {
      startServerCommand: "npm run serve",
      startServerReadyPattern: "Accepting connections",
      url: [`${BASE}/`, `${BASE}/tasks/${run.task}/`, `${BASE}/runs/${run.id}/`],
      numberOfRuns: 3,
      chromePath: chromium.executablePath(),
      settings: { preset: "desktop", chromeFlags: "--no-sandbox --headless=new" },
    },
    assert: {
      assertions: {
        "categories:performance": ["error", { minScore: 0.9, aggregationMethod: "median-run" }],
        "categories:accessibility": ["error", { minScore: 1, aggregationMethod: "median-run" }],
        "categories:best-practices": ["error", { minScore: 0.95, aggregationMethod: "median-run" }],
        "cumulative-layout-shift": ["error", { maxNumericValue: 0.02, aggregationMethod: "median-run" }],
      },
    },
    // reports stay on the runner: nothing is uploaded to a public server
    upload: { target: "filesystem", outputDir: ".lighthouseci/reports" },
  },
};
