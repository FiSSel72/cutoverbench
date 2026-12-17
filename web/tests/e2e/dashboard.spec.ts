import { expect, test } from "@playwright/test";

test("results page shows calibration agents as reference rows", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("The books have to balance");
  const oracle = page.getByRole("rowheader", { name: /^oracle/ }).first();
  await expect(oracle).toContainText("ceiling");
  await expect(page.getByRole("region", { name: "Checks by agent", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Tickmarks" })).toBeVisible();
});

test("a visitor can drill from tasks to a single run", async ({ page }) => {
  await page.goto("/tasks/");
  await page.getByRole("link", { name: "hard-31" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("ap-vendor-cutover-hard-31");
  await expect(page.getByRole("heading", { name: "Open-item rows (BSIK) must tie out" })).toBeVisible();

  await page.getByRole("link", { name: "naive baseline" }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("naive baseline on hard-31");
  await expect(page.getByText("Not reconciled", { exact: true })).toBeVisible();
  await expect(page.getByRole("row", { name: /Duplicates merged.*failed/ })).toBeVisible();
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
    ["/about/", "How grading works"],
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
  for (const path of ["/", "/tasks/", "/tasks/ap-vendor-cutover-hard-31/", "/defects/", "/about/"]) {
    await page.goto(path);
    const width = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(width, path).toBeLessThanOrEqual(375);
  }
});
