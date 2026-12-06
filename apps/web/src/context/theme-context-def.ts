import { createContext } from "react";

export type Theme = "system" | "light" | "dark";

export interface ThemeContextType {
  theme: Theme;
  resolvedTheme: "light" | "dark";
  setTheme: (theme: Theme) => void;
}

export const THEME_STORAGE_KEY = "gilani_theme_preference";

export const ThemeContext = createContext<ThemeContextType | undefined>(undefined);
