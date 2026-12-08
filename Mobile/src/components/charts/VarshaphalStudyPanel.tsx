import {
  buildVarshaphalD1Adapter,
  clampVarshaYear,
  isMuddaDashaActive,
} from "@taravya/shared/helpers/m6-helpers";
import {
  CLASSICAL_SEVEN_ORDER,
  formatDms,
  formatUtcWithWeekdayInTimezone,
  getRashiMeta,
  PLANET_DISPLAY,
} from "@taravya/shared/helpers/vedic-helpers";
import type { LocationSuggestion } from "@taravya/shared/types/locations";
import type { VarshaphalPayload } from "@taravya/shared/types/m6-engines";
import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { NativeNorthIndianChartSvg } from "@/components/charts/NativeNorthIndianChartSvg";
import { NativeSouthIndianChartSvg } from "@/components/charts/NativeSouthIndianChartSvg";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalDivider } from "@/components/ui/ArchivalDivider";
import { LocationAutocompleteField } from "@/components/vault/LocationAutocompleteField";
import type { ChartStylePreference } from "@/lib/preferences";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

type VarshaphalSubTabKey = "bala" | "yogas_sahams" | "mudda_dasha";

const VARSHAPHAL_SUB_TABS: readonly { key: VarshaphalSubTabKey; label: string }[] = [
  { key: "bala", label: "Bala & Ledger" },
  { key: "yogas_sahams", label: "Yogas & Sahams" },
  { key: "mudda_dasha", label: "Mudda Dasha" },
] as const;

export interface VarshaphalStudyPanelProps {
  payload: VarshaphalPayload | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  varshaYear: number;
  birthYear: number;
  activeTajikaYear: number;
  onStepYear: (delta: number) => void;
  onJumpActiveYear: () => void;
  relocatedPlaceLabel: string | null;
  isRelocated: boolean;
  onSelectRelocation: (suggestion: LocationSuggestion) => void;
  onResetRelocation: () => void;
  chartStyle: ChartStylePreference;
  onChangeChartStyle: (style: ChartStylePreference) => void;
  ayanamsaLabel: string;
}

export function VarshaphalStudyPanel({
  payload,
  loading,
  error,
  onRetry,
  varshaYear,
  birthYear,
  activeTajikaYear,
  onStepYear,
  onJumpActiveYear,
  relocatedPlaceLabel,
  isRelocated,
  onSelectRelocation,
  onResetRelocation,
  chartStyle,
  onChangeChartStyle,
  ayanamsaLabel,
}: VarshaphalStudyPanelProps) {
  const [subTab, setSubTab] = useState<VarshaphalSubTabKey>("bala");
  const [relocationOpen, setRelocationOpen] = useState(false);
  const [relocationQuery, setRelocationQuery] = useState("");

  const minYear = clampVarshaYear(birthYear, birthYear);
  const adaptedVarshaD1 = useMemo(
    () => (payload ? buildVarshaphalD1Adapter(payload) : null),
    [payload],
  );

  const varshaLagnaMeta = payload ? getRashiMeta(payload.varsha_lagna_rashi) : null;
  const munthaMeta = payload ? getRashiMeta(payload.muntha_rashi) : null;

  return (
    <View style={styles.stack}>
      {/* Year & Relocation Controls Card */}
      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
              Tajika Solar Return · {minYear}–2399
            </Text>
            <Text style={styles.controlTitle}>
              Varsha Year {varshaYear}
              {payload ? ` · Age ${payload.completed_years}` : ""}
            </Text>
          </View>
          {varshaYear !== activeTajikaYear ? (
            <ArchivalButton
              label="Active Year"
              variant="secondary"
              compact
              onPress={onJumpActiveYear}
            />
          ) : (
            <ArchivalBadge label="Current Year" tone="gold" />
          )}
        </View>

        <View style={styles.yearStepperRow}>
          <ArchivalButton
            label="Prev Year"
            variant="secondary"
            compact
            disabled={varshaYear <= minYear || loading}
            onPress={() => onStepYear(-1)}
          />
          <View style={styles.yearReadoutBox}>
            <Text style={styles.yearReadout}>{varshaYear}</Text>
          </View>
          <ArchivalButton
            label="Next Year"
            variant="secondary"
            compact
            disabled={varshaYear >= 2399 || loading}
            onPress={() => onStepYear(1)}
          />
        </View>

        <View style={styles.relocationBar}>
          <View style={styles.flexOne}>
            <Text style={styles.relocationLabel} numberOfLines={1}>
              {isRelocated
                ? `Relocated: ${relocatedPlaceLabel ?? payload?.iana_timezone ?? "Custom City"}`
                : "Location: Native Birth Place"}
            </Text>
          </View>
          <View style={styles.relocationActions}>
            {isRelocated ? (
              <ArchivalButton
                label="Reset"
                variant="ghost"
                compact
                onPress={() => {
                  setRelocationOpen(false);
                  setRelocationQuery("");
                  onResetRelocation();
                }}
              />
            ) : null}
            <ArchivalButton
              label={relocationOpen ? "Close" : "Relocate"}
              variant="secondary"
              compact
              onPress={() => setRelocationOpen((prev) => !prev)}
            />
          </View>
        </View>

        {relocationOpen ? (
          <LocationAutocompleteField
            label="Relocated Annual City"
            placeholder="e.g. Mumbai, London, New York"
            helperText="Re-casts Varsha Lagna & Muntha for your solar return city."
            value={relocationQuery}
            onChangeText={setRelocationQuery}
            onSelectSuggestion={(suggestion) => {
              setRelocationQuery(suggestion.place_name);
              setRelocationOpen(false);
              onSelectRelocation(suggestion);
            }}
          />
        ) : null}
      </ArchivalCard>

      {error ? (
        <ArchivalCard variant="crimson" style={styles.cardGap}>
          <Text style={styles.errorText}>{error}</Text>
          <ArchivalButton label="Retry Varshaphal" variant="secondary" compact onPress={onRetry} />
        </ArchivalCard>
      ) : null}

      {loading && !payload ? (
        <ArchivalCard style={styles.loadingRow}>
          <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Converging Solar Return, Muntha, Varsheshwar & Mudda Dasha…
          </Text>
        </ArchivalCard>
      ) : null}

      {payload && adaptedVarshaD1 && varshaLagnaMeta && munthaMeta ? (
        <>
          {/* Annual Header Ledger */}
          <ArchivalCard style={styles.cardGap}>
            <View style={styles.rowBetween}>
              <View style={styles.flexOne}>
                <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Solar Return Ledger</Text>
                <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                  Annual Header & Varsheshwar
                </Text>
              </View>
              <ArchivalBadge
                label={payload.is_daytime_return ? "Day Return" : "Night Return"}
                tone={payload.is_daytime_return ? "gold" : "neutral"}
              />
            </View>

            <View style={styles.returnMomentBox}>
              <Text style={styles.momentPrimary}>
                {formatUtcWithWeekdayInTimezone(payload.solar_return_utc, payload.iana_timezone)}
              </Text>
              <Text style={styles.momentSub}>
                {payload.solar_return_utc.slice(0, 19).replace("T", " ")} UTC · {payload.iana_timezone}
              </Text>
            </View>

            <View style={styles.tileGrid}>
              <View style={styles.tile}>
                <Text style={styles.tileLabel}>Varsha Lagna</Text>
                <Text style={styles.tilePrimary}>
                  {varshaLagnaMeta.english} ({varshaLagnaMeta.sanskrit})
                </Text>
                <Text style={styles.tileMono}>
                  {formatDms(payload.varsha_lagna_longitude)} · Lord{" "}
                  {PLANET_DISPLAY[payload.panchadhikari.varsha_lagna_lord].abbr}
                </Text>
              </View>

              <View style={styles.tile}>
                <Text style={styles.tileLabel}>Muntha</Text>
                <Text style={styles.tilePrimary}>
                  {munthaMeta.english} · House {payload.muntha_house_from_varsha_lagna}
                </Text>
                <Text style={styles.tileMono}>
                  Lord: {PLANET_DISPLAY[payload.panchadhikari.muntha_lord].name}
                </Text>
              </View>

              <View style={styles.tileFull}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={styles.tileLabel}>Varsheshwar (Year Lord)</Text>
                    <Text style={styles.varsheshName}>
                      {PLANET_DISPLAY[payload.panchadhikari.varsheshwar].name}
                    </Text>
                  </View>
                  <ArchivalBadge
                    label={`${payload.panchadhikari.varsheshwar_biswas.toFixed(2)} Biswas`}
                    tone="crimson"
                  />
                </View>
                <Text style={styles.tileMono}>
                  House {payload.panchadhikari.varsheshwar_house_from_lagna} from Varsha Lagna
                  {payload.panchadhikari.varsheshwar_aspects_lagna ? " · Aspects Lagna" : ""}
                </Text>
              </View>
            </View>

            <ArchivalDivider verticalSpace="sm" />

            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Panchadhikari Office-Bearers</Text>
            <View style={styles.panchadhikariGrid}>
              <Text style={styles.panchadhikariItem}>
                Muntha: {PLANET_DISPLAY[payload.panchadhikari.muntha_lord].name}
              </Text>
              <Text style={styles.panchadhikariItem}>
                Birth Lagna: {PLANET_DISPLAY[payload.panchadhikari.birth_lagna_lord].name}
              </Text>
              <Text style={styles.panchadhikariItem}>
                Varsha Lagna: {PLANET_DISPLAY[payload.panchadhikari.varsha_lagna_lord].name}
              </Text>
              <Text style={styles.panchadhikariItem}>
                Tri-Rashi: {PLANET_DISPLAY[payload.panchadhikari.tri_rashi_pati].name}
              </Text>
              <Text style={styles.panchadhikariItem}>
                Din-Ratri: {PLANET_DISPLAY[payload.panchadhikari.din_ratri_pati].name}
              </Text>
            </View>
            <Text style={styles.selectionReason}>{payload.panchadhikari.selection_reason}</Text>
          </ArchivalCard>

          {/* Native Varsha Kundli SVG */}
          <ArchivalCard style={styles.cardGap}>
            <View style={styles.rowBetween}>
              <View style={styles.flexOne}>
                <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Annual Rashi Chart</Text>
                <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                  Varsha Kundli · {payload.varsha_year}
                </Text>
              </View>
              <ArchivalBadge label={ayanamsaLabel} tone="neutral" />
            </View>

            <View style={styles.styleRow}>
              {(["north", "south"] as const).map((styleKey) => {
                const active = chartStyle === styleKey;
                return (
                  <Pressable
                    key={styleKey}
                    onPress={() => onChangeChartStyle(styleKey)}
                    style={[styles.styleBtn, active && styles.styleBtnActive]}
                  >
                    <Text style={[styles.styleLabel, active && styles.styleLabelActive]}>
                      {styleKey === "north" ? "North Indian" : "South Indian"}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            {chartStyle === "north" ? (
              <NativeNorthIndianChartSvg
                varga={adaptedVarshaD1}
                basePlanets={payload.planets}
                title={`Varsha · ${payload.varsha_year}`}
                legendText={`Muntha H${payload.muntha_house_from_varsha_lagna} · ${munthaMeta.short}`}
                footerRightText={`Varsheshwar: ${PLANET_DISPLAY[payload.panchadhikari.varsheshwar].abbr}`}
                anchorBadge="Varsha Lagna"
              />
            ) : (
              <NativeSouthIndianChartSvg
                varga={adaptedVarshaD1}
                basePlanets={payload.planets}
                title={`Varsha ${payload.varsha_year}`}
                centerLabel={`Muntha H${payload.muntha_house_from_varsha_lagna} (${munthaMeta.short})`}
                ayanamsaLabel={ayanamsaLabel}
                anchorBadge="Varsha Lagna"
              />
            )}
          </ArchivalCard>

          {/* Sub-section Archival Pill Tabs */}
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.subTabContent}
          >
            {VARSHAPHAL_SUB_TABS.map((tab) => {
              const active = subTab === tab.key;
              return (
                <Pressable
                  key={tab.key}
                  onPress={() => setSubTab(tab.key)}
                  style={[styles.subTabPill, active && styles.subTabPillActive]}
                >
                  <Text style={[styles.subTabLabel, active && styles.subTabLabelActive]}>
                    {tab.label}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>

          {subTab === "bala" ? (
            <ArchivalCard style={styles.cardGap}>
              <View style={styles.rowBetween}>
                <View style={styles.flexOne}>
                  <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Max 20 Biswas</Text>
                  <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Pancha-Vargiya Bala</Text>
                </View>
                <ArchivalBadge label={`Ayanamsa ${formatDms(payload.ayanamsa_deg)}`} tone="gold" />
              </View>

              {CLASSICAL_SEVEN_ORDER.map((planet) => {
                const row = payload.panchavargiya_bala[planet];
                const isVarshesh = payload.panchadhikari.varsheshwar === planet;
                return (
                  <View
                    key={planet}
                    style={[styles.balaRow, isVarshesh && styles.balaRowHighlight]}
                  >
                    <View style={styles.rowBetween}>
                      <View style={styles.balaNameWrap}>
                        <Text style={styles.balaPlanetName}>{PLANET_DISPLAY[planet].name}</Text>
                        {isVarshesh ? <ArchivalBadge label="Varshesh" tone="crimson" /> : null}
                      </View>
                      <Text style={styles.balaTotal}>{row.total_biswas.toFixed(2)} Biswas</Text>
                    </View>
                    <Text style={styles.balaBreakdown}>
                      Kshetra {row.kshetra_bala.toFixed(1)} · Uchcha {row.uchcha_bala.toFixed(1)} ·
                      Hadda {row.hadda_bala.toFixed(1)} · D3 {row.drekkana_bala.toFixed(1)} · D9{" "}
                      {row.navamsha_bala.toFixed(1)}
                    </Text>
                  </View>
                );
              })}
            </ArchivalCard>
          ) : null}

          {subTab === "yogas_sahams" ? (
            <View style={styles.stack}>
              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Deeptamsha Aspects</Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Tajika Yogas</Text>
                  </View>
                  <ArchivalBadge label={`${payload.tajika_yogas.length} Found`} tone="gold" />
                </View>

                {payload.tajika_yogas.length === 0 ? (
                  <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                    No applying or separating Tajika aspect pairs fall within orb at this solar return.
                  </Text>
                ) : (
                  payload.tajika_yogas.map((yoga, idx) => (
                    <View
                      key={`${yoga.yoga_type}-${yoga.faster_planet}-${yoga.slower_planet}-${idx}`}
                      style={styles.listRow}
                    >
                      <View style={styles.rowBetween}>
                        <ArchivalBadge label={yoga.yoga_type.toUpperCase()} tone="crimson" />
                        <Text style={styles.monoSmall}>
                          {PLANET_DISPLAY[yoga.faster_planet].abbr} →{" "}
                          {PLANET_DISPLAY[yoga.slower_planet].abbr} ·{" "}
                          {yoga.degree_gap_in_sign.toFixed(2)}° / {yoga.effective_orb_deg.toFixed(1)}°
                        </Text>
                      </View>
                      <Text style={styles.yogaDesc}>{yoga.description}</Text>
                    </View>
                  ))
                )}
              </ArchivalCard>

              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Sensitive Annual Points</Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Sahams</Text>
                  </View>
                  <ArchivalBadge label={`${payload.sahams.length} Computed`} tone="sage" />
                </View>

                {payload.sahams.map((saham) => (
                  <View key={saham.code} style={styles.listRow}>
                    <View style={styles.rowBetween}>
                      <Text style={styles.sahamName}>{saham.name}</Text>
                      <Text style={styles.monoStrong}>
                        {getRashiMeta(saham.rashi).english} {formatDms(saham.degree_in_sign)}
                      </Text>
                    </View>
                    <Text style={styles.monoSmall}>
                      {saham.formula_used}
                      {saham.added_30_deg_adjustment ? " (+30°)" : ""} · Long{" "}
                      {formatDms(saham.longitude)}
                    </Text>
                  </View>
                ))}
              </ArchivalCard>
            </View>
          ) : null}

          {subTab === "mudda_dasha" ? (
            <ArchivalCard style={styles.cardGap}>
              <View style={styles.rowBetween}>
                <View style={styles.flexOne}>
                  <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Annual Compressed Dasha</Text>
                  <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                    Mudda Dasha ({payload.varsha_year}–{payload.varsha_year + 1})
                  </Text>
                </View>
                <ArchivalBadge
                  label={`${payload.solar_year_duration_days.toFixed(2)} d`}
                  tone="gold"
                />
              </View>

              {payload.mudda_dasha.map((period) => {
                const active = isMuddaDashaActive(period);
                return (
                  <View
                    key={`${period.index}-${period.lord}`}
                    style={[styles.muddaRow, active && styles.muddaRowActive]}
                  >
                    <View style={styles.rowBetween}>
                      <View style={styles.balaNameWrap}>
                        <Text style={styles.monoSmall}>#{period.index}</Text>
                        <Text style={styles.balaPlanetName}>
                          {PLANET_DISPLAY[period.lord].name}
                        </Text>
                        {period.is_partial_balance ? (
                          <ArchivalBadge label="Balance" tone="gold" />
                        ) : null}
                        {active ? <ArchivalBadge label="Active" tone="sage" /> : null}
                      </View>
                      <Text style={styles.monoSmall}>{period.duration_days.toFixed(2)} d</Text>
                    </View>
                    <Text style={styles.muddaDates}>
                      {formatUtcWithWeekdayInTimezone(period.start_utc, payload.iana_timezone)} →{" "}
                      {formatUtcWithWeekdayInTimezone(period.end_utc, payload.iana_timezone)}
                    </Text>
                  </View>
                );
              })}
            </ArchivalCard>
          ) : null}
        </>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  stack: {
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
  flexOne: {
    flex: 1,
  },
  controlTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 17,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  yearStepperRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  yearReadoutBox: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 7,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  yearReadout: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 15,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.crimson,
  },
  relocationBar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: ARCHIVAL_SPACING.xs,
  },
  relocationLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  relocationActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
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
  returnMomentBox: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: ARCHIVAL_SPACING.sm,
    gap: 2,
  },
  momentPrimary: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  momentSub: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    fontVariant: ["tabular-nums"],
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
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: ARCHIVAL_SPACING.sm,
    gap: 2,
  },
  tileFull: {
    width: "100%",
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.goldSoft,
    padding: ARCHIVAL_SPACING.sm,
    gap: 4,
  },
  tileLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  tilePrimary: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  varsheshName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 16,
    color: ARCHIVAL_COLORS.crimson,
    marginTop: 1,
  },
  tileMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  panchadhikariGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.xs,
  },
  panchadhikariItem: {
    flexBasis: "47.5%",
    flexGrow: 1,
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.ink,
  },
  selectionReason: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.inkMuted,
    fontStyle: "italic",
  },
  styleRow: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  styleBtn: {
    flex: 1,
    alignItems: "center",
    paddingVertical: 7,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  styleBtnActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  styleLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  styleLabelActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  subTabContent: {
    gap: ARCHIVAL_SPACING.xs,
  },
  subTabPill: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
  },
  subTabPillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  subTabLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  subTabLabelActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  balaRow: {
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 3,
  },
  balaRowHighlight: {
    backgroundColor: ARCHIVAL_COLORS.goldSoft,
    padding: ARCHIVAL_SPACING.xs,
    borderRadius: ARCHIVAL_RADII.sm,
  },
  balaNameWrap: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.xs,
    flex: 1,
  },
  balaPlanetName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14.5,
    color: ARCHIVAL_COLORS.ink,
  },
  balaTotal: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  balaBreakdown: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  listRow: {
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 3,
  },
  yogaDesc: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12.5,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  sahamName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14.5,
    color: ARCHIVAL_COLORS.ink,
    flex: 1,
  },
  monoSmall: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  monoStrong: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  muddaRow: {
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 3,
  },
  muddaRowActive: {
    backgroundColor: ARCHIVAL_COLORS.sageSoft,
    padding: ARCHIVAL_SPACING.xs,
    borderRadius: ARCHIVAL_RADII.sm,
  },
  muddaDates: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
});
