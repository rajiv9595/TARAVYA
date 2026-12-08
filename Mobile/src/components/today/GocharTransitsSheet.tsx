import {
  buildGocharVargaAdapter,
  formatDhaiyaType,
  formatSadeSatiPhase,
  formatTransitTargetName,
  formatWesternTransitBodyName,
} from "@taravya/shared/helpers/transits-helpers";
import {
  formatDms,
  formatLabelToken,
  formatUtcWithWeekdayInTimezone,
  getRashiMeta,
  PLANET_DISPLAY,
  VEDIC_PLANET_ORDER,
} from "@taravya/shared/helpers/vedic-helpers";
import type {
  GocharAnchorMode,
  TransitPlanetAssessmentPayload,
  TransitSnapshotPayload,
} from "@taravya/shared/types/transits";
import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { NativeNorthIndianChartSvg } from "@/components/charts/NativeNorthIndianChartSvg";
import { NativeSouthIndianChartSvg } from "@/components/charts/NativeSouthIndianChartSvg";
import { ArchivalBadge, type ArchivalBadgeTone } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import type { ChartStylePreference } from "@/lib/preferences";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export interface GocharTransitsSheetProps {
  visible: boolean;
  onClose: () => void;
  snapshot: TransitSnapshotPayload | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  displayTimezone: string;
  selectedDate: string;
  todayDate: string;
  onStepDate: (deltaDays: number) => void;
  onResetToday: () => void;
  chartStyle: ChartStylePreference;
  onChangeChartStyle: (style: ChartStylePreference) => void;
}

function getGocharBadge(item: TransitPlanetAssessmentPayload): {
  label: string;
  tone: ArchivalBadgeTone;
  note: string | null;
} {
  if (item.net_favorable_from_moon && item.is_vipareeta_vedha) {
    const by = item.vipareeta_vedha_by
      .map((b) => PLANET_DISPLAY[b]?.name ?? b)
      .join(", ");
    return {
      label: "Vipareeta Vedha",
      tone: "gold",
      note: by ? `Counteracted by ${by}` : null,
    };
  }
  if (item.net_favorable_from_moon) {
    return {
      label: "Favorable",
      tone: "sage",
      note: item.vedha_house !== null ? `Vedha H${item.vedha_house} Clear` : null,
    };
  }
  if (item.gochar_favorable_from_moon && item.is_vedha_obstructed) {
    const by = item.vedha_obstructed_by
      .map((b) => PLANET_DISPLAY[b]?.name ?? b)
      .join(", ");
    return {
      label: "Vedha Obstructed",
      tone: "crimson",
      note: `H${item.vedha_house ?? "?"} blocked by ${by || "planet"}`,
    };
  }
  return {
    label: "Unfavorable",
    tone: "neutral",
    note: null,
  };
}

export function GocharTransitsSheet({
  visible,
  onClose,
  snapshot,
  loading,
  error,
  onRetry,
  displayTimezone,
  selectedDate,
  todayDate,
  onStepDate,
  onResetToday,
  chartStyle,
  onChangeChartStyle,
}: GocharTransitsSheetProps) {
  const [anchorMode, setAnchorMode] = useState<GocharAnchorMode>("moon");

  const adapter = useMemo(
    () => (snapshot ? buildGocharVargaAdapter(snapshot, anchorMode) : null),
    [snapshot, anchorMode],
  );

  const natalMoonMeta = snapshot ? getRashiMeta(snapshot.natal_moon_rashi) : null;
  const natalLagnaMeta = snapshot ? getRashiMeta(snapshot.natal_lagna_rashi) : null;

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <SafeAreaView style={styles.sheetWrap} edges={["top", "bottom", "left", "right"]}>
          <View style={styles.sheetCard}>
            <View style={styles.header}>
              <View style={styles.flexOne}>
                <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Sidereal Transit Overlay</Text>
                <Text style={styles.sheetTitle}>Gochar Transits, BAV & Vedha</Text>
              </View>
              <ArchivalButton label="Done" variant="secondary" compact onPress={onClose} />
            </View>

            <View style={styles.controlsBand}>
              <View style={styles.dateRow}>
                <ArchivalButton
                  label="Prev"
                  variant="secondary"
                  compact
                  onPress={() => onStepDate(-1)}
                />
                <View style={styles.dateCenter}>
                  <Text style={styles.dateValue}>{selectedDate}</Text>
                  {selectedDate !== todayDate ? (
                    <Pressable onPress={onResetToday}>
                      <Text style={styles.resetLink}>Return to Today</Text>
                    </Pressable>
                  ) : (
                    <Text style={styles.todayHint}>Today · {displayTimezone}</Text>
                  )}
                </View>
                <ArchivalButton
                  label="Next"
                  variant="secondary"
                  compact
                  onPress={() => onStepDate(1)}
                />
              </View>
            </View>

            <ScrollView
              style={styles.bodyScroll}
              contentContainerStyle={styles.bodyContent}
            >
              {error ? (
                <ArchivalCard variant="crimson" style={styles.cardGap}>
                  <Text style={styles.errorText}>{error}</Text>
                  <ArchivalButton label="Retry" variant="secondary" compact onPress={onRetry} />
                </ArchivalCard>
              ) : null}

              {loading && !snapshot ? (
                <ArchivalCard style={styles.loadingRow}>
                  <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
                  <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                    Computing Gochar positions, Ashtakavarga BAV bindus, and Vedha pairs…
                  </Text>
                </ArchivalCard>
              ) : null}

              {snapshot && adapter && natalMoonMeta && natalLagnaMeta ? (
                <>
                  <ArchivalCard variant="inset" style={styles.cardGap}>
                    <Text style={styles.momentText}>
                      Transit Moment: {formatUtcWithWeekdayInTimezone(snapshot.transit_utc, displayTimezone)}
                    </Text>
                    <Text style={styles.momentSub}>
                      Natal Moon: {natalMoonMeta.english} ({natalMoonMeta.sanskrit}) · Natal Lagna:{" "}
                      {natalLagnaMeta.english} ({natalLagnaMeta.sanskrit})
                    </Text>
                  </ArchivalCard>

                  <View style={styles.tileGrid}>
                    <View style={styles.tile}>
                      <View style={styles.rowBetween}>
                        <Text style={styles.tileLabel}>Sade Sati</Text>
                        <ArchivalBadge
                          label={snapshot.sade_sati.is_active ? "Active" : "Clear"}
                          tone={snapshot.sade_sati.is_active ? "crimson" : "sage"}
                        />
                      </View>
                      <Text style={styles.tileTitle}>
                        {formatSadeSatiPhase(snapshot.sade_sati.phase)}
                      </Text>
                      <Text style={styles.tileSub}>
                        Saturn H{snapshot.sade_sati.saturn_house_from_moon} from Moon
                      </Text>
                    </View>

                    <View style={styles.tile}>
                      <View style={styles.rowBetween}>
                        <Text style={styles.tileLabel}>Saturn Dhaiya</Text>
                        <ArchivalBadge
                          label={snapshot.dhaiya.is_active ? "Active" : "Clear"}
                          tone={snapshot.dhaiya.is_active ? "crimson" : "sage"}
                        />
                      </View>
                      <Text style={styles.tileTitle}>
                        {formatDhaiyaType(snapshot.dhaiya.dhaiya_type)}
                      </Text>
                      <Text style={styles.tileSub}>
                        Saturn H{snapshot.dhaiya.saturn_house_from_moon} from Moon
                      </Text>
                    </View>

                    <View style={styles.tile}>
                      <View style={styles.rowBetween}>
                        <Text style={styles.tileLabel}>Tarabala</Text>
                        <ArchivalBadge
                          label={snapshot.tarabala.is_favorable ? "Good" : "Caution"}
                          tone={snapshot.tarabala.is_favorable ? "sage" : "crimson"}
                        />
                      </View>
                      <Text style={styles.tileTitle}>
                        #{snapshot.tarabala.tara_number} · {snapshot.tarabala.tara_name}
                      </Text>
                      <Text style={styles.tileSub}>
                        {snapshot.tarabala.transit_moon_nakshatra.name} Moon
                      </Text>
                    </View>

                    <View style={styles.tile}>
                      <View style={styles.rowBetween}>
                        <Text style={styles.tileLabel}>Chandrabala</Text>
                        <ArchivalBadge
                          label={snapshot.chandrabala.is_favorable ? "Good" : "Caution"}
                          tone={snapshot.chandrabala.is_favorable ? "sage" : "crimson"}
                        />
                      </View>
                      <Text style={styles.tileTitle}>
                        House {snapshot.chandrabala.house_from_natal_moon} from Moon
                      </Text>
                      <Text style={styles.tileSub}>
                        {snapshot.chandrabala.is_ashtama_chandra
                          ? "Ashtama Chandra (8th)"
                          : "Moon transit strength"}
                      </Text>
                    </View>
                  </View>

                  <ArchivalCard style={styles.cardGap}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Gochar Kundli</Text>
                        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                          {anchorMode === "moon" ? "From Natal Moon" : "From Natal Lagna"}
                        </Text>
                      </View>
                    </View>

                    <View style={styles.toggleRow}>
                      {(["moon", "lagna"] as const).map((anchor) => {
                        const active = anchorMode === anchor;
                        return (
                          <Pressable
                            key={anchor}
                            onPress={() => setAnchorMode(anchor)}
                            style={[styles.toggleBtn, active && styles.toggleBtnActive]}
                          >
                            <Text
                              style={[styles.toggleLabel, active && styles.toggleLabelActive]}
                            >
                              {anchor === "moon" ? "Chandra (Moon)" : "Lagna (Asc)"}
                            </Text>
                          </Pressable>
                        );
                      })}
                    </View>

                    <View style={styles.toggleRow}>
                      {(["north", "south"] as const).map((styleKey) => {
                        const active = chartStyle === styleKey;
                        return (
                          <Pressable
                            key={styleKey}
                            onPress={() => onChangeChartStyle(styleKey)}
                            style={[styles.toggleBtn, active && styles.toggleBtnActive]}
                          >
                            <Text
                              style={[styles.toggleLabel, active && styles.toggleLabelActive]}
                            >
                              {styleKey === "north" ? "North Indian" : "South Indian"}
                            </Text>
                          </Pressable>
                        );
                      })}
                    </View>

                    {chartStyle === "north" ? (
                      <NativeNorthIndianChartSvg
                        varga={adapter.varga}
                        basePlanets={adapter.basePlanets}
                        title={`Gochar · ${selectedDate}`}
                        legendText={`${anchorMode === "moon" ? natalMoonMeta.english : natalLagnaMeta.english} Anchor`}
                        footerRightText={
                          anchorMode === "moon" ? "Chandra Anchor" : "Lagna Anchor"
                        }
                        anchorBadge={anchorMode === "moon" ? "Moon" : "Lagna"}
                      />
                    ) : (
                      <NativeSouthIndianChartSvg
                        varga={adapter.varga}
                        basePlanets={adapter.basePlanets}
                        title="Gochar"
                        centerLabel={`${anchorMode === "moon" ? "Chandra" : "Lagna"} Anchor`}
                        ayanamsaLabel={selectedDate}
                        anchorBadge={anchorMode === "moon" ? "Moon" : "Lagna"}
                      />
                    )}
                  </ArchivalCard>

                  <ArchivalCard style={styles.cardGap}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>9-Graha Overlay</Text>
                        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                          Gochar Positions, BAV & Vedha
                        </Text>
                      </View>
                    </View>

                    {VEDIC_PLANET_ORDER.map((planetKey) => {
                      const item = snapshot.planets[planetKey];
                      const meta = getRashiMeta(item.rashi);
                      const badge = getGocharBadge(item);
                      return (
                        <View key={planetKey} style={styles.planetRow}>
                          <View style={styles.rowBetween}>
                            <View style={styles.planetTitleRow}>
                              <Text style={styles.planetName}>
                                {PLANET_DISPLAY[planetKey].name}
                              </Text>
                              {item.is_retrograde ? (
                                <ArchivalBadge label="R" tone="crimson" />
                              ) : null}
                            </View>
                            <ArchivalBadge label={badge.label} tone={badge.tone} />
                          </View>

                          <View style={styles.rowBetween}>
                            <Text style={styles.planetSign}>
                              {meta.sanskrit} ({meta.english}) · {formatDms(item.degree_in_sign)}
                            </Text>
                            <Text style={styles.monoSmall}>
                              H{item.house_from_natal_moon} Moon · H{item.house_from_natal_lagna} Lagna
                            </Text>
                          </View>

                          <View style={styles.rowBetween}>
                            <Text style={styles.planetDetail}>
                              {item.nakshatra.name} P{item.pada} · Kakshya #{item.kakshya_number} (
                              {formatLabelToken(item.kakshya_lord)})
                            </Text>
                            <Text style={styles.monoSmall}>
                              BAV {item.natal_bav_bindus ?? "—"} · SAV {item.natal_sav_bindus}
                            </Text>
                          </View>

                          {badge.note ? (
                            <Text style={styles.vedhaNote}>{badge.note}</Text>
                          ) : null}
                        </View>
                      );
                    })}
                  </ArchivalCard>

                  {snapshot.vedic_aspects.length > 0 ? (
                    <ArchivalCard style={styles.cardGap}>
                      <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Natal Targets Triggered</Text>
                      <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                        Vedic Graha Drishti ({snapshot.vedic_aspects.length})
                      </Text>
                      {snapshot.vedic_aspects.slice(0, 14).map((asp, idx) => (
                        <View
                          key={`${asp.transiting_body}-${asp.target_name}-${idx}`}
                          style={styles.aspectRow}
                        >
                          <Text style={styles.aspectText}>
                            Transit {PLANET_DISPLAY[asp.transiting_body].name} →{" "}
                            {formatTransitTargetName(asp.target_name)}
                          </Text>
                          <Text style={styles.monoSmall}>
                            {asp.aspect_house_distance}th Aspect · {getRashiMeta(asp.target_rashi).short}
                          </Text>
                        </View>
                      ))}
                    </ArchivalCard>
                  ) : null}

                  {snapshot.western_aspects.length > 0 ? (
                    <ArchivalCard style={styles.cardGap}>
                      <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Exact Orb Geometry</Text>
                      <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                        Western Cross-Aspects ({snapshot.western_aspects.length})
                      </Text>
                      {snapshot.western_aspects.slice(0, 12).map((asp, idx) => (
                        <View
                          key={`${asp.body_a}-${asp.body_b}-${asp.aspect_type}-${idx}`}
                          style={styles.aspectRow}
                        >
                          <Text style={styles.aspectText}>
                            {formatWesternTransitBodyName(asp.body_a)} ·{" "}
                            {formatLabelToken(asp.aspect_type)} ·{" "}
                            {formatWesternTransitBodyName(asp.body_b)}
                          </Text>
                          <Text style={styles.monoSmall}>
                            Orb {asp.orb_deg.toFixed(2)}° ({formatLabelToken(asp.phase)})
                          </Text>
                        </View>
                      ))}
                    </ArchivalCard>
                  ) : null}
                </>
              ) : null}
            </ScrollView>
          </View>
        </SafeAreaView>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(30, 27, 24, 0.45)",
    justifyContent: "flex-end",
  },
  sheetWrap: {
    flex: 1,
    marginTop: 18,
  },
  sheetCard: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderTopLeftRadius: ARCHIVAL_RADII.lg,
    borderTopRightRadius: ARCHIVAL_RADII.lg,
    borderTopWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    overflow: "hidden",
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.md,
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
  },
  flexOne: {
    flex: 1,
  },
  sheetTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 18,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  controlsBand: {
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.sm,
  },
  dateRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  dateCenter: {
    alignItems: "center",
    gap: 1,
  },
  dateValue: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 14,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  todayHint: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  resetLink: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10.5,
    color: ARCHIVAL_COLORS.crimson,
    textDecorationLine: "underline",
  },
  bodyScroll: {
    flex: 1,
  },
  bodyContent: {
    padding: ARCHIVAL_SPACING.lg,
    gap: ARCHIVAL_SPACING.md,
  },
  cardGap: {
    gap: ARCHIVAL_SPACING.sm,
  },
  rowBetween: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  errorText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 13,
    color: ARCHIVAL_COLORS.crimson,
  },
  momentText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  momentSub: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  tileGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.sm,
  },
  tile: {
    flexBasis: "47.5%",
    flexGrow: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
    padding: ARCHIVAL_SPACING.sm,
    gap: 3,
  },
  tileLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  tileTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  tileSub: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  toggleRow: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  toggleBtn: {
    flex: 1,
    alignItems: "center",
    paddingVertical: 7,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  toggleBtnActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  toggleLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  toggleLabelActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  planetRow: {
    paddingTop: ARCHIVAL_SPACING.sm,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 3,
  },
  planetTitleRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.xs,
  },
  planetName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 15,
    color: ARCHIVAL_COLORS.ink,
  },
  planetSign: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.ink,
  },
  planetDetail: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.inkMuted,
    flex: 1,
  },
  monoSmall: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  vedhaNote: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    color: ARCHIVAL_COLORS.crimson,
  },
  aspectRow: {
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 2,
  },
  aspectText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.ink,
  },
});
