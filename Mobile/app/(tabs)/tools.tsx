import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { MatchmakingPanel } from "@/components/tools/MatchmakingPanel";
import { PrashnaPanel } from "@/components/tools/PrashnaPanel";
import { ArchivalScreen } from "@/components/ui/ArchivalScreen";
import { useProfiles } from "@/context/ProfileContext";
import { parseToolsRouteMode, type ToolsModeKey } from "@/lib/m4-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export default function HoraryAndMatchScreen() {
  const { activeProfile, visibleProfiles, preferences, setChartStyle } = useProfiles();
  const { tool: routeToolParam } = useLocalSearchParams<{ tool?: string }>();

  const [selectedMode, setSelectedMode] = useState<ToolsModeKey>("prashna");
  const paramMode = parseToolsRouteMode(routeToolParam);
  const activeMode = paramMode ?? selectedMode;

  const switchMode = (nextMode: ToolsModeKey) => {
    setSelectedMode(nextMode);
    if (paramMode) {
      router.setParams({ tool: undefined });
    }
  };

  return (
    <ArchivalScreen edges={["left", "right"]} bottomPadding="floatingTab">
      <View style={styles.headerBlock}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Applied Horary & Synastry</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.pageTitle}>Horary & Matchmaking</Text>
      </View>

      <View style={styles.segmentRow}>
        {(
          [
            { key: "prashna", label: "Prashna & KP-249" },
            { key: "matchmaking", label: "Ashtakoota Match" },
          ] as const
        ).map((tab) => {
          const active = activeMode === tab.key;
          return (
            <Pressable
              key={tab.key}
              onPress={() => switchMode(tab.key)}
              style={[styles.segmentPill, active && styles.segmentPillActive]}
            >
              <Text style={[styles.segmentText, active && styles.segmentTextActive]}>
                {tab.label}
              </Text>
            </Pressable>
          );
        })}
      </View>

      {activeMode === "prashna" ? (
        <PrashnaPanel
          activeProfile={activeProfile}
          chartStyle={preferences.chartStyle}
          onChangeChartStyle={(style) => void setChartStyle(style)}
        />
      ) : (
        <MatchmakingPanel
          visibleProfiles={visibleProfiles}
          activeProfile={activeProfile}
          ayanamsa={preferences.ayanamsa}
        />
      )}
    </ArchivalScreen>
  );
}

const styles = StyleSheet.create({
  headerBlock: {
    gap: 3,
  },
  segmentRow: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  segmentPill: {
    flex: 1,
    alignItems: "center",
    paddingVertical: 9,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
  },
  segmentPillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  segmentText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 13,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  segmentTextActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
});
