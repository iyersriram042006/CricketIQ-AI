import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";

async function expectTabInsideStrip(page, name) {
  const strip = page.getByRole("tablist", { name: "Player analytics", exact: true }).locator("xpath=..");
  const tab = page.getByRole("tab", { name });
  await expect(tab).toHaveAttribute("aria-selected", "true");
  await expect.poll(async () => {
    const outer = await strip.boundingBox();
    const inner = await tab.boundingBox();
    return inner.x >= outer.x - 1 && inner.x + inner.width <= outer.x + outer.width + 1;
  }).toBe(true);
}

async function expectChevronInside(page, name) {
  const select = page.getByRole("combobox", { name });
  const box = await select.boundingBox();
  const chevron = await select.locator("xpath=..").locator("svg").boundingBox();
  expect(chevron.x).toBeGreaterThanOrEqual(box.x);
  expect(chevron.x + chevron.width).toBeLessThanOrEqual(box.x + box.width);
}

test("mobile selected tab stays in view on direct URL, tab change and browser history", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const api = await installMockApi(page);
  await page.goto("/players/ba607b88?tab=form");
  await expectTabInsideStrip(page, "Form & Consistency");
  expect(await page.evaluate(() => scrollY)).toBe(0);
  await page.getByRole("tab", { name: "Batting", exact: true }).click();
  await expectTabInsideStrip(page, "Batting");
  await page.goBack();
  await expectTabInsideStrip(page, "Form & Consistency");
  await expect(page.getByRole("tab", { name: "Batting", exact: true })).toBeFocused();
  const pageY = await page.evaluate(() => scrollY);
  await page.getByRole("tab", { name: "Batting", exact: true }).press("End");
  await expect(page.getByRole("tab", { name: "Form & Consistency" })).toBeFocused();
  await expectTabInsideStrip(page, "Form & Consistency");
  expect(await page.evaluate(() => scrollY)).toBe(pageY);
  api.assertClean();
});

test("select chevrons stay within compact controls and wide tables show a scroll cue", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const api = await installMockApi(page);
  await page.goto("/players/ba607b88?tab=form");
  for (const name of ["Form role", "Form history", "Consistency cohort"]) {
    await expectChevronInside(page, name);
  }
  await expect(page.getByText("Scroll table horizontally")).toBeVisible();
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(page.getByText("Scroll table horizontally")).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByText("Scroll table horizontally")).toBeVisible();
  await page.getByRole("combobox", { name: "Form role" }).selectOption("bowling");
  await expect(page.getByRole("heading", { name: "Detailed Form History (Bounded Window)" })).toBeVisible();
  await expect(page.getByText("Scroll table horizontally")).toBeVisible();
  api.assertClean();
});

test("shared inline selects retain alignment in pagination and the dashboard chart", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const api = await installMockApi(page);
  await page.goto("/players");
  await expectChevronInside(page, "Per page");
  await page.getByRole("combobox", { name: "Per page" }).selectOption("25");
  await expect(page.getByText("Showing 1-25 of 60 players")).toBeVisible();
  await page.goto("/");
  await expectChevronInside(page, "Show");
  api.assertClean();
});

test("career chart reduces tick labels without dropping innings", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const api = await installMockApi(page, { handler: (req) => req.path.endsWith("/career-progression") ? { body: Array.from({ length: 80 }, (_, i) => ({ match_id: i + 1, season: "2025", runs: i % 10 })) } : false });
  await page.goto("/players/ba607b88");
  const chart = page.getByRole("img", { name: /Line chart showing cumulative career runs across 80 innings/ });
  await expect(chart).toBeVisible();
  await expect.poll(() => chart.locator(".recharts-xAxis .recharts-cartesian-axis-tick").count()).toBeGreaterThan(1);
  expect(await chart.locator(".recharts-xAxis .recharts-cartesian-axis-tick").count()).toBeLessThan(20);
  api.assertClean();
});

test("unequal analytics card pairs align at the top without stretching", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const api = await installMockApi(page);
  for (const [tab, heading] of [["overview", "Season-wise Performance"], ["batting", "Opponent Performance"], ["bowling", "Opponent Performance"], ["fielding", "Opponent Performance"]]) {
    await page.goto(`/players/ba607b88?tab=${tab}`);
    const card = page.getByRole("heading", { name: heading, exact: true }).first().locator("xpath=ancestor::section[1]");
    await expect(card).toBeVisible();
    expect(await card.evaluate((element) => getComputedStyle(element.parentElement).alignItems)).toMatch(/^(flow-start|start|flex-start)$/);
  }
  api.assertClean();
});
