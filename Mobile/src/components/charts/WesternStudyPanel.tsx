import {
  getWesternSignMeta,
  WESTERN_ASPECT_STYLE,
  WESTERN_BODY_DISPLAY,
  WESTERN_BODY_ORDER,
  WESTERN_SIGNS_ORDER,
} from "@taravya/shared/helpers/multi-system-helpers";
import { formatDms, formatLabelToken } from "@taravya/shared/helpers/vedic-helpers";
import type {
  WesternAspectBodyKey,
  WesternChartPayload,
} from "@taravya/shared/types/multi-system";
import { useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { NativeWesternWheelSvg } from "@/components/charts/NativeWesternWheelSvg";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

function signNameFromAbsDeg(lon: number): string {
  const idx = (((Math.floor(((lon % 360) + 360) % 360 / 30) % 12) + 12) % 12);
  return WESTERN_SIGNS_ORDER[idx]?.name ?? "Aries";
}

export interface WesternStudyPanelProps {
  chart: WesternChartPayload;
}

export function WesternStudyPanel({ chart }: WesternStudyPanelProps) {
  const [highlightedBody, setHighlightedBody] = useState<WesternAspectBodyKey | null>(
    null,
  );

  const ascLon = chart.houses.ascendant;
  const mcLon = chart.houses.midheaven;
  const dscLon = (ascLon + 180) % 360;
  const icLon = (mcLon + 180) % 360;

  const angleCards = [
    { key: "ASC", title: "Ascendant", lon: ascLon },
    { key: "MC", title: "Midheaven", lon: mcLon },
    { key: "DSC", title: "Descendant", lon: dscLon },
    { key: "IC", title: "Imum Coeli", lon: icLon },
  ] as const;

  const filteredAspects =
    highlightedBody === null
      ? chart.aspects
      : chart.aspects.filter(
          (a) => a.body_a === highlightedBody || a.body_b === highlightedBody,
        );

  return (
    <View style={styles.stack}>
      <NativeWesternWheelSvg
        chart={chart}
        highlightedBody={highlightedBody}
        onSelectBody={setHighlightedBody}
      />

      <ArchivalCard style={styles.cardGap}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Cardinal Angles & Balance</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>ASC / MC / DSC / IC</Text>

        <View style={styles.anglesGrid}>
          {angleCards.map((angle) => (
            <View key={angle.key} style={styles.angleTile}>
              <Text style={styles.angleKey}>{angle.key}</Text>
              <Text style={styles.angleSign}>{signNameFromAbsDeg(angle.lon)}</Text>
              <Text style={styles.angleDeg}>{formatDms(((angle.lon % 30) + 30) % 30)}</Text>
            </View>
          ))}
        </View>

        <View style={styles.chipWrap}>
          <ArchivalBadge label={`Fire ${chart.element_counts.fire}`} tone="crimson" />
          <ArchivalBadge label={`Earth ${chart.element_counts.earth}`} tone="gold" />
          <ArchivalBadge label={`Air ${chart.element_counts.air}`} tone="neutral" />
          <ArchivalBadge label={`Water ${chart.element_counts.water}`} tone="sage" />
        </View>
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Tropical Ephemeris</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Bodies & Placidus Houses</Text>

        {WESTERN_BODY_ORDER.map((bodyKey, idx) => {
          const state = chart.planets[bodyKey];
          if (!state) {
            return null;
          }
          const display = WESTERN_BODY_DISPLAY[bodyKey];
          const signMeta = getWesternSignMeta(state.sign);
          return (
            <View
              key={bodyKey}
              style={[styles.bodyRow, idx > 0 && styles.rowBorder]}
            >
              <View style={styles.flexOne}>
                <View style={styles.titleRow}>
                  <Text style={styles.bodyName}>{display.name}</Text>
                  {state.position.is_retrograde ? (
                    <ArchivalBadge label="R" tone="crimson" />
                  ) : null}
                </View>
                <Text style={styles.bodySub}>
                  {signMeta.name} · House {state.house} · {formatLabelToken(state.element)}
                </Text>
              </View>
              <Text style={styles.degreeMono}>{formatDms(state.degree_in_sign)}</Text>
            </View>
          );
        })}
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Harmonic Aspects</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
              {highlightedBody
                ? `Aspects for ${WESTERN_BODY_DISPLAY[highlightedBody].name}`
                : "Major Tropical Aspects"}
            </Text>
          </View>
          <ArchivalBadge label={`${filteredAspects.length}`} tone="gold" />
        </View>

        {filteredAspects.map((aspect, idx) => {
          const styleMeta = WESTERN_ASPECT_STYLE[aspect.aspect_type];
          return (
            <View
              key={`${aspect.body_a}-${aspect.body_b}-${aspect.aspect_type}-${idx}`}
              style={styles.aspectCard}
            >
              <View style={styles.rowBetween}>
                <Text style={[styles.bodyName, styles.flexOne]}>
                  {WESTERN_BODY_DISPLAY[aspect.body_a].name} {styleMeta.symbol}{" "}
                  {WESTERN_BODY_DISPLAY[aspect.body_b].name}
                </Text>
                <ArchivalBadge
                  label={styleMeta.label}
                  tone={styleMeta.isHard ? "crimson" : "sage"}
                />
              </View>
              <Text style={styles.aspectMeta}>
                Orb {aspect.orb_deg.toFixed(2)}° · {formatLabelToken(aspect.phase)}
              </Text>
            </View>
          );
        })}
      </ArchivalCard>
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
  anglesGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.sm,
  },
  angleTile: {
    flexBasis: "47.5%",
    flexGrow: 1,
    padding: ARCHIVAL_SPACING.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    gap: 2,
  },
  angleKey: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10.5,
    color: ARCHIVAL_COLORS.crimson,
  },
  angleSign: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  angleDeg: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  chipWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.xs,
  },
  bodyRow: {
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
  titleRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  bodyName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  bodySub: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  degreeMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  aspectCard: {
    padding: ARCHIVAL_SPACING.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    gap: 3,
  },
  aspectMeta: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
});
