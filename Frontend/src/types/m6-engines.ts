import type {
  KPChartPayload,
  KPCuspPayload,
  KPPlanetPayload,
  KPRulingPlanetsPayload,
} from "@/types/multi-system";
import type { DstAmbiguityPolicy } from "@/types/taravya";
import type {
  AyanamsaOption,
  BhavaBoundariesPayload,
  ChartResponseRaw,
  ClassicalPlanetKey,
  NakshatraMetaPayload,
  NodeDignityRuleOption,
  NodeTypeOption,
  PanchangPayload,
  PlanetDignityPayload,
  VargaChartPayload,
  VedicPlanetKey,
  VedicPlanetStatePayload,
  VimshottariPeriodPayload,
} from "@/types/vedic";

// ============================================================================
// 1. Tajika Varshaphal (Annual Solar Return)
// ============================================================================

export interface VarshaphalRequestPayload {
  profile_id: string;
  varsha_year: number;
  varsha_latitude?: number | null;
  varsha_longitude?: number | null;
  iana_timezone?: string | null;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
}

export interface PanchaVargiyaBalaEntryPayload {
  body: ClassicalPlanetKey;
  kshetra_bala: number;
  uchcha_bala: number;
  hadda_bala: number;
  drekkana_bala: number;
  navamsha_bala: number;
  total_biswas: number;
  hadda_lord: ClassicalPlanetKey;
}

export interface PanchadhikariPayload {
  muntha_lord: ClassicalPlanetKey;
  birth_lagna_lord: ClassicalPlanetKey;
  varsha_lagna_lord: ClassicalPlanetKey;
  tri_rashi_pati: ClassicalPlanetKey;
  din_ratri_pati: ClassicalPlanetKey;
  varsheshwar: ClassicalPlanetKey;
  varsheshwar_biswas: number;
  varsheshwar_aspects_lagna: boolean;
  varsheshwar_house_from_lagna: number;
  selection_reason: string;
}

export interface MuddaDashaEntryPayload {
  index: number;
  lord: VedicPlanetKey;
  start_jd_ut: number;
  end_jd_ut: number;
  start_utc: string;
  end_utc: string;
  duration_days: number;
  is_partial_balance: boolean;
}

export interface TajikaYogaPayload {
  yoga_type: string;
  faster_planet: ClassicalPlanetKey;
  slower_planet: ClassicalPlanetKey;
  house_distance: number;
  degree_gap_in_sign: number;
  effective_orb_deg: number;
  description: string;
}

export interface SahamEntryPayload {
  code: string;
  name: string;
  longitude: number;
  rashi: number;
  degree_in_sign: number;
  formula_used: string;
  added_30_deg_adjustment: boolean;
}

export interface VarshaphalPayload {
  engine_version: string;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  ayanamsa_deg: number;
  birth_year: number;
  varsha_year: number;
  completed_years: number;
  natal_sun_longitude: number;
  solar_return_jd_ut: number;
  solar_return_utc: string;
  next_solar_return_jd_ut: number;
  next_solar_return_utc: string;
  solar_year_duration_days: number;
  location: {
    latitude: number;
    longitude: number;
    elevation_m: number;
  };
  iana_timezone: string;
  is_daytime_return: boolean;
  varsha_lagna_longitude: number;
  varsha_lagna_rashi: number;
  muntha_rashi: number;
  muntha_house_from_varsha_lagna: number;
  planets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
  dignities: Record<VedicPlanetKey, PlanetDignityPayload>;
  panchavargiya_bala: Record<ClassicalPlanetKey, PanchaVargiyaBalaEntryPayload>;
  panchadhikari: PanchadhikariPayload;
  mudda_dasha: MuddaDashaEntryPayload[];
  tajika_yogas: TajikaYogaPayload[];
  sahams: SahamEntryPayload[];
}

export interface VarshaphalEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: VarshaphalPayload;
}

// ============================================================================
// 2. Prashna & KP 1-249 Horary
// ============================================================================

export interface PrashnaRequestPayload {
  local_date?: string | null;
  local_time?: string | null;
  latitude: number;
  longitude: number;
  iana_timezone?: string | null;
  dst_ambiguity_policy: DstAmbiguityPolicy;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  kp_horary_number?: number | null;
}

export interface PrashnaHoraryEntryPayload {
  number: number;
  start_deg: number;
  end_deg: number;
  rashi: number;
  sign_lord: VedicPlanetKey;
  nakshatra: NakshatraMetaPayload;
  star_lord: VedicPlanetKey;
  sub_lord: VedicPlanetKey;
}

export interface PrashnaKpBlockPayload {
  engine_version: string;
  ayanamsa_deg: number;
  cusps: KPCuspPayload[];
  planets: Record<VedicPlanetKey, KPPlanetPayload>;
  significators: KPChartPayload["significators"];
  ruling_planets: KPRulingPlanetsPayload;
  horary_number?: number;
  horary_entry?: PrashnaHoraryEntryPayload;
}

export interface PrashnaPayload {
  engine_version: string;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  kp_horary_number: number | null;
  localized_query: {
    local_datetime: string;
    utc_datetime: string;
    iana_timezone: string;
    utc_offset_seconds: number;
    fold: number;
    is_ambiguous: boolean;
  };
  location: {
    latitude: number;
    longitude: number;
    elevation_m: number;
  };
  ayanamsa_deg: number;
  vedic_lagna_longitude: number;
  vedic_lagna_rashi: number;
  bhava_boundaries: BhavaBoundariesPayload;
  planets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
  dignities: Record<VedicPlanetKey, PlanetDignityPayload>;
  d1: VargaChartPayload;
  d9: VargaChartPayload;
  panchang: PanchangPayload;
  active_vimshottari_chain: VimshottariPeriodPayload[];
  kp_horary: PrashnaKpBlockPayload | null;
  kp_moment: PrashnaKpBlockPayload | null;
}

export interface PrashnaEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: PrashnaPayload;
}

// ============================================================================
// 3. Doshas, Vulnerability Points & Safe Remedy Matrix
// ============================================================================

export interface DoshasAndRemediesRequestPayload {
  profile_id: string;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  node_dignity_rule: NodeDignityRuleOption;
}

export interface DoshaAssessmentPayload {
  code: string;
  name: string;
  is_present: boolean;
  severity: "none" | "partial" | "full";
  dosha_type: string | null;
  involved_planets: VedicPlanetKey[];
  triggers: string[];
  cancellation_reasons: string[];
  is_effective: boolean;
}

export interface VulnerabilityPointPayload {
  code: string;
  label: string;
  anchor: "lagna" | "moon";
  rashi: number;
  lord: VedicPlanetKey;
  occupants_in_d1: VedicPlanetKey[];
}

export interface DoshasAndVulnerabilitiesPayload {
  kaal_sarp: DoshaAssessmentPayload;
  pitru: DoshaAssessmentPayload;
  shrapit: DoshaAssessmentPayload;
  guru_chandal: DoshaAssessmentPayload;
  kemadruma: DoshaAssessmentPayload;
  vulnerability_64th_navamsha_lagna: VulnerabilityPointPayload;
  vulnerability_64th_navamsha_moon: VulnerabilityPointPayload;
  vulnerability_22nd_drekkana_lagna: VulnerabilityPointPayload;
  vulnerability_22nd_drekkana_moon: VulnerabilityPointPayload;
}

export interface FunctionalNatureEntryPayload {
  body: VedicPlanetKey;
  functional_nature: string;
  houses_owned: number[];
  occupied_house: number;
  is_yogakaraka: boolean;
  is_maraka: boolean;
  is_badhaka: boolean;
  owns_dusthana_houses: number[];
  in_dusthana: boolean;
}

export interface SpecialPointsPayload {
  yogi_avayogi: {
    yogi_point_longitude: number;
    yogi_point_rashi: number;
    yogi_point_nakshatra_name: string;
    yogi_planet: VedicPlanetKey;
    sahayogi_planet: VedicPlanetKey;
    avayogi_point_longitude: number;
    avayogi_planet: VedicPlanetKey;
  };
  bhrigu_bindu: {
    longitude: number;
    rashi: number;
    degree_in_sign: number;
    nakshatra_name: string;
  };
  indu_lagna: {
    rashi: number;
    lord: VedicPlanetKey;
    ninth_lord_from_lagna: VedicPlanetKey;
    ninth_lord_from_moon: VedicPlanetKey;
    total_kalas: number;
    steps_from_moon: number;
  };
}

export interface TrikonaGemstonePayload {
  slot: string;
  house_ruled: number;
  planet: VedicPlanetKey;
  gemstone_name: string;
  is_safe_to_recommend: boolean;
  exclusion_reasons: string[];
  recommended_alternative: string;
}

export interface PlanetRemedyEntryPayload {
  body: VedicPlanetKey;
  functional_role: string;
  gemstone_name: string;
  is_gemstone_safe: boolean;
  exclusion_reasons: string[];
  remedy_mode: string;
  mantra: string;
  daan_item: string;
  prescribed_day: string;
  behavioral_guidance: string;
}

export interface FunctionalAndRemediesPayload {
  lagna_rashi: number;
  badhaka_house: number;
  badhaka_lord: VedicPlanetKey;
  functional_table: Record<VedicPlanetKey, FunctionalNatureEntryPayload>;
  special_points: SpecialPointsPayload;
  trikona_gemstones: TrikonaGemstonePayload[];
  planet_remedies: Record<VedicPlanetKey, PlanetRemedyEntryPayload>;
}

export interface DoshasAndRemediesPayload {
  engine_version: string;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  lagna_rashi: number;
  moon_rashi: number;
  doshas_and_vulnerabilities: DoshasAndVulnerabilitiesPayload;
  functional_and_remedies: FunctionalAndRemediesPayload;
}

export interface DoshasAndRemediesEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: DoshasAndRemediesPayload;
}
