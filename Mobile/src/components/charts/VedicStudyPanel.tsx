import {
  ALL_VARGA_META,
  findActiveDashaPath,
  formatDms,
  formatLabelToken,
  formatShortDateUtc,
  getDashaNodeKey,
  getRashiMeta,
  PLANET_DISPLAY,
  QUICK_VARGA_DIVISIONS,
  RASHI_LIST,
  VEDIC_PLANET_ORDER,
  verifySavTotal,
} from "@taravya/shared/helpers/vedic-helpers";
import type {
  PlanetDignityPayload,
  VargaDivisionKey,
  VedicChartPayload,
  VimshottariPeriodPayload,
} from "@taravya/shared/types/vedic";
import { useMemo, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { NativeNorthIndianChartSvg } from "@/components/charts/NativeNorthIndianChartSvg";
import { NativeSouthIndianChartSvg } from "@/components/charts/NativeSouthIndianChartSvg";
import { VargaPickerModal } from "@/components/charts/VargaPickerModal";
import { ArchivalBadge, type ArchivalBadgeTone } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalDivider } from "@/components/ui/ArchivalDivider";
import type { ChartStylePreference } from "@/lib/preferences";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export interface VedicStudyPanelProps {
  chart: VedicChartPayload;
  ayanamsaLabel: string;
  chartStyle: ChartStylePreference;
  onChangeChartStyle: (style: ChartStylePreference) => void;
}

function getDignityTone(dignity: PlanetDignityPayload): ArchivalBadgeTone {
  if (dignity.is_exalted || dignity.is_moolatrikona || dignity.is_own_sign) {
    return "sage";
  }
  if (dignity.is_debilitated) {
    return "crimson";
  }
  return "neutral";
}

function findSelectedBranchPeriods(
  mahadashas: readonly VimshottariPeriodPayload[],
  activePath: readonly string[],
): {
  maha: VimshottariPeriodPayload | null;
  antar: VimshottariPeriodPayload | null;
  pratyantar: VimshottariPeriodPayload | null;
} {
  const maha = mahadashas.find((m) => getDashaNodeKey(m) === activePath[0]) ?? null;
  const antar =
    maha?.sub_periods.find((a) => getDashaNodeKey(a) === activePath[1]) ?? null;
  const pratyantar =
    antar?.sub_periods.find((p) => getDashaNodeKey(p) === activePath[2]) ?? null;
  return { maha, antar, pratyantar };
}

export function VedicStudyPanel({
  chart,
  ayanamsaLabel,
  chartStyle,
  onChangeChartStyle,
}: VedicStudyPanelProps) {
  const [selectedVarga, setSelectedVarga] = useState<VargaDivisionKey>("D1");
  const [vargaPickerOpen, setVargaPickerOpen] = useState(false);
  const [showAllMahadashas, setShowAllMahadashas] = useState(false);

  const activeVarga = chart.vargas[selectedVarga] ?? chart.vargas.D1;
  const activeVargaMeta =
    ALL_VARGA_META.find((item) => item.key === selectedVarga) ?? ALL_VARGA_META[0];

  const activePath = useMemo(
    () => findActiveDashaPath(chart.vimshottari.mahadashas),
    [chart.vimshottari.mahadashas],
  );
  const activeDashaBranch = useMemo(
    () => findSelectedBranchPeriods(chart.vimshottari.mahadashas, activePath),
    [chart.vimshottari.mahadashas, activePath],
  );
  const savTotal = useMemo(
    () => verifySavTotal(chart.ashtakavarga.sav_by_sign),
    [chart.ashtakavarga.sav_by_sign],
  );

  return (
    <View style={styles.stack}>
      <ArchivalCard style={styles.controlsCard}>
        <View style={styles.controlTopRow}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Chart Style & Division</Text>
            <Text style={styles.controlTitle}>{activeVargaMeta.title}</Text>
          </View>
          <ArchivalButton
            label="D1–D60"
            variant="secondary"
            compact
            onPress={() => setVargaPickerOpen(true)}
          />
        </View>

        <View style={styles.styleRow}>
          {(["north", "south"] as const).map((styleKey) => {
            const active = chartStyle === styleKey;
            return (
              <Pressable
                key={styleKey}
                onPress={() => onChangeChartStyle(styleKey)}
                style={[styles.stylePill, active && styles.pillActive]}
              >
                <Text style={[styles.pillText, active && styles.pillTextActive]}>
                  {styleKey === "north" ? "North Indian" : "South Indian"}
                </Text>
              </Pressable>
            );
          })}
        </View>

        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.vargaStrip}
        >
          {QUICK_VARGA_DIVISIONS.map((div) => {
            const active = selectedVarga === div;
            return (
              <Pressable
                key={div}
                onPress={() => setSelectedVarga(div)}
                style={[styles.vargaChip, active && styles.pillActive]}
              >
                <Text style={[styles.vargaChipText, active && styles.pillTextActive]}>
                  {div}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </ArchivalCard>

      {chartStyle === "south" ? (
        <NativeSouthIndianChartSvg
          varga={activeVarga}
          basePlanets={chart.planets}
          ayanamsaLabel={ayanamsaLabel}
        />
      ) : (
        <NativeNorthIndianChartSvg varga={activeVarga} basePlanets={chart.planets} />
      )}

      <ArchivalCard style={styles.cardGap}>
        <View style={styles.cardHeaderRow}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>{selectedVarga} Planetary Ledger</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Grahas, Nakshatra & Dignity</Text>
          </View>
          <ArchivalBadge
            label={`Ayanamsa ${chart.ayanamsa_deg.toFixed(2)}°`}
            tone="gold"
          />
        </View>

        {VEDIC_PLANET_ORDER.map((planetKey, idx) => {
          const p = chart.planets[planetKey];
          const dignity = chart.dignities[planetKey];
          const vargaPos = activeVarga.planets[planetKey];
          const signMeta = getRashiMeta(vargaPos ? vargaPos.rashi : p.rashi);
          const degInDisplaySign = vargaPos ? vargaPos.degree_in_sign : p.degree_in_sign;
          const houseNum = vargaPos ? vargaPos.whole_sign_house : p.whole_sign_house;

          return (
            <View
              key={planetKey}
              style={[styles.ledgerRow, idx > 0 && styles.ledgerBorder]}
            >
              <View style={styles.ledgerMain}>
                <View style={styles.planetTitleRow}>
                  <Text style={styles.planetName}>{PLANET_DISPLAY[planetKey].name}</Text>
                  {p.is_retrograde ? <ArchivalBadge label="R" tone="crimson" /> : null}
                  {p.is_combust ? <ArchivalBadge label="Combust" tone="gold" /> : null}
                  {vargaPos?.is_vargottama ? (
                    <ArchivalBadge label="Vargottama" tone="sage" />
                  ) : null}
                </View>

                <Text style={styles.ledgerMetaText}>
                  {signMeta.sanskrit} ({signMeta.english}) · House {houseNum}
                </Text>
                <Text style={styles.ledgerSubText}>
                  {p.nakshatra.name} · Pada {p.pada}
                </Text>
              </View>

              <View style={styles.ledgerRight}>
                <Text style={styles.degreeMono}>{formatDms(degInDisplaySign)}</Text>
                {dignity ? (
                  <ArchivalBadge
                    label={formatLabelToken(dignity.dignity)}
                    tone={getDignityTone(dignity)}
                  />
                ) : null}
              </View>
            </View>
          );
        })}
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <View style={styles.cardHeaderRow}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Vimshottari Dasha</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Active Maha / Antar / Pratyantar</Text>
          </View>
          <ArchivalBadge
            label={`Bal ${chart.vimshottari.balance_at_birth_years.toFixed(1)}y`}
            tone="neutral"
          />
        </View>

        <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
          Janma Nakshatra: {chart.vimshottari.moon_nakshatra_name} · Starting Lord:{" "}
          {PLANET_DISPLAY[chart.vimshottari.birth_dasha_lord].name}
        </Text>

        {(
          [
            { tier: "Mahadasha", period: activeDashaBranch.maha, tone: "crimson" as const },
            { tier: "Antardasha", period: activeDashaBranch.antar, tone: "gold" as const },
            {
              tier: "Pratyantardasha",
              period: activeDashaBranch.pratyantar,
              tone: "sage" as const,
            },
          ] as const
        ).map((item) => (
          <View key={item.tier} style={styles.dashaActiveRow}>
            <View style={styles.dashaLeft}>
              <ArchivalBadge label={item.tier} tone={item.tone} />
              <Text style={styles.dashaLord}>
                {item.period ? PLANET_DISPLAY[item.period.lord].name : "Not computed"}
              </Text>
            </View>
            {item.period ? (
              <Text style={styles.dashaDates}>
                {formatShortDateUtc(item.period.start_utc)} →{" "}
                {formatShortDateUtc(item.period.end_utc)}
              </Text>
            ) : null}
          </View>
        ))}

        <ArchivalDivider verticalSpace="sm" />

        <ArchivalButton
          label={showAllMahadashas ? "Hide 9 Mahadashas" : "Show All 9 Mahadashas"}
          variant="secondary"
          compact
          onPress={() => setShowAllMahadashas((v) => !v)}
        />

        {showAllMahadashas
          ? chart.vimshottari.mahadashas.map((maha) => {
              const isActive = getDashaNodeKey(maha) === activePath[0];
              return (
                <View
                  key={getDashaNodeKey(maha)}
                  style={[styles.mahaItemRow, isActive && styles.mahaItemActive]}
                >
                  <Text style={styles.mahaItemLord}>
                    {PLANET_DISPLAY[maha.lord].name}
                    {isActive ? " (Active)" : ""}
                  </Text>
                  <Text style={styles.dashaDates}>
                    {formatShortDateUtc(maha.start_utc)} → {formatShortDateUtc(maha.end_utc)}
                  </Text>
                </View>
              );
            })
          : null}
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <View style={styles.cardHeaderRow}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Parashari Yogas</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Detected Combinations</Text>
          </View>
          <ArchivalBadge label={`${chart.yogas.length} Found`} tone="gold" />
        </View>

        {chart.yogas.length === 0 ? (
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            No classical Yogas triggered under strict Parashari rules for this configuration.
          </Text>
        ) : (
          chart.yogas.map((yoga) => (
            <View key={yoga.code} style={styles.yogaRow}>
              <View style={styles.yogaTopRow}>
                <Text style={styles.yogaName}>{yoga.name}</Text>
                <ArchivalBadge
                  label={yoga.is_benefic ? "Benefic" : "Challenging"}
                  tone={yoga.is_benefic ? "sage" : "crimson"}
                />
              </View>
              <Text style={styles.yogaDesc}>{yoga.description}</Text>
              <Text style={styles.yogaMeta}>
                {formatLabelToken(yoga.category)} ·{" "}
                {yoga.planets.map((k) => PLANET_DISPLAY[k].abbr).join(", ")}
              </Text>
            </View>
          ))
        )}
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <View style={styles.cardHeaderRow}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Sarvashtakavarga</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>SAV Bindus by Rashi</Text>
          </View>
          <ArchivalBadge label={`Total ${savTotal}`} tone="sage" />
        </View>

        <View style={styles.savGrid}>
          {RASHI_LIST.map((rashi, idx) => {
            const bindus = chart.ashtakavarga.sav_by_sign[idx] ?? 0;
            const strong = bindus >= 30;
            const weak = bindus < 25;
            return (
              <View
                key={rashi.num}
                style={[
                  styles.savCell,
                  strong && styles.savStrong,
                  weak && styles.savWeak,
                ]}
              >
                <Text style={styles.savSign}>{rashi.short}</Text>
                <Text style={styles.savValue}>{bindus}</Text>
              </View>
            );
          })}
        </View>
      </ArchivalCard>

      <VargaPickerModal
        visible={vargaPickerOpen}
        selected={selectedVarga}
        onSelect={setSelectedVarga}
        onClose={() => setVargaPickerOpen(false)}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  stack: {
    gap: ARCHIVAL_SPACING.md,
  },
  controlsCard: {
    gap: ARCHIVAL_SPACING.sm,
  },
  controlTopRow: {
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
    fontSize: 16,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  styleRow: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  stylePill: {
    flex: 1,
    paddingVertical: 7,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    alignItems: "center",
  },
  vargaStrip: {
    gap: ARCHIVAL_SPACING.xs,
    paddingTop: 2,
  },
  vargaChip: {
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: 6,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  pillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  pillText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  vargaChipText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  pillTextActive: {
    color: ARCHIVAL_COLORS.crimson,
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
  },
  cardGap: {
    gap: ARCHIVAL_SPACING.sm,
  },
  cardHeaderRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  ledgerRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: ARCHIVAL_SPACING.sm,
    gap: ARCHIVAL_SPACING.sm,
  },
  ledgerBorder: {
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
  },
  ledgerMain: {
    flex: 1,
    gap: 2,
  },
  planetTitleRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: 5,
  },
  planetName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 15,
    color: ARCHIVAL_COLORS.ink,
  },
  ledgerMetaText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
  },
  ledgerSubText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  ledgerRight: {
    alignItems: "flex-end",
    gap: 4,
  },
  degreeMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  dashaActiveRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    padding: ARCHIVAL_SPACING.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    gap: ARCHIVAL_SPACING.xs,
  },
  dashaLeft: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  dashaLord: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  dashaDates: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  mahaItemRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 6,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    borderRadius: ARCHIVAL_RADII.sm,
  },
  mahaItemActive: {
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  mahaItemLord: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
  },
  yogaRow: {
    padding: ARCHIVAL_SPACING.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    gap: 4,
  },
  yogaTopRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  yogaName: {
    flex: 1,
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  yogaDesc: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  yogaMeta: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.gold,
  },
  savGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.xs,
  },
  savCell: {
    flexBasis: "22.5%",
    flexGrow: 1,
    paddingVertical: ARCHIVAL_SPACING.sm,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    alignItems: "center",
    gap: 2,
  },
  savStrong: {
    borderColor: ARCHIVAL_COLORS.sage,
    backgroundColor: ARCHIVAL_COLORS.sageSoft,
  },
  savWeak: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  savSign: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  savValue: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 14,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
});
