import type { components } from "@/types/api.generated";

export type AyanamsaOption = Exclude<components["schemas"]["Ayanamsa"], "tropical">;
export type HouseSystemOption = components["schemas"]["HouseSystem"];
export type NodeTypeOption = components["schemas"]["NodeType"];
export type SunriseConventionOption = components["schemas"]["SunriseConvention"];
export type BhavaChalitSystemOption = components["schemas"]["BhavaChalitSystem"];
export type HoraRuleOption = components["schemas"]["HoraRule"];
export type DashaYearLengthOption = components["schemas"]["DashaYearLength"];
export type CheshtaBalaMethodOption = components["schemas"]["CheshtaBalaMethod"];
export type AbdaMasaRuleOption = components["schemas"]["AbdaMasaRule"];
export type NodeDignityRuleOption = components["schemas"]["NodeDignityRule"];

export type VedicChartRequestPayload = Omit<
  components["schemas"]["VedicChartRequest"],
  "ayanamsa"
> & {
  ayanamsa: AyanamsaOption;
};

export type ChartResponseRaw = components["schemas"]["ChartResponse"];

export type VedicPlanetKey =
  | "sun"
  | "moon"
  | "mars"
  | "mercury"
  | "jupiter"
  | "venus"
  | "saturn"
  | "rahu"
  | "ketu";

export type ClassicalPlanetKey =
  | "sun"
  | "moon"
  | "mars"
  | "mercury"
  | "jupiter"
  | "venus"
  | "saturn";

export type VargaDivisionKey =
  | "D1"
  | "D2"
  | "D3"
  | "D4"
  | "D7"
  | "D9"
  | "D10"
  | "D12"
  | "D16"
  | "D20"
  | "D24"
  | "D27"
  | "D30"
  | "D40"
  | "D45"
  | "D60";

export interface NakshatraMetaPayload {
  number: number;
  name: string;
  lord: VedicPlanetKey;
  gana: string;
  nadi: string;
  yoni_animal: string;
  yoni_gender: string;
}

export interface PlanetaryWarStatePayload {
  in_war: boolean;
  opponent: VedicPlanetKey | null;
  is_winner: boolean | null;
  separation_deg: number | null;
}

export interface VedicPlanetStatePayload {
  body: VedicPlanetKey;
  longitude: number;
  latitude: number;
  speed_longitude: number;
  rashi: number;
  degree_in_sign: number;
  nakshatra: NakshatraMetaPayload;
  pada: number;
  nakshatra_elapsed_fraction: number;
  whole_sign_house: number;
  bhava_chalit_house: number;
  motion_state: "direct" | "retrograde" | "stationary";
  is_retrograde: boolean;
  is_combust: boolean;
  sun_distance_deg: number | null;
  combustion_orb_deg: number | null;
  war_state: PlanetaryWarStatePayload;
}

export interface PlanetDignityPayload {
  body: VedicPlanetKey;
  rashi: number;
  degree_in_sign: number;
  sign_lord: VedicPlanetKey;
  dignity: string;
  natural_relation: number | null;
  temporary_relation: number | null;
  compound_relation: string | null;
  is_exalted: boolean;
  is_debilitated: boolean;
  is_moolatrikona: boolean;
  is_own_sign: boolean;
}

export interface BhavaBoundariesPayload {
  system: string;
  madhyas: number[];
  sandhi_starts: number[];
  sandhi_ends: number[];
}

export interface ShashtiamsaDeityPayload {
  number: number;
  name: string;
  is_benefic: boolean;
}

export interface VargaPositionPayload {
  division: VargaDivisionKey;
  body: VedicPlanetKey | null;
  rashi: number;
  degree_in_sign: number;
  longitude: number;
  whole_sign_house: number;
  is_vargottama: boolean;
  shashtiamsa_deity: ShashtiamsaDeityPayload | null;
}

export interface VargaChartPayload {
  division: VargaDivisionKey;
  lagna: VargaPositionPayload;
  planets: Record<VedicPlanetKey, VargaPositionPayload>;
}

export interface TithiInfoPayload {
  number: number;
  name: string;
  paksha: "shukla" | "krishna";
  elapsed_percent: number;
  remaining_percent: number;
}

export interface YogaInfoPayload {
  number: number;
  name: string;
  elapsed_percent: number;
  remaining_percent: number;
}

export interface KaranaInfoPayload {
  half_tithi_number: number;
  name: string;
  is_fixed: boolean;
  elapsed_percent: number;
}

export interface PanchangPayload {
  sunrise_jd_ut: number;
  sunset_jd_ut: number;
  next_sunrise_jd_ut: number;
  sunrise_utc: string;
  sunset_utc: string;
  is_daytime: boolean;
  vara: string;
  vara_lord: ClassicalPlanetKey;
  hora_index: number;
  hora_lord: ClassicalPlanetKey;
  tithi: TithiInfoPayload;
  nakshatra: NakshatraMetaPayload;
  nakshatra_pada: number;
  nakshatra_elapsed_percent: number;
  yoga: YogaInfoPayload;
  karana: KaranaInfoPayload;
}

export interface VimshottariPeriodPayload {
  level: number;
  lord: VedicPlanetKey;
  start_jd_ut: number;
  end_jd_ut: number;
  start_utc: string;
  end_utc: string;
  duration_days: number;
  sub_periods: VimshottariPeriodPayload[];
}

export interface VimshottariTimelinePayload {
  year_length: string;
  moon_nakshatra_number: number;
  moon_nakshatra_name: string;
  birth_dasha_lord: VedicPlanetKey;
  balance_at_birth_years: number;
  mahadashas: VimshottariPeriodPayload[];
}

export interface BhinnaAshtakavargaPayload {
  target: ClassicalPlanetKey | null;
  matrix_8x12: Record<string, number[]>;
  bindus_by_sign: number[];
  total_bindus: number;
  trikona_reduced: number[];
  ekadhipatya_reduced: number[];
  rashi_pinda: number;
  graha_pinda: number;
  shodhya_pinda: number;
}

export interface AshtakavargaPayload {
  shodhana_rule: string;
  planet_bavs: Record<ClassicalPlanetKey, BhinnaAshtakavargaPayload>;
  lagna_bav: BhinnaAshtakavargaPayload;
  sav_by_sign: number[];
  sav_total: number;
  sav_trikona_reduced: number[];
  sav_ekadhipatya_reduced: number[];
}

export interface SthanaBalaBreakdownPayload {
  uchcha: number;
  saptavargaja: number;
  ojhayugma: number;
  kendradi: number;
  drekkana: number;
  total: number;
}

export interface KalaBalaBreakdownPayload {
  nathonnata: number;
  paksha: number;
  tribhaga: number;
  abda: number;
  masa: number;
  vara: number;
  hora: number;
  ayana: number;
  yuddha: number;
  total: number;
}

export interface PlanetShadbalaPayload {
  body: ClassicalPlanetKey;
  sthana: SthanaBalaBreakdownPayload;
  dig: number;
  kala: KalaBalaBreakdownPayload;
  cheshta: number;
  naisargika: number;
  drik: number;
  total_virupas: number;
  total_rupas: number;
  required_rupas: number;
  meets_minimum: boolean;
  ishta_phala: number;
  kashta_phala: number;
}

export interface ShadbalaPayload {
  cheshta_method: string;
  abda_masa_rule: string;
  abda_lord: ClassicalPlanetKey;
  masa_lord: ClassicalPlanetKey;
  planets: Record<ClassicalPlanetKey, PlanetShadbalaPayload>;
}

export interface DetectedYogaPayload {
  code: string;
  name: string;
  category: string;
  is_benefic: boolean;
  planets: VedicPlanetKey[];
  description: string;
  notes: string[];
}

export interface VedicChartPayload {
  engine_version: string;
  ayanamsa_deg: number;
  lagna_longitude: number;
  lagna_rashi: number;
  bhava_boundaries: BhavaBoundariesPayload;
  planets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
  dignities: Record<VedicPlanetKey, PlanetDignityPayload>;
  vargas: Record<VargaDivisionKey, VargaChartPayload>;
  panchang: PanchangPayload;
  vimshottari: VimshottariTimelinePayload;
  ashtakavarga: AshtakavargaPayload;
  shadbala: ShadbalaPayload;
  yogas: DetectedYogaPayload[];
}

export interface VedicChartEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: VedicChartPayload;
}
