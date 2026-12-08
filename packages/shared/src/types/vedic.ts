export type AyanamsaOption =
  | "lahiri"
  | "lahiri_icrc"
  | "lahiri_1940"
  | "lahiri_vp285"
  | "krishnamurti"
  | "krishnamurti_vp291"
  | "raman"
  | "fagan_bradley"
  | "yukteshwar"
  | "true_citra"
  | "true_revati";

export type HouseSystemOption =
  | "whole_sign"
  | "placidus"
  | "equal"
  | "porphyry"
  | "koch"
  | "campanus"
  | "regiomontanus"
  | "vehlow_equal";

export type NodeTypeOption = "mean" | "true";

export type SunriseConventionOption =
  | "hindu_geometric"
  | "center_no_refraction"
  | "center_with_refraction"
  | "apparent_upper_limb";

export type BhavaChalitSystemOption =
  | "sripati"
  | "equal_midpoint"
  | "placidus_cusp_start";

export type HoraRuleOption = "parashari" | "parivritti_cyclic";

export type DashaYearLengthOption =
  | "gregorian_365_2425"
  | "julian_365_25"
  | "savana_360";

export type CheshtaBalaMethodOption = "bphs_seegrochha" | "speed_ratio";
export type AbdaMasaRuleOption = "solar_sankranti" | "ahargana_360";
export type NodeDignityRuleOption =
  | "taurus_scorpio_exaltation"
  | "gemini_sagittarius_exaltation"
  | "none";
export type CombustionRuleOption = "parashari_surya_siddhanta";
export type ShodhanaRuleOption = "bphs_strict";

export interface VedicChartRequestPayload {
  profile_id: string;
  ayanamsa: AyanamsaOption;
  house_system: HouseSystemOption;
  node_type: NodeTypeOption;
  sunrise_convention: SunriseConventionOption;
  bhava_system: BhavaChalitSystemOption;
  hora_rule: HoraRuleOption;
  dasha_year_length: DashaYearLengthOption;
  cheshta_bala_method: CheshtaBalaMethodOption;
  abda_masa_rule: AbdaMasaRuleOption;
  node_dignity_rule: NodeDignityRuleOption;
  combustion_rule: CombustionRuleOption;
  shodhana_rule: ShodhanaRuleOption;
  vimshottari_max_level: number;
  include_house_2_manglik: boolean;
  manglik_from_moon: boolean;
  manglik_from_venus: boolean;
  manglik_apply_cancellations: boolean;
  graha_yuddha_orb_deg: number;
}

export interface ChartResponseRaw {
  chart_type: string;
  engine_version: string;
  ayanamsa: string;
  house_system: string;
  node_type: string;
  rule_fingerprint: string;
  cache_status: "redis_hit" | "postgres_hit" | "computed";
  etag: string;
  computed_at: string;
  snapshot_id?: string | null;
  birth_profile_id?: string | null;
  payload: Record<string, unknown>;
}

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

export interface TimeWindowPayload {
  start_jd_ut: number;
  end_jd_ut: number;
  start_utc: string;
  end_utc: string;
}

export interface AbhijitMuhurtaWindowPayload extends TimeWindowPayload {
  is_avoided_on_wednesday: boolean;
}

export interface DurmuhurtaWindowPayload extends TimeWindowPayload {
  period: "day" | "night";
  muhurta_index: number;
}

export interface NakshatraMuhurtaWindowPayload extends TimeWindowPayload {
  nakshatra_number: number;
  nakshatra_name: string;
  ghatika_start: number;
  ghatika_end: number;
}

export interface PanchangLimbSpanPayload extends TimeWindowPayload {
  index_number: number;
  name: string;
  subtitle: string | null;
}

export interface ChoghadiyaWindowPayload extends TimeWindowPayload {
  index: number;
  period: "day" | "night";
  name: string;
  quality: "auspicious" | "neutral" | "inauspicious";
}

export interface HoraWindowPayload extends TimeWindowPayload {
  hora_index: number;
  period: "day" | "night";
  lord: VedicPlanetKey;
}

export interface LunarCalendarInfoPayload {
  amanta_masa: string;
  purnimanta_masa: string;
  is_adhika_masa: boolean;
  ayana: "Uttarayana" | "Dakshinayana";
  ritu: string;
  sun_rashi: number;
  moon_rashi: number;
  shaka_samvat: number;
  vikram_samvat: number;
  samvatsara: string;
}

export interface PanchangAlmanacPayload {
  next_sunrise_utc: string;
  moonrise_utc: string | null;
  moonset_utc: string | null;
  dinamana_seconds: number;
  ratrimana_seconds: number;
  tithi_window: PanchangLimbSpanPayload;
  next_tithi_window: PanchangLimbSpanPayload | null;
  nakshatra_window: PanchangLimbSpanPayload;
  next_nakshatra_window: PanchangLimbSpanPayload | null;
  yoga_window: PanchangLimbSpanPayload;
  next_yoga_window: PanchangLimbSpanPayload | null;
  karana_window: PanchangLimbSpanPayload;
  next_karana_window: PanchangLimbSpanPayload | null;
  rahu_kalam: TimeWindowPayload;
  yamagandam: TimeWindowPayload;
  gulika_kalam: TimeWindowPayload;
  abhijit_muhurta: AbhijitMuhurtaWindowPayload;
  durmuhurtam: DurmuhurtaWindowPayload[];
  brahma_muhurta: TimeWindowPayload;
  pradosh_kalam: TimeWindowPayload;
  nishita_muhurta: TimeWindowPayload;
  godhuli_muhurta: TimeWindowPayload;
  varjyam: NakshatraMuhurtaWindowPayload[];
  amrit_kalam: NakshatraMuhurtaWindowPayload[];
  choghadiyas: ChoghadiyaWindowPayload[];
  horas: HoraWindowPayload[];
  lunar_calendar: LunarCalendarInfoPayload;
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
  almanac?: PanchangAlmanacPayload | null;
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
