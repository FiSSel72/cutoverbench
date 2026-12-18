import { expect, test } from "@playwright/test";
import results from "../../data/results.json";

/** A naive-baseline run: its page has the longest notes, so it is the one most likely to overflow. */
const RUN = `/runs/${results.runs.find((r) => r.agent_key.startsWith("naive"))!.id}/`;

test("results page shows calibration agents as reference rows", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("every count and total still ties out");
  const oracle = page.getByRole("rowheader", { name: /^oracle/ }).first();
  await expect(oracle).toContainText("ceiling");
  for (const ref of ["A-1", "A-2", "A-3", "A-4", "A-5", "A-6"]) {
    await expect(page.getByRole("heading", { level: 2, name: new RegExp(`^${ref} `) })).toBeVisible();
  }
  for (const name of ["Results table", "Results by task", "Checks by agent", "Defects by agent"]) {
    await expect(page.getByRole("region", { name, exact: true })).toBeVisible();
  }
  await expect(page.getByRole("heading", { name: "Tickmarks" })).toBeVisible();
});

test("with no model agent graded, the results table says so where the row will land", async ({ page }) => {
  await page.goto("/");
  const table = page.getByRole("region", { name: "Results table", exact: true });
  await expect(table.getByText("Awaiting first model run.")).toBeVisible();
  await expect(table.getByText("cutoverbench export --jobs jobs")).toBeVisible();
  await expect(page.getByRole("button", { name: /Show all/ })).toHaveCount(0);
});

test("the showcase exhibit marks dirty values and ties its footing", async ({ page }) => {
  await page.goto("/");
  const exhibit = page.locator("section.exhibit");
  await expect(exhibit.getByRole("heading", { name: /One vendor, three spellings/ })).toBeVisible();
  await expect(exhibit.locator("td.dirty").first()).toBeVisible();
  await expect(
    page.getByRole("table", { name: "Open-item rows (BSIK) must tie out" }).getByText("Footed"),
  ).toBeAttached();
});

test("a visitor can drill from tasks to a single run", async ({ page }) => {
  await page.goto("/tasks/");
  await page.getByRole("link", { name: "hard-31" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Task hard-31");
  await expect(page.getByRole("table", { name: "Open-item rows (BSIK) must tie out" })).toBeVisible();
  // calibration runs are filed last, so the oracle's come before the naive baseline's
  const runs = page.getByRole("region", { name: "Runs", exact: true });
  const agents = await runs.getByRole("rowheader").allTextContents();
  expect(agents.findIndex((a) => a.startsWith("oracle"))).toBeLessThan(agents.findIndex((a) => a.startsWith("naive")));

  await runs.getByRole("link", { name: "naive baseline" }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("naive baseline on task hard-31");
  await expect(page.locator(".verdict")).toContainText(/Not reconciled: \d of 9 checks failed/);
  // a run page belongs to Tasks, without claiming to be the Tasks page
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Tasks" })).toHaveAttribute(
    "aria-current",
    "true",
  );
  await expect(page.getByRole("row", { name: /Duplicates merged.*exception/ })).toContainText("Targets in this task");
  await page.getByRole("link", { name: "Task hard-31" }).click();
  await expect(page).toHaveURL(/\/tasks\/ap-vendor-cutover-hard-31\/$/);
});

test("defect links on a task page land on the defect row", async ({ page }) => {
  await page.goto("/tasks/ap-vendor-cutover-hard-31/");
  await page.getByRole("link", { name: "Greek VAT prefix EL" }).click();
  await expect(page).toHaveURL(/\/defects\/#greek_vat$/);
  await expect(page.locator("#greek_vat")).toBeInViewport();
});

test("every page has one h1, a main landmark and the current page marked", async ({ page }) => {
  for (const [path, nav] of [
    ["/", "Results"],
    ["/tasks/", "Tasks"],
    ["/defects/", "Defects"],
    ["/grading/", "How grading works"],
  ]) {
    await page.goto(path);
    await expect(page.locator("h1")).toHaveCount(1);
    await expect(page.getByRole("main")).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: nav })).toHaveAttribute(
      "aria-current",
      "page",
    );
  }
});

test("no page scrolls sideways at 375 px", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  for (const path of ["/", "/tasks/", "/tasks/ap-vendor-cutover-hard-31/", RUN, "/defects/", "/grading/"]) {
    await page.goto(path);
    const width = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(width, path).toBeLessThanOrEqual(375);
  }
});

test("the grading page shows the self-test from the export, every strategy as expected", async ({ page }) => {
  await page.goto("/grading/");
  const selftest = page.locator("section:has(#g2) table");
  await expect(selftest.getByRole("row")).toHaveCount(results.selftest!.rows.length + 1);
  await expect(selftest.getByText("as expected", { exact: true })).toHaveCount(results.selftest!.rows.length);
  await expect(page.getByRole("region", { name: "Checks", exact: true }).getByRole("row")).toHaveCount(
    results.catalog.checks.length + 1,
  );
});

test("the defect register anchors every defect and the old /about/ address is gone", async ({ page }) => {
  await page.goto("/defects/");
  for (const d of results.catalog.defects) await expect(page.locator(`tr#${d.key}`)).toContainText(d.label);
  const res = await page.goto("/about/");
  expect(res?.status()).toBe(404);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("No page at this address");
  await page.getByRole("main").getByRole("link", { name: "How grading works" }).click();
  await expect(page).toHaveURL(/\/grading\/$/);
});

test("at 375 px the matrices keep a 9rem first column, so an agent column fits beside it", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto("/");
  for (const name of ["Checks by agent", "Defects by agent"]) {
    const region = page.getByRole("region", { name, exact: true });
    const first = await region.locator("tbody th[scope=row]").first().boundingBox();
    const box = await region.boundingBox();
    expect(first!.width, name).toBeLessThanOrEqual(9 * 16 + 1);
    expect(box!.width - first!.width, name).toBeGreaterThan(100);
  }
});
