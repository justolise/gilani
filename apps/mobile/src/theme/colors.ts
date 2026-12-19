/**
 * GilaniAI — "Scholarly hearth" brand palette
 * Warm parchment (light) and deep warm charcoal (dark), matching apps/web/src/index.css.
 */
export const LIGHT_COLORS = {
  bg: "#fbfaf7",
  surface: "#ffffff",
  surfaceMuted: "#f5f2ed",
  border: "#e6e0d6",
  borderStrong: "#d5ccc0",
  text: "#1f1914",
  textSecondary: "#574c42",
  textMuted: "#73665a",
  primary: "#b04203",
  primarySoft: "#fdf1ea",
  primaryDark: "#8c3402",
  primaryMutedText: "#fde6d8",
  success: "#15803d",
  successSoft: "#ecfdf5",
  warning: "#b45309",
  warningSoft: "#fef3c7",
  danger: "#b91c1c",
  dangerSoft: "#fef2f2",
  codeBg: "#1f1914",
  codeText: "#fbfaf7",
  white: "#ffffff",
} as const;

export const DARK_COLORS = {
  bg: "#0f1117",
  surface: "#161a23",
  surfaceMuted: "#1e222d",
  border: "#2a2f3d",
  borderStrong: "#3b4254",
  text: "#f0ede8",
  textSecondary: "#cfc8be",
  textMuted: "#989187",
  primary: "#d4754a",
  primarySoft: "#2d1f18",
  primaryDark: "#f09970",
  primaryMutedText: "#fde6d8",
  success: "#34d399",
  successSoft: "#132920",
  warning: "#fbbf24",
  warningSoft: "#2b2210",
  danger: "#f87171",
  dangerSoft: "#2e1616",
  codeBg: "#0c0f17",
  codeText: "#f0ede8",
  white: "#ffffff",
} as const;

export type ThemeColors = {
  [K in keyof typeof LIGHT_COLORS]: string;
};

export const COLORS = LIGHT_COLORS;
