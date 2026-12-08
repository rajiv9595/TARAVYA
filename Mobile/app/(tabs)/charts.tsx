import { SIDEREAL_AYANAMSA_OPTIONS } from "@taravya/shared/helpers/vedic-helpers";
import { router } from "expo-router";
import { StyleSheet, Text, View } from "react-native";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalScreen } from "@/components/ui/ArchivalScreen";
import { useProfiles } from "@/context/ProfileContext";
import { ARCHIVAL_SPACING, ARCHIVAL_TYPOGRAPHY } from "@/theme/archival";

export default function ChartsShellScreen() {
  const { activeProfile, preferences } = useProfiles();

  const ayanamsaLabel =
    SIDEREAL_AYANAMSA_OPTIONS.find((opt) => opt.value === preferences.ayanamsa)?.label ??
    preferences.ayanamsa;

  return (
    <ArchivalScreen edges={["left", "right"]}>
      <View style={styles.headerBlock}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Native SVG Kundli Suite · M2</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.pageTitle}>Charts & Systems</Text>
      </View>

      <ArchivalCard style={styles.cardGap}>
        <ArchivalBadge label="Preferences Ready" tone="sage" />
        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
          {activeProfile ? activeProfile.name : "No Birth Profile Selected"}
        </Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
          Default Chart Layout:{" "}
          {preferences.chartStyle === "south" ? "South Indian" : "North Indian"} · Sidereal Ayanamsa: {ayanamsaLabel}.
        </Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
          Native SVG Rashi / Navamsha / Shodashvarga wheels, Vimshottari timelines, KP Cusps, Jaimini Karakas, Western Tropical charts, and Numerology land in Mobile M2.
        </Text>
        <ArchivalButton
          label="Adjust Chart Defaults in Vault"
          variant="secondary"
          compact
          onPress={() => router.push("/(tabs)/vault")}
        />
      </ArchivalCard>
    </ArchivalScreen>
  );
}

const styles = StyleSheet.create({
  headerBlock: {
    gap: 3,
  },
  cardGap: {
    gap: ARCHIVAL_SPACING.sm,
  },
});
