import {
  type ChartPlanetBadge,
  getCurrentDateTimeInTimezone,
  getRashiMeta,
  groupPlanetsByNorthHouse,
  groupPlanetsBySouthSign,
  type RashiMeta,
  rashiForNorthHouse,
} from "@taravya/shared/helpers/vedic-helpers";
import type {
  AyanamsaOption,
  VargaChartPayload,
  VedicPlanetKey,
  VedicPlanetStatePayload,
} from "@taravya/shared/types/vedic";

export type ChartSystemKey =
  | "vedic"
  | "kp"
  | "jaimini"
  | "varshaphal"
  | "doshas"
  | "western"
  | "numerology";

export const CHART_SYSTEM_TABS: readonly {
  key: ChartSystemKey;
  label: string;
  subtitle: string;
}[] = [
  { key: "vedic", label: "Vedic", subtitle: "Parashari D1–D60" },
  { key: "kp", label: "KP 249", subtitle: "Cusps & Significators" },
  { key: "jaimini", label: "Jaimini", subtitle: "Karakas & Chara Dasha" },
  { key: "varshaphal", label: "Varshaphal", subtitle: "Tajika Solar Return" },
  { key: "doshas", label: "Doshas", subtitle: "Doshas & Safe Remedies" },
  { key: "western", label: "Western", subtitle: "Tropical & Aspects" },
  { key: "numerology", label: "Numerology", subtitle: "Chaldean & Pythagorean" },
] as const;

export interface NorthHouseGeometry {
  house: number;
  signX: number;
  signY: number;
  planetX: number;
  planetY: number;
  maxPerRow: number;
}

export const NORTH_HOUSE_GEOMETRY: readonly NorthHouseGeometry[] = [
  { house: 1, signX: 200, signY: 180, planetX: 200, planetY: 102, maxPerRow: 3 },
  { house: 2, signX: 102, signY: 86, planetX: 102, planetY: 44, maxPerRow: 2 },
  { house: 3, signX: 84, signY: 105, planetX: 48, planetY: 102, maxPerRow: 1 },
  { house: 4, signX: 178, signY: 204, planetX: 102, planetY: 200, maxPerRow: 3 },
  { house: 5, signX: 84, signY: 302, planetX: 48, planetY: 298, maxPerRow: 1 },
  { house: 6, signX: 102, signY: 322, planetX: 102, planetY: 360, maxPerRow: 2 },
  { house: 7, signX: 200, signY: 224, planetX: 200, planetY: 298, maxPerRow: 3 },
  { house: 8, signX: 298, signY: 322, planetX: 298, planetY: 360, maxPerRow: 2 },
  { house: 9, signX: 316, signY: 302, planetX: 352, planetY: 298, maxPerRow: 1 },
  { house: 10, signX: 222, signY: 204, planetX: 298, planetY: 200, maxPerRow: 3 },
  { house: 11, signX: 316, signY: 105, planetX: 352, planetY: 102, maxPerRow: 1 },
  { house: 12, signX: 298, signY: 86, planetX: 298, planetY: 44, maxPerRow: 2 },
] as const;

export interface SouthCellCoord {
  rashi: number;
  col: number;
  row: number;
}

export const SOUTH_ORIGIN = 4;
export const SOUTH_CELL_SIZE = 98;

export const SOUTH_SIGN_CELLS: readonly SouthCellCoord[] = [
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
] as const;

export function chunkChartBadges(
  items: readonly ChartPlanetBadge[],
  perRow: number,
  adaptiveTightHouses = false,
): ChartPlanetBadge[][] {
  if (items.length === 0) {
    return [];
  }
  const safePerRow = Math.max(1, perRow);
  const effectivePerRow =
    adaptiveTightHouses && items.length > 4 && safePerRow === 1 ? 2 : safePerRow;
  const rows: ChartPlanetBadge[][] = [];
  for (let idx = 0; idx < items.length; idx += effectivePerRow) {
    rows.push(items.slice(idx, idx + effectivePerRow));
  }
  return rows;
}

export interface ResolvedNorthHouseCell {
  house: number;
  signNum: number;
  signMeta: RashiMeta;
  signX: number;
  signY: number;
  planetX: number;
  planetY: number;
  occupants: ChartPlanetBadge[];
  rows: ChartPlanetBadge[][];
  startY: number;
  lineHeight: number;
}

export function resolveNorthChartHouses(
  varga: VargaChartPayload,
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>,
  houseSignOverrides?: Record<number, number>,
): ResolvedNorthHouseCell[] {
  const lagnaRashi = varga.lagna.rashi;
  const byHouse = groupPlanetsByNorthHouse(varga, basePlanets);
  const lineHeight = 13;

  return NORTH_HOUSE_GEOMETRY.map((geom) => {
    const signNum =
      houseSignOverrides?.[geom.house] ?? rashiForNorthHouse(lagnaRashi, geom.house);
    const signMeta = getRashiMeta(signNum);
    const occupants = byHouse[geom.house] ?? [];
    const rows = chunkChartBadges(occupants, geom.maxPerRow, true);
    const blockHeight = rows.length * lineHeight;
    const startY = geom.planetY - blockHeight / 2 + 9;

    return {
      house: geom.house,
      signNum,
      signMeta,
      signX: geom.signX,
      signY: geom.signY,
      planetX: geom.planetX,
      planetY: geom.planetY,
      occupants,
      rows,
      startY,
      lineHeight,
    };
  });
}

export interface ResolvedSouthSignCell {
  rashi: number;
  col: number;
  row: number;
  x: number;
  y: number;
  cellSize: number;
  isLagna: boolean;
  signMeta: RashiMeta;
  occupants: ChartPlanetBadge[];
  rows: ChartPlanetBadge[][];
  startY: number;
  lineHeight: number;
  tickLine: { x1: number; y1: number; x2: number; y2: number };
}

export function resolveSouthChartCells(
  varga: VargaChartPayload,
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>,
): ResolvedSouthSignCell[] {
  const lagnaRashi = varga.lagna.rashi;
  const bySign = groupPlanetsBySouthSign(varga, basePlanets);

  return SOUTH_SIGN_CELLS.map((cell) => {
    const x = SOUTH_ORIGIN + cell.col * SOUTH_CELL_SIZE;
    const y = SOUTH_ORIGIN + cell.row * SOUTH_CELL_SIZE;
    const occupants = bySign[cell.rashi] ?? [];
    const hasLongLabels = occupants.some((b) => b.label.length >= 4);
    const perRow = hasLongLabels && occupants.length <= 3 ? 1 : 2;
    const rows = chunkChartBadges(occupants, perRow, false);
    const lineHeight = rows.length >= 4 ? 12.5 : 14.5;
    const startY = rows.length >= 4 ? y + 34 : y + 40;

    return {
      rashi: cell.rashi,
      col: cell.col,
      row: cell.row,
      x,
      y,
      cellSize: SOUTH_CELL_SIZE,
      isLagna: cell.rashi === lagnaRashi,
      signMeta: getRashiMeta(cell.rashi),
      occupants,
      rows,
      startY,
      lineHeight,
      tickLine: {
        x1: x,
        y1: y + 20,
        x2: x + 20,
        y2: y,
      },
    };
  });
}

export function buildMobileChartCacheKey(params: {
  profileId: string;
  ayanamsa: AyanamsaOption | "tropical" | "none";
  system: ChartSystemKey;
  subVariant?: string;
}): string {
  const profile = params.profileId.trim();
  const variant = params.subVariant ? `:${params.subVariant.trim()}` : "";
  return `${profile}::${params.ayanamsa}::${params.system}${variant}`;
}

export function resolveTodayIsoDate(ianaTimezone: string, nowMs: number = Date.now()): string {
  return getCurrentDateTimeInTimezone(ianaTimezone, nowMs).localDate;
}
