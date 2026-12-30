import { useCallback, useEffect, useMemo, useState } from "react";
import {
  DARK_MEDIA_QUERY,
  applyTheme,
  getSystemTheme,
  isValidThemePreference,
  readStoredTheme,
  resolveTheme,
  writeStoredTheme,
} from "../utils/theme";
import { ThemeContext } from "./themeContext";

export function ThemeProvider({ children, defaultPreference = null }) {
  const [preference, setPreferenceState] = useState(() =>
    defaultPreference && isValidThemePreference(defaultPreference)
      ? defaultPreference
      : readStoredTheme(),
  );
  const [systemTheme, setSystemTheme] = useState(() => getSystemTheme());

  const resolvedTheme = resolveTheme(preference, systemTheme);

  useEffect(() => {
    applyTheme(preference, resolvedTheme);
  }, [preference, resolvedTheme]);

  useEffect(() => {
    if (preference !== "system") return undefined;
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return undefined;
    }

    let mediaQuery;
    try {
      mediaQuery = window.matchMedia(DARK_MEDIA_QUERY);
    } catch {
      return undefined;
    }

    setSystemTheme(mediaQuery.matches ? "dark" : "light");

    const handleChange = (event) => {
      setSystemTheme(event.matches ? "dark" : "light");
    };

    if (typeof mediaQuery.addEventListener === "function") {
      mediaQuery.addEventListener("change", handleChange);
      return () => mediaQuery.removeEventListener("change", handleChange);
    }

    if (typeof mediaQuery.addListener === "function") {
      mediaQuery.addListener(handleChange);
      return () => mediaQuery.removeListener(handleChange);
    }

    return undefined;
  }, [preference]);

  const setPreference = useCallback((nextPreference) => {
    if (!isValidThemePreference(nextPreference)) return;
    setPreferenceState(nextPreference);
    writeStoredTheme(nextPreference);
  }, []);

  const value = useMemo(
    () => ({
      preference,
      resolvedTheme,
      setPreference,
    }),
    [preference, resolvedTheme, setPreference],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}
