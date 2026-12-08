import { StyleSheet, View, type StyleProp, type ViewStyle } from "react-native";
import { ARCHIVAL_COLORS, ARCHIVAL_SPACING } from "@/theme/archival";

export interface ArchivalDividerProps {
  verticalSpace?: "none" | "sm" | "md";
  style?: StyleProp<ViewStyle>;
}

export function ArchivalDivider({ verticalSpace = "sm", style }: ArchivalDividerProps) {
  return (
    <View
      style={[
        styles.line,
        verticalSpace === "sm" && styles.spaceSm,
        verticalSpace === "md" && styles.spaceMd,
        style,
      ]}
    />
  );
}

const styles = StyleSheet.create({
  line: {
    height: 1,
    width: "100%",
    backgroundColor: ARCHIVAL_COLORS.border,
  },
  spaceSm: {
    marginVertical: ARCHIVAL_SPACING.sm,
  },
  spaceMd: {
    marginVertical: ARCHIVAL_SPACING.md,
  },
});
