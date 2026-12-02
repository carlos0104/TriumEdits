// Colour theme: "blue" (navy, the original look) or "light" (white). The choice is kept
// in this browser and applied to <html data-theme> before the app renders.
import { useSyncExternalStore } from "react";

export type Theme = "blue" | "light";
const KEY = "trium-theme";
const listeners = new Set<() => void>();

function read(): Theme {
  try {
    return localStorage.getItem(KEY) === "light" ? "light" : "blue";
  } catch {
    return "blue";
  }
}

let current: Theme = read();

export function applyTheme(theme: Theme = current) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "light" ? "#FFFFFF" : "#071538");
}

export function setTheme(theme: Theme) {
  current = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // Private mode: the choice lasts until the page is closed.
  }
  applyTheme(theme);
  listeners.forEach((listener) => listener());
}

export function useTheme(): Theme {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => current,
  );
}
