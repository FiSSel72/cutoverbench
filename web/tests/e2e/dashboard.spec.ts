import { expect, test } from "@playwright/test";

test("leaderboard shows the sign-off sheet and calibration agents", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("The books have to balance");
  const sheet = page.getByRole("table", { name: /each agent passed each verifier check/ });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole("rowheader").first()).toContainText("oracle");
  await expect(page.getByRole("img", { name: /oracle, Totals balance: passed in \d+ of \d+ runs/ })).toBeVisible();
});

test("a visitor can drill from tasks to a single run", async ({ page }) => {
  await page.goto("/tasks/");
  await page.getByRole("link", { name: "hard-31" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("ap-vendor-cutover-hard-31");
  await expect(page.getByRole("heading", { name: "What the answer key expects" })).toBeVisible();

  await page.getByRole("link", { name: "naive-baseline" }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("naive-baseline on hard-31");
  await expect(page.getByText("not reconciled")).toBeVisible();
  await expect(page.getByRole("img", { name: "Duplicates merged: failed" })).toBeVisible();
});

test("defect links on a task page land on the defect row", async ({ page }) => {
  await page.goto("/tasks/ap-vendor-cutover-hard-31/");
  await page.getByRole("link", { name: "Greek VAT prefix EL" }).click();
  await expect(page).toHaveURL(/\/defects\/#greek_vat$/);
  await expect(page.locator("#greek_vat")).toBeInViewport();
});

test("every page has one h1 and a working main landmark", async ({ page }) => {
  for (const path of ["/", "/tasks/", "/defects/", "/about/"]) {
    await page.goto(path);
    await expect(page.locator("h1")).toHaveCount(1);
    await expect(page.getByRole("main")).toBeVisible();
  }
});
