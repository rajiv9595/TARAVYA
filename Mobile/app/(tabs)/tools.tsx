import { StyleSheet, Text, View } from "react-native";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalScreen } from "@/components/ui/ArchivalScreen";
import { ARCHIVAL_SPACING, ARCHIVAL_TYPOGRAPHY } from "@/theme/archival";

export default function HoraryAndMatchShellScreen() {
  return (
    <ArchivalScreen edges={["left", "right"]} bottomPadding="floatingTab">
      <View style={styles.headerBlock}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Applied Horary & Synastry · M4</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.pageTitle}>Horary & Matchmaking</Text>
      </View>

      <ArchivalCard style={styles.cardGap}>
        <ArchivalBadge label="Mobile M4 Modules" tone="neutral" />
        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
          Prashna, Varshaphal, Doshas & Ashtakoota
        </Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
          KP 1–249 horary seed casting, Tajika solar return charts, 36-point Ashtakoota matchmaking, and safe remedy checklists land in Mobile M4.
        </Text>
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
