import { Ionicons } from "@expo/vector-icons";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useAuth } from "@/context/AuthContext";
import { useProfiles } from "@/context/ProfileContext";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export function PersistentTabHeader() {
  const { updateRequired, healthLive, apiConfigError } = useAuth();
  const { activeProfile, setSwitcherOpen } = useProfiles();

  return (
    <SafeAreaView style={styles.safeWrap} edges={["top"]}>
      <View style={styles.bar}>
        <View style={styles.brandBlock}>
          <Text style={styles.brandText}>TARAVYA</Text>
          {healthLive?.engine_version ? (
            <Text style={styles.versionText}>v{healthLive.engine_version}</Text>
          ) : null}
        </View>

        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Switch active birth profile"
          onPress={() => setSwitcherOpen(true)}
          style={({ pressed }) => [styles.switcherPill, pressed && styles.pillPressed]}
        >
          <Ionicons
            name="person-circle-outline"
            size={16}
            color={ARCHIVAL_COLORS.crimson}
          />
          <Text style={styles.switcherText} numberOfLines={1}>
            {activeProfile ? activeProfile.name : "Select Profile"}
          </Text>
          <Ionicons
            name="chevron-down"
            size={14}
            color={ARCHIVAL_COLORS.inkMuted}
          />
        </Pressable>
      </View>

      {apiConfigError ? (
        <View style={styles.alertBanner}>
          <Text style={styles.alertBannerText}>{apiConfigError}</Text>
        </View>
      ) : updateRequired && healthLive ? (
        <View style={styles.updateBanner}>
          <Text style={styles.updateBannerText}>
            Update available: TARAVYA requires v{healthLive.min_mobile_version} or newer for full hosted compatibility.
          </Text>
        </View>
      ) : null}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeWrap: {
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
  },
  bar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.sm,
    gap: ARCHIVAL_SPACING.md,
  },
  brandBlock: {
    flexDirection: "row",
    alignItems: "baseline",
    gap: ARCHIVAL_SPACING.sm,
  },
  brandText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifBold,
    fontSize: 16,
    letterSpacing: 1.2,
    color: ARCHIVAL_COLORS.ink,
  },
  versionText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.gold,
  },
  switcherPill: {
    maxWidth: "62%",
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.xs,
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: 6,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.sm,
  },
  pillPressed: {
    opacity: 0.8,
  },
  switcherText: {
    flexShrink: 1,
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.ink,
  },
  updateBanner: {
    backgroundColor: ARCHIVAL_COLORS.goldSoft,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.gold,
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: 6,
  },
  updateBannerText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 11,
    lineHeight: 15,
    color: ARCHIVAL_COLORS.gold,
  },
  alertBanner: {
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.crimson,
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: 6,
  },
  alertBannerText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 11,
    lineHeight: 15,
    color: ARCHIVAL_COLORS.crimson,
  },
});
