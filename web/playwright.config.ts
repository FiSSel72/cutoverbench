import { defineConfig, devices } from "@playwright/test";

// Runs against the static export in ./out, so build first: npm run build
export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  // no retries anywhere: on Linux a flaky test is a real bug (ADR-0009)
  retries: 0,
  reporter: process.env.CI ? "github" : "list",
  use: { baseURL: "http://localhost:3200", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: {
    command: "npm run serve",
    url: "http://localhost:3200",
    reuseExistingServer: !process.env.CI,
  },
});
