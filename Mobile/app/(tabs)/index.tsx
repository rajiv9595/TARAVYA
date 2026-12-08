import { SIDEREAL_AYANAMSA_OPTIONS } from "@taravya/shared/helpers/vedic-helpers";
import { router } from "expo-router";
import { StyleSheet, Text, View } from "react-native";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalDivider } from "@/components/ui/ArchivalDivider";
import { ArchivalScreen } from "@/components/ui/ArchivalScreen";
import { useAuth } from "@/context/AuthContext";
import { useProfiles } from "@/context/ProfileContext";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export default function TodayScreen() {
  const { user, healthLive } = useAuth();
  const { activeProfile, preferences, loadingProfiles, refreshProfiles, setSwitcherOpen } =
    useProfiles();

  const ayanamsaLabel =
    SIDEREAL_AYANAMSA_OPTIONS.find((item) => item.value === preferences.ayanamsa)?.label ??
    preferences.ayanamsa;

  return (
    <ArchivalScreen
      edges={["left", "right"]}
      bottomPadding="floatingTab"
      refreshing={loadingProfiles}
      onRefresh={() => void refreshProfiles()}
    >
      <View style={styles.titleBlock}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Daily Ephemeris Overview</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.pageTitle}>Today at a Glance</Text>
        {user ? (
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Signed in as {user.email}
          </Text>
        ) : null}
      </View>

      {activeProfile ? (
        <ArchivalCard style={styles.cardGap}>
          <View style={styles.rowBetween}>
            <ArchivalBadge label="Active Birth Record" tone="crimson" />
            <ArchivalButton
              label="Switch"
              variant="secondary"
              compact
              onPress={() => setSwitcherOpen(true)}
            />
          </View>

          <Text style={styles.profileName}>{activeProfile.name}</Text>

          <View style={styles.ledgerGrid}>
            <Text style={styles.ledgerMono}>
              {activeProfile.birth_date} · {activeProfile.birth_time}
            </Text>
            <Text style={styles.ledgerMuted}>
              {activeProfile.place_name ?? "Custom Coordinates"} · {activeProfile.iana_timezone}
            </Text>
            <Text style={styles.ledgerMono}>
              {activeProfile.latitude.toFixed(4)}°, {activeProfile.longitude.toFixed(4)}°
            </Text>
          </View>

          <ArchivalDivider verticalSpace="sm" />

          <View style={styles.prefRow}>
            <ArchivalBadge
              label={`Style: ${preferences.chartStyle === "south" ? "South Indian" : "North Indian"}`}
              tone="gold"
            />
            <ArchivalBadge label={`Ayanamsa: ${ayanamsaLabel}`} tone="neutral" />
          </View>
        </ArchivalCard>
      ) : (
        <ArchivalCard variant="inset" style={styles.cardGap}>
          <ArchivalBadge label="No Profile Selected" tone="gold" />
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Add Your First Birth Profile</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Open the Birth Profile Vault to create an immutable birth record with Geoapify location & timezone resolution.
          </Text>
          <ArchivalButton
            label="Open Profile Vault"
            onPress={() => router.push("/(tabs)/vault")}
          />
        </ArchivalCard>
      )}

      <Text style={[ARCHIVAL_TYPOGRAPHY.eyebrow, styles.sectionLead]}>Quick Navigation</Text>

      <View style={styles.quickGrid}>
        <ArchivalCard style={styles.quickCard}>
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Charts & Vargas</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Vedic D1–D60, KP Cusps, Jaimini Karakas & Western Tropical wheels (landing in M2).
          </Text>
          <ArchivalButton
            label="Open Charts"
            variant="secondary"
            compact
            onPress={() => router.push("/(tabs)/charts")}
          />
        </ArchivalCard>

        <ArchivalCard style={styles.quickCard}>
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>AI Jyotish Council</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Deterministic fact-pack synthesis & verification drawer (landing in M4).
          </Text>
          <ArchivalButton
            label="Open AI Council"
            variant="secondary"
            compact
            onPress={() => router.push("/(tabs)/ai")}
          />
        </ArchivalCard>

        <ArchivalCard style={styles.quickCard}>
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Horary & Matchmaking</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            KP 1–249 Prashna, Ashtakoota synastry & Varshaphal tools (landing in M4).
          </Text>
          <ArchivalButton
            label="Open Horary & Match"
            variant="secondary"
            compact
            onPress={() => router.push("/(tabs)/tools")}
          />
        </ArchivalCard>
      </View>

      <ArchivalCard variant="inset" style={styles.cardGap}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Panchang & Gochar · M3</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
          Live sunrise/sunset Almanac, Rahu Kalam timelines, and personalized Sade Sati Gochar overlays arrive in Mobile M3 on Engine{" "}
          {healthLive ? `v${healthLive.engine_version}` : "1.4.0"}.
        </Text>
      </ArchivalCard>
    </ArchivalScreen>
  );
}

const styles = StyleSheet.create({
  titleBlock: {
    gap: 3,
  },
  cardGap: {
    gap: ARCHIVAL_SPACING.sm,
  },
  rowBetween: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  profileName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 20,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  ledgerGrid: {
    gap: 2,
  },
  ledgerMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  ledgerMuted: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 13,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  prefRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.sm,
  },
  sectionLead: {
    marginTop: ARCHIVAL_SPACING.xs,
  },
  quickGrid: {
    gap: ARCHIVAL_SPACING.md,
  },
  quickCard: {
    gap: ARCHIVAL_SPACING.sm,
  },
});
