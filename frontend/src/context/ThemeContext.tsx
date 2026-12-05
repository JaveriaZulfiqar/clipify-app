import { createContext, useContext, useEffect, useRef, useState, ReactNode } from "react";

export type Theme = "dark" | "light";
// A new key: everyone starts on the new light theme once (the old key held "dark" for most people, the old default).
const STORAGE_KEY = "clipify_theme_v2";

interface ThemeContextType {
  theme: Theme;
  setTheme: (theme: Theme) => void;
}

const ThemeContext = createContext<ThemeContextType | null>(null);

// The phone's status bar takes this colour, so it matches the top bar (bg-card) instead of staying orange in both themes.
const BROWSER_BAR_COLOR: Record<Theme, string> = { dark: "#0b1020", light: "#f4f7fc" };

function applyTheme(theme: Theme) {
  document.documentElement.classList.toggle("dark", theme === "dark");
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", BROWSER_BAR_COLOR[theme]);
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(() => {
    const saved = localStorage.getItem(STORAGE_KEY);
    // Light is the default look; Dark is still one click away in Settings and is remembered once picked.
    const initial: Theme = saved === "dark" ? "dark" : "light";
    // Applied here too (not just the effect below) so the class lands
    // during this render pass, before the browser's first paint — otherwise
    // there's a one-frame flash of the unstyled :root (light) tokens.
    applyTheme(initial);
    return initial;
  });

  // Skip the first run — the lazy initializer above already applied the
  // class synchronously during render. Without this, this effect (parent)
  // fires after a page-level effect that deliberately overrides the theme
  // on mount (e.g. Login forcing light), and re-adds "dark" right back
  // since `theme` state itself hasn't changed — only re-apply on an actual
  // setTheme() call from here on.
  const isFirstRun = useRef(true);
  useEffect(() => {
    if (isFirstRun.current) {
      isFirstRun.current = false;
      return;
    }
    applyTheme(theme);
  }, [theme]);

  const setTheme = (next: Theme) => {
    localStorage.setItem(STORAGE_KEY, next);
    setThemeState(next);
  };

  return <ThemeContext.Provider value={{ theme, setTheme }}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextType {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used within a ThemeProvider");
  return ctx;
}
