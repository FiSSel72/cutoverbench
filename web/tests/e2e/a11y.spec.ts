import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import results from "../../data/results.json";

/** Every kind of page the site builds, the 404 included. */
const naive = results.runs.find((r) => r.agent_key.startsWith("naive"))!;
const ROUTES = [
  "/",
  "/tasks/",
  `/tasks/${naive.task}/`,
  `/runs/${naive.id}/`,
  "/defects/",
  "/grading/",
  "/runs/no-such-run/",
];

for (const path of ROUTES) {
  test.describe(path, () => {
    test("has no WCAG 2.1 AA violations axe can find", async ({ page }) => {
      await page.goto(path);
      const { violations } = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      // name each rule and the first offending element, so a failure says what to fix
      expect(violations.map((v) => `${v.id}: ${v.nodes[0]?.target.join(" ")}`)).toEqual([]);
    });

    test("has one h1, a main landmark, and a legend wherever marks appear", async ({ page }) => {
      await page.goto(path);
      await expect(page.locator("h1")).toHaveCount(1);
      await expect(page.getByRole("main")).toHaveCount(1);
      const marks = await page.locator("main :is(.tick, .tm, .gates)").count();
      const legend = await page.locator("main section.legend").count();
      if (marks > legend) expect(legend, "tickmarks without a legend").toBe(1);
    });

    test("labels every scroll region and lets the keyboard reach it", async ({ page }) => {
      await page.goto(path);
      for (const region of await page.locator(".scroll").all()) {
        await expect(region).toHaveAttribute("role", "region");
        await expect(region).toHaveAttribute("tabindex", "0");
        await expect(region).toHaveAttribute("aria-label", /\S/);
      }
    });

    test("does not scroll sideways at 375 px", async ({ page }) => {
      await page.setViewportSize({ width: 375, height: 800 });
      await page.goto(path);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
    });
  });
}

test("the first Tab lands on a skip link that moves focus to the main content", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to content" });
  await expect(skip).toBeFocused();
  await skip.press("Enter");
  await expect(page).toHaveURL(/#main$/);
  await expect(page.locator("#main")).toBeAttached();
});
