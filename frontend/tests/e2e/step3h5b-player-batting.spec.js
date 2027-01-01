import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";

for (const theme of ["light", "dark"]) {
  for (const width of [390, 1440]) {
    test(`${theme} ${width}px batting analytics`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((value) => localStorage.setItem("ciq-theme", value), theme);
      const api = await installMockApi(page);
      await page.goto("/players/ba607b88?tab=batting");
      await expect(page.getByRole("tab", { name: "Batting" })).toHaveAttribute("aria-selected", "true");
      await expect(page.getByRole("heading", { name: "Career Batting Summary" })).toBeVisible();
      await expect(page.getByRole("img", { name: /runs on the left axis and strike rate on the right axis/ })).toBeVisible();
      await expect(page.getByRole("heading", { name: "Detailed Batting Innings History" })).toBeVisible();
      await expect(page.getByRole("region", { name: "Batting position statistics" }).getByText("Simultaneous first appearance")).toBeVisible();
      await expect(page.getByRole("region", { name: "Detailed batting innings" }).getByText("75*")).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
      await page.getByRole("region", { name: "Batting innings history" }).getByText("Innings filters").click();
      await page.getByRole("combobox", { name: "Season" }).selectOption("2025");
      await expect.poll(() => api.requests.some((request) => request.path.endsWith("/batting/innings") && request.searchParams.season === "2025")).toBe(true);
      await page.getByRole("checkbox", { name: "Include shortened innings" }).click();
      await expect(page.getByRole("checkbox", { name: "Include shortened innings" })).not.toBeChecked();
      await expect.poll(() => api.requests.some((request) => request.path.endsWith("/batting/positions") && request.searchParams.include_shortened === "false")).toBe(true);
      expect(api.requests.filter((request) => request.path.endsWith("/batting/overview"))).toHaveLength(1);
      expect(api.requests.some((request) => /matchups|phases|\/form/.test(request.path))).toBe(false);
      api.assertClean();
    });
  }
}
