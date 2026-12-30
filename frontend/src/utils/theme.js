export const THEME_STORAGE_KEY = "ciq-theme";
export const THEME_PREFERENCES = ["light", "dark", "system"];
export const DARK_MEDIA_QUERY = "(prefers-color-scheme: dark)";

export function isValidThemePreference(value) {
  return THEME_PREFERENCES.includes(value);
}

export function readStoredTheme(storage) {
  try {
    const store = storage ?? (typeof window !== "undefined" ? window.localStorage : null);
    if (!store) return "system";
    const value = store.getItem(THEME_STORAGE_KEY);
    return isValidThemePreference(value) ? value : "system";
  } catch {
    return "system";
  }
}

export function writeStoredTheme(preference, storage) {
  if (!isValidThemePreference(preference)) return false;
  try {
    const store = storage ?? (typeof window !== "undefined" ? window.localStorage : null);
    if (!store) return false;
    store.setItem(THEME_STORAGE_KEY, preference);
    return true;
  } catch {
    return false;
  }
}

export function getSystemTheme() {
  try {
    if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
      return window.matchMedia(DARK_MEDIA_QUERY).matches ? "dark" : "light";
    }
  } catch {
    return "light";
  }
  return "light";
}

export function resolveTheme(preference, systemTheme = "light") {
  if (preference === "dark" || preference === "light") {
    return preference;
  }
  return systemTheme === "dark" ? "dark" : "light";
}

export function applyTheme(
  preference,
  resolvedTheme,
  root = typeof document !== "undefined" ? document.documentElement : null,
) {
  if (!root) return;
  const safePref = isValidThemePreference(preference) ? preference : "system";
  const safeResolved = resolvedTheme === "dark" ? "dark" : "light";
  root.classList.remove("light", "dark");
  root.classList.add(safeResolved);
  root.setAttribute("data-theme-preference", safePref);
  root.setAttribute("data-theme", safeResolved);
  root.style.colorScheme = safeResolved;
}
