import { useState } from "react";
import {
  StyleSheet,
  Text,
  TextInput,
  View,
  type StyleProp,
  type TextInputProps,
  type ViewStyle,
} from "react-native";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export interface ArchivalInputProps extends Omit<TextInputProps, "style"> {
  label: string;
  helperText?: string;
  error?: string | null;
  mono?: boolean;
  required?: boolean;
  containerStyle?: StyleProp<ViewStyle>;
}

export function ArchivalInput({
  label,
  helperText,
  error,
  mono = false,
  required = false,
  containerStyle,
  onFocus,
  onBlur,
  ...rest
}: ArchivalInputProps) {
  const [focused, setFocused] = useState(false);

  return (
    <View style={[styles.container, containerStyle]}>
      <Text style={styles.label}>
        {label}
        {required ? <Text style={styles.requiredMark}> *</Text> : null}
      </Text>
      <TextInput
        placeholderTextColor={ARCHIVAL_COLORS.inkMuted}
        selectionColor={ARCHIVAL_COLORS.crimson}
        {...rest}
        onFocus={(e) => {
          setFocused(true);
          onFocus?.(e);
        }}
        onBlur={(e) => {
          setFocused(false);
          onBlur?.(e);
        }}
        style={[
          styles.input,
          mono && styles.inputMono,
          focused && styles.inputFocused,
          Boolean(error) && styles.inputError,
          rest.editable === false && styles.inputReadonly,
        ]}
      />
      {error ? (
        <Text accessibilityLiveRegion="polite" style={styles.errorText}>
          {error}
        </Text>
      ) : helperText ? (
        <Text style={styles.helperText}>{helperText}</Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: ARCHIVAL_SPACING.xs,
  },
  label: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    lineHeight: 14,
    letterSpacing: 0.9,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  requiredMark: {
    color: ARCHIVAL_COLORS.crimson,
  },
  input: {
    minHeight: 44,
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: ARCHIVAL_SPACING.sm,
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  inputMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontVariant: ["tabular-nums"],
  },
  inputFocused: {
    borderColor: ARCHIVAL_COLORS.crimson,
  },
  inputError: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  inputReadonly: {
    backgroundColor: ARCHIVAL_COLORS.parchmentDeep,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  errorText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    lineHeight: 16,
    color: ARCHIVAL_COLORS.crimson,
  },
  helperText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    lineHeight: 16,
    color: ARCHIVAL_COLORS.inkMuted,
  },
});
