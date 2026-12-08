import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONTS,
  ARCHIVAL_RADII,
  ARCHIVAL_SEMANTIC,
  ARCHIVAL_SPACING,
  ARCHIVAL_TOKENS,
} from "@taravya/shared/tokens/archival";
import type { TextStyle } from "react-native";

export {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONTS,
  ARCHIVAL_RADII,
  ARCHIVAL_SEMANTIC,
  ARCHIVAL_SPACING,
  ARCHIVAL_TOKENS,
};

export const ARCHIVAL_FONT_FAMILIES = {
  serifRegular: "NotoSerif_400Regular",
  serifMedium: "NotoSerif_500Medium",
  serifSemiBold: "NotoSerif_600SemiBold",
  serifBold: "NotoSerif_700Bold",
  sansRegular: "IBMPlexSans_400Regular",
  sansMedium: "IBMPlexSans_500Medium",
  sansSemiBold: "IBMPlexSans_600SemiBold",
  sansBold: "IBMPlexSans_700Bold",
  monoRegular: "IBMPlexMono_400Regular",
  monoMedium: "IBMPlexMono_500Medium",
  monoSemiBold: "IBMPlexMono_600SemiBold",
} as const;

export const ARCHIVAL_TYPOGRAPHY: Record<string, TextStyle> = {
  pageTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 22,
    lineHeight: 28,
    color: ARCHIVAL_COLORS.ink,
  },
  sectionTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 17,
    lineHeight: 23,
    color: ARCHIVAL_COLORS.ink,
  },
  eyebrow: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    lineHeight: 14,
    letterSpacing: 1.2,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.gold,
  },
  body: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 14,
    lineHeight: 21,
    color: ARCHIVAL_COLORS.ink,
  },
  bodyMuted: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 13,
    lineHeight: 19,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  label: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 13,
    lineHeight: 18,
    color: ARCHIVAL_COLORS.ink,
  },
  monoData: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 12,
    lineHeight: 17,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  monoCaption: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    lineHeight: 15,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
};
