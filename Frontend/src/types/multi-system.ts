import type { components } from "@/types/api.generated";
import type {
  AyanamsaOption,
  ChartResponseRaw,
  DashaYearLengthOption,
  HouseSystemOption,
  NakshatraMetaPayload,
  NodeTypeOption,
  SunriseConventionOption,
  VedicPlanetKey,
} from "@/types/vedic";

export type KPNodeAgentRuleOption = components["schemas"]["KPNodeAgentRule"];
export type CharaKarakaSchemeOption = components["schemas"]["CharaKarakaScheme"];
export type CharaDashaRuleOption = components["schemas"]["CharaDashaRule"];
export type DualLordRuleOption = components["schemas"]["DualLordRule"];
export type ArudhaExceptionRuleOption = components["schemas"]["ArudhaExceptionRule"];
export type NumerologySystemOption = components["schemas"]["NumerologySystem"];
export type VowelRuleOption = components["schemas"]["VowelRule"];
export type WesternAspectTypeOption = components["schemas"]["WesternAspectType"];

export type KPChartRequestPayload = Omit<
  components["schemas"]["KPChartRequest"],
  "ayanamsa"
> & {
  ayanamsa: AyanamsaOption;
};

export type JaiminiChartRequestPayload = Omit<
  components["schemas"]["JaiminiChartRequest"],
  "ayanamsa"
> & {
  ayanamsa: AyanamsaOption;
};

export type WesternChartRequestPayload = components["schemas"]["WesternChartRequest"];
export type NumerologyChartRequestPayload = components["schemas"]["NumerologyChartRequest"];

// ============================================================================
// KP (Krishnamurti Paddhati) Payloads
// ============================================================================

export interface KPLordsPayload {
  longitude: number;
  division_249_number: number;
  rashi: number;
  sign_lord: VedicPlanetKey;
  nakshatra: NakshatraMetaPayload;
  star_lord: VedicPlanetKey;
  sub_lord: VedicPlanetKey;
  sub_sub_lord: VedicPlanetKey;
  division_start_deg: number;
  division_end_deg: number;
}

export interface KPCuspPayload {
  house_number: number;
  longitude: number;
  lords: KPLordsPayload;
}

export interface KPPlanetPayload {
  body: VedicPlanetKey;
  longitude: number;
  latitude: number;
  speed_longitude: number;
  is_retrograde: boolean;
  house: number;
  lords: KPLordsPayload;
}

export interface KPHouseSignificatorsPayload {
  house_number: number;
  cusp_lord: VedicPlanetKey;
  occupants: VedicPlanetKey[];
  level_a: VedicPlanetKey[];
  level_b: VedicPlanetKey[];
  level_c: VedicPlanetKey[];
  level_d: VedicPlanetKey[];
  all_significators: VedicPlanetKey[];
}

export interface KPPlanetSignificatorsPayload {
  body: VedicPlanetKey;
  direct_houses: number[];
  agent_for_planets: VedicPlanetKey[];
  combined_houses: number[];
}

export interface KPRulingPlanetsPayload {
  vara: string;
  day_lord: VedicPlanetKey;
  lagna_lords: KPLordsPayload;
  moon_lords: KPLordsPayload;
  ordered_ruling_planets: VedicPlanetKey[];
}

export interface KPChartPayload {
  engine_version: string;
  ayanamsa_deg: number;
  cusps: KPCuspPayload[];
  planets: Record<VedicPlanetKey, KPPlanetPayload>;
  significators: {
    node_agent_rule: KPNodeAgentRuleOption;
    by_house: Record<string, KPHouseSignificatorsPayload>;
    by_planet: Record<VedicPlanetKey, KPPlanetSignificatorsPayload>;
  };
  ruling_planets: KPRulingPlanetsPayload;
}

export interface KPChartEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: KPChartPayload;
}

// ============================================================================
// Jaimini Sutras Payloads
// ============================================================================

export interface CharaKarakaEntryPayload {
  role: string;
  body: VedicPlanetKey;
  rashi: number;
  raw_degree_in_sign: number;
  effective_degree: number;
}

export interface CharaKarakasPayload {
  scheme: CharaKarakaSchemeOption;
  entries: CharaKarakaEntryPayload[];
  by_role: Record<string, CharaKarakaEntryPayload>;
  by_planet: Record<string, CharaKarakaEntryPayload>;
  atmakaraka: VedicPlanetKey;
  karakamsha_rashi: number;
}

export interface ArudhaPadaEntryPayload {
  house_number: number;
  code: string;
  base_rashi: number;
  lord_used: VedicPlanetKey;
  lord_rashi: number;
  raw_rashi: number;
  pada_rashi: number;
  exception_applied: boolean;
}

export interface ArudhaPadasPayload {
  dual_lord_rule: DualLordRuleOption;
  exception_rule: ArudhaExceptionRuleOption;
  padas: Record<string, ArudhaPadaEntryPayload>;
  arudha_lagna: ArudhaPadaEntryPayload;
  upapada_lagna: ArudhaPadaEntryPayload;
}

export interface CharaDashaPeriodPayload {
  level: number;
  rashi: number;
  lord_used: VedicPlanetKey;
  duration_years: number;
  start_jd_ut: number;
  end_jd_ut: number;
  start_utc: string;
  end_utc: string;
  sub_periods: CharaDashaPeriodPayload[];
}

export interface CharaDashaTimelinePayload {
  rule: CharaDashaRuleOption;
  year_length: DashaYearLengthOption;
  lagna_rashi: number;
  is_forward_from_lagna: boolean;
  mahadashas: CharaDashaPeriodPayload[];
}

export interface ArgalaEntryPayload {
  category: string;
  argala_house: number;
  argala_rashi: number;
  argala_planets: VedicPlanetKey[];
  virodhargala_house: number;
  virodhargala_rashi: number;
  virodhargala_planets: VedicPlanetKey[];
  is_active: boolean;
  is_obstructed: boolean;
}

export interface JaiminiChartPayload {
  engine_version: string;
  ayanamsa_deg: number;
  lagna_longitude: number;
  lagna_rashi: number;
  planet_longitudes: Record<VedicPlanetKey, number>;
  planet_rashis: Record<VedicPlanetKey, number>;
  chara_karakas: CharaKarakasPayload;
  arudha_padas: ArudhaPadasPayload;
  chara_dasha: CharaDashaTimelinePayload;
  rashi_drishti: Record<string, number[]>;
  argala_from_lagna: ArgalaEntryPayload[];
  argala_from_karakamsha: ArgalaEntryPayload[];
}

export interface JaiminiChartEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: JaiminiChartPayload;
}

// ============================================================================
// Western Tropical Payloads
// ============================================================================

export type WesternSignKey =
  | "aries"
  | "taurus"
  | "gemini"
  | "cancer"
  | "leo"
  | "virgo"
  | "libra"
  | "scorpio"
  | "sagittarius"
  | "capricorn"
  | "aquarius"
  | "pisces";

export type WesternBodyKey =
  | "sun"
  | "moon"
  | "mercury"
  | "venus"
  | "mars"
  | "jupiter"
  | "saturn"
  | "uranus"
  | "neptune"
  | "pluto"
  | "chiron"
  | "rahu"
  | "ketu";

export type WesternAspectBodyKey = WesternBodyKey | "ascendant" | "midheaven";
export type WesternElement = "fire" | "earth" | "air" | "water";
export type WesternModality = "cardinal" | "fixed" | "mutable";
export type AspectPhaseOption = "applying" | "exact" | "separating";

export interface WesternHousesPayload {
  house_system: HouseSystemOption;
  ayanamsa: "tropical";
  cusps: number[];
  ascendant: number;
  midheaven: number;
  armc: number;
  vertex: number;
  equatorial_ascendant: number;
}

export interface WesternPositionPayload {
  body: WesternBodyKey;
  longitude: number;
  latitude: number;
  distance_au: number;
  speed_longitude: number;
  is_retrograde: boolean;
  ayanamsa: "tropical";
}

export interface WesternPlanetStatePayload {
  body: WesternBodyKey;
  position: WesternPositionPayload;
  sign: WesternSignKey;
  degree_in_sign: number;
  house: number;
  element: WesternElement;
  modality: WesternModality;
}

export interface WesternAspectPayload {
  body_a: WesternAspectBodyKey;
  body_b: WesternAspectBodyKey;
  aspect_type: WesternAspectTypeOption;
  exact_angle_deg: number;
  separation_deg: number;
  orb_deg: number;
  phase: AspectPhaseOption;
}

export interface WesternChartPayload {
  engine_version: string;
  config: {
    house_system: HouseSystemOption;
    node_type: NodeTypeOption;
    include_minor_aspects: boolean;
    include_chiron: boolean;
    include_lunar_nodes: boolean;
    include_angles_in_aspects: boolean;
    aspect_orbs: Record<WesternAspectTypeOption, number>;
  };
  houses: WesternHousesPayload;
  ascendant_sign: WesternSignKey;
  midheaven_sign: WesternSignKey;
  planets: Partial<Record<WesternBodyKey, WesternPlanetStatePayload>>;
  aspects: WesternAspectPayload[];
  element_counts: Record<WesternElement, number>;
  modality_counts: Record<WesternModality, number>;
}

export interface WesternChartEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: WesternChartPayload;
}

// ============================================================================
// Numerology Payloads
// ============================================================================

export interface NumerologyNumberPair {
  compound: number;
  reduced: number;
}

export interface NumerologyChartPayload {
  config: {
    system: NumerologySystemOption;
    vowel_rule: VowelRuleOption;
    preserve_master_numbers: boolean;
  };
  config_fingerprint: string;
  normalized_name: string;
  birth_date: string;
  target_date: string;
  birth_number: NumerologyNumberPair;
  life_path: NumerologyNumberPair;
  expression_number: NumerologyNumberPair;
  soul_urge: NumerologyNumberPair;
  personality_number: NumerologyNumberPair;
  personal_year: NumerologyNumberPair;
  personal_month: NumerologyNumberPair;
  personal_day: NumerologyNumberPair;
}

export interface NumerologyChartEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: NumerologyChartPayload;
}

export type AnySystemConfigReference = {
  ayanamsa?: AyanamsaOption;
  sunrise_convention?: SunriseConventionOption;
};
