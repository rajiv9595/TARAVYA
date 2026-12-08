import {
  buildKpHouseSignOverrides,
  buildKpVargaAdapter,
} from "@taravya/shared/helpers/multi-system-helpers";
import {
  formatDms,
  formatVaraDisplay,
  getRashiMeta,
  PLANET_DISPLAY,
  VEDIC_PLANET_ORDER,
} from "@taravya/shared/helpers/vedic-helpers";
import type { KPChartPayload } from "@taravya/shared/types/multi-system";
import { useMemo, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { NativeNorthIndianChartSvg } from "@/components/charts/NativeNorthIndianChartSvg";
import { NativeSouthIndianChartSvg } from "@/components/charts/NativeSouthIndianChartSvg";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import type { ChartStylePreference } from "@/lib/preferences";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export interface KpStudyPanelProps {
  chart: KPChartPayload;
  chartStyle: ChartStylePreference;
  onChangeChartStyle: (style: ChartStylePreference) => void;
}

export function KpStudyPanel({
  chart,
  chartStyle,
  onChangeChartStyle,
}: KpStudyPanelProps) {
  const [selectedHouseNum, setSelectedHouseNum] = useState<number>(1);

  const adapted = useMemo(() => buildKpVargaAdapter(chart), [chart]);
  const houseSignOverrides = useMemo(
    () => buildKpHouseSignOverrides(chart.cusps),
    [chart.cusps],
  );

  const selectedSignificator =
    chart.significators.by_house[String(selectedHouseNum)] ?? null;

  return (
    <View style={styles.stack}>
      <ArchivalCard style={styles.controlsCard}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Krishnamurti Paddhati · 249</Text>
            <Text style={styles.controlTitle}>Placidus Cusps & Sub-Lords</Text>
          </View>
          <ArchivalBadge
            label={`KP Ayanamsa ${chart.ayanamsa_deg.toFixed(2)}°`}
            tone="gold"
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
      </ArchivalCard>

      {chartStyle === "south" ? (
        <NativeSouthIndianChartSvg
          varga={adapted.varga}
          basePlanets={adapted.basePlanets}
          title="KP Cuspal Chart · South Indian"
          ayanamsaLabel="Krishnamurti"
          centerLabel="KP"
        />
      ) : (
        <NativeNorthIndianChartSvg
          varga={adapted.varga}
          basePlanets={adapted.basePlanets}
          title="KP Cuspal Chart · North Indian"
          houseSignOverrides={houseSignOverrides}
          legendText="Placidus Cusp Signs · (R) Retrograde"
        />
      )}

      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Ruling Planets (RP)</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Natal Significator Anchors</Text>
          </View>
          <ArchivalBadge
            label={formatVaraDisplay(chart.ruling_planets.vara)}
            tone="neutral"
          />
        </View>

        <View style={styles.rpGrid}>
          <View style={styles.rpRow}>
            <Text style={styles.rpLabel}>Day Lord</Text>
            <Text style={styles.rpValue}>
              {PLANET_DISPLAY[chart.ruling_planets.day_lord].name}
            </Text>
          </View>
          <View style={styles.rpRow}>
            <Text style={styles.rpLabel}>Lagna S / St / Sub</Text>
            <Text style={styles.rpMono}>
              {PLANET_DISPLAY[chart.ruling_planets.lagna_lords.sign_lord].abbr} ·{" "}
              {PLANET_DISPLAY[chart.ruling_planets.lagna_lords.star_lord].abbr} ·{" "}
              <Text style={styles.crimsonInline}>
                {PLANET_DISPLAY[chart.ruling_planets.lagna_lords.sub_lord].abbr}
              </Text>
            </Text>
          </View>
          <View style={styles.rpRow}>
            <Text style={styles.rpLabel}>Moon S / St / Sub</Text>
            <Text style={styles.rpMono}>
              {PLANET_DISPLAY[chart.ruling_planets.moon_lords.sign_lord].abbr} ·{" "}
              {PLANET_DISPLAY[chart.ruling_planets.moon_lords.star_lord].abbr} ·{" "}
              <Text style={styles.crimsonInline}>
                {PLANET_DISPLAY[chart.ruling_planets.moon_lords.sub_lord].abbr}
              </Text>
            </Text>
          </View>
        </View>

        <View style={styles.chipWrap}>
          {chart.ruling_planets.ordered_ruling_planets.map((pKey, idx) => (
            <ArchivalBadge
              key={`${pKey}-${idx}`}
              label={`${idx + 1}. ${PLANET_DISPLAY[pKey].name}`}
              tone={idx === 0 ? "crimson" : "gold"}
            />
          ))}
        </View>
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Placidus Bhava Cusps</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>C1–C12 Cusp Sub-Lords</Text>

        {chart.cusps.map((cusp, idx) => {
          const signMeta = getRashiMeta(cusp.lords.rashi);
          return (
            <View
              key={cusp.house_number}
              style={[styles.cuspRow, idx > 0 && styles.rowBorder]}
            >
              <View style={styles.cuspLeft}>
                <Text style={styles.cuspNum}>C{cusp.house_number}</Text>
                <View>
                  <Text style={styles.cuspDeg}>
                    {signMeta.short} {formatDms(cusp.longitude % 30)}
                  </Text>
                  <Text style={styles.cuspSub}>
                    KP #{cusp.lords.division_249_number} · {cusp.lords.nakshatra.name}
                  </Text>
                </View>
              </View>

              <View style={styles.cuspLordsCol}>
                <Text style={styles.lordsChain}>
                  {PLANET_DISPLAY[cusp.lords.sign_lord].abbr} /{" "}
                  {PLANET_DISPLAY[cusp.lords.star_lord].abbr} /{" "}
                  <Text style={styles.crimsonInline}>
                    {PLANET_DISPLAY[cusp.lords.sub_lord].abbr}
                  </Text>{" "}
                  / {PLANET_DISPLAY[cusp.lords.sub_sub_lord].abbr}
                </Text>
                <Text style={styles.lordsHint}>Sign / Star / Sub / SS</Text>
              </View>
            </View>
          );
        })}
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>KP Planetary Lords</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Planet Sign, Star & Sub Lords</Text>

        {VEDIC_PLANET_ORDER.map((planetKey, idx) => {
          const planet = chart.planets[planetKey];
          const signMeta = getRashiMeta(planet.lords.rashi);
          return (
            <View
              key={planetKey}
              style={[styles.cuspRow, idx > 0 && styles.rowBorder]}
            >
              <View style={styles.flexOne}>
                <View style={styles.planetHead}>
                  <Text style={styles.planetName}>{PLANET_DISPLAY[planetKey].name}</Text>
                  {planet.is_retrograde ? <ArchivalBadge label="R" tone="crimson" /> : null}
                </View>
                <Text style={styles.cuspSub}>
                  House {planet.house} · {signMeta.short} {formatDms(planet.longitude % 30)} ·{" "}
                  {planet.lords.nakshatra.name}
                </Text>
              </View>
              <Text style={styles.lordsChain}>
                {PLANET_DISPLAY[planet.lords.sign_lord].abbr} /{" "}
                {PLANET_DISPLAY[planet.lords.star_lord].abbr} /{" "}
                <Text style={styles.crimsonInline}>
                  {PLANET_DISPLAY[planet.lords.sub_lord].abbr}
                </Text>
              </Text>
            </View>
          );
        })}
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>4-Level Significators</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>House Significators (A / B / C / D)</Text>

        <View style={styles.houseTabsGrid}>
          {Array.from({ length: 12 }, (_, idx) => idx + 1).map((hNum) => {
            const active = selectedHouseNum === hNum;
            return (
              <Pressable
                key={hNum}
                onPress={() => setSelectedHouseNum(hNum)}
                style={[styles.houseNumBtn, active && styles.pillActive]}
              >
                <Text style={[styles.houseNumText, active && styles.pillTextActive]}>
                  H{hNum}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {selectedSignificator ? (
          <View style={styles.sigPanel}>
            <View style={styles.rowBetween}>
              <Text style={[styles.planetName, styles.flexOne]}>
                House {selectedSignificator.house_number} Significators
              </Text>
              <ArchivalBadge
                label={`Cusp Lord: ${PLANET_DISPLAY[selectedSignificator.cusp_lord].name}`}
                tone="gold"
              />
            </View>

            {(
              [
                { label: "Level A (Star Occupants)", items: selectedSignificator.level_a },
                { label: "Level B (House Occupants)", items: selectedSignificator.level_b },
                { label: "Level C (Star of Owner)", items: selectedSignificator.level_c },
                { label: "Level D (House Owner)", items: selectedSignificator.level_d },
              ] as const
            ).map((lvl) => (
              <View key={lvl.label} style={styles.sigRow}>
                <Text style={styles.sigLabel}>{lvl.label}</Text>
                <Text style={styles.sigPlanets}>
                  {lvl.items.length > 0
                    ? lvl.items.map((k) => PLANET_DISPLAY[k].name).join(", ")
                    : "None"}
                </Text>
              </View>
            ))}
          </View>
        ) : null}
      </ArchivalCard>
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
  pillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  pillText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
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
  rpGrid: {
    gap: ARCHIVAL_SPACING.xs,
  },
  rpRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 6,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
  },
  rpLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  rpValue: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
  },
  rpMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 12,
    color: ARCHIVAL_COLORS.ink,
  },
  crimsonInline: {
    color: ARCHIVAL_COLORS.crimson,
  },
  chipWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.xs,
  },
  cuspRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: ARCHIVAL_SPACING.sm,
    gap: ARCHIVAL_SPACING.sm,
  },
  rowBorder: {
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
  },
  cuspLeft: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  cuspNum: {
    width: 30,
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.crimson,
  },
  cuspDeg: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  cuspSub: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  cuspLordsCol: {
    alignItems: "flex-end",
  },
  lordsChain: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 12,
    color: ARCHIVAL_COLORS.ink,
  },
  lordsHint: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 9.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  planetHead: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
  },
  planetName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  houseTabsGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.xs,
  },
  houseNumBtn: {
    width: "15%",
    minWidth: 44,
    paddingVertical: 6,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    alignItems: "center",
  },
  houseNumText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  sigPanel: {
    padding: ARCHIVAL_SPACING.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    gap: ARCHIVAL_SPACING.xs,
  },
  sigRow: {
    paddingTop: 4,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 2,
  },
  sigLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10.5,
    color: ARCHIVAL_COLORS.gold,
  },
  sigPlanets: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
  },
});
