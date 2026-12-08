import { router, useLocalSearchParams } from "expo-router";
import { type ComponentRef, useRef, useState } from "react";
import { Pressable, type ScrollView, StyleSheet, Text, View } from "react-native";
import { MatchmakingPanel } from "@/components/tools/MatchmakingPanel";
import { MuhurtaPanel } from "@/components/tools/MuhurtaPanel";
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
  const toolsScrollRef = useRef<ComponentRef<typeof ScrollView> | null>(null);
  const paramMode = parseToolsRouteMode(routeToolParam);
  const activeMode = paramMode ?? selectedMode;

  const switchMode = (nextMode: ToolsModeKey) => {
    setSelectedMode(nextMode);
    if (paramMode) {
      router.setParams({ tool: undefined });
    }
  };

  return (
    <ArchivalScreen edges={["left", "right"]} bottomPadding="floatingTab" scrollRef={toolsScrollRef}>
      <View style={styles.headerBlock}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Applied Horary, Synastry & Electional</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.pageTitle}>Horary, Match & Sumuhurtam</Text>
      </View>

      <View style={styles.segmentRow}>
        {(
          [
            { key: "prashna", label: "Prashna" },
            { key: "matchmaking", label: "Matchmaking" },
            { key: "muhurta", label: "Sumuhurtam" },
          ] as const
        ).map((tab) => {
          const active = activeMode === tab.key;
          return (
            <Pressable
              key={tab.key}
              onPress={() => switchMode(tab.key)}
              style={[styles.segmentPill, active && styles.segmentPillActive]}
            >
              <Text
                style={[styles.segmentText, active && styles.segmentTextActive]}
                numberOfLines={1}
                adjustsFontSizeToFit
                minimumFontScale={0.85}
              >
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
      ) : activeMode === "matchmaking" ? (
        <MatchmakingPanel
          visibleProfiles={visibleProfiles}
          activeProfile={activeProfile}
          ayanamsa={preferences.ayanamsa}
        />
      ) : (
        <MuhurtaPanel
          visibleProfiles={visibleProfiles}
          activeProfile={activeProfile}
          ayanamsa={preferences.ayanamsa}
          scrollRef={toolsScrollRef}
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
    paddingHorizontal: 4,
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
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  segmentTextActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
});
