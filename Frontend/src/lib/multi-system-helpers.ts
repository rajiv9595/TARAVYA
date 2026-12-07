import type {
  ArudhaExceptionRuleOption,
  CharaDashaPeriodPayload,
  CharaDashaRuleOption,
  CharaKarakaSchemeOption,
  DualLordRuleOption,
  JaiminiChartRequestPayload,
  KPChartPayload,
  KPChartRequestPayload,
  KPCuspPayload,
  KPNodeAgentRuleOption,
  NumerologyChartRequestPayload,
  NumerologySystemOption,
  VowelRuleOption,
  WesternAspectBodyKey,
  WesternAspectTypeOption,
  WesternBodyKey,
  WesternChartRequestPayload,
  WesternSignKey,
} from "../types/multi-system.ts";
import type {
  VargaChartPayload,
  VargaPositionPayload,
  VedicPlanetKey,
  VedicPlanetStatePayload,
} from "../types/vedic.ts";
import { VEDIC_PLANET_ORDER } from "./vedic-helpers.ts";

// ============================================================================
// Option Catalogs (Strictly Aligned to Backend OpenAPI Enums)
// ============================================================================

export const KP_NODE_AGENT_OPTIONS: readonly {
  value: KPNodeAgentRuleOption;
  label: string;
}[] = [
  { value: "all_four_levels", label: "All 4 Levels (Occupant, Owner, Star, Sub)" },
  { value: "conjunct_star_sign", label: "Conjunct, Star & Sign Lord" },
  { value: "dispositor_only", label: "Sign Dispositor Only" },
] as const;

export const JAIMINI_KARAKA_SCHEME_OPTIONS: readonly {
  value: CharaKarakaSchemeOption;
  label: string;
}[] = [
  { value: "seven_karaka", label: "7 Chara Karakas (Sun–Saturn)" },
  { value: "eight_karaka_with_rahu", label: "8 Chara Karakas (+ Rahu Inverse)" },
] as const;

export const JAIMINI_DASHA_RULE_OPTIONS: readonly {
  value: CharaDashaRuleOption;
  label: string;
}[] = [
  { value: "kn_rao", label: "K.N. Rao School" },
  { value: "jaimini_sutra", label: "Classical Jaimini Sutra" },
] as const;

export const JAIMINI_DUAL_LORD_OPTIONS: readonly {
  value: DualLordRuleOption;
  label: string;
}[] = [
  { value: "jaimini_sutra_stronger", label: "Jaimini Stronger Lord (Sc/Aq)" },
  { value: "mars_saturn_only", label: "Mars & Saturn Only" },
] as const;

export const JAIMINI_EXCEPTION_RULE_OPTIONS: readonly {
  value: ArudhaExceptionRuleOption;
  label: string;
}[] = [
  { value: "tenth_from_base", label: "10th from Base House (1st/7th Exception)" },
  { value: "tenth_from_raw_position", label: "10th from Raw Position" },
] as const;

export const NUMEROLOGY_SYSTEM_OPTIONS: readonly {
  value: NumerologySystemOption;
  label: string;
}[] = [
  { value: "chaldean", label: "Chaldean (1–8 Compound)" },
  { value: "pythagorean", label: "Pythagorean (1–9 Standard)" },
] as const;

export const NUMEROLOGY_VOWEL_RULE_OPTIONS: readonly {
  value: VowelRuleOption;
  label: string;
}[] = [
  { value: "aeiou_only", label: "A, E, I, O, U Only" },
  { value: "aeiou_with_y_contextual", label: "Contextual Y (Vowel When Syllable Nucleus)" },
] as const;

export const KARAKA_ROLE_TITLES: Record<string, string> = {
  AK: "Atmakaraka (Self)",
  AmK: "Amatyakaraka (Career)",
  BK: "Bhratrukaraka (Siblings)",
  MK: "Matrukaraka (Mother)",
  PiK: "Pitrukaraka (Father)",
  PK: "Putrakaraka (Progeny)",
  GK: "Gnatikaraka (Obstacles)",
  DK: "Darakaraka (Spouse)",
};

export const WESTERN_SIGNS_ORDER: readonly {
  key: WesternSignKey;
  abbr: string;
  name: string;
  symbol: string;
  element: string;
}[] = [
  { key: "aries", abbr: "Ari", name: "Aries", symbol: "♈", element: "fire" },
  { key: "taurus", abbr: "Tau", name: "Taurus", symbol: "♉", element: "earth" },
  { key: "gemini", abbr: "Gem", name: "Gemini", symbol: "♊", element: "air" },
  { key: "cancer", abbr: "Can", name: "Cancer", symbol: "♋", element: "water" },
  { key: "leo", abbr: "Leo", name: "Leo", symbol: "♌", element: "fire" },
  { key: "virgo", abbr: "Vir", name: "Virgo", symbol: "♍", element: "earth" },
  { key: "libra", abbr: "Lib", name: "Libra", symbol: "♎", element: "air" },
  { key: "scorpio", abbr: "Sco", name: "Scorpio", symbol: "♏", element: "water" },
  { key: "sagittarius", abbr: "Sag", name: "Sagittarius", symbol: "♐", element: "fire" },
  { key: "capricorn", abbr: "Cap", name: "Capricorn", symbol: "♑", element: "earth" },
  { key: "aquarius", abbr: "Aqu", name: "Aquarius", symbol: "♒", element: "air" },
  { key: "pisces", abbr: "Pis", name: "Pisces", symbol: "♓", element: "water" },
] as const;

export const WESTERN_BODY_ORDER: readonly WesternBodyKey[] = [
  "sun",
  "moon",
  "mercury",
  "venus",
  "mars",
  "jupiter",
  "saturn",
  "uranus",
  "neptune",
  "pluto",
  "chiron",
  "rahu",
  "ketu",
] as const;

export const WESTERN_BODY_DISPLAY: Record<
  WesternAspectBodyKey,
  { abbr: string; name: string; symbol: string }
> = {
  sun: { abbr: "Su", name: "Sun", symbol: "☉" },
  moon: { abbr: "Mo", name: "Moon", symbol: "☽" },
  mercury: { abbr: "Me", name: "Mercury", symbol: "☿" },
  venus: { abbr: "Ve", name: "Venus", symbol: "♀" },
  mars: { abbr: "Ma", name: "Mars", symbol: "♂" },
  jupiter: { abbr: "Ju", name: "Jupiter", symbol: "♃" },
  saturn: { abbr: "Sa", name: "Saturn", symbol: "♄" },
  uranus: { abbr: "Ur", name: "Uranus", symbol: "♅" },
  neptune: { abbr: "Ne", name: "Neptune", symbol: "♆" },
  pluto: { abbr: "Pl", name: "Pluto", symbol: "♇" },
  chiron: { abbr: "Ch", name: "Chiron", symbol: "⚷" },
  rahu: { abbr: "NN", name: "North Node", symbol: "☊" },
  ketu: { abbr: "SN", name: "South Node", symbol: "☋" },
  ascendant: { abbr: "ASC", name: "Ascendant", symbol: "AC" },
  midheaven: { abbr: "MC", name: "Midheaven", symbol: "MC" },
};

export const WESTERN_ASPECT_STYLE: Record<
  WesternAspectTypeOption,
  { label: string; short: string; angle: number; isHard: boolean; symbol: string }
> = {
  conjunction: { label: "Conjunction", short: "Cnj", angle: 0, isHard: false, symbol: "☌" },
  sextile: { label: "Sextile", short: "Sex", angle: 60, isHard: false, symbol: "⚹" },
  square: { label: "Square", short: "Sqr", angle: 90, isHard: true, symbol: "□" },
  trine: { label: "Trine", short: "Tri", angle: 120, isHard: false, symbol: "△" },
  opposition: { label: "Opposition", short: "Opp", angle: 180, isHard: true, symbol: "☍" },
  semi_sextile: { label: "Semi-Sextile", short: "SSx", angle: 30, isHard: false, symbol: "⚺" },
  semi_square: { label: "Semi-Square", short: "SSq", angle: 45, isHard: true, symbol: "∠" },
  sesquiquadrate: { label: "Sesquiquadrate", short: "Ses", angle: 135, isHard: true, symbol: "⚼" },
  quincunx: { label: "Quincunx", short: "Qnx", angle: 150, isHard: false, symbol: "⚻" },
};

export function getWesternSignMeta(signKey: WesternSignKey) {
  return (
    WESTERN_SIGNS_ORDER.find((s) => s.key === signKey) ?? WESTERN_SIGNS_ORDER[0]
  );
}

// ============================================================================
// Default Requests & Cache Keys
// ============================================================================

export function buildDefaultKPRequest(profileId: string): KPChartRequestPayload {
  return {
    profile_id: profileId,
    ayanamsa: "krishnamurti",
    node_type: "mean",
    node_agent_rule: "all_four_levels",
    sunrise_convention: "hindu_geometric",
    node_conjunction_orb_deg: 10 / 3,
  };
}

export function buildDefaultJaiminiRequest(profileId: string): JaiminiChartRequestPayload {
  return {
    profile_id: profileId,
    ayanamsa: "lahiri",
    node_type: "mean",
    karaka_scheme: "seven_karaka",
    chara_dasha_rule: "kn_rao",
    arudha_dual_lord_rule: "jaimini_sutra_stronger",
    arudha_exception_rule: "tenth_from_base",
    dasha_year_length: "gregorian_365_2425",
    include_antardasha: true,
  };
}

export function buildDefaultWesternRequest(profileId: string): WesternChartRequestPayload {
  return {
    profile_id: profileId,
    house_system: "placidus",
    node_type: "true",
    include_minor_aspects: false,
    include_chiron: true,
    include_lunar_nodes: true,
    include_angles_in_aspects: true,
    aspect_orbs: null,
  };
}

export function buildDefaultNumerologyRequest(
  profileId: string,
  targetDateIso: string,
): NumerologyChartRequestPayload {
  return {
    profile_id: profileId,
    system: "chaldean",
    vowel_rule: "aeiou_only",
    preserve_master_numbers: true,
    target_date: targetDateIso,
    full_name: null,
  };
}

export function buildSystemCacheKey(req: unknown): string {
  return JSON.stringify(req);
}

// ============================================================================
// KP Projection & Chart SVG Adaptation Helpers (Zero Calculation)
// ============================================================================

/** Project which cusp house numbers (1..12) list each planet as sign_lord. */
export function extractKpCuspsOwned(
  cusps: readonly KPCuspPayload[],
): Record<VedicPlanetKey, number[]> {
  const owned: Record<VedicPlanetKey, number[]> = {
    sun: [],
    moon: [],
    mars: [],
    mercury: [],
    jupiter: [],
    venus: [],
    saturn: [],
    rahu: [],
    ketu: [],
  };
  for (const cusp of cusps) {
    const lord = cusp.lords.sign_lord;
    if (owned[lord]) {
      owned[lord].push(cusp.house_number);
    }
  }
  return owned;
}

/** Map KP house number (1..12) to its exact Placidus cusp Rashi integer (1..12). */
export function buildKpHouseSignOverrides(
  cusps: readonly KPCuspPayload[],
): Record<number, number> {
  const map: Record<number, number> = {};
  for (const cusp of cusps) {
    map[cusp.house_number] = cusp.lords.rashi;
  }
  return map;
}

/** Adapt KP cusps/planets into VargaChartPayload props for existing North/South SVG components. */
export function buildKpVargaAdapter(kp: KPChartPayload): {
  varga: VargaChartPayload;
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
} {
  const cusp1 = kp.cusps.find((c) => c.house_number === 1) ?? kp.cusps[0];
  const emptyWar = {
    in_war: false,
    opponent: null,
    is_winner: null,
    separation_deg: null,
  };

  const adaptedPlanets = {} as Record<VedicPlanetKey, VargaPositionPayload>;
  const basePlanets = {} as Record<VedicPlanetKey, VedicPlanetStatePayload>;

  for (const key of VEDIC_PLANET_ORDER) {
    const kpPlanet = kp.planets[key];
    const degInSign = ((kpPlanet.longitude % 30) + 30) % 30;
    adaptedPlanets[key] = {
      division: "D1",
      body: key,
      rashi: kpPlanet.lords.rashi,
      degree_in_sign: degInSign,
      longitude: kpPlanet.longitude,
      whole_sign_house: kpPlanet.house,
      is_vargottama: false,
      shashtiamsa_deity: null,
    };
    basePlanets[key] = {
      body: key,
      longitude: kpPlanet.longitude,
      latitude: kpPlanet.latitude,
      speed_longitude: kpPlanet.speed_longitude,
      rashi: kpPlanet.lords.rashi,
      degree_in_sign: degInSign,
      nakshatra: kpPlanet.lords.nakshatra,
      pada: 1,
      nakshatra_elapsed_fraction: 0,
      whole_sign_house: kpPlanet.house,
      bhava_chalit_house: kpPlanet.house,
      motion_state: kpPlanet.is_retrograde ? "retrograde" : "direct",
      is_retrograde: kpPlanet.is_retrograde,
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
        rashi: cusp1?.lords.rashi ?? 1,
        degree_in_sign: ((cusp1?.longitude ?? 0) % 30 + 30) % 30,
        longitude: cusp1?.longitude ?? 0,
        whole_sign_house: 1,
        is_vargottama: false,
        shashtiamsa_deity: null,
      },
      planets: adaptedPlanets,
    },
    basePlanets,
  };
}

// ============================================================================
// Jaimini Chara Dasha Active Period Lookup
// ============================================================================

export function getCharaDashaKey(period: CharaDashaPeriodPayload): string {
  return `${period.level}:${period.rashi}:${period.start_utc}`;
}

export function isCharaDashaActive(
  period: CharaDashaPeriodPayload,
  nowMs: number = Date.now(),
): boolean {
  const start = Date.parse(period.start_utc);
  const end = Date.parse(period.end_utc);
  if (Number.isNaN(start) || Number.isNaN(end)) {
    return false;
  }
  return nowMs >= start && nowMs < end;
}

export function findActiveCharaDashaKey(
  mahadashas: readonly CharaDashaPeriodPayload[],
  nowMs: number = Date.now(),
): string | null {
  const hit = mahadashas.find((item) => isCharaDashaActive(item, nowMs));
  return hit ? getCharaDashaKey(hit) : null;
}

// ============================================================================
// Western Tropical SVG Wheel Pure Geometry Helpers
// ============================================================================

export function normalizeDeg(deg: number): number {
  return ((deg % 360) + 360) % 360;
}

/**
 * Map ecliptic longitude onto standard SVG screen angle degrees:
 * Ascendant sits at 9 o'clock (180 deg) and longitudes increase counter-clockwise.
 */
export function longitudeToSvgAngleDeg(longitude: number, ascendantDeg: number): number {
  const deltaFromAsc = normalizeDeg(longitude - ascendantDeg);
  return 180 - deltaFromAsc;
}

export function polarToCartesian(
  cx: number,
  cy: number,
  radius: number,
  svgAngleDeg: number,
): { x: number; y: number } {
  const rad = (svgAngleDeg * Math.PI) / 180;
  return {
    x: cx + radius * Math.cos(rad),
    y: cy + radius * Math.sin(rad),
  };
}

export function computeHouseMidpointLongitude(startLon: number, endLon: number): number {
  const span = normalizeDeg(endLon - startLon);
  return normalizeDeg(startLon + span / 2);
}

export interface AngularPlotItem {
  id: string;
  longitude: number;
}

export interface ResolvedAngularPlotItem extends AngularPlotItem {
  displayLongitude: number;
}

/** Forward shortest signed angular offset in (-180, 180] from a to b. */
function signedDeltaDeg(a: number, b: number): number {
  const raw = normalizeDeg(b - a);
  return raw > 180 ? raw - 360 : raw;
}

/**
 * Deterministic collision-avoidance spreader around a 360-degree circle so
 * tightly conjunct Western planets do not overlap on the wheel.
 */
export function spreadAngularLabels(
  items: readonly AngularPlotItem[],
  minSeparationDeg: number = 11,
): ResolvedAngularPlotItem[] {
  if (items.length === 0) {
    return [];
  }
  const working = items
    .map((item) => ({
      id: item.id,
      longitude: normalizeDeg(item.longitude),
      displayLongitude: normalizeDeg(item.longitude),
    }))
    .sort((a, b) => a.longitude - b.longitude);

  if (working.length === 1) {
    return working;
  }

  const maxIterations = 24;
  for (let iter = 0; iter < maxIterations; iter += 1) {
    let adjusted = false;
    for (let idx = 0; idx < working.length; idx += 1) {
      const nextIdx = (idx + 1) % working.length;
      const curr = working[idx];
      const next = working[nextIdx];
      const delta = signedDeltaDeg(curr.displayLongitude, next.displayLongitude);
      const absDelta = Math.abs(delta);
      if (absDelta < minSeparationDeg) {
        const push = (minSeparationDeg - absDelta) / 2 + 0.05;
        curr.displayLongitude = normalizeDeg(curr.displayLongitude - push);
        next.displayLongitude = normalizeDeg(next.displayLongitude + push);
        adjusted = true;
      }
    }
    if (!adjusted) {
      break;
    }
  }

  return working;
}
