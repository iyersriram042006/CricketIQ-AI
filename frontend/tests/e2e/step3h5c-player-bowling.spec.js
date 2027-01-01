import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { installMockApi } from "./helpers/mockApi.js";

async function expectValidDefinitionLists(page, heading, label) {
  await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
  await expect(page.locator("dt").filter({ hasText: label })).toHaveCount(1);

  const audit = await new AxeBuilder({ page })
    .withRules(["definition-list", "dlitem"])
    .analyze();

  expect(audit.violations).toEqual([]);
}


for (const theme of ["light", "dark"]) {
  for (const width of [390, 768, 1440]) {
    test(`${theme} ${width}px bowling analytics`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((value) => localStorage.setItem("ciq-theme", value), theme);
      const api = await installMockApi(page);
      await page.goto("/players/ba607b88?tab=bowling");
      await expect(page.getByRole("tab", { name: "Bowling" })).toHaveAttribute("aria-selected", "true");
      await expect(page.getByRole("heading", { name: "Career Bowling Summary" })).toBeVisible();
      await expect(page.getByRole("img", { name: /wickets on the left axis and economy on the right axis/ })).toBeVisible();
      await expect(page.getByRole("heading", { name: "Detailed Bowling Innings History" })).toBeVisible();
      await expectValidDefinitionLists(page, "Bowling Discipline", "Legal delivery %");
      await expect(page.getByRole("region", { name: "Detailed bowling innings" }).getByText("Shortened")).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
      await page.getByRole("region", { name: "Bowling innings history" }).getByText("Innings filters").click();
      await page.getByRole("combobox", { name: "Season", exact: true }).selectOption("2025");
      await expect.poll(() => api.requests.some((request) => request.path.endsWith("/bowling/innings") && request.searchParams.season === "2025")).toBe(true);
      await page.getByRole("checkbox", { name: "Include shortened innings" }).click();
      await expect.poll(() => api.requests.some((request) => request.path.endsWith("/bowling/discipline") && request.searchParams.include_shortened === "false")).toBe(true);
      expect(api.requests.filter((request) => request.path.endsWith("/bowling/overview"))).toHaveLength(1);
      expect(api.requests.some((request) => /matchups|phases|\/form$/.test(request.path))).toBe(false);
      api.assertClean();
    });
  }
}
