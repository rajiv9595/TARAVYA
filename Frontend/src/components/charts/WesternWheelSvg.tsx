"use client";

import {
  WESTERN_ASPECT_STYLE,
  WESTERN_BODY_DISPLAY,
  WESTERN_BODY_ORDER,
  WESTERN_SIGNS_ORDER,
  computeHouseMidpointLongitude,
  getWesternSignMeta,
  longitudeToSvgAngleDeg,
  polarToCartesian,
  spreadAngularLabels,
} from "@/lib/multi-system-helpers";
import { formatDms } from "@/lib/vedic-helpers";
import type {
  WesternAspectBodyKey,
  WesternAspectPayload,
  WesternChartPayload,
} from "@/types/multi-system";

interface WesternWheelSvgProps {
  chart: WesternChartPayload;
  highlightedBody?: WesternAspectBodyKey | null;
  highlightedAspectIdx?: number | null;
  onSelectBody?: (body: WesternAspectBodyKey | null) => void;
}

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

export function WesternWheelSvg({
  chart,
  highlightedBody = null,
  highlightedAspectIdx = null,
  onSelectBody,
}: WesternWheelSvgProps) {
  const { houses, planets, aspects } = chart;
  const asc = houses.ascendant;
  const ascMeta = getWesternSignMeta(chart.ascendant_sign);
  const mcMeta = getWesternSignMeta(chart.midheaven_sign);

  // Build ordered plot items for active bodies
  const activeBodies = WESTERN_BODY_ORDER.filter((key) => Boolean(planets[key]));
  const placedBodies = spreadAngularLabels(
    activeBodies.map((key) => ({
      id: key,
      longitude: planets[key]!.position.longitude,
    })),
    11.5,
  );

  // Subtle 5-degree graduation ticks along sign inner edge
  const degreeTicks = Array.from({ length: 72 }, (_, idx) => idx * 5);

  const axisAngles = [
    { label: "ASC", lon: houses.ascendant, desc: "Ascendant (Cusp 1)" },
    { label: "IC", lon: (houses.midheaven + 180) % 360, desc: "Imum Coeli (Cusp 4)" },
    { label: "DSC", lon: (houses.ascendant + 180) % 360, desc: "Descendant (Cusp 7)" },
    { label: "MC", lon: houses.midheaven, desc: "Midheaven (Cusp 10)" },
  ];

  const isHighlightedAspect = (aspect: WesternAspectPayload, idx: number): boolean => {
    if (highlightedAspectIdx !== null) {
      return highlightedAspectIdx === idx;
    }
    if (highlightedBody !== null) {
      return aspect.body_a === highlightedBody || aspect.body_b === highlightedBody;
    }
    return false;
  };

  const hasFilter = highlightedBody !== null || highlightedAspectIdx !== null;

  return (
    <figure className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5">
      <div className="mb-2.5 flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
        <div>
          <span className="font-serif text-[16px] font-semibold text-[#1E1B18]">
            Western Tropical Wheel ·{" "}
            <span className="capitalize">{houses.house_system.replace("_", " ")}</span>
          </span>
          <span className="ml-2 font-mono text-[11px] text-[#5C5449]">
            ASC {ascMeta.abbr} · MC {mcMeta.abbr}
          </span>
        </div>
        <span className="font-mono text-[11px] text-[#9A6B26] tabular-nums">
          ASC {formatDms(houses.ascendant % 30)}
        </span>
      </div>

      <svg
        viewBox="0 0 560 560"
        role="img"
        aria-label={`Western Tropical Wheel centered on ${ascMeta.name} Ascendant`}
        className="mx-auto block w-full h-auto max-w-[520px]"
      >
        {/* Outer archival parchment circle */}
        <circle cx={CX} cy={CY} r={R_OUTER} fill="#FAF7F0" stroke="#1E1B18" strokeWidth="1.5" />

        {/* 12 Zodiac sign segments & divisions */}
        {WESTERN_SIGNS_ORDER.map((signMeta, idx) => {
          const startLon = idx * 30;
          const midLon = startLon + 15;
          const bAngle = longitudeToSvgAngleDeg(startLon, asc);
          const mAngle = longitudeToSvgAngleDeg(midLon, asc);
          const pIn = polarToCartesian(CX, CY, R_SIGN_INNER, bAngle);
          const pOut = polarToCartesian(CX, CY, R_OUTER, bAngle);
          const pLabel = polarToCartesian(CX, CY, (R_OUTER + R_SIGN_INNER) / 2, mAngle);

          return (
            <g key={signMeta.key}>
              <title>
                {signMeta.name} ({signMeta.element.toUpperCase()}) · {startLon}°–{startLon + 30}°
              </title>
              <line
                x1={pIn.x}
                y1={pIn.y}
                x2={pOut.x}
                y2={pOut.y}
                stroke="#1E1B18"
                strokeWidth="1.1"
              />
              <text
                x={pLabel.x}
                y={pLabel.y}
                textAnchor="middle"
                dominantBaseline="central"
                fill={idx % 2 === 0 ? "#7C241D" : "#1E1B18"}
                fontSize="11"
                fontWeight="600"
                className="font-mono"
              >
                {signMeta.symbol} {signMeta.abbr}
              </text>
            </g>
          );
        })}

        {/* Zodiac inner boundary & degree scale ring */}
        <circle
          cx={CX}
          cy={CY}
          r={R_SIGN_INNER}
          fill="#FAF7F0"
          stroke="#1E1B18"
          strokeWidth="1.2"
        />

        {/* Subtle 5° / 10° / 30° degree ticks on inner edge of Zodiac ring */}
        {degreeTicks.map((deg) => {
          const isMajor = deg % 10 === 0;
          const angle = longitudeToSvgAngleDeg(deg, asc);
          const p1 = polarToCartesian(CX, CY, R_SIGN_INNER, angle);
          const p2 = polarToCartesian(CX, CY, R_SIGN_INNER - (isMajor ? 7 : 4), angle);
          return (
            <line
              key={`tick-${deg}`}
              x1={p1.x}
              y1={p1.y}
              x2={p2.x}
              y2={p2.y}
              stroke="#5C5449"
              strokeWidth={isMajor ? "0.9" : "0.5"}
              strokeOpacity="0.65"
            />
          );
        })}

        {/* 12 House Cusp spokes & House numerals */}
        {houses.cusps.map((cuspLon, idx) => {
          const houseNum = idx + 1;
          const nextCusp = houses.cusps[(idx + 1) % 12];
          const isAngular = houseNum === 1 || houseNum === 4 || houseNum === 7 || houseNum === 10;
          const spokeAngle = longitudeToSvgAngleDeg(cuspLon, asc);
          const pInner = polarToCartesian(CX, CY, R_ASPECT, spokeAngle);
          const pOuter = polarToCartesian(CX, CY, R_SIGN_INNER, spokeAngle);

          const midLon = computeHouseMidpointLongitude(cuspLon, nextCusp);
          const midAngle = longitudeToSvgAngleDeg(midLon, asc);
          const pNum = polarToCartesian(CX, CY, R_HOUSE_NUM, midAngle);

          return (
            <g key={`house-${houseNum}`}>
              <title>
                House {houseNum} Cusp: {formatDms(cuspLon % 30)} (Abs {cuspLon.toFixed(2)}°)
              </title>
              <line
                x1={pInner.x}
                y1={pInner.y}
                x2={pOuter.x}
                y2={pOuter.y}
                stroke={isAngular ? "#7C241D" : "#D8CFC0"}
                strokeWidth={isAngular ? "1.6" : "1.0"}
              />
              <text
                x={pNum.x}
                y={pNum.y}
                textAnchor="middle"
                dominantBaseline="central"
                fill="#9A6B26"
                fontSize="10"
                fontWeight="600"
                className="font-mono tabular-nums"
              >
                {houseNum}
              </text>
            </g>
          );
        })}

        {/* Cardinal Axis Callouts (ASC, IC, DSC, MC) outside outer rim */}
        {axisAngles.map((axis) => {
          const angle = longitudeToSvgAngleDeg(axis.lon, asc);
          const pRim = polarToCartesian(CX, CY, R_OUTER, angle);
          const pTip = polarToCartesian(CX, CY, R_OUTER + 8, angle);
          const pText = polarToCartesian(CX, CY, R_OUTER + 20, angle);
          const isAscMc = axis.label === "ASC" || axis.label === "MC";
          return (
            <g
              key={axis.label}
              onClick={() => {
                if (!onSelectBody) return;
                if (axis.label === "ASC") {
                  onSelectBody(highlightedBody === "ascendant" ? null : "ascendant");
                } else if (axis.label === "MC") {
                  onSelectBody(highlightedBody === "midheaven" ? null : "midheaven");
                }
              }}
              className={isAscMc && onSelectBody ? "cursor-pointer" : undefined}
            >
              <title>
                {axis.desc}: {formatDms(axis.lon % 30)}
              </title>
              <line
                x1={pRim.x}
                y1={pRim.y}
                x2={pTip.x}
                y2={pTip.y}
                stroke="#7C241D"
                strokeWidth="1.6"
              />
              <text
                x={pText.x}
                y={pText.y}
                textAnchor="middle"
                dominantBaseline="central"
                fill={
                  (axis.label === "ASC" && highlightedBody === "ascendant") ||
                  (axis.label === "MC" && highlightedBody === "midheaven")
                    ? "#7C241D"
                    : "#5C5449"
                }
                fontSize="10"
                fontWeight="700"
                className="font-mono"
              >
                {axis.label}
              </text>
            </g>
          );
        })}

        {/* Inner aspect circle */}
        <circle
          cx={CX}
          cy={CY}
          r={R_ASPECT}
          fill="#F5F0E6"
          stroke="#D8CFC0"
          strokeWidth="1.2"
        />

        {/* Major & Minor Aspect Chords inside inner ring */}
        {aspects.map((aspect, idx) => {
          const lonA = getBodyLongitude(aspect.body_a, chart);
          const lonB = getBodyLongitude(aspect.body_b, chart);
          if (lonA === null || lonB === null) {
            return null;
          }
          const ptA = polarToCartesian(CX, CY, R_ASPECT - 2, longitudeToSvgAngleDeg(lonA, asc));
          const ptB = polarToCartesian(CX, CY, R_ASPECT - 2, longitudeToSvgAngleDeg(lonB, asc));
          const style = WESTERN_ASPECT_STYLE[aspect.aspect_type];
          const active = isHighlightedAspect(aspect, idx);
          const opacity = hasFilter ? (active ? 0.95 : 0.16) : 0.72;
          const strokeWidth = active ? 2.2 : aspect.phase === "exact" ? 1.5 : 1.05;

          return (
            <line
              key={`asp-${aspect.body_a}-${aspect.body_b}-${aspect.aspect_type}-${idx}`}
              x1={ptA.x}
              y1={ptA.y}
              x2={ptB.x}
              y2={ptB.y}
              stroke={style.isHard ? "#7C241D" : "#9A6B26"}
              strokeWidth={strokeWidth}
              strokeOpacity={opacity}
              strokeDasharray={aspect.phase === "separating" ? "3.5 2.5" : undefined}
            >
              <title>
                {WESTERN_BODY_DISPLAY[aspect.body_a].name} {style.label}{" "}
                {WESTERN_BODY_DISPLAY[aspect.body_b].name} · Orb {aspect.orb_deg.toFixed(2)}° (
                {aspect.phase})
              </title>
            </line>
          );
        })}

        {/* Planetary Degree Dots, Leader Lines & Labels */}
        {placedBodies.map((placed) => {
          const pKey = placed.id as keyof typeof planets;
          const pState = planets[pKey];
          if (!pState) {
            return null;
          }
          const display = WESTERN_BODY_DISPLAY[pKey];
          const signMeta = getWesternSignMeta(pState.sign);
          const trueAngle = longitudeToSvgAngleDeg(placed.longitude, asc);
          const labelAngle = longitudeToSvgAngleDeg(placed.displayLongitude, asc);
          const pDot = polarToCartesian(CX, CY, R_DEGREE_TICK, trueAngle);
          const pSignTick = polarToCartesian(CX, CY, R_SIGN_INNER, trueAngle);
          const pLabel = polarToCartesian(CX, CY, R_PLANET_LABEL, labelAngle);
          const isSelected = highlightedBody === pKey;
          const degInt = Math.floor(pState.degree_in_sign);

          return (
            <g
              key={pKey}
              onClick={() => {
                if (!onSelectBody) return;
                onSelectBody(isSelected ? null : pKey);
              }}
              className={onSelectBody ? "cursor-pointer" : undefined}
            >
              <title>
                {display.name} in {signMeta.name} {formatDms(pState.degree_in_sign)} (House{" "}
                {pState.house}
                {pState.position.is_retrograde ? ", Retrograde" : ""})
              </title>

              {/* Hairline leader connecting spaced badge back to true degree dot */}
              <line
                x1={pLabel.x}
                y1={pLabel.y}
                x2={pDot.x}
                y2={pDot.y}
                stroke={isSelected ? "#7C241D" : "#D8CFC0"}
                strokeWidth="0.9"
              />
              <line
                x1={pDot.x}
                y1={pDot.y}
                x2={pSignTick.x}
                y2={pSignTick.y}
                stroke="#1E1B18"
                strokeWidth="1"
              />
              <circle
                cx={pDot.x}
                cy={pDot.y}
                r={isSelected ? "3.2" : "2.4"}
                fill={pState.position.is_retrograde ? "#7C241D" : "#1E1B18"}
              />

              {/* Compact archival badge pill behind symbol/degree so lines don't obscure text */}
              <rect
                x={pLabel.x - 16}
                y={pLabel.y - 10}
                width="32"
                height="20"
                rx="2"
                fill={isSelected ? "#7C241D" : "#FAF7F0"}
                stroke={isSelected ? "#7C241D" : "#D8CFC0"}
                strokeWidth="0.9"
              />
              <text
                x={pLabel.x}
                y={pLabel.y - 1.5}
                textAnchor="middle"
                dominantBaseline="central"
                fill={
                  isSelected
                    ? "#FAF7F0"
                    : pState.position.is_retrograde
                      ? "#7C241D"
                      : "#1E1B18"
                }
                fontSize="10"
                fontWeight="700"
                className="font-mono"
              >
                {display.abbr}
                {pState.position.is_retrograde ? "R" : ""}
              </text>
              <text
                x={pLabel.x}
                y={pLabel.y + 6.5}
                textAnchor="middle"
                dominantBaseline="central"
                fill={isSelected ? "#FAF7F0" : "#5C5449"}
                fontSize="7.5"
                className="font-mono tabular-nums"
              >
                {degInt}°
              </text>
            </g>
          );
        })}
      </svg>

      {/* Wheel Legend Footer */}
      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5C5449] font-mono">
        <span>
          <span className="text-[#7C241D] font-semibold">— Hard (Cnj/Sqr/Opp)</span> ·{" "}
          <span className="text-[#9A6B26] font-semibold">— Soft (Tri/Sex)</span> · Dashed:
          Separating
        </span>
        {highlightedBody && onSelectBody ? (
          <button
            type="button"
            onClick={() => onSelectBody(null)}
            className="text-[#7C241D] underline cursor-pointer"
          >
            Clear {WESTERN_BODY_DISPLAY[highlightedBody].abbr} Filter
          </button>
        ) : (
          <span>Click planet to isolate chords</span>
        )}
      </div>
    </figure>
  );
}
