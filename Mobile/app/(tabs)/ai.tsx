import { router } from "expo-router";
import { StyleSheet, Text, View } from "react-native";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalScreen } from "@/components/ui/ArchivalScreen";
import { useProfiles } from "@/context/ProfileContext";
import { ARCHIVAL_SPACING, ARCHIVAL_TYPOGRAPHY } from "@/theme/archival";

export default function AiCouncilShellScreen() {
  const { activeProfile } = useProfiles();

  return (
    <ArchivalScreen edges={["left", "right"]} bottomPadding="floatingTab">
      <View style={styles.headerBlock}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Neuro-Symbolic Synthesis · M4</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.pageTitle}>AI Jyotish Council</Text>
      </View>

      <ArchivalCard style={styles.cardGap}>
        <ArchivalBadge label="Session Context Armed" tone="gold" />
        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
          {activeProfile ? `Ready for ${activeProfile.name}` : "Select a Birth Profile"}
        </Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
          Multi-specialist consultations, KP 1–249 horary seeding, symbolic verification scorecards, and cited rule bottom sheets land in Mobile M4.
        </Text>
        {!activeProfile ? (
          <ArchivalButton
            label="Create Profile in Vault"
            variant="secondary"
            compact
            onPress={() => router.push("/(tabs)/vault")}
          />
        ) : null}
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
