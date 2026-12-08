import type { ReactNode } from "react";
import { StyleSheet, View, type StyleProp, type ViewStyle } from "react-native";
import { ARCHIVAL_COLORS, ARCHIVAL_RADII, ARCHIVAL_SPACING } from "@/theme/archival";

export interface ArchivalCardProps {
  children: ReactNode;
  variant?: "surface" | "inset" | "crimson";
  padded?: boolean;
  style?: StyleProp<ViewStyle>;
}

export function ArchivalCard({
  children,
  variant = "surface",
  padded = true,
  style,
}: ArchivalCardProps) {
  return (
    <View
      style={[
        styles.base,
        variant === "inset" && styles.inset,
        variant === "crimson" && styles.crimson,
        padded && styles.padded,
        style,
      ]}
    >
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  base: {
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.md,
  },
  inset: {
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  crimson: {
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
    borderColor: ARCHIVAL_COLORS.crimson,
  },
  padded: {
    padding: ARCHIVAL_SPACING.lg,
  },
});
