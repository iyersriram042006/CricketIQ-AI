import { expect, test } from "@playwright/test";
import { installMockApi } from "./helpers/mockApi.js";

test.describe("Step 2D theme and font foundation", () => {
  test("loads self-hosted WOFF2 fonts locally with zero external requests", async ({
    page,
  }) => {
    const apiSpy = await installMockApi(page);
    const fontResponses = [];

    page.on("response", (res) => {
      if (res.url().includes("/fonts/")) {
        fontResponses.push({ url: res.url(), status: res.status() });
      }
    });

    await page.goto("/");
    await expect(
      page.getByRole("heading", { level: 1, name: "Cricket. Beyond the Scorecard." }),
    ).toBeVisible();
    await page.evaluate(() => document.fonts.ready);

    // Preloaded local fonts loaded HTTP 200
    expect(fontResponses.some((r) => r.url.endsWith("/fonts/inter-latin.woff2") && r.status === 200)).toBe(true);
    expect(fontResponses.some((r) => r.url.endsWith("/fonts/manrope-latin.woff2") && r.status === 200)).toBe(true);
    apiSpy.assertClean();
  });

  test("resolves system theme, exposes light and dark CSS tokens, and persists across reload", async ({
    page,
  }) => {
    const apiSpy = await installMockApi(page);

    // Default system preference = light
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/");
    await expect(
      page.getByRole("heading", { level: 1, name: "Cricket. Beyond the Scorecard." }),
    ).toBeVisible();

    const lightTokens = await page.evaluate(() => {
      const root = document.documentElement;
      const styles = getComputedStyle(root);
      return {
        hasLight: root.classList.contains("light"),
        pref: root.getAttribute("data-theme-preference"),
        scheme: root.style.colorScheme,
        canvas: styles.getPropertyValue("--ciq-canvas").trim().toLowerCase(),
        surface: styles.getPropertyValue("--ciq-surface").trim().toLowerCase(),
        primary: styles.getPropertyValue("--ciq-primary").trim().toLowerCase(),
        onSurface: styles.getPropertyValue("--ciq-on-surface").trim().toLowerCase(),
        success: styles.getPropertyValue("--ciq-success").trim().toLowerCase(),
        warning: styles.getPropertyValue("--ciq-warning").trim().toLowerCase(),
        neutral: styles.getPropertyValue("--ciq-neutral").trim().toLowerCase(),
        focus: styles.getPropertyValue("--ciq-focus-ring").trim().toLowerCase(),
      };
    });
    expect(lightTokens).toMatchObject({
      hasLight: true,
      pref: "system",
      scheme: "light",
      canvas: "#f9f9ff",
      surface: "#fff",
      primary: "#004bd3",
      onSurface: "#111c2d",
    });
    expect(lightTokens.success).not.toBe("");
    expect(lightTokens.warning).not.toBe("");
    expect(lightTokens.neutral).not.toBe("");
    expect(lightTokens.focus).not.toBe("");

    // OS switches to dark while preference is still system
    await page.emulateMedia({ colorScheme: "dark" });
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
      .toBe(true);

    const darkTokens = await page.evaluate(() => {
      const styles = getComputedStyle(document.documentElement);
      return {
        canvas: styles.getPropertyValue("--ciq-canvas").trim().toLowerCase(),
        surface: styles.getPropertyValue("--ciq-surface").trim().toLowerCase(),
        primary: styles.getPropertyValue("--ciq-primary").trim().toLowerCase(),
        onSurface: styles.getPropertyValue("--ciq-on-surface").trim().toLowerCase(),
        error: styles.getPropertyValue("--ciq-error").trim().toLowerCase(),
      };
    });
    expect(darkTokens).toEqual({
      canvas: "#081425",
      surface: "#040e1f",
      primary: "#b5c4ff",
      onSurface: "#d8e3fb",
      error: "#ffb4ab",
    });

    // Stored explicit "light" overrides dark OS and persists across reload
    await page.evaluate(() => window.localStorage.setItem("ciq-theme", "light"));
    await page.reload();
    await expect(
      page.getByRole("heading", { level: 1, name: "Cricket. Beyond the Scorecard." }),
    ).toBeVisible();
    const persistedLight = await page.evaluate(() => ({
      hasLight: document.documentElement.classList.contains("light"),
      pref: document.documentElement.getAttribute("data-theme-preference"),
      canvas: getComputedStyle(document.documentElement)
        .getPropertyValue("--ciq-canvas")
        .trim()
        .toLowerCase(),
    }));
    expect(persistedLight).toEqual({
      hasLight: true,
      pref: "light",
      canvas: "#f9f9ff",
    });

    // Verify existing pages stay clean under stored dark theme too
    await page.evaluate(() => window.localStorage.setItem("ciq-theme", "dark"));
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/matches/1082625");
    await expect(page.getByText("Mumbai Indians (Super Over)")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.classList.contains("dark"))).toBe(true);

    apiSpy.assertClean();
  });
});
