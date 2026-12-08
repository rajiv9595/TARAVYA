import type { ComponentRef, ReactNode, RefObject } from "react";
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
import {
  SafeAreaView,
  useSafeAreaInsets,
  type Edge,
} from "react-native-safe-area-context";
import { FLOATING_TAB_BAR_CLEARANCE } from "@/components/layout/FloatingGlassTabBar";
import { ARCHIVAL_COLORS, ARCHIVAL_SPACING } from "@/theme/archival";

export type ArchivalScrollRef = RefObject<ComponentRef<typeof ScrollView> | null>;

export interface ArchivalScreenProps {
  children: ReactNode;
  scroll?: boolean;
  keyboardAvoiding?: boolean;
  header?: ReactNode;
  edges?: readonly Edge[];
  bottomPadding?: "default" | "floatingTab";
  contentContainerStyle?: StyleProp<ViewStyle>;
  refreshing?: boolean;
  onRefresh?: () => void;
  scrollRef?: ArchivalScrollRef;
}

export function ArchivalScreen({
  children,
  scroll = true,
  keyboardAvoiding = true,
  header,
  edges = ["top", "left", "right"],
  bottomPadding = "default",
  contentContainerStyle,
  refreshing = false,
  onRefresh,
  scrollRef,
}: ArchivalScreenProps) {
  const insets = useSafeAreaInsets();
  const extraBottomPadding =
    bottomPadding === "floatingTab"
      ? Math.max(insets.bottom, 12) + FLOATING_TAB_BAR_CLEARANCE
      : ARCHIVAL_SPACING.xxl;

  const inner = scroll ? (
    <ScrollView
      ref={scrollRef}
      style={styles.flex}
      contentContainerStyle={[
        styles.scrollContent,
        { paddingBottom: extraBottomPadding },
        contentContainerStyle,
      ]}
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
    <View
      style={[
        styles.flex,
        styles.staticContent,
        bottomPadding === "floatingTab" && { paddingBottom: extraBottomPadding },
        contentContainerStyle,
      ]}
    >
      {children}
    </View>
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
    gap: ARCHIVAL_SPACING.md,
  },
  staticContent: {
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingTop: ARCHIVAL_SPACING.lg,
    paddingBottom: ARCHIVAL_SPACING.lg,
  },
});
