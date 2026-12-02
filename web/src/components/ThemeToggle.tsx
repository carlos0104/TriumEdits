import { Moon, Sun } from "lucide-react";
import { setTheme, useTheme } from "../theme";

/** Switches between the blue and the white look. */
export function ThemeToggle({ className = "icon-button" }: { className?: string }) {
  const theme = useTheme();
  const next = theme === "light" ? "blue" : "light";
  const label = next === "light" ? "Usar tema branco" : "Usar tema azul";
  return (
    <button type="button" className={className} onClick={() => setTheme(next)} aria-label={label} title={label}>
      {next === "light" ? <Sun size={18} aria-hidden="true" /> : <Moon size={18} aria-hidden="true" />}
    </button>
  );
}
