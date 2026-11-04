import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

export function ThemeToggle() {
  const [theme, setTheme] = useState(() =>
    document.documentElement.dataset.theme === "light" ? "light" : "dark",
  );
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("cw-theme", theme);
    } catch {
      /* Theme remains usable without storage. */
    }
  }, [theme]);
  return (
    <button
      className="theme-toggle"
      aria-label={theme === "dark" ? "切换浅色主题" : "切换深色主题"}
      onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
    >
      {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
      <span>{theme === "dark" ? "浅色" : "深色"}</span>
    </button>
  );
}
