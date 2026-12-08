import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  type StyleProp,
  type ViewStyle,
} from "react-native";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export interface ArchivalButtonProps {
  label: string;
  onPress: () => void;
  variant?: "primary" | "secondary" | "ghost" | "dangerOutline";
  loading?: boolean;
  disabled?: boolean;
  compact?: boolean;
  style?: StyleProp<ViewStyle>;
  accessibilityLabel?: string;
}

export function ArchivalButton({
  label,
  onPress,
  variant = "primary",
  loading = false,
  disabled = false,
  compact = false,
  style,
  accessibilityLabel,
}: ArchivalButtonProps) {
  const isDisabled = disabled || loading;

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel ?? label}
      accessibilityState={{ disabled: isDisabled, busy: loading }}
      disabled={isDisabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.base,
        compact && styles.compact,
        variant === "primary" && styles.primary,
        variant === "secondary" && styles.secondary,
        variant === "ghost" && styles.ghost,
        variant === "dangerOutline" && styles.dangerOutline,
        pressed && !isDisabled && styles.pressed,
        isDisabled && styles.disabled,
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator
          size="small"
          color={variant === "primary" ? ARCHIVAL_COLORS.surface : ARCHIVAL_COLORS.crimson}
        />
      ) : null}
      <Text
        style={[
          styles.label,
          compact && styles.labelCompact,
          variant === "primary" && styles.primaryLabel,
          variant === "secondary" && styles.secondaryLabel,
          variant === "ghost" && styles.ghostLabel,
          variant === "dangerOutline" && styles.dangerLabel,
        ]}
      >
        {label}
      </Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    minHeight: 44,
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.sm,
    borderRadius: ARCHIVAL_RADII.md,
    borderWidth: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  compact: {
    minHeight: 34,
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: ARCHIVAL_SPACING.xs,
  },
  primary: {
    backgroundColor: ARCHIVAL_COLORS.crimson,
    borderColor: ARCHIVAL_COLORS.crimson,
  },
  secondary: {
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderColor: ARCHIVAL_COLORS.borderStrong,
  },
  ghost: {
    backgroundColor: "transparent",
    borderColor: "transparent",
  },
  dangerOutline: {
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderColor: ARCHIVAL_COLORS.crimson,
  },
  pressed: {
    opacity: 0.84,
  },
  disabled: {
    opacity: 0.55,
  },
  label: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 14,
    lineHeight: 18,
  },
  labelCompact: {
    fontSize: 12,
    lineHeight: 16,
  },
  primaryLabel: {
    color: ARCHIVAL_COLORS.surface,
  },
  secondaryLabel: {
    color: ARCHIVAL_COLORS.ink,
  },
  ghostLabel: {
    color: ARCHIVAL_COLORS.crimson,
  },
  dangerLabel: {
    color: ARCHIVAL_COLORS.crimson,
  },
});
