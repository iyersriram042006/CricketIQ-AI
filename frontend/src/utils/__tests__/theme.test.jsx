import fs from "node:fs";
import path from "node:path";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider } from "../../context/ThemeProvider";
import { useTheme } from "../../hooks/useTheme";
import {
  THEME_STORAGE_KEY,
  applyTheme,
  readStoredTheme,
  resolveTheme,
  writeStoredTheme,
} from "../theme";

function createMockMatchMedia(initialDark = false) {
  let matches = initialDark;
  const listeners = new Set();
  const mock = vi.fn((query) => ({
    get matches() {
      return matches;
    },
    media: query,
    onchange: null,
    addEventListener: (event, cb) => {
      if (event === "change") listeners.add(cb);
    },
    removeEventListener: (event, cb) => {
      if (event === "change") listeners.delete(cb);
    },
    addListener: vi.fn((cb) => listeners.add(cb)),
    removeListener: vi.fn((cb) => listeners.delete(cb)),
    dispatchEvent: vi.fn(),
  }));

  return {
    mock,
    listenerCount: () => listeners.size,
    setDark(nextDark) {
      matches = nextDark;
      listeners.forEach((cb) => cb({ matches: nextDark }));
    },
  };
}

function ThemeProbe() {
  const { preference, resolvedTheme, setPreference } = useTheme();
  return (
    <div>
      <p data-testid="pref">{preference}</p>
      <p data-testid="resolved">{resolvedTheme}</p>
      <button type="button" onClick={() => setPreference("light")}>
        Light
      </button>
      <button type="button" onClick={() => setPreference("dark")}>
        Dark
      </button>
      <button type="button" onClick={() => setPreference("system")}>
        System
      </button>
      <button type="button" onClick={() => setPreference("invalid")}>
        Invalid
      </button>
    </div>
  );
}

describe("theme utilities, provider, pre-paint script, and tokens", () => {
  let originalMatchMedia;

  beforeEach(() => {
    originalMatchMedia = window.matchMedia;
    window.localStorage.clear();
    document.documentElement.className = "";
    document.documentElement.removeAttribute("data-theme");
    document.documentElement.removeAttribute("data-theme-preference");
    document.documentElement.style.colorScheme = "";
  });

  afterEach(() => {
    window.matchMedia = originalMatchMedia;
    window.localStorage.clear();
  });

  it("defaults to system theme and tracks OS changes only while system is selected", async () => {
    const user = userEvent.setup();
    const mm = createMockMatchMedia(false);
    window.matchMedia = mm.mock;

    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );

    expect(screen.getByTestId("pref")).toHaveTextContent("system");
    expect(screen.getByTestId("resolved")).toHaveTextContent("light");
    expect(document.documentElement).toHaveClass("light");
    expect(document.documentElement.getAttribute("data-theme-preference")).toBe("system");
    expect(document.documentElement.style.colorScheme).toBe("light");

    // OS switches to dark while preference is system -> follows OS
    act(() => mm.setDark(true));
    expect(screen.getByTestId("resolved")).toHaveTextContent("dark");
    expect(document.documentElement).toHaveClass("dark");

    // Explicit light -> persists & stops tracking OS changes
    await user.click(screen.getByRole("button", { name: "Light" }));
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
    expect(screen.getByTestId("pref")).toHaveTextContent("light");
    expect(screen.getByTestId("resolved")).toHaveTextContent("light");
    expect(mm.listenerCount()).toBe(0);

    act(() => mm.setDark(true));
    expect(screen.getByTestId("resolved")).toHaveTextContent("light");

    // Explicit invalid value ignored
    await user.click(screen.getByRole("button", { name: "Invalid" }));
    expect(screen.getByTestId("pref")).toHaveTextContent("light");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");

    // Explicit system -> persists "system" & picks up current OS dark mode
    await user.click(screen.getByRole("button", { name: "System" }));
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("system");
    expect(screen.getByTestId("resolved")).toHaveTextContent("dark");
    expect(mm.listenerCount()).toBe(1);
  });

  it("persists explicit preferences across remount (reload simulation)", () => {
    window.matchMedia = createMockMatchMedia(false).mock;
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");

    const { unmount } = render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );

    expect(screen.getByTestId("pref")).toHaveTextContent("dark");
    expect(screen.getByTestId("resolved")).toHaveTextContent("dark");
    expect(document.documentElement).toHaveClass("dark");
    unmount();

    window.localStorage.setItem(THEME_STORAGE_KEY, "light");
    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );
    expect(screen.getByTestId("pref")).toHaveTextContent("light");
    expect(screen.getByTestId("resolved")).toHaveTextContent("light");
    expect(document.documentElement).toHaveClass("light");
  });

  it("handles invalid and unavailable localStorage safely", async () => {
    const user = userEvent.setup();
    window.matchMedia = createMockMatchMedia(true).mock;
    window.localStorage.setItem(THEME_STORAGE_KEY, "neon-purple");
    expect(readStoredTheme()).toBe("system");

    const throwingStorage = {
      getItem: () => {
        throw new Error("SecurityError");
      },
      setItem: () => {
        throw new Error("QuotaExceededError");
      },
    };
    expect(readStoredTheme(throwingStorage)).toBe("system");
    expect(writeStoredTheme("dark", throwingStorage)).toBe(false);
    expect(resolveTheme("system", "dark")).toBe("dark");
    expect(resolveTheme("light", "dark")).toBe("light");

    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });

    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>,
    );
    expect(screen.getByTestId("pref")).toHaveTextContent("system");
    expect(screen.getByTestId("resolved")).toHaveTextContent("dark");

    await user.click(screen.getByRole("button", { name: "Light" }));
    expect(screen.getByTestId("pref")).toHaveTextContent("light");
    expect(screen.getByTestId("resolved")).toHaveTextContent("light");
  });

  it("throws when useTheme is called outside ThemeProvider", () => {
    const errSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => render(<ThemeProbe />)).toThrow(
      "useTheme must be used within a ThemeProvider",
    );
    errSpy.mockRestore();
  });

  it("pre-paint script in index.html produces identical root state as applyTheme", () => {
    const htmlPath = path.resolve("index.html");
    const html = fs.readFileSync(htmlPath, "utf8");
    const match = html.match(/<script>([\s\S]*?)<\/script>/);
    expect(match).not.toBeNull();
    const runPrePaint = new Function(match[1]);

    const cases = [
      { stored: null, osDark: false, expectedPref: "system", expectedResolved: "light" },
      { stored: null, osDark: true, expectedPref: "system", expectedResolved: "dark" },
      { stored: "light", osDark: true, expectedPref: "light", expectedResolved: "light" },
      { stored: "dark", osDark: false, expectedPref: "dark", expectedResolved: "dark" },
      { stored: "bogus", osDark: true, expectedPref: "system", expectedResolved: "dark" },
    ];

    for (const c of cases) {
      window.localStorage.clear();
      if (c.stored !== null) window.localStorage.setItem(THEME_STORAGE_KEY, c.stored);
      window.matchMedia = createMockMatchMedia(c.osDark).mock;

      runPrePaint();
      const preClasses = [...document.documentElement.classList].sort();
      const prePref = document.documentElement.getAttribute("data-theme-preference");
      const preTheme = document.documentElement.getAttribute("data-theme");
      const preScheme = document.documentElement.style.colorScheme;

      applyTheme(c.expectedPref, c.expectedResolved);
      expect(preClasses).toEqual([...document.documentElement.classList].sort());
      expect(prePref).toBe(c.expectedPref);
      expect(preTheme).toBe(c.expectedResolved);
      expect(preScheme).toBe(c.expectedResolved);
    }
  });

  it("defines required semantic tokens, fonts, exclusions, and avoids global overflow-x:hidden", () => {
    const css = fs.readFileSync(path.resolve("src/index.css"), "utf8");
    expect(css).toContain("@custom-variant dark (&:where(.dark, .dark *));");
    expect(css).toContain('@source not "../tests";');
    expect(css).toContain('@source not "./test";');
    expect(css).toContain('@source not "./**/__tests__";');
    expect(css).not.toMatch(/overflow-x\s*:\s*hidden/);

    const requiredHexes = [
      "#f9f9ff", "#081425",
      "#ffffff", "#040e1f",
      "#f0f3ff", "#111c2d",
      "#e7eeff", "#152031",
      "#d8e3fb", "#434656", "#c3c5d8",
      "#004bd3", "#b5c4ff",
      "#006591", "#89ceff",
      "#9f3300", "#ffb59b",
      "#ba1a1a", "#ffb4ab",
    ];
    for (const hex of requiredHexes) {
      expect(css.toLowerCase()).toContain(hex);
    }

    for (const asset of [
      "public/fonts/manrope-latin.woff2",
      "public/fonts/inter-latin.woff2",
      "public/fonts/source-code-pro-latin.woff2",
      "public/fonts/Manrope-OFL.txt",
      "public/fonts/Inter-OFL.txt",
      "public/fonts/SourceCodePro-OFL.txt",
    ]) {
      expect(fs.existsSync(path.resolve(asset))).toBe(true);
    }
  });
});
