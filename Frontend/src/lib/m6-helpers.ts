import type {
  DoshaAssessmentPayload,
  DoshasAndRemediesRequestPayload,
  DoshasAndVulnerabilitiesPayload,
  MuddaDashaEntryPayload,
  PrashnaKpBlockPayload,
  PrashnaPayload,
  PrashnaRequestPayload,
  VarshaphalPayload,
  VarshaphalRequestPayload,
  VulnerabilityPointPayload,
} from "../types/m6-engines.ts";
import type { ProfileResponse } from "../types/taravya.ts";
import type {
  VargaChartPayload,
  VargaPositionPayload,
  VedicPlanetKey,
} from "../types/vedic.ts";
import { VEDIC_PLANET_ORDER } from "./vedic-helpers.ts";

export interface DoshaClassificationBadge {
  status: "active" | "cancelled" | "absent";
  label: string;
  className: string;
}

export function clampVarshaYear(year: number, birthYear: number): number {
  const minYear = Math.max(1800, birthYear);
  const maxYear = 2399;
  if (!Number.isFinite(year)) {
    return minYear;
  }
  return Math.max(minYear, Math.min(maxYear, Math.trunc(year)));
}

/**
 * Determine the active Tajika Solar Return calendar year (`varsha_year`) from birth date.
 * If today's month/day precedes the birthday month/day, the running solar year started last year.
 */
export function computeActiveTajikaYear(
  birthDateIso: string,
  nowDate: Date = new Date(),
): number {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(birthDateIso.trim());
  const birthYear = match ? Number.parseInt(match[1], 10) : 2000;
  const birthMonth = match ? Number.parseInt(match[2], 10) : 1;
  const birthDay = match ? Number.parseInt(match[3], 10) : 1;

  const currentYear = nowDate.getUTCFullYear();
  const currentMonth = nowDate.getUTCMonth() + 1;
  const currentDay = nowDate.getUTCDate();

  const beforeBirthdayThisYear =
    currentMonth < birthMonth || (currentMonth === birthMonth && currentDay < birthDay);

  const candidateYear = beforeBirthdayThisYear ? currentYear - 1 : currentYear;
  return clampVarshaYear(candidateYear, birthYear);
}

export function isMuddaDashaActive(
  entry: Pick<MuddaDashaEntryPayload, "start_utc" | "end_utc">,
  nowMs: number = Date.now(),
): boolean {
  const startMs = Date.parse(entry.start_utc);
  const endMs = Date.parse(entry.end_utc);
  if (!Number.isFinite(startMs) || !Number.isFinite(endMs)) {
    return false;
  }
  return startMs <= nowMs && nowMs < endMs;
}

export function buildVarshaphalD1Adapter(payload: VarshaphalPayload): VargaChartPayload {
  const planets = {} as Record<VedicPlanetKey, VargaPositionPayload>;
  for (const key of VEDIC_PLANET_ORDER) {
    const p = payload.planets[key];
    planets[key] = {
      division: "D1",
      body: key,
      rashi: p.rashi,
      degree_in_sign: p.degree_in_sign,
      longitude: p.longitude,
      whole_sign_house: p.whole_sign_house,
      is_vargottama: false,
      shashtiamsa_deity: null,
    };
  }
  return {
    division: "D1",
    lagna: {
      division: "D1",
      body: null,
      rashi: payload.varsha_lagna_rashi,
      degree_in_sign: ((payload.varsha_lagna_longitude % 30) + 30) % 30,
      longitude: payload.varsha_lagna_longitude,
      whole_sign_house: 1,
      is_vargottama: false,
      shashtiamsa_deity: null,
    },
    planets,
  };
}

export function extractPrashnaKpBlock(
  payload: Pick<PrashnaPayload, "kp_horary" | "kp_moment">,
): { mode: "horary_249" | "moment"; block: PrashnaKpBlockPayload | null } {
  if (payload.kp_horary) {
    return { mode: "horary_249", block: payload.kp_horary };
  }
  return { mode: "moment", block: payload.kp_moment ?? null };
}

export function buildPrashnaKpVargaAdapter(block: PrashnaKpBlockPayload): VargaChartPayload {
  const cusp1 = block.cusps.find((c) => c.house_number === 1) ?? block.cusps[0];
  const adaptedPlanets = {} as Record<VedicPlanetKey, VargaPositionPayload>;
  for (const key of VEDIC_PLANET_ORDER) {
    const p = block.planets[key];
    adaptedPlanets[key] = {
      division: "D1",
      body: key,
      rashi: p.lords.rashi,
      degree_in_sign: ((p.longitude % 30) + 30) % 30,
      longitude: p.longitude,
      whole_sign_house: p.house,
      is_vargottama: false,
      shashtiamsa_deity: null,
    };
  }
  return {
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
  };
}

export function classifyDoshaStatus(dosha: DoshaAssessmentPayload): DoshaClassificationBadge {
  if (dosha.is_effective) {
    return {
      status: "active",
      label: dosha.severity === "full" ? "ACTIVE · FULL" : "ACTIVE · PARTIAL",
      className: "border-[#7C241D] bg-[#FAF0EE] text-[#7C241D]",
    };
  }
  if (dosha.is_present) {
    return {
      status: "cancelled",
      label: "CANCELLED (BHANGA)",
      className: "border-[#9A6B26] bg-[#FAF3E3] text-[#9A6B26]",
    };
  }
  return {
    status: "absent",
    label: "ABSENT",
    className: "border-[#2D6A4F] bg-[#EDF5F0] text-[#2D6A4F]",
  };
}

export function extractDoshaList(
  payload: DoshasAndVulnerabilitiesPayload,
): DoshaAssessmentPayload[] {
  return [
    payload.kaal_sarp,
    payload.pitru,
    payload.shrapit,
    payload.guru_chandal,
    payload.kemadruma,
  ];
}

export function extractVulnerabilityList(
  payload: DoshasAndVulnerabilitiesPayload,
): VulnerabilityPointPayload[] {
  return [
    payload.vulnerability_64th_navamsha_lagna,
    payload.vulnerability_64th_navamsha_moon,
    payload.vulnerability_22nd_drekkana_lagna,
    payload.vulnerability_22nd_drekkana_moon,
  ];
}

export function formatFunctionalNatureLabel(raw: string): string {
  switch (raw.toLowerCase()) {
    case "yogakaraka":
      return "Yogakaraka";
    case "functional_benefic":
      return "Functional Benefic";
    case "functional_malefic":
      return "Functional Malefic";
    case "maraka":
      return "Maraka";
    case "badhaka":
      return "Badhaka";
    case "chaya_graha":
      return "Chaya Graha";
    case "neutral":
      return "Neutral";
    default:
      return raw.replace(/_/g, " ");
  }
}

export function buildDefaultVarshaphalRequest(
  profile: Pick<ProfileResponse, "id" | "birth_date">,
): VarshaphalRequestPayload {
  return {
    profile_id: profile.id,
    varsha_year: computeActiveTajikaYear(profile.birth_date),
    varsha_latitude: null,
    varsha_longitude: null,
    iana_timezone: null,
    ayanamsa: "lahiri",
    node_type: "mean",
  };
}

export function buildDefaultPrashnaRequest(
  profile: Pick<ProfileResponse, "latitude" | "longitude" | "iana_timezone"> | null,
): PrashnaRequestPayload {
  return {
    local_date: null,
    local_time: null,
    latitude: profile ? profile.latitude : 28.6139,
    longitude: profile ? profile.longitude : 77.209,
    iana_timezone: profile ? profile.iana_timezone : "Asia/Kolkata",
    dst_ambiguity_policy: "raise",
    ayanamsa: "krishnamurti",
    node_type: "mean",
    kp_horary_number: 108,
  };
}

export function buildDefaultDoshasRemediesRequest(
  profileId: string,
): DoshasAndRemediesRequestPayload {
  return {
    profile_id: profileId,
    ayanamsa: "lahiri",
    node_type: "mean",
    node_dignity_rule: "taurus_scorpio_exaltation",
  };
}

export function generateRandomKpHorarySeed(): number {
  return Math.floor(Math.random() * 249) + 1;
}
