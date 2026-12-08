import { StyleSheet, Text, View, type StyleProp, type ViewStyle } from "react-native";
import {
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SEMANTIC,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export type ArchivalBadgeTone = "neutral" | "gold" | "crimson" | "sage";

export interface ArchivalBadgeProps {
  label: string;
  tone?: ArchivalBadgeTone;
  style?: StyleProp<ViewStyle>;
}

const TONE_MAP = {
  neutral: ARCHIVAL_SEMANTIC.neutral,
  gold: ARCHIVAL_SEMANTIC.mixed,
  crimson: ARCHIVAL_SEMANTIC.challenging,
  sage: ARCHIVAL_SEMANTIC.favorable,
} as const;

export function ArchivalBadge({ label, tone = "neutral", style }: ArchivalBadgeProps) {
  const palette = TONE_MAP[tone];

  return (
    <View
      style={[
        styles.pill,
        {
          borderColor: palette.border,
          backgroundColor: palette.background,
        },
        style,
      ]}
    >
      <Text style={[styles.text, { color: palette.text }]} numberOfLines={1}>
        {label}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  pill: {
    alignSelf: "flex-start",
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: 3,
    borderWidth: 1,
    borderRadius: ARCHIVAL_RADII.sm,
  },
  text: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10,
    lineHeight: 13,
    letterSpacing: 0.8,
    textTransform: "uppercase",
    fontVariant: ["tabular-nums"],
  },
});
