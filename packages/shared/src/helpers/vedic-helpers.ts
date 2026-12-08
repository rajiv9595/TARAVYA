import type {
  AyanamsaOption,
  BhavaChalitSystemOption,
  ClassicalPlanetKey,
  DashaYearLengthOption,
  HouseSystemOption,
  SunriseConventionOption,
  VargaChartPayload,
  VargaDivisionKey,
  VargaPositionPayload,
  VedicChartRequestPayload,
  VedicPlanetKey,
  VedicPlanetStatePayload,
  VimshottariPeriodPayload,
} from "../types/vedic.ts";

export interface RashiMeta {
  num: number;
  sanskrit: string;
  english: string;
  short: string;
}

export const RASHI_LIST: readonly RashiMeta[] = [
  { num: 1, sanskrit: "Mesha", english: "Aries", short: "Ar" },
  { num: 2, sanskrit: "Vrishabha", english: "Taurus", short: "Ta" },
  { num: 3, sanskrit: "Mithuna", english: "Gemini", short: "Ge" },
  { num: 4, sanskrit: "Karka", english: "Cancer", short: "Cn" },
  { num: 5, sanskrit: "Simha", english: "Leo", short: "Le" },
  { num: 6, sanskrit: "Kanya", english: "Virgo", short: "Vi" },
  { num: 7, sanskrit: "Tula", english: "Libra", short: "Li" },
  { num: 8, sanskrit: "Vrischika", english: "Scorpio", short: "Sc" },
  { num: 9, sanskrit: "Dhanu", english: "Sagittarius", short: "Sg" },
  { num: 10, sanskrit: "Makara", english: "Capricorn", short: "Cp" },
  { num: 11, sanskrit: "Kumbha", english: "Aquarius", short: "Aq" },
  { num: 12, sanskrit: "Meena", english: "Pisces", short: "Pi" },
] as const;

export function getRashiMeta(rashiNum: number): RashiMeta {
  const normalized = (((Math.trunc(rashiNum) - 1) % 12) + 12) % 12;
  return RASHI_LIST[normalized] ?? RASHI_LIST[0];
}

export const VEDIC_PLANET_ORDER: readonly VedicPlanetKey[] = [
  "sun",
  "moon",
  "mars",
  "mercury",
  "jupiter",
  "venus",
  "saturn",
  "rahu",
  "ketu",
] as const;

export const CLASSICAL_SEVEN_ORDER: readonly ClassicalPlanetKey[] = [
  "sun",
  "moon",
  "mars",
  "mercury",
  "jupiter",
  "venus",
  "saturn",
] as const;

export const PLANET_DISPLAY: Record<
  VedicPlanetKey,
  { abbr: string; name: string; sanskrit: string }
> = {
  sun: { abbr: "Su", name: "Sun", sanskrit: "Surya" },
  moon: { abbr: "Mo", name: "Moon", sanskrit: "Chandra" },
  mars: { abbr: "Ma", name: "Mars", sanskrit: "Mangala" },
  mercury: { abbr: "Me", name: "Mercury", sanskrit: "Budha" },
  jupiter: { abbr: "Ju", name: "Jupiter", sanskrit: "Guru" },
  venus: { abbr: "Ve", name: "Venus", sanskrit: "Shukra" },
  saturn: { abbr: "Sa", name: "Saturn", sanskrit: "Shani" },
  rahu: { abbr: "Ra", name: "Rahu", sanskrit: "Rahu" },
  ketu: { abbr: "Ke", name: "Ketu", sanskrit: "Ketu" },
};

export const SIDEREAL_AYANAMSA_OPTIONS: readonly { value: AyanamsaOption; label: string }[] = [
  { value: "lahiri", label: "Lahiri (Chitrapaksha)" },
  { value: "lahiri_icrc", label: "Lahiri ICRC" },
  { value: "lahiri_1940", label: "Lahiri 1940" },
  { value: "lahiri_vp285", label: "Lahiri VP285" },
  { value: "krishnamurti", label: "Krishnamurti (KP)" },
  { value: "krishnamurti_vp291", label: "KP VP291" },
  { value: "raman", label: "Raman" },
  { value: "fagan_bradley", label: "Fagan-Bradley" },
  { value: "yukteshwar", label: "Yukteshwar" },
  { value: "true_citra", label: "True Chitra" },
  { value: "true_revati", label: "True Revati" },
] as const;

export const HOUSE_SYSTEM_OPTIONS: readonly { value: HouseSystemOption; label: string }[] = [
  { value: "whole_sign", label: "Whole Sign" },
  { value: "placidus", label: "Placidus" },
  { value: "equal", label: "Equal" },
  { value: "porphyry", label: "Porphyry" },
  { value: "koch", label: "Koch" },
  { value: "campanus", label: "Campanus" },
  { value: "regiomontanus", label: "Regiomontanus" },
  { value: "vehlow_equal", label: "Vehlow Equal" },
] as const;

export const SUNRISE_CONVENTION_OPTIONS: readonly {
  value: SunriseConventionOption;
  label: string;
}[] = [
  { value: "hindu_geometric", label: "Hindu Geometric (Disc Center, No Refraction)" },
  { value: "center_no_refraction", label: "Disc Center (No Refraction)" },
  { value: "center_with_refraction", label: "Disc Center + Atmospheric Refraction" },
  { value: "apparent_upper_limb", label: "Apparent Upper Limb" },
] as const;

export const BHAVA_SYSTEM_OPTIONS: readonly { value: BhavaChalitSystemOption; label: string }[] = [
  { value: "sripati", label: "Sripati" },
  { value: "equal_midpoint", label: "Equal Midpoint" },
  { value: "placidus_cusp_start", label: "Placidus Cusp Start" },
] as const;

export const DASHA_YEAR_LENGTH_OPTIONS: readonly {
  value: DashaYearLengthOption;
  label: string;
}[] = [
  { value: "gregorian_365_2425", label: "365.2425 days (Gregorian)" },
  { value: "julian_365_25", label: "365.25 days (Julian)" },
  { value: "savana_360", label: "360 days (Savana)" },
] as const;

export const QUICK_VARGA_DIVISIONS: readonly VargaDivisionKey[] = [
  "D1",
  "D9",
  "D10",
  "D7",
  "D2",
  "D3",
  "D12",
  "D30",
  "D60",
] as const;

export const ALL_VARGA_META: readonly { key: VargaDivisionKey; title: string }[] = [
  { key: "D1", title: "D1 · Rashi (Root)" },
  { key: "D2", title: "D2 · Hora (Wealth)" },
  { key: "D3", title: "D3 · Drekkana (Siblings)" },
  { key: "D4", title: "D4 · Chaturthamsha (Assets)" },
  { key: "D7", title: "D7 · Saptamsha (Progeny)" },
  { key: "D9", title: "D9 · Navamsa (Dharma & Marriage)" },
  { key: "D10", title: "D10 · Dasamsha (Karma & Career)" },
  { key: "D12", title: "D12 · Dwadasamsha (Parents)" },
  { key: "D16", title: "D16 · Shodashamsha (Conveyances)" },
  { key: "D20", title: "D20 · Vimshamsha (Upasana)" },
  { key: "D24", title: "D24 · Chaturvimshamsha (Learning)" },
  { key: "D27", title: "D27 · Saptavimshamsha (Strength)" },
  { key: "D30", title: "D30 · Trimshamsha (Misfortunes)" },
  { key: "D40", title: "D40 · Khavedamsha (Maternal)" },
  { key: "D45", title: "D45 · Akshavedamsha (Character)" },
  { key: "D60", title: "D60 · Shashtiamsa (Karma Subtle)" },
] as const;

export function buildDefaultVedicRequest(profileId: string): VedicChartRequestPayload {
  return {
    profile_id: profileId,
    ayanamsa: "lahiri",
    house_system: "whole_sign",
    node_type: "mean",
    sunrise_convention: "hindu_geometric",
    bhava_system: "sripati",
    hora_rule: "parashari",
    dasha_year_length: "gregorian_365_2425",
    cheshta_bala_method: "bphs_seegrochha",
    abda_masa_rule: "solar_sankranti",
    node_dignity_rule: "taurus_scorpio_exaltation",
    combustion_rule: "parashari_surya_siddhanta",
    shodhana_rule: "bphs_strict",
    vimshottari_max_level: 2,
    include_house_2_manglik: true,
    manglik_from_moon: true,
    manglik_from_venus: true,
    manglik_apply_cancellations: true,
    graha_yuddha_orb_deg: 1.0,
  };
}

export function buildVedicCacheKey(req: VedicChartRequestPayload): string {
  return JSON.stringify(req);
}

/** Format an angle into DD°MM'SS" monospace readout without precision carry glitches. */
export function formatDms(rawDegrees: number): string {
  const safe = Number.isFinite(rawDegrees) ? Math.max(0, rawDegrees) : 0;
  let totalSeconds = Math.round(safe * 3600);
  const deg = Math.floor(totalSeconds / 3600);
  totalSeconds -= deg * 3600;
  const min = Math.floor(totalSeconds / 60);
  const sec = totalSeconds - min * 60;
  const pad2 = (n: number): string => String(n).padStart(2, "0");
  return `${deg}°${pad2(min)}'${pad2(sec)}"`;
}

export const VARA_ENGLISH_MAP: Record<string, string> = {
  ravivara: "Sunday",
  somavara: "Monday",
  mangalavara: "Tuesday",
  budhavara: "Wednesday",
  guruvara: "Thursday",
  shukravara: "Friday",
  shanivara: "Saturday",
};

export function formatVaraDisplay(vara: string): string {
  const token = formatLabelToken(vara);
  const eng = VARA_ENGLISH_MAP[vara.trim().toLowerCase()];
  return eng ? `${token} (${eng})` : token;
}

export function julianDayUtToIsoUtc(jdUt: number): string {
  if (!Number.isFinite(jdUt)) {
    return "";
  }
  const unixMs = (jdUt - 2440587.5) * 86400000;
  return new Date(unixMs).toISOString();
}

export function formatUtcIsoInTimezone(isoUtc: string, ianaTimezone: string): string {
  const parsed = new Date(isoUtc);
  if (Number.isNaN(parsed.getTime())) {
    return isoUtc;
  }
  try {
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: ianaTimezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    }).format(parsed);
  } catch {
    return isoUtc;
  }
}

export function formatUtcWithWeekdayInTimezone(isoUtc: string, ianaTimezone: string): string {
  const parsed = new Date(isoUtc);
  if (Number.isNaN(parsed.getTime())) {
    return isoUtc;
  }
  try {
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: ianaTimezone,
      weekday: "short",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    }).format(parsed);
  } catch {
    return isoUtc;
  }
}

export function getCalendarDateKeyInTimezone(isoUtc: string, ianaTimezone: string): string {
  const parsed = new Date(isoUtc);
  if (Number.isNaN(parsed.getTime())) {
    return "";
  }
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: ianaTimezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(parsed);
    const y = parts.find((p) => p.type === "year")?.value ?? "";
    const m = parts.find((p) => p.type === "month")?.value ?? "";
    const d = parts.find((p) => p.type === "day")?.value ?? "";
    return y && m && d ? `${y}-${m}-${d}` : "";
  } catch {
    return parsed.toISOString().slice(0, 10);
  }
}

export function getCurrentDateTimeInTimezone(
  ianaTimezone: string,
  nowMs: number = Date.now(),
): { localDate: string; localTime: string } {
  const dateObj = new Date(nowMs);
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: ianaTimezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    }).formatToParts(dateObj);
    const get = (t: Intl.DateTimeFormatPartTypes) =>
      parts.find((p) => p.type === t)?.value ?? "";
    const y = get("year");
    const m = get("month");
    const d = get("day");
    const hh = get("hour");
    const mm = get("minute");
    const ss = get("second");
    if (y && m && d && hh && mm && ss) {
      return {
        localDate: `${y}-${m}-${d}`,
        localTime: `${hh}:${mm}:${ss}`,
      };
    }
  } catch {
    // Fallback to UTC below
  }
  const iso = dateObj.toISOString();
  return {
    localDate: iso.slice(0, 10),
    localTime: iso.slice(11, 19),
  };
}

export function formatCivilMomentWithWeekday(localDate: string, localTime: string): string {
  const parts = localDate.split("-");
  if (parts.length !== 3) {
    return `${localDate} ${localTime}`;
  }
  const y = Number.parseInt(parts[0], 10);
  const m = Number.parseInt(parts[1], 10);
  const d = Number.parseInt(parts[2], 10);
  if (!Number.isFinite(y) || !Number.isFinite(m) || !Number.isFinite(d)) {
    return `${localDate} ${localTime}`;
  }
  const utcAnchor = new Date(Date.UTC(y, m - 1, d, 12, 0, 0));
  const weekday = new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    timeZone: "UTC",
  }).format(utcAnchor);
  const pad2 = (n: number) => String(n).padStart(2, "0");
  return `${weekday}, ${pad2(d)}/${pad2(m)}/${y}, ${localTime}`;
}

export function formatShortDateUtc(isoUtc: string): string {
  const parsed = new Date(isoUtc);
  if (Number.isNaN(parsed.getTime())) {
    return isoUtc;
  }
  return parsed.toISOString().slice(0, 10);
}

export function formatLabelToken(raw: string): string {
  return raw
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

/** Display sign integer (1..12) for a North Indian house (1..12) given Lagna sign (1..12). */
export function rashiForNorthHouse(lagnaRashi: number, houseNumber: number): number {
  const base = (((Math.trunc(lagnaRashi) - 1) % 12) + 12) % 12;
  const offset = (((Math.trunc(houseNumber) - 1) % 12) + 12) % 12;
  return ((base + offset) % 12) + 1;
}

export interface ChartPlanetBadge {
  key: VedicPlanetKey;
  abbr: string;
  label: string;
  isRetrograde: boolean;
  isCombust: boolean;
  isVargottama: boolean;
  rashi: number;
  wholeSignHouse: number;
  degreeInSign: number;
  shashtiamsaDeityName: string | null;
}

export function toPlanetBadge(
  key: VedicPlanetKey,
  pos: VargaPositionPayload,
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>,
): ChartPlanetBadge {
  const base = basePlanets[key];
  const isRetrograde = key === "rahu" || key === "ketu" ? false : Boolean(base?.is_retrograde);
  const isCombust = Boolean(base?.is_combust);
  const abbrBase = PLANET_DISPLAY[key].abbr;
  const suffix = `${isRetrograde ? "(R)" : ""}${isCombust ? "^" : ""}${pos.is_vargottama ? "*" : ""}`;
  return {
    key,
    abbr: abbrBase,
    label: `${abbrBase}${suffix}`,
    isRetrograde,
    isCombust,
    isVargottama: pos.is_vargottama,
    rashi: pos.rashi,
    wholeSignHouse: pos.whole_sign_house,
    degreeInSign: pos.degree_in_sign,
    shashtiamsaDeityName: pos.shashtiamsa_deity?.name ?? null,
  };
}

export function groupPlanetsByNorthHouse(
  varga: VargaChartPayload,
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>,
): Record<number, ChartPlanetBadge[]> {
  const byHouse: Record<number, ChartPlanetBadge[]> = {};
  for (let h = 1; h <= 12; h += 1) {
    byHouse[h] = [];
  }
  for (const pKey of VEDIC_PLANET_ORDER) {
    const pos = varga.planets[pKey];
    if (!pos) {
      continue;
    }
    const houseNum = pos.whole_sign_house;
    if (houseNum >= 1 && houseNum <= 12) {
      byHouse[houseNum].push(toPlanetBadge(pKey, pos, basePlanets));
    }
  }
  return byHouse;
}

export function groupPlanetsBySouthSign(
  varga: VargaChartPayload,
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>,
): Record<number, ChartPlanetBadge[]> {
  const bySign: Record<number, ChartPlanetBadge[]> = {};
  for (let s = 1; s <= 12; s += 1) {
    bySign[s] = [];
  }
  for (const pKey of VEDIC_PLANET_ORDER) {
    const pos = varga.planets[pKey];
    if (!pos) {
      continue;
    }
    const signNum = pos.rashi;
    if (signNum >= 1 && signNum <= 12) {
      bySign[signNum].push(toPlanetBadge(pKey, pos, basePlanets));
    }
  }
  return bySign;
}

export function getDashaNodeKey(period: VimshottariPeriodPayload): string {
  return `${period.level}:${period.lord}:${period.start_utc}`;
}

export function isDashaPeriodActive(period: VimshottariPeriodPayload, nowMs: number): boolean {
  const start = Date.parse(period.start_utc);
  const end = Date.parse(period.end_utc);
  if (Number.isNaN(start) || Number.isNaN(end)) {
    return false;
  }
  return nowMs >= start && nowMs < end;
}

/** Return ordered array of active node keys `[mahaKey, antarKey, pratyantarKey, sookshmaKey]`. */
export function findActiveDashaPath(
  mahadashas: readonly VimshottariPeriodPayload[],
  nowMs: number = Date.now(),
): string[] {
  const activeKeys: string[] = [];
  let branch: readonly VimshottariPeriodPayload[] = mahadashas;
  while (branch.length > 0) {
    const hit = branch.find((p) => isDashaPeriodActive(p, nowMs));
    if (!hit) {
      break;
    }
    activeKeys.push(getDashaNodeKey(hit));
    branch = hit.sub_periods ?? [];
  }
  return activeKeys;
}

export function verifySavTotal(savBySign: readonly number[]): number {
  return savBySign.reduce((acc, value) => acc + value, 0);
}
