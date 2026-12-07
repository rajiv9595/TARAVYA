"use client";

import {
  type ChartPlanetBadge,
  formatDms,
  getRashiMeta,
  groupPlanetsByNorthHouse,
  PLANET_DISPLAY,
  rashiForNorthHouse,
} from "@/lib/vedic-helpers";
import type {
  VargaChartPayload,
  VedicPlanetKey,
  VedicPlanetStatePayload,
} from "@/types/vedic";

interface NorthIndianChartSvgProps {
  varga: VargaChartPayload;
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
  title?: string;
  compact?: boolean;
  houseSignOverrides?: Record<number, number>;
  legendText?: string;
  footerRightText?: string;
  anchorBadge?: string;
  anchorTitlePrefix?: string;
  showAnchorDegree?: boolean;
}

interface HouseGeometry {
  house: number;
  signX: number;
  signY: number;
  planetX: number;
  planetY: number;
  maxPerRow: number;
}

// Geometric anchors on [0..400] x [0..400] keeping Rashi digits in inner tips and planets centered.
const NORTH_HOUSE_GEOMETRY: readonly HouseGeometry[] = [
  { house: 1, signX: 200, signY: 182, planetX: 200, planetY: 100, maxPerRow: 3 },
  { house: 2, signX: 102, signY: 86, planetX: 102, planetY: 42, maxPerRow: 2 },
  { house: 3, signX: 84, signY: 105, planetX: 44, planetY: 102, maxPerRow: 1 },
  { house: 4, signX: 178, signY: 204, planetX: 98, planetY: 200, maxPerRow: 3 },
  { house: 5, signX: 84, signY: 302, planetX: 44, planetY: 298, maxPerRow: 1 },
  { house: 6, signX: 102, signY: 322, planetX: 102, planetY: 364, maxPerRow: 2 },
  { house: 7, signX: 200, signY: 224, planetX: 200, planetY: 300, maxPerRow: 3 },
  { house: 8, signX: 298, signY: 322, planetX: 298, planetY: 364, maxPerRow: 2 },
  { house: 9, signX: 316, signY: 302, planetX: 356, planetY: 298, maxPerRow: 1 },
  { house: 10, signX: 222, signY: 204, planetX: 302, planetY: 200, maxPerRow: 3 },
  { house: 11, signX: 316, signY: 105, planetX: 356, planetY: 102, maxPerRow: 1 },
  { house: 12, signX: 298, signY: 86, planetX: 298, planetY: 42, maxPerRow: 2 },
];

function chunkBadges(items: readonly ChartPlanetBadge[], perRow: number): ChartPlanetBadge[][] {
  if (items.length === 0) {
    return [];
  }
  const effectivePerRow = items.length > 4 && perRow === 1 ? 2 : perRow;
  const rows: ChartPlanetBadge[][] = [];
  for (let idx = 0; idx < items.length; idx += effectivePerRow) {
    rows.push(items.slice(idx, idx + effectivePerRow));
  }
  return rows;
}

export function NorthIndianChartSvg({
  varga,
  basePlanets,
  title,
  compact = false,
  houseSignOverrides,
  legendText = "(R) Retrograde · ^ Combust · * Vargottama",
  footerRightText,
  anchorBadge = "ASC",
  anchorTitlePrefix = "Asc:",
  showAnchorDegree = true,
}: NorthIndianChartSvgProps) {
  const lagnaRashi = varga.lagna.rashi;
  const lagnaMeta = getRashiMeta(lagnaRashi);
  const byHouse = groupPlanetsByNorthHouse(varga, basePlanets);

  return (
    <figure className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5">
      <div className="mb-2.5 flex items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
        <div>
          <span className="font-serif text-[16px] font-semibold text-[#1E1B18]">
            {title ?? `${varga.division} · North Indian`}
          </span>
          <span className="ml-2 font-mono text-[11px] text-[#5C5449]">
            {anchorTitlePrefix} {lagnaMeta.english} ({lagnaMeta.sanskrit})
          </span>
        </div>
        {showAnchorDegree && (
          <span className="font-mono text-[11px] text-[#9A6B26] tabular-nums">
            {formatDms(varga.lagna.degree_in_sign)}
          </span>
        )}
      </div>

      <svg
        viewBox="0 0 400 400"
        role="img"
        aria-label={`${varga.division} North Indian Kundli Chart with ${lagnaMeta.english} Ascendant`}
        className={`mx-auto block w-full h-auto ${compact ? "max-w-[340px]" : "max-w-[430px]"}`}
      >
        <rect
          x="4"
          y="4"
          width="392"
          height="392"
          fill="#FAF7F0"
          stroke="#7C241D"
          strokeWidth="1.5"
        />
        {/* Corner diagonals */}
        <line x1="4" y1="4" x2="396" y2="396" stroke="#7C241D" strokeWidth="1.2" />
        <line x1="396" y1="4" x2="4" y2="396" stroke="#7C241D" strokeWidth="1.2" />
        {/* Midpoint rotated inner diamond */}
        <polygon
          points="200,4 396,200 200,396 4,200"
          fill="none"
          stroke="#7C241D"
          strokeWidth="1.2"
        />

        {/* Subtle Anchor/Ascendant crown in House 1 */}
        <text
          x="200"
          y="28"
          textAnchor="middle"
          fill="#7C241D"
          fontSize="10"
          fontWeight="600"
          className="font-mono"
        >
          {anchorBadge}
        </text>

        {NORTH_HOUSE_GEOMETRY.map((geom) => {
          const signNum =
            houseSignOverrides?.[geom.house] ?? rashiForNorthHouse(lagnaRashi, geom.house);
          const signMeta = getRashiMeta(signNum);
          const occupants = byHouse[geom.house] ?? [];
          const rows = chunkBadges(occupants, geom.maxPerRow);
          const lineHeight = 14;
          const blockHeight = rows.length * lineHeight;
          const startY = geom.planetY - blockHeight / 2 + 10;

          return (
            <g key={geom.house}>
              <title>
                House {geom.house} · {signMeta.english} ({signMeta.sanskrit})
                {occupants.length > 0
                  ? `: ${occupants
                      .map((b) => `${PLANET_DISPLAY[b.key].name} ${formatDms(b.degreeInSign)}`)
                      .join(", ")}`
                  : ""}
              </title>

              <text
                x={geom.signX}
                y={geom.signY}
                textAnchor="middle"
                fill="#9A6B26"
                fontSize="11"
                fontWeight="600"
                className="font-mono tabular-nums"
              >
                {signNum}
              </text>

              {rows.map((rowItems, rowIdx) => (
                <text
                  key={`${geom.house}-r-${rowIdx}`}
                  x={geom.planetX}
                  y={startY + rowIdx * lineHeight}
                  textAnchor="middle"
                  fill="#1E1B18"
                  fontSize={occupants.length > 4 ? "10.5" : "12"}
                  fontWeight="600"
                  className="font-mono"
                >
                  {rowItems.map((b, colIdx) => (
                    <tspan
                      key={b.key}
                      fill={b.isRetrograde ? "#7C241D" : "#1E1B18"}
                    >
                      {colIdx > 0 ? " " : ""}
                      {b.label}
                    </tspan>
                  ))}
                </text>
              ))}
            </g>
          );
        })}
      </svg>

      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5C5449] font-mono">
        <span>{legendText}</span>
        <span>{footerRightText ?? `H1: Rashi ${lagnaRashi} (${lagnaMeta.short})`}</span>
      </div>
    </figure>
  );
}
