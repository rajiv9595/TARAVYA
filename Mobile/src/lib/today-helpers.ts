import {
  addDaysToIsoDate,
  parseIsoDateToUtcMs,
} from "@taravya/shared/helpers/transits-helpers";
import {
  findActiveDashaPath,
  getDashaNodeKey,
  VEDIC_PLANET_ORDER,
} from "@taravya/shared/helpers/vedic-helpers";
import type { TransitSnapshotPayload } from "@taravya/shared/types/transits";
import type {
  AyanamsaOption,
  VedicPlanetKey,
  VimshottariPeriodPayload,
} from "@taravya/shared/types/vedic";

export interface TodayLocationState {
  latitude: number;
  longitude: number;
  ianaTimezone: string;
  label: string;
  isFallbackDefault: boolean;
}

export const TODAY_FALLBACK_LOCATION: TodayLocationState = {
  latitude: 28.6139,
  longitude: 77.209,
  ianaTimezone: "Asia/Kolkata",
  label: "New Delhi (Default)",
  isFallbackDefault: true,
};

/**
 * Shift an ISO date (`YYYY-MM-DD`) by `deltaDays` (positive or negative) using
 * strict UTC calendar arithmetic across month, year, and leap-year boundaries.
 * Throws when `isoDate` is not a valid calendar date.
 */
export function shiftIsoDate(isoDate: string, deltaDays: number): string {
  const baseMs = parseIsoDateToUtcMs(isoDate);
  if (baseMs === null) {
    throw new Error(`Invalid ISO calendar date: "${isoDate}"`);
  }
  if (!Number.isFinite(deltaDays)) {
    throw new Error(`Invalid day delta: ${String(deltaDays)}`);
  }
  return addDaysToIsoDate(isoDate, Math.trunc(deltaDays));
}

export type TodayCacheDomain = "panchang" | "gochar" | "vedic";

/**
 * Construct a strict cache key isolated by `(profileIdOrFallback, ayanamsa, localDate, lat, lng)`
 * alongside the Today domain so stepping dates, changing ayanamsa, switching profiles, or
 * overriding the city never leaks stale data.
 */
export function buildTodayCacheKey(params: {
  domain: TodayCacheDomain;
  profileIdOrFallback: string;
  ayanamsa: AyanamsaOption;
  localDate: string;
  latitude: number;
  longitude: number;
}): string {
  const profilePart = params.profileIdOrFallback.trim() || "fallback";
  const latPart = Number.isFinite(params.latitude) ? params.latitude.toFixed(4) : "0.0000";
  const lngPart = Number.isFinite(params.longitude) ? params.longitude.toFixed(4) : "0.0000";
  return `${params.domain}::${profilePart}::${params.ayanamsa}::${params.localDate.trim()}::${latPart},${lngPart}`;
}

export interface ActiveVimshottariTriad {
  maha: VimshottariPeriodPayload | null;
  antar: VimshottariPeriodPayload | null;
  pratyantar: VimshottariPeriodPayload | null;
}

export function extractActiveVimshottariTriad(
  mahadashas: readonly VimshottariPeriodPayload[],
  nowMs: number = Date.now(),
): ActiveVimshottariTriad {
  const activePath = findActiveDashaPath(mahadashas, nowMs);
  const maha = mahadashas.find((m) => getDashaNodeKey(m) === activePath[0]) ?? null;
  const antar =
    maha?.sub_periods.find((a) => getDashaNodeKey(a) === activePath[1]) ?? null;
  const pratyantar =
    antar?.sub_periods.find((p) => getDashaNodeKey(p) === activePath[2]) ?? null;
  return { maha, antar, pratyantar };
}

export interface GocharSummaryHighlights {
  favorableBodies: VedicPlanetKey[];
  obstructedBodies: VedicPlanetKey[];
  retrogradeBodies: VedicPlanetKey[];
  moonHouseFromMoon: number;
  moonHouseFromLagna: number;
  saturnHouseFromMoon: number;
  jupiterHouseFromMoon: number;
}

export function summarizeGocharHighlights(
  snapshot: TransitSnapshotPayload,
): GocharSummaryHighlights {
  const favorableBodies: VedicPlanetKey[] = [];
  const obstructedBodies: VedicPlanetKey[] = [];
  const retrogradeBodies: VedicPlanetKey[] = [];

  for (const key of VEDIC_PLANET_ORDER) {
    const entry = snapshot.planets[key];
    if (!entry) {
      continue;
    }
    if (entry.net_favorable_from_moon) {
      favorableBodies.push(key);
    } else if (entry.gochar_favorable_from_moon && entry.is_vedha_obstructed) {
      obstructedBodies.push(key);
    }
    if (entry.is_retrograde && key !== "rahu" && key !== "ketu") {
      retrogradeBodies.push(key);
    }
  }

  return {
    favorableBodies,
    obstructedBodies,
    retrogradeBodies,
    moonHouseFromMoon: snapshot.planets.moon?.house_from_natal_moon ?? 1,
    moonHouseFromLagna: snapshot.planets.moon?.house_from_natal_lagna ?? 1,
    saturnHouseFromMoon:
      snapshot.sade_sati.saturn_house_from_moon ??
      snapshot.planets.saturn?.house_from_natal_moon ??
      1,
    jupiterHouseFromMoon: snapshot.planets.jupiter?.house_from_natal_moon ?? 1,
  };
}
