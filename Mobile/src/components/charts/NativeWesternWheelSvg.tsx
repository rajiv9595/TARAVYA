import {
  computeHouseMidpointLongitude,
  getWesternSignMeta,
  longitudeToSvgAngleDeg,
  polarToCartesian,
  spreadAngularLabels,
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
import { StyleSheet, Text, View } from "react-native";
import Svg, {
  Circle as SvgCircle,
  G,
  Line as SvgLine,
  Rect as SvgRect,
  Text as SvgText,
} from "react-native-svg";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

const CX = 280;
const CY = 280;
const R_OUTER = 244;
const R_SIGN_INNER = 208;
const R_DEGREE_TICK = 198;
const R_PLANET_LABEL = 176;
const R_HOUSE_NUM = 145;
const R_ASPECT = 130;

function getBodyLongitude(
  body: WesternAspectBodyKey,
  chart: WesternChartPayload,
): number | null {
  if (body === "ascendant") {
    return chart.houses.ascendant;
  }
  if (body === "midheaven") {
    return chart.houses.midheaven;
  }
  const p = chart.planets[body];
  return p ? p.position.longitude : null;
}

export interface NativeWesternWheelSvgProps {
  chart: WesternChartPayload;
  highlightedBody?: WesternAspectBodyKey | null;
  onSelectBody?: (body: WesternAspectBodyKey | null) => void;
}

export function NativeWesternWheelSvg({
  chart,
  highlightedBody = null,
  onSelectBody,
}: NativeWesternWheelSvgProps) {
  const { houses, planets, aspects } = chart;
  const asc = houses.ascendant;
  const ascMeta = getWesternSignMeta(chart.ascendant_sign);
  const mcMeta = getWesternSignMeta(chart.midheaven_sign);

  const activeBodies = WESTERN_BODY_ORDER.filter((key) => Boolean(planets[key]));
  const placedBodies = spreadAngularLabels(
    activeBodies.map((key) => ({
      id: key,
      longitude: planets[key]!.position.longitude,
    })),
    12,
  );

  const degreeTicks = Array.from({ length: 72 }, (_, idx) => idx * 5);

  const axisAngles: readonly {
    label: "ASC" | "IC" | "DSC" | "MC";
    lon: number;
  }[] = [
    { label: "ASC", lon: houses.ascendant },
    { label: "IC", lon: (houses.midheaven + 180) % 360 },
    { label: "DSC", lon: (houses.ascendant + 180) % 360 },
    { label: "MC", lon: houses.midheaven },
  ];

  const hasFilter = highlightedBody !== null;

  return (
    <ArchivalCard padded={false} style={styles.card}>
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <Text style={styles.title} numberOfLines={1}>
            Western Tropical · {formatLabelToken(houses.house_system)}
          </Text>
          <Text style={styles.subtitle} numberOfLines={1}>
            ASC {ascMeta.abbr} · MC {mcMeta.abbr}
          </Text>
        </View>
        <Text style={styles.degreeBadge}>ASC {formatDms(houses.ascendant % 30)}</Text>
      </View>

      <View
        style={styles.svgContainer}
        accessible
        accessibilityRole="image"
        accessibilityLabel={`Western Tropical Wheel centered on ${ascMeta.name} Ascendant`}
      >
        <Svg width="100%" height="100%" viewBox="0 0 560 560">
          <SvgCircle
            cx={CX}
            cy={CY}
            r={R_OUTER}
            fill={ARCHIVAL_COLORS.surface}
            stroke={ARCHIVAL_COLORS.ink}
            strokeWidth={1.5}
          />

          {WESTERN_SIGNS_ORDER.map((signMeta, idx) => {
            const startLon = idx * 30;
            const midLon = startLon + 15;
            const bAngle = longitudeToSvgAngleDeg(startLon, asc);
            const mAngle = longitudeToSvgAngleDeg(midLon, asc);
            const pIn = polarToCartesian(CX, CY, R_SIGN_INNER, bAngle);
            const pOut = polarToCartesian(CX, CY, R_OUTER, bAngle);
            const pLabel = polarToCartesian(CX, CY, (R_OUTER + R_SIGN_INNER) / 2, mAngle);

            return (
              <G key={signMeta.key}>
                <SvgLine
                  x1={pIn.x}
                  y1={pIn.y}
                  x2={pOut.x}
                  y2={pOut.y}
                  stroke={ARCHIVAL_COLORS.ink}
                  strokeWidth={1.1}
                />
                <SvgText
                  x={pLabel.x}
                  y={pLabel.y + 4}
                  textAnchor="middle"
                  fill={idx % 2 === 0 ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.ink}
                  fontSize={10.5}
                  fontWeight="600"
                  fontFamily={ARCHIVAL_FONT_FAMILIES.monoSemiBold}
                >
                  {`${signMeta.abbr}`}
                </SvgText>
              </G>
            );
          })}

          <SvgCircle
            cx={CX}
            cy={CY}
            r={R_SIGN_INNER}
            fill={ARCHIVAL_COLORS.surface}
            stroke={ARCHIVAL_COLORS.ink}
            strokeWidth={1.2}
          />

          {degreeTicks.map((deg) => {
            const isMajor = deg % 10 === 0;
            const angle = longitudeToSvgAngleDeg(deg, asc);
            const p1 = polarToCartesian(CX, CY, R_SIGN_INNER, angle);
            const p2 = polarToCartesian(CX, CY, R_SIGN_INNER - (isMajor ? 7 : 4), angle);
            return (
              <SvgLine
                key={`tick-${deg}`}
                x1={p1.x}
                y1={p1.y}
                x2={p2.x}
                y2={p2.y}
                stroke={ARCHIVAL_COLORS.inkMuted}
                strokeWidth={isMajor ? 0.9 : 0.5}
                strokeOpacity={0.65}
              />
            );
          })}

          {houses.cusps.map((cuspLon, idx) => {
            const houseNum = idx + 1;
            const nextCusp = houses.cusps[(idx + 1) % 12];
            const isAngular =
              houseNum === 1 || houseNum === 4 || houseNum === 7 || houseNum === 10;
            const spokeAngle = longitudeToSvgAngleDeg(cuspLon, asc);
            const pInner = polarToCartesian(CX, CY, R_ASPECT, spokeAngle);
            const pOuter = polarToCartesian(CX, CY, R_SIGN_INNER, spokeAngle);
            const midLon = computeHouseMidpointLongitude(cuspLon, nextCusp);
            const midAngle = longitudeToSvgAngleDeg(midLon, asc);
            const pNum = polarToCartesian(CX, CY, R_HOUSE_NUM, midAngle);

            return (
              <G key={`house-${houseNum}`}>
                <SvgLine
                  x1={pInner.x}
                  y1={pInner.y}
                  x2={pOuter.x}
                  y2={pOuter.y}
                  stroke={isAngular ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.border}
                  strokeWidth={isAngular ? 1.6 : 1.0}
                />
                <SvgText
                  x={pNum.x}
                  y={pNum.y + 3.5}
                  textAnchor="middle"
                  fill={ARCHIVAL_COLORS.gold}
                  fontSize={10}
                  fontWeight="600"
                  fontFamily={ARCHIVAL_FONT_FAMILIES.monoSemiBold}
                >
                  {String(houseNum)}
                </SvgText>
              </G>
            );
          })}

          {axisAngles.map((axis) => {
            const angle = longitudeToSvgAngleDeg(axis.lon, asc);
            const pRim = polarToCartesian(CX, CY, R_OUTER, angle);
            const pTip = polarToCartesian(CX, CY, R_OUTER + 8, angle);
            const pText = polarToCartesian(CX, CY, R_OUTER + 20, angle);
            const isHighlighted =
              (axis.label === "ASC" && highlightedBody === "ascendant") ||
              (axis.label === "MC" && highlightedBody === "midheaven");

            return (
              <G
                key={axis.label}
                onPress={
                  onSelectBody
                    ? () => {
                        if (axis.label === "ASC") {
                          onSelectBody(highlightedBody === "ascendant" ? null : "ascendant");
                        } else if (axis.label === "MC") {
                          onSelectBody(highlightedBody === "midheaven" ? null : "midheaven");
                        }
                      }
                    : undefined
                }
              >
                <SvgLine
                  x1={pRim.x}
                  y1={pRim.y}
                  x2={pTip.x}
                  y2={pTip.y}
                  stroke={ARCHIVAL_COLORS.crimson}
                  strokeWidth={1.6}
                />
                <SvgText
                  x={pText.x}
                  y={pText.y + 3.5}
                  textAnchor="middle"
                  fill={isHighlighted ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.inkMuted}
                  fontSize={10}
                  fontWeight="700"
                  fontFamily={ARCHIVAL_FONT_FAMILIES.monoSemiBold}
                >
                  {axis.label}
                </SvgText>
              </G>
            );
          })}

          <SvgCircle
            cx={CX}
            cy={CY}
            r={R_ASPECT}
            fill={ARCHIVAL_COLORS.parchment}
            stroke={ARCHIVAL_COLORS.border}
            strokeWidth={1.2}
          />

          {aspects.map((aspect, idx) => {
            const lonA = getBodyLongitude(aspect.body_a, chart);
            const lonB = getBodyLongitude(aspect.body_b, chart);
            if (lonA === null || lonB === null) {
              return null;
            }
            const ptA = polarToCartesian(
              CX,
              CY,
              R_ASPECT - 2,
              longitudeToSvgAngleDeg(lonA, asc),
            );
            const ptB = polarToCartesian(
              CX,
              CY,
              R_ASPECT - 2,
              longitudeToSvgAngleDeg(lonB, asc),
            );
            const aspectMeta = WESTERN_ASPECT_STYLE[aspect.aspect_type];
            const active =
              highlightedBody !== null &&
              (aspect.body_a === highlightedBody || aspect.body_b === highlightedBody);
            const opacity = hasFilter ? (active ? 0.95 : 0.16) : 0.72;
            const strokeWidth = active ? 2.2 : aspect.phase === "exact" ? 1.5 : 1.0;

            return (
              <SvgLine
                key={`asp-${aspect.body_a}-${aspect.body_b}-${aspect.aspect_type}-${idx}`}
                x1={ptA.x}
                y1={ptA.y}
                x2={ptB.x}
                y2={ptB.y}
                stroke={aspectMeta.isHard ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.gold}
                strokeWidth={strokeWidth}
                strokeOpacity={opacity}
                strokeDasharray={aspect.phase === "separating" ? "3.5 2.5" : undefined}
              />
            );
          })}

          {placedBodies.map((placed) => {
            const pKey = placed.id as keyof typeof planets;
            const pState = planets[pKey];
            if (!pState) {
              return null;
            }
            const display = WESTERN_BODY_DISPLAY[pKey];
            const trueAngle = longitudeToSvgAngleDeg(placed.longitude, asc);
            const labelAngle = longitudeToSvgAngleDeg(placed.displayLongitude, asc);
            const pDot = polarToCartesian(CX, CY, R_DEGREE_TICK, trueAngle);
            const pSignTick = polarToCartesian(CX, CY, R_SIGN_INNER, trueAngle);
            const pLabel = polarToCartesian(CX, CY, R_PLANET_LABEL, labelAngle);
            const isSelected = highlightedBody === pKey;
            const degInt = Math.floor(pState.degree_in_sign);

            return (
              <G
                key={pKey}
                onPress={
                  onSelectBody
                    ? () => onSelectBody(isSelected ? null : pKey)
                    : undefined
                }
              >
                <SvgLine
                  x1={pLabel.x}
                  y1={pLabel.y}
                  x2={pDot.x}
                  y2={pDot.y}
                  stroke={isSelected ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.border}
                  strokeWidth={0.9}
                />
                <SvgLine
                  x1={pDot.x}
                  y1={pDot.y}
                  x2={pSignTick.x}
                  y2={pSignTick.y}
                  stroke={ARCHIVAL_COLORS.ink}
                  strokeWidth={1}
                />
                <SvgCircle
                  cx={pDot.x}
                  cy={pDot.y}
                  r={isSelected ? 3.2 : 2.4}
                  fill={
                    pState.position.is_retrograde
                      ? ARCHIVAL_COLORS.crimson
                      : ARCHIVAL_COLORS.ink
                  }
                />
                <SvgRect
                  x={pLabel.x - 16}
                  y={pLabel.y - 10}
                  width={32}
                  height={20}
                  rx={2}
                  fill={isSelected ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.surface}
                  stroke={isSelected ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.border}
                  strokeWidth={0.9}
                />
                <SvgText
                  x={pLabel.x}
                  y={pLabel.y - 0.5}
                  textAnchor="middle"
                  fill={
                    isSelected
                      ? ARCHIVAL_COLORS.surface
                      : pState.position.is_retrograde
                        ? ARCHIVAL_COLORS.crimson
                        : ARCHIVAL_COLORS.ink
                  }
                  fontSize={9.5}
                  fontWeight="700"
                  fontFamily={ARCHIVAL_FONT_FAMILIES.monoSemiBold}
                >
                  {`${display.abbr}${pState.position.is_retrograde ? "R" : ""}`}
                </SvgText>
                <SvgText
                  x={pLabel.x}
                  y={pLabel.y + 7.5}
                  textAnchor="middle"
                  fill={isSelected ? ARCHIVAL_COLORS.surface : ARCHIVAL_COLORS.inkMuted}
                  fontSize={7.5}
                  fontFamily={ARCHIVAL_FONT_FAMILIES.monoRegular}
                >
                  {`${degInt}°`}
                </SvgText>
              </G>
            );
          })}
        </Svg>
      </View>

      <View style={styles.footer}>
        <Text style={styles.footerText}>Crimson: Square / Opposition · Gold: Trine / Sextile</Text>
        <Text style={styles.footerText}>Tap body to isolate aspects</Text>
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
