/**
 * Canonical TARAVYA Archival Parchment & Classical Ink design tokens.
 * Shared identically by Next.js Web (`Frontend/`) and Expo React Native (`Mobile/`).
 */

export const ARCHIVAL_COLORS = {
  /** Primary parchment background */
  parchment: "#F5F0E6",
  /** Elevated archival card / surface background */
  surface: "#FAF7F0",
  /** Warm subtle nested ledger highlight */
  parchmentDeep: "#EFE8DA",
  /** Hairline archival border */
  border: "#D8CFC0",
  /** Strong divider / subtle grid line */
  borderStrong: "#C8BBA8",
  /** Primary classical ink text */
  ink: "#1E1B18",
  /** Muted secondary caption / label ink */
  inkMuted: "#5C5449",
  /** Crimson primary accent (active states, destructive actions, sacred headings) */
  crimson: "#7C241D",
  crimsonHover: "#661D17",
  crimsonSoft: "#FAF0EE",
  /** Antique gold secondary accent (badges, metadata labels, timing highlights) */
  gold: "#9A6B26",
  goldSoft: "#FAF3E3",
  /** Classical sage green (approved, favorable, verified states) */
  sage: "#2D6A4F",
  sageSoft: "#EDF5F0",
} as const;

export const ARCHIVAL_SEMANTIC = {
  favorable: {
    border: ARCHIVAL_COLORS.sage,
    background: ARCHIVAL_COLORS.sageSoft,
    text: ARCHIVAL_COLORS.sage,
  },
  challenging: {
    border: ARCHIVAL_COLORS.crimson,
    background: ARCHIVAL_COLORS.crimsonSoft,
    text: ARCHIVAL_COLORS.crimson,
  },
  mixed: {
    border: ARCHIVAL_COLORS.gold,
    background: ARCHIVAL_COLORS.goldSoft,
    text: ARCHIVAL_COLORS.gold,
  },
  neutral: {
    border: ARCHIVAL_COLORS.border,
    background: ARCHIVAL_COLORS.parchment,
    text: ARCHIVAL_COLORS.inkMuted,
  },
} as const;

export const ARCHIVAL_FONTS = {
  serif: "Noto Serif",
  sans: "IBM Plex Sans",
  mono: "IBM Plex Mono",
} as const;

export const ARCHIVAL_RADII = {
  sm: 2,
  md: 3,
  lg: 4,
} as const;

export const ARCHIVAL_SPACING = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
  xxl: 32,
} as const;

export type ArchivalTokens = {
  colors: typeof ARCHIVAL_COLORS;
  semantic: typeof ARCHIVAL_SEMANTIC;
  fonts: typeof ARCHIVAL_FONTS;
  radii: typeof ARCHIVAL_RADII;
  spacing: typeof ARCHIVAL_SPACING;
};

export const ARCHIVAL_TOKENS: ArchivalTokens = {
  colors: ARCHIVAL_COLORS,
  semantic: ARCHIVAL_SEMANTIC,
  fonts: ARCHIVAL_FONTS,
  radii: ARCHIVAL_RADII,
  spacing: ARCHIVAL_SPACING,
};
