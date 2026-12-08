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
  Rect as SvgRect,
  Text as SvgText,
  TSpan as SvgTSpan,
} from "react-native-svg";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import {
  resolveSouthChartCells,
  SOUTH_CELL_SIZE,
  SOUTH_ORIGIN,
} from "@/lib/chart-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export interface NativeSouthIndianChartSvgProps {
  varga: VargaChartPayload;
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
  ayanamsaLabel?: string;
  title?: string;
  anchorBadge?: string;
  anchorTitlePrefix?: string;
  centerLabel?: string;
  showAnchorDegree?: boolean;
}

export function NativeSouthIndianChartSvg({
  varga,
  basePlanets,
  ayanamsaLabel,
  title,
  anchorBadge = "Asc",
  anchorTitlePrefix = "Asc:",
  centerLabel,
  showAnchorDegree = true,
}: NativeSouthIndianChartSvgProps) {
  const lagnaRashi = varga.lagna.rashi;
  const lagnaMeta = getRashiMeta(lagnaRashi);
  const cells = resolveSouthChartCells(varga, basePlanets);

  return (
    <ArchivalCard padded={false} style={styles.card}>
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <Text style={styles.title} numberOfLines={1}>
            {title ?? `${varga.division} · South Indian`}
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
        accessibilityLabel={`${varga.division} South Indian Kundli Chart with ${lagnaMeta.english} Ascendant`}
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

          <SvgRect
            x={SOUTH_ORIGIN + SOUTH_CELL_SIZE}
            y={SOUTH_ORIGIN + SOUTH_CELL_SIZE}
            width={SOUTH_CELL_SIZE * 2}
            height={SOUTH_CELL_SIZE * 2}
            fill={ARCHIVAL_COLORS.parchment}
            stroke={ARCHIVAL_COLORS.crimson}
            strokeWidth={1.2}
          />

          <SvgText
            x={200}
            y={170}
            textAnchor="middle"
            fill={ARCHIVAL_COLORS.crimson}
            fontSize={22}
            fontWeight="600"
            fontFamily={ARCHIVAL_FONT_FAMILIES.serifSemiBold}
          >
            {centerLabel ?? varga.division}
          </SvgText>
          <SvgText
            x={200}
            y={192}
            textAnchor="middle"
            fill={ARCHIVAL_COLORS.ink}
            fontSize={12.5}
            fontWeight="600"
            fontFamily={ARCHIVAL_FONT_FAMILIES.serifSemiBold}
          >
            {lagnaMeta.english}
          </SvgText>
          <SvgText
            x={200}
            y={207}
            textAnchor="middle"
            fill={ARCHIVAL_COLORS.inkMuted}
            fontSize={10.5}
            fontFamily={ARCHIVAL_FONT_FAMILIES.sansMedium}
          >
            {lagnaMeta.sanskrit}
          </SvgText>
          <SvgText
            x={200}
            y={224}
            textAnchor="middle"
            fill={ARCHIVAL_COLORS.inkMuted}
            fontSize={10.5}
            fontFamily={ARCHIVAL_FONT_FAMILIES.monoRegular}
          >
            {showAnchorDegree ? `Asc ${formatDms(varga.lagna.degree_in_sign)}` : anchorTitlePrefix}
          </SvgText>
          {ayanamsaLabel ? (
            <SvgText
              x={200}
              y={241}
              textAnchor="middle"
              fill={ARCHIVAL_COLORS.gold}
              fontSize={9}
              fontFamily={ARCHIVAL_FONT_FAMILIES.monoMedium}
            >
              {ayanamsaLabel.toUpperCase()}
            </SvgText>
          ) : null}

          {cells.map((cell) => (
            <G key={cell.rashi}>
              <SvgRect
                x={cell.x}
                y={cell.y}
                width={cell.cellSize}
                height={cell.cellSize}
                fill={ARCHIVAL_COLORS.surface}
                stroke={ARCHIVAL_COLORS.crimson}
                strokeWidth={1.1}
              />

              {cell.isLagna ? (
                <G>
                  <SvgLine
                    x1={cell.tickLine.x1}
                    y1={cell.tickLine.y1}
                    x2={cell.tickLine.x2}
                    y2={cell.tickLine.y2}
                    stroke={ARCHIVAL_COLORS.crimson}
                    strokeWidth={1.5}
                  />
                  <SvgText
                    x={cell.x + 22}
                    y={cell.y + 15}
                    fill={ARCHIVAL_COLORS.crimson}
                    fontSize={9.5}
                    fontWeight="700"
                    fontFamily={ARCHIVAL_FONT_FAMILIES.monoSemiBold}
                  >
                    {anchorBadge}
                  </SvgText>
                </G>
              ) : null}

              <SvgText
                x={cell.x + cell.cellSize - 6}
                y={cell.y + 15}
                textAnchor="end"
                fill={ARCHIVAL_COLORS.gold}
                fontSize={9.5}
                fontWeight="600"
                fontFamily={ARCHIVAL_FONT_FAMILIES.monoSemiBold}
              >
                {`${cell.rashi} ${cell.signMeta.short}`}
              </SvgText>

              {cell.rows.map((rowItems, rowIdx) => (
                <SvgText
                  key={`${cell.rashi}-r-${rowIdx}`}
                  x={cell.x + cell.cellSize / 2}
                  y={cell.startY + rowIdx * cell.lineHeight}
                  textAnchor="middle"
                  fill={ARCHIVAL_COLORS.ink}
                  fontSize={
                    cell.occupants.length >= 4 || rowItems.some((b) => b.label.length >= 5)
                      ? 9.5
                      : 10.5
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
        <Text style={styles.footerText}>(R) Retrograde · ^ Combust · * Vargottama</Text>
        <Text style={styles.footerText}>Diagonal Tick = Lagna ({lagnaMeta.short})</Text>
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
