"use client";

import {
  type ChartPlanetBadge,
  formatDms,
  getRashiMeta,
  groupPlanetsBySouthSign,
  PLANET_DISPLAY,
} from "@/lib/vedic-helpers";
import type {
  VargaChartPayload,
  VedicPlanetKey,
  VedicPlanetStatePayload,
} from "@/types/vedic";

interface SouthIndianChartSvgProps {
  varga: VargaChartPayload;
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
  ayanamsaLabel?: string;
  title?: string;
  compact?: boolean;
  anchorBadge?: string;
  anchorTitlePrefix?: string;
  centerLabel?: string;
  showAnchorDegree?: boolean;
}

interface SouthCellCoord {
  rashi: number;
  col: number;
  row: number;
}

// Clockwise fixed-sign grid: Pisces top-left (0,0), Aries (0,1) -> Aquarius (1,0).
const SOUTH_SIGN_CELLS: readonly SouthCellCoord[] = [
  { rashi: 12, col: 0, row: 0 },
  { rashi: 1, col: 1, row: 0 },
  { rashi: 2, col: 2, row: 0 },
  { rashi: 3, col: 3, row: 0 },
  { rashi: 4, col: 3, row: 1 },
  { rashi: 5, col: 3, row: 2 },
  { rashi: 6, col: 3, row: 3 },
  { rashi: 7, col: 2, row: 3 },
  { rashi: 8, col: 1, row: 3 },
  { rashi: 9, col: 0, row: 3 },
  { rashi: 10, col: 0, row: 2 },
  { rashi: 11, col: 0, row: 1 },
];

function chunkBadges(items: readonly ChartPlanetBadge[], perRow: number): ChartPlanetBadge[][] {
  const rows: ChartPlanetBadge[][] = [];
  for (let idx = 0; idx < items.length; idx += perRow) {
    rows.push(items.slice(idx, idx + perRow));
  }
  return rows;
}

export function SouthIndianChartSvg({
  varga,
  basePlanets,
  ayanamsaLabel,
  title,
  compact = false,
  anchorBadge = "Asc",
  anchorTitlePrefix = "Asc:",
  centerLabel,
  showAnchorDegree = true,
}: SouthIndianChartSvgProps) {
  const lagnaRashi = varga.lagna.rashi;
  const lagnaMeta = getRashiMeta(lagnaRashi);
  const bySign = groupPlanetsBySouthSign(varga, basePlanets);
  const cellSize = 98;
  const origin = 4;

  return (
    <figure className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5">
      <div className="mb-2.5 flex items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
        <div>
          <span className="font-serif text-[16px] font-semibold text-[#1E1B18]">
            {title ?? `${varga.division} · South Indian`}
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
        aria-label={`${varga.division} South Indian Kundli Chart with ${lagnaMeta.english} Ascendant`}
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

        {/* Central courtyard box */}
        <rect
          x={origin + cellSize}
          y={origin + cellSize}
          width={cellSize * 2}
          height={cellSize * 2}
          fill="#F5F0E6"
          stroke="#7C241D"
          strokeWidth="1.2"
        />
        <text
          x="200"
          y="174"
          textAnchor="middle"
          fill="#7C241D"
          fontSize="22"
          fontWeight="600"
          className="font-serif"
        >
          {centerLabel ?? varga.division}
        </text>
        <text
          x="200"
          y="198"
          textAnchor="middle"
          fill="#1E1B18"
          fontSize="12"
          fontWeight="600"
          className="font-serif"
        >
          {lagnaMeta.english} ({lagnaMeta.sanskrit})
        </text>
        <text
          x="200"
          y="217"
          textAnchor="middle"
          fill="#5C5449"
          fontSize="11"
          className="font-mono tabular-nums"
        >
          {showAnchorDegree ? `Asc ${formatDms(varga.lagna.degree_in_sign)}` : anchorTitlePrefix}
        </text>
        {ayanamsaLabel && (
          <text
            x="200"
            y="236"
            textAnchor="middle"
            fill="#9A6B26"
            fontSize="10"
            className="font-mono uppercase"
          >
            {ayanamsaLabel}
          </text>
        )}

        {SOUTH_SIGN_CELLS.map((cell) => {
          const x = origin + cell.col * cellSize;
          const y = origin + cell.row * cellSize;
          const signMeta = getRashiMeta(cell.rashi);
          const isLagna = cell.rashi === lagnaRashi;
          const occupants = bySign[cell.rashi] ?? [];
          const perRow = occupants.length > 4 ? 2 : 2;
          const rows = chunkBadges(occupants, perRow);

          return (
            <g key={cell.rashi}>
              <title>
                {signMeta.english} ({signMeta.sanskrit})
                {isLagna ? " — Ascendant (Lagna)" : ""}
                {occupants.length > 0
                  ? `: ${occupants
                      .map((b) => `${PLANET_DISPLAY[b.key].name} ${formatDms(b.degreeInSign)}`)
                      .join(", ")}`
                  : ""}
              </title>

              <rect
                x={x}
                y={y}
                width={cellSize}
                height={cellSize}
                fill="#FAF7F0"
                stroke="#7C241D"
                strokeWidth="1.1"
              />

              {/* Diagonal Lagna corner tick & marker */}
              {isLagna && (
                <>
                  <line
                    x1={x}
                    y1={y + 22}
                    x2={x + 22}
                    y2={y}
                    stroke="#7C241D"
                    strokeWidth="1.5"
                  />
                  <text
                    x={x + 26}
                    y={y + 15}
                    fill="#7C241D"
                    fontSize="10"
                    fontWeight="700"
                    className="font-mono"
                  >
                    {anchorBadge}
                  </text>
                </>
              )}

              {/* Fixed Sign Short Code top-right */}
              <text
                x={x + cellSize - 6}
                y={y + 15}
                textAnchor="end"
                fill="#9A6B26"
                fontSize="10"
                fontWeight="600"
                className="font-mono tabular-nums"
              >
                {cell.rashi} {signMeta.short}
              </text>

              {rows.map((rowItems, rowIdx) => (
                <text
                  key={`${cell.rashi}-r-${rowIdx}`}
                  x={x + cellSize / 2}
                  y={y + 38 + rowIdx * 15}
                  textAnchor="middle"
                  fill="#1E1B18"
                  fontSize={occupants.length > 5 ? "10.5" : "11.5"}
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
        <span>(R) Retrograde · ^ Combust · * Vargottama</span>
        <span>Diagonal Tick = Lagna ({lagnaMeta.short})</span>
      </div>
    </figure>
  );
}
