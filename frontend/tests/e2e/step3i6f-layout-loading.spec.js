import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";

function gate() {
  let release;
  const promise = new Promise((resolve) => { release = resolve; });
  return { promise, release };
}

async function expectFooterBelowViewport(page) {
  const footer = await page.locator("footer").boundingBox();
  const viewport = page.viewportSize();
  expect(footer.y).toBeGreaterThanOrEqual(viewport.height);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
}

test("mobile fielding route keeps the footer below the viewport through delayed overview stages", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const batting = gate();
  const fielding = gate();
  const api = await installMockApi(page, { handler: async (req) => {
    if (req.path.endsWith("/batting/overview")) { await batting.promise; return false; }
    if (req.path.endsWith("/fielding/overview")) { await fielding.promise; return false; }
    return false;
  } });
  await page.goto("/players/ba607b88?tab=fielding");
  await expect(page.getByText("Loading player profile...")).toBeVisible();
  await expectFooterBelowViewport(page);
  batting.release();
  await expect(page.getByRole("heading", { name: "V Kohli" })).toBeVisible();
  await expect(page.getByText("Loading fielding overview...")).toBeVisible();
  await expectFooterBelowViewport(page);
  fielding.release();
  await expect(page.getByRole("heading", { name: "Career Fielding Summary" })).toBeVisible();
  api.assertClean();
});

test("desktop phases loading reserves cohort and chart space above Statistical Context", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const phases = gate();
  const api = await installMockApi(page, { handler: async (req) => {
    if (req.path.endsWith("/batting/phases")) { await phases.promise; return false; }
    return false;
  } });
  await page.goto("/players/ba607b88?tab=phases");
  await expect(page.getByRole("heading", { name: "Phase-wise Performance" })).toBeVisible();
  await expect(page.getByText("Loading phase analytics...")).toBeVisible();
  await expectFooterBelowViewport(page);
  const context = await page.getByRole("heading", { name: "Statistical Context" }).boundingBox();
  expect(context.y).toBeGreaterThanOrEqual(page.viewportSize().height);
  phases.release();
  await expect(page.getByRole("heading", { name: "Eligible full-20-over innings cohort" })).toBeVisible();
  api.assertClean();
});
