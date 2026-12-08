import type { ReactNode } from "react";
import {
  KeyboardAvoidingView,
  Platform,
  RefreshControl,
  ScrollView,
  StyleSheet,
  View,
  type StyleProp,
  type ViewStyle,
} from "react-native";
import { SafeAreaView, type Edge } from "react-native-safe-area-context";
import { ARCHIVAL_COLORS, ARCHIVAL_SPACING } from "@/theme/archival";

export interface ArchivalScreenProps {
  children: ReactNode;
  scroll?: boolean;
  keyboardAvoiding?: boolean;
  header?: ReactNode;
  edges?: readonly Edge[];
  contentContainerStyle?: StyleProp<ViewStyle>;
  refreshing?: boolean;
  onRefresh?: () => void;
}

export function ArchivalScreen({
  children,
  scroll = true,
  keyboardAvoiding = true,
  header,
  edges = ["top", "left", "right"],
  contentContainerStyle,
  refreshing = false,
  onRefresh,
}: ArchivalScreenProps) {
  const inner = scroll ? (
    <ScrollView
      style={styles.flex}
      contentContainerStyle={[styles.scrollContent, contentContainerStyle]}
      keyboardShouldPersistTaps="handled"
      refreshControl={
        onRefresh ? (
          <RefreshControl
            refreshing={refreshing}
            onRefresh={onRefresh}
            tintColor={ARCHIVAL_COLORS.crimson}
            colors={[ARCHIVAL_COLORS.crimson]}
          />
        ) : undefined
      }
    >
      {children}
    </ScrollView>
  ) : (
    <View style={[styles.flex, styles.staticContent, contentContainerStyle]}>{children}</View>
  );

  const wrapped = keyboardAvoiding ? (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      {header}
      {inner}
    </KeyboardAvoidingView>
  ) : (
    <View style={styles.flex}>
      {header}
      {inner}
    </View>
  );

  return (
    <SafeAreaView style={styles.root} edges={edges}>
      {wrapped}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  flex: {
    flex: 1,
  },
  scrollContent: {
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingTop: ARCHIVAL_SPACING.lg,
    paddingBottom: ARCHIVAL_SPACING.xxl,
    gap: ARCHIVAL_SPACING.md,
  },
  staticContent: {
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingTop: ARCHIVAL_SPACING.lg,
    paddingBottom: ARCHIVAL_SPACING.lg,
  },
});
