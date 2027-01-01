import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";
for (const theme of ["light", "dark"]) for (const width of [390, 768, 1440]) {
  test(`${theme} ${width}px fielding analytics`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript((value) => localStorage.setItem("ciq-theme", value), theme);
    const api = await installMockApi(page);
    await page.goto("/players/ba607b88?tab=fielding");
    await expect(page.getByRole("tab", { name: "Fielding" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("heading", { name: "Career Fielding Summary" })).toBeVisible();
    await expect(page.getByRole("img", { name: /Season fielding chart/ })).toBeVisible();
    await expect(page.getByRole("region", { name: "Detailed fielding matches" }).getByText("Shortened")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    await page.getByRole("region", { name: "Fielding match history" }).getByText("Match filters").click();
    await page.getByRole("combobox", { name: "Season", exact: true }).selectOption("2025");
    await expect.poll(() => api.requests.some((r) => r.path.endsWith("/fielding/matches") && r.searchParams.season === "2025")).toBe(true);
    await page.getByRole("checkbox", { name: "Include shortened innings" }).click();
    await expect.poll(() => api.requests.some((r) => r.path.endsWith("/fielding/dismissal-types") && r.searchParams.include_shortened === "false")).toBe(true);
    expect(api.requests.filter((r) => r.path.endsWith("/fielding/overview"))).toHaveLength(1);
    api.assertClean();
  });
}
