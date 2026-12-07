import type {
  DhaiyaStatusPayload,
  GocharAnchorMode,
  SadeSatiStatusPayload,
  TransitEventType,
  TransitEventsRequestPayload,
  TransitSnapshotPayload,
  TransitSnapshotRequestPayload,
} from "../types/transits.ts";
import type {
  VargaChartPayload,
  VargaPositionPayload,
  VedicPlanetKey,
  VedicPlanetStatePayload,
} from "../types/vedic.ts";
import {
  PLANET_DISPLAY,
  VEDIC_PLANET_ORDER,
  formatDms,
  formatLabelToken,
  formatUtcIsoInTimezone,
  formatUtcWithWeekdayInTimezone,
  getCalendarDateKeyInTimezone,
  getRashiMeta,
} from "./vedic-helpers.ts";

export const MAX_TRANSIT_EVENTS_SPAN_DAYS = 730;
export const DEFAULT_TRANSIT_EVENTS_PRESET_DAYS = 90;

export const TRANSIT_EVENTS_PRESETS: readonly {
  id: string;
  label: string;
  days: number;
}[] = [
  { id: "30d", label: "Next 30 Days", days: 30 },
  { id: "90d", label: "Next 90 Days", days: 90 },
  { id: "365d", label: "Next 1 Year", days: 365 },
  { id: "730d", label: "2 Years (Max)", days: 730 },
] as const;

export const SLOW_TRANSIT_PLANETS: readonly VedicPlanetKey[] = [
  "mars",
  "jupiter",
  "saturn",
  "rahu",
  "ketu",
] as const;

// ============================================================================
// Almanac Window, Time, & Duration Formatters (Zero Astrology Calculation)
// ============================================================================

export function formatDurationSeconds(rawSeconds: number): string {
  if (!Number.isFinite(rawSeconds) || rawSeconds < 0) {
    return "—";
  }
  const rounded = Math.round(rawSeconds);
  const hours = Math.floor(rounded / 3600);
  const minutes = Math.floor((rounded % 3600) / 60);
  const seconds = rounded % 60;
  return `${hours}h ${String(minutes).padStart(2, "0")}m ${String(seconds).padStart(2, "0")}s`;
}

export function formatTimeOnlyInTimezone(isoUtc: string, ianaTimezone: string): string {
  const parsed = new Date(isoUtc);
  if (Number.isNaN(parsed.getTime())) {
    return isoUtc;
  }
  try {
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: ianaTimezone,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    }).format(parsed);
  } catch {
    return isoUtc;
  }
}

export function formatDateTimeCompactInTimezone(
  isoUtc: string,
  ianaTimezone: string,
): string {
  const formatted = formatUtcIsoInTimezone(isoUtc, ianaTimezone);
  // Output of formatUtcIsoInTimezone is "DD/MM/YYYY, HH:MM:SS" -> keep concise "DD/MM HH:MM:SS"
  const match = /^(\d{2})\/(\d{2})\/\d{4},\s*(.+)$/.exec(formatted);
  if (match) {
    return `${match[1]}/${match[2]} ${match[3]}`;
  }
  return formatted;
}

export function formatTimeWindowInTimezone(
  startUtc: string,
  endUtc: string,
  ianaTimezone: string,
  options: { alwaysIncludeDate?: boolean } = {},
): string {
  const startKey = getCalendarDateKeyInTimezone(startUtc, ianaTimezone);
  const endKey = getCalendarDateKeyInTimezone(endUtc, ianaTimezone);
  if (!options.alwaysIncludeDate && startKey && endKey && startKey === endKey) {
    const startTime = formatTimeOnlyInTimezone(startUtc, ianaTimezone);
    const endTime = formatTimeOnlyInTimezone(endUtc, ianaTimezone);
    return `${startTime} – ${endTime}`;
  }
  const startLabel = formatDateTimeCompactInTimezone(startUtc, ianaTimezone);
  const endLabel =
    startKey && endKey && startKey === endKey
      ? formatTimeOnlyInTimezone(endUtc, ianaTimezone)
      : formatDateTimeCompactInTimezone(endUtc, ianaTimezone);
  return `${startLabel} – ${endLabel}`;
}

export function formatLimbTransitionRange(
  startUtc: string,
  endUtc: string,
  ianaTimezone: string,
): string {
  const startLabel = formatDateTimeCompactInTimezone(startUtc, ianaTimezone);
  const endLabel = formatDateTimeCompactInTimezone(endUtc, ianaTimezone);
  return `${startLabel} → ${endLabel}`;
}

export function isMomentInsideWindow(
  momentMs: number,
  startUtc: string,
  endUtc: string,
): boolean {
  if (!Number.isFinite(momentMs)) {
    return false;
  }
  const start = Date.parse(startUtc);
  const end = Date.parse(endUtc);
  if (Number.isNaN(start) || Number.isNaN(end)) {
    return false;
  }
  return momentMs >= start && momentMs < end;
}

export function zonedWallClockToUtcMs(
  localDate: string,
  localTime: string,
  ianaTimezone: string,
): number | null {
  const dMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(localDate.trim());
  const tMatch = /^(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(localTime.trim());
  if (!dMatch || !tMatch) {
    return null;
  }
  const y = Number.parseInt(dMatch[1], 10);
  const mo = Number.parseInt(dMatch[2], 10);
  const da = Number.parseInt(dMatch[3], 10);
  const hh = Number.parseInt(tMatch[1], 10);
  const mm = Number.parseInt(tMatch[2], 10);
  const ss = Number.parseInt(tMatch[3] ?? "0", 10);
  const targetUtcGuess = Date.UTC(y, mo - 1, da, hh, mm, ss);
  try {
    const fmt = new Intl.DateTimeFormat("en-CA", {
      timeZone: ianaTimezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    });
    const readOffsetMs = (probeMs: number): number => {
      const parts = fmt.formatToParts(new Date(probeMs));
      const get = (t: Intl.DateTimeFormatPartTypes) =>
        Number.parseInt(parts.find((p) => p.type === t)?.value ?? "0", 10);
      const asUtc = Date.UTC(
        get("year"),
        get("month") - 1,
        get("day"),
        get("hour"),
        get("minute"),
        get("second"),
      );
      return asUtc - probeMs;
    };
    const offset1 = readOffsetMs(targetUtcGuess);
    const pass1 = targetUtcGuess - offset1;
    const offset2 = readOffsetMs(pass1);
    return targetUtcGuess - offset2;
  } catch {
    return null;
  }
}

// ============================================================================
// Transit Date Guards & Default Request Builders
// ============================================================================

const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;

export function parseIsoDateToUtcMs(isoDate: string): number | null {
  const match = ISO_DATE_RE.exec(isoDate.trim());
  if (!match) {
    return null;
  }
  const year = Number.parseInt(match[1], 10);
  const month = Number.parseInt(match[2], 10);
  const day = Number.parseInt(match[3], 10);
  const ms = Date.UTC(year, month - 1, day, 0, 0, 0, 0);
  const verify = new Date(ms);
  if (
    verify.getUTCFullYear() !== year ||
    verify.getUTCMonth() + 1 !== month ||
    verify.getUTCDate() !== day
  ) {
    return null;
  }
  return ms;
}

export function addDaysToIsoDate(isoDate: string, days: number): string {
  const baseMs = parseIsoDateToUtcMs(isoDate);
  if (baseMs === null || !Number.isFinite(days)) {
    return isoDate;
  }
  const next = new Date(baseMs + Math.trunc(days) * 86400000);
  return next.toISOString().slice(0, 10);
}

export function calculateDateSpanDays(
  startDate: string,
  endDate: string,
): number | null {
  const startMs = parseIsoDateToUtcMs(startDate);
  const endMs = parseIsoDateToUtcMs(endDate);
  if (startMs === null || endMs === null) {
    return null;
  }
  return Math.round((endMs - startMs) / 86400000);
}

export function validateTransitEventsDateRange(
  startDate: string,
  endDate: string,
): { valid: boolean; spanDays: number | null; error: string | null } {
  const spanDays = calculateDateSpanDays(startDate, endDate);
  if (spanDays === null) {
    return {
      valid: false,
      spanDays: null,
      error: "Select valid Start Date and End Date in YYYY-MM-DD format.",
    };
  }
  if (spanDays <= 0) {
    return {
      valid: false,
      spanDays,
      error: "End Date must be strictly after Start Date.",
    };
  }
  if (spanDays > MAX_TRANSIT_EVENTS_SPAN_DAYS) {
    return {
      valid: false,
      spanDays,
      error: `Transit events range cannot exceed ${MAX_TRANSIT_EVENTS_SPAN_DAYS} days (currently ${spanDays} days).`,
    };
  }
  return { valid: true, spanDays, error: null };
}

export function buildDefaultTransitSnapshotRequest(
  profileId: string,
  options: {
    transitDate?: string | null;
    transitTime?: string | null;
    ianaTimezone?: string | null;
    latitude?: number | null;
    longitude?: number | null;
  } = {},
): TransitSnapshotRequestPayload {
  return {
    profile_id: profileId,
    transit_date: options.transitDate ?? null,
    transit_time: options.transitTime ?? null,
    iana_timezone: options.ianaTimezone ?? null,
    latitude: options.latitude ?? null,
    longitude: options.longitude ?? null,
    dst_ambiguity_policy: "raise",
    ayanamsa: "lahiri",
    node_type: "mean",
    include_western_aspects: true,
  };
}

export function buildDefaultTransitEventsRequest(
  startDate: string,
  endDate?: string,
): TransitEventsRequestPayload {
  const resolvedEnd =
    endDate ?? addDaysToIsoDate(startDate, DEFAULT_TRANSIT_EVENTS_PRESET_DAYS);
  return {
    start_date: startDate,
    end_date: resolvedEnd,
    ayanamsa: "lahiri",
    node_type: "mean",
    bodies: [...VEDIC_PLANET_ORDER],
    include_rashi_ingress: true,
    include_nakshatra_ingress: true,
    include_retrograde_stations: true,
  };
}

// ============================================================================
// Gochar Chart SVG Adapter & Domain Formatting (Zero Calculation)
// ============================================================================

/**
 * Adapt backend-computed Gochar planet positions & relative houses into the
 * `{ varga, basePlanets }` contract consumed by NorthIndianChartSvg / SouthIndianChartSvg.
 */
export function buildGocharVargaAdapter(
  snapshot: TransitSnapshotPayload,
  anchor: GocharAnchorMode,
): {
  varga: VargaChartPayload;
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
} {
  const anchorRashi =
    anchor === "moon" ? snapshot.natal_moon_rashi : snapshot.natal_lagna_rashi;
  const anchorLongitude = ((anchorRashi - 1) % 12) * 30;
  const emptyWar = {
    in_war: false,
    opponent: null,
    is_winner: null,
    separation_deg: null,
  };

  const adaptedPlanets = {} as Record<VedicPlanetKey, VargaPositionPayload>;
  const basePlanets = {} as Record<VedicPlanetKey, VedicPlanetStatePayload>;

  for (const key of VEDIC_PLANET_ORDER) {
    const p = snapshot.planets[key];
    const houseForAnchor =
      anchor === "moon" ? p.house_from_natal_moon : p.house_from_natal_lagna;

    adaptedPlanets[key] = {
      division: "D1",
      body: key,
      rashi: p.rashi,
      degree_in_sign: p.degree_in_sign,
      longitude: p.longitude,
      whole_sign_house: houseForAnchor,
      is_vargottama: false,
      shashtiamsa_deity: null,
    };

    basePlanets[key] = {
      body: key,
      longitude: p.longitude,
      latitude: 0,
      speed_longitude: p.speed_longitude,
      rashi: p.rashi,
      degree_in_sign: p.degree_in_sign,
      nakshatra: p.nakshatra,
      pada: p.pada,
      nakshatra_elapsed_fraction: 0,
      whole_sign_house: houseForAnchor,
      bhava_chalit_house: p.house_from_natal_lagna,
      motion_state: p.is_retrograde ? "retrograde" : "direct",
      is_retrograde: p.is_retrograde,
      is_combust: false,
      sun_distance_deg: null,
      combustion_orb_deg: null,
      war_state: emptyWar,
    };
  }

  return {
    varga: {
      division: "D1",
      lagna: {
        division: "D1",
        body: null,
        rashi: anchorRashi,
        degree_in_sign: 0,
        longitude: anchorLongitude,
        whole_sign_house: 1,
        is_vargottama: false,
        shashtiamsa_deity: null,
      },
      planets: adaptedPlanets,
    },
    basePlanets,
  };
}

export function formatSadeSatiPhase(phase: SadeSatiStatusPayload["phase"]): string {
  switch (phase) {
    case "rising_12th":
      return "Rising Phase (12th from Moon)";
    case "peak_1st":
      return "Peak Phase (1st · Natal Moon)";
    case "setting_2nd":
      return "Setting Phase (2nd from Moon)";
    default:
      return "Not Active";
  }
}

export function formatDhaiyaType(dhaiyaType: DhaiyaStatusPayload["dhaiya_type"]): string {
  switch (dhaiyaType) {
    case "kantaka_4th":
      return "Kantaka Shani (4th from Moon)";
    case "ashtama_8th":
      return "Ashtama Shani (8th from Moon)";
    default:
      return "Not Active";
  }
}

export function formatTransitTargetName(targetName: string): string {
  if (targetName === "natal_lagna") {
    return "Natal Lagna";
  }
  const stripped = targetName.replace(/^natal_/, "");
  const planet = PLANET_DISPLAY[stripped as VedicPlanetKey];
  return planet ? `Natal ${planet.name}` : formatLabelToken(targetName);
}

export function formatWesternTransitBodyName(rawName: string): string {
  if (rawName.startsWith("transit_")) {
    const key = rawName.slice("transit_".length);
    return `Transit ${formatLabelToken(key)}`;
  }
  if (rawName === "natal_ascendant") {
    return "Natal Ascendant";
  }
  if (rawName.startsWith("natal_")) {
    const key = rawName.slice("natal_".length);
    return `Natal ${formatLabelToken(key)}`;
  }
  return formatLabelToken(rawName);
}

export function formatTransitEventTypeLabel(eventType: TransitEventType): string {
  switch (eventType) {
    case "rashi_ingress":
      return "Rashi Ingress";
    case "nakshatra_ingress":
      return "Nakshatra Ingress";
    case "station_retrograde":
      return "Station Retrograde";
    case "station_direct":
      return "Station Direct";
  }
}

export function formatSiderealLongitudeWithRashi(longitudeDeg: number): string {
  const norm = ((longitudeDeg % 360) + 360) % 360;
  const rashiNum = Math.floor(norm / 30) + 1;
  const degInSign = norm - (rashiNum - 1) * 30;
  const meta = getRashiMeta(rashiNum);
  return `${meta.english} (${meta.sanskrit}) ${formatDms(degInSign)}`;
}

export function formatTransitEventUtc(isoUtc: string, ianaTimezone: string): string {
  return formatUtcWithWeekdayInTimezone(isoUtc, ianaTimezone);
}
