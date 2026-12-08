import { formatDms, getRashiMeta } from "@taravya/shared/helpers/vedic-helpers";
import type {
  VargaChartPayload,
  VedicPlanetKey,
  VedicPlanetStatePayload,
} from "@taravya/shared/types/vedic";
import { StyleSheet, Text, View } from "react-native";
import Svg, {
  G,
  Line as SvgLine,
  Polygon as SvgPolygon,
  Rect as SvgRect,
  Text as SvgText,
  TSpan as SvgTSpan,
} from "react-native-svg";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { resolveNorthChartHouses } from "@/lib/chart-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export interface NativeNorthIndianChartSvgProps {
  varga: VargaChartPayload;
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
  title?: string;
  houseSignOverrides?: Record<number, number>;
  legendText?: string;
  footerRightText?: string;
  anchorBadge?: string;
  anchorTitlePrefix?: string;
  showAnchorDegree?: boolean;
}

export function NativeNorthIndianChartSvg({
  varga,
  basePlanets,
  title,
  houseSignOverrides,
  legendText = "(R) Retrograde · ^ Combust · * Vargottama",
  footerRightText,
  anchorBadge = "ASC",
  anchorTitlePrefix = "Asc:",
  showAnchorDegree = true,
}: NativeNorthIndianChartSvgProps) {
  const lagnaRashi = varga.lagna.rashi;
  const lagnaMeta = getRashiMeta(lagnaRashi);
  const houses = resolveNorthChartHouses(varga, basePlanets, houseSignOverrides);

  return (
    <ArchivalCard padded={false} style={styles.card}>
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <Text style={styles.title} numberOfLines={1}>
            {title ?? `${varga.division} · North Indian`}
          </Text>
          <Text style={styles.subtitle} numberOfLines={1}>
            {anchorTitlePrefix} {lagnaMeta.english} · {lagnaMeta.sanskrit}
          </Text>
        </View>
        {showAnchorDegree ? (
          <Text style={styles.degreeBadge}>{formatDms(varga.lagna.degree_in_sign)}</Text>
        ) : null}
      </View>

      <View
        style={styles.svgContainer}
        accessible
        accessibilityRole="image"
        accessibilityLabel={`${varga.division} North Indian Kundli Chart with ${lagnaMeta.english} Ascendant`}
      >
        <Svg width="100%" height="100%" viewBox="0 0 400 400">
          <SvgRect
            x={4}
            y={4}
            width={392}
            height={392}
            fill={ARCHIVAL_COLORS.surface}
            stroke={ARCHIVAL_COLORS.crimson}
            strokeWidth={1.5}
          />
          <SvgLine
            x1={4}
            y1={4}
            x2={396}
            y2={396}
            stroke={ARCHIVAL_COLORS.crimson}
            strokeWidth={1.2}
          />
          <SvgLine
            x1={396}
            y1={4}
            x2={4}
            y2={396}
            stroke={ARCHIVAL_COLORS.crimson}
            strokeWidth={1.2}
          />
          <SvgPolygon
            points="200,4 396,200 200,396 4,200"
            fill="none"
            stroke={ARCHIVAL_COLORS.crimson}
            strokeWidth={1.2}
          />

          <SvgText
            x={200}
            y={28}
            textAnchor="middle"
            fill={ARCHIVAL_COLORS.crimson}
            fontSize={10}
            fontWeight="600"
            fontFamily={ARCHIVAL_FONT_FAMILIES.monoSemiBold}
          >
            {anchorBadge}
          </SvgText>

          {houses.map((cell) => (
            <G key={cell.house}>
              <SvgText
                x={cell.signX}
                y={cell.signY}
                textAnchor="middle"
                fill={ARCHIVAL_COLORS.gold}
                fontSize={11}
                fontWeight="600"
                fontFamily={ARCHIVAL_FONT_FAMILIES.monoSemiBold}
              >
                {String(cell.signNum)}
              </SvgText>

              {cell.rows.map((rowItems, rowIdx) => (
                <SvgText
                  key={`${cell.house}-r-${rowIdx}`}
                  x={cell.planetX}
                  y={cell.startY + rowIdx * cell.lineHeight}
                  textAnchor="middle"
                  fill={ARCHIVAL_COLORS.ink}
                  fontSize={
                    cell.occupants.length >= 4 || rowItems.some((b) => b.label.length >= 5)
                      ? 9.5
                      : 11
                  }
                  fontWeight="600"
                  fontFamily={ARCHIVAL_FONT_FAMILIES.monoSemiBold}
                >
                  {rowItems.map((b, colIdx) => (
                    <SvgTSpan
                      key={b.key}
                      fill={b.isRetrograde ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.ink}
                    >
                      {colIdx > 0 ? " " : ""}
                      {b.label}
                    </SvgTSpan>
                  ))}
                </SvgText>
              ))}
            </G>
          ))}
        </Svg>
      </View>

      <View style={styles.footer}>
        <Text style={styles.footerText}>{legendText}</Text>
        <Text style={styles.footerText}>
          {footerRightText ?? `H1: Rashi ${lagnaRashi} (${lagnaMeta.short})`}
        </Text>
      </View>
    </ArchivalCard>
  );
}

const styles = StyleSheet.create({
  card: {
    padding: ARCHIVAL_SPACING.md,
    gap: ARCHIVAL_SPACING.sm,
  },
  header: {
    flexDirection: "row",
    alignItems: "baseline",
    justifyContent: "space-between",
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
    paddingBottom: ARCHIVAL_SPACING.sm,
    gap: ARCHIVAL_SPACING.sm,
  },
  headerLeft: {
    flex: 1,
    gap: 2,
  },
  title: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 16,
    color: ARCHIVAL_COLORS.ink,
  },
  subtitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  degreeBadge: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.gold,
  },
  svgContainer: {
    width: "100%",
    aspectRatio: 1,
    maxWidth: 420,
    alignSelf: "center",
  },
  footer: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.xs,
    paddingTop: 2,
  },
  footerText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
});
