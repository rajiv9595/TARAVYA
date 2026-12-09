import type { AyanamsaOption, VedicPlanetKey } from "./vedic.ts";

export type MuhurtaEventType =
  | "new_vehicle"
  | "griha_pravesh"
  | "land_property"
  | "business_opening"
  | "gold_jewelry"
  | "marriage"
  | "general_auspicious";

export type MuhurtaVerdict =
  | "most_favourable"
  | "favourable"
  | "caution"
  | "not_considerable";

export type NakshatraNature =
  | "dhruva"
  | "chara"
  | "kshipra"
  | "mridu"
  | "mishra"
  | "ugra"
  | "tikshna";

export type TithiClass = "nanda" | "bhadra" | "jaya" | "rikta" | "purna" | "amavasya";

export type PatrikaScript = "en" | "te" | "hi" | "sa";

export type PatrikaChartStyle = "north" | "south";

export type PrimaryPartnerRole = "bride" | "groom";

export type BhadraVasaLocation = "none" | "swarga" | "patala" | "mrityuloka";

export type MuhurtaStrictnessMode = "standard" | "strict_purohita";

export type MethodologyId =
  | "legacy_v1_7"
  | "telugu_amanta_purohita_v1"
  | "telugu_amanta_conservative_v1";

export type MuhurtaSearchMode = "find_best" | "check_date";

export type MuhurtaDateVerdict = "good_date" | "avoid_date";

export type PriestTier = "uttama" | "shubha";

export interface MethodologyStampPayload {
  methodology_id: MethodologyId;
  methodology_version: string;
  calendar_system: string;
  ayanamsa: string;
  observer_latitude: number;
  observer_longitude: number;
  observer_timezone: string;
  engine_version: string;
}

export type HouseEntryType = "nutan" | "jeerna";

export type DoorFacingDirection = "east" | "south" | "west" | "north";

export type VivahaMasaTier = "uttama" | "madhyama" | "prohibited" | "not_applicable";

export type AgnivasaLocation = "prithvi" | "akasha" | "patala";

export type DoorFacingAlignment = "aligned" | "mismatch" | "not_applicable";

export interface BalaTrayaSummaryPayload {
  guru_bala_partner: string | null;
  guru_bala_house: number | null;
  guru_bala_status: "good" | "moderate" | "weak" | null;
  surya_bala_partner: string | null;
  surya_bala_house: number | null;
  surya_bala_status: "good" | "moderate" | "weak" | null;
  chandra_bala_ok: boolean;
  notes: string[];
}

export interface DoshaBhangaEntryPayload {
  code: string;
  rule_name: string;
  mitigated_issue: string;
  reason: string;
}

export interface MuhurtaSearchRequestPayload {
  event_type: MuhurtaEventType;
  from_date: string;
  to_date: string;
  profile_id?: string | null;
  secondary_profile_id?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  iana_timezone?: string | null;
  location_name?: string | null;
  ayanamsa?: AyanamsaOption;
  daytime_only?: boolean;
  min_window_minutes?: number;
  include_caution_windows?: boolean;
  include_rejected_windows?: boolean;
  primary_partner_role?: PrimaryPartnerRole;
  strictness_mode?: MuhurtaStrictnessMode;
  methodology_id?: MethodologyId;
  house_entry_type?: HouseEntryType;
  door_facing?: DoorFacingDirection | null;
  mode?: MuhurtaSearchMode;
}

export interface PatrikaPdfRequestPayload {
  event_type: MuhurtaEventType;
  start_utc: string;
  end_utc: string;
  profile_id?: string | null;
  secondary_profile_id?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  iana_timezone?: string | null;
  location_name?: string | null;
  ayanamsa?: AyanamsaOption;
  script?: PatrikaScript;
  chart_style?: PatrikaChartStyle;
  primary_partner_role?: PrimaryPartnerRole;
  strictness_mode?: MuhurtaStrictnessMode;
  methodology_id?: MethodologyId;
  house_entry_type?: HouseEntryType;
  door_facing?: DoorFacingDirection | null;
}

export interface MacroCalendarAuditPayload {
  amanta_masa: string;
  purnimanta_masa: string;
  sun_rashi: number;
  is_adhika_masa: boolean;
  is_kharmas: boolean;
  is_chaturmas: boolean;
  is_pitru_paksha: boolean;
  guru_moudhya: boolean;
  shukra_moudhya: boolean;
  guru_sun_distance_deg: number;
  shukra_sun_distance_deg: number;
  active_flags: string[];
  fatal_reasons: string[];
  caution_reasons: string[];
  guru_balatva?: boolean;
  guru_vriddhatva?: boolean;
  shukra_balatva?: boolean;
  shukra_vriddhatva?: boolean;
  eclipse_blackout?: boolean;
  eclipse_nakshatra_taint?: boolean;
  masa_shunya_tithi?: boolean;
  masa_shunya_nakshatra?: boolean;
  simhastha_guru?: boolean;
  vivaha_masa_tier?: VivahaMasaTier;
  griha_pravesh_masa_ok?: boolean | null;
  uttara_dakshinayana_ok?: boolean | null;
  karaka_health_ok?: boolean;
  karaka_health_notes?: string[];
}

export interface PanchangaShuddhiAuditPayload {
  vara: string;
  vara_name: string;
  vara_number: number;
  tithi_number: number;
  tithi_name: string;
  paksha: string;
  tithi_class: TithiClass;
  nakshatra_number: number;
  nakshatra_name: string;
  nakshatra_nature: NakshatraNature;
  yoga_number: number;
  yoga_name: string;
  karana_name: string;
  special_yogas: string[];
  fatal_reasons: string[];
  caution_reasons: string[];
  bhadra_vasa?: BhadraVasaLocation;
  is_dagdha_yoga?: boolean;
  is_visha_yoga?: boolean;
  is_avama_tithi?: boolean;
  is_yugadi_manvadi?: boolean;
  is_dhanishta_panchaka?: boolean;
  kalasha_chakra_count?: number | null;
  kalasha_chakra_ok?: boolean | null;
  bhumi_shayana_active?: boolean;
  bhumi_shayana_sankranti_caution?: boolean;
  latta_planets?: string[];
  has_malefic_latta?: boolean;
  abujha_muhurta?: string | null;
  agnivasa?: AgnivasaLocation;
  agnivasa_exempted_by_shastra?: boolean;
}

export interface PartnerCompatibilityAuditPayload {
  label: string;
  natal_moon_nakshatra_number: number;
  natal_moon_rashi: number;
  natal_lagna_rashi: number;
  tara_number: number;
  tara_name: string;
  tara_status: "good" | "caution" | "rejected";
  moon_house_from_natal_moon: number;
  chandrabala_status: "good" | "neutral" | "caution" | "rejected";
  is_ashtama_lagna_from_natal_lagna: boolean;
  is_ashtama_lagna_from_natal_moon: boolean;
  fatal_reasons: string[];
  caution_reasons: string[];
  tarabala_paryaya?: number;
  guru_bala_house?: number | null;
  guru_bala_status?: "good" | "moderate" | "weak" | null;
  surya_bala_house?: number | null;
  surya_bala_status?: "good" | "moderate" | "weak" | null;
}

export interface PanchakaRahitaAuditPayload {
  tithi_number: number;
  weekday_number: number;
  nakshatra_number: number;
  lagna_rashi_number: number;
  total: number;
  remainder: number;
  label: string;
  is_clean: boolean;
  is_banned_for_event: boolean;
}

export interface LagnaShuddhiAuditPayload {
  lagna_rashi: number;
  lagna_modality: string;
  d9_lagna_rashi: number;
  eighth_house_planets: VedicPlanetKey[];
  seventh_house_planets: VedicPlanetKey[];
  kendra_benefics: VedicPlanetKey[];
  trikona_benefics: VedicPlanetKey[];
  house_11_count: number;
  house_12_count: number;
  panchaka_rahita: PanchakaRahitaAuditPayload;
  fatal_reasons: string[];
  caution_reasons: string[];
  strength_notes: string[];
  masa_shunya_lagna?: boolean;
  lagna_tyajya_band?: string | null;
  udayasta_shuddhi_ok?: boolean;
  udayasta_note?: string | null;
  lagna_lord?: VedicPlanetKey | null;
  lagna_lord_house?: number | null;
  lagna_lord_weak?: boolean;
  lagna_lord_neecha_bhanga?: boolean;
  fourth_house_malefics?: VedicPlanetKey[];
  seventh_house_moon_malefics?: VedicPlanetKey[];
  twelfth_house_malefics?: VedicPlanetKey[];
  tenth_house_malefics?: VedicPlanetKey[];
  second_house_malefics?: VedicPlanetKey[];
  door_facing_alignment?: DoorFacingAlignment;
  door_facing_note?: string | null;
}

export interface MahadoshaAuditPayload {
  kartari_dosha: boolean;
  kuja_ashtama: boolean;
  bhrigu_shatka: boolean;
  shad_ashta_chandra: boolean;
  sagraha_chandra: boolean;
  moon_gandanta: boolean;
  lagna_gandanta: boolean;
  sankranti_overlap: boolean;
  kunavamsha: boolean;
  detected_doshas: string[];
  grahanotpata_dosha?: boolean;
  krura_samyuta?: boolean;
  papashadvarga?: boolean;
  papashadvarga_count?: number;
  mahapata_dosha?: boolean;
  ekargala_dosha?: boolean;
  udayasta_dosha?: boolean;
  sankranti_16_ghati?: boolean;
  tithi_gandanta?: boolean;
  lagna_tyajya?: boolean;
  mahadosha_flags?: string[];
}

export interface PushkaraNavamshaInfoPayload {
  is_active: boolean;
  d1_sign: number;
  d9_sign: number | null;
  arc_start_deg: number | null;
  arc_end_deg: number | null;
}

export interface PushkaraBhagaInfoPayload {
  is_active: boolean;
  exact_deg: number | null;
  start_utc: string | null;
  end_utc: string | null;
}

export interface MicroTimingBoostersPayload {
  pushkara_navamsha: PushkaraNavamshaInfoPayload;
  pushkara_bhaga: PushkaraBhagaInfoPayload;
  abhijit_overlap: boolean;
  abhijit_avoided_wednesday: boolean;
  choghadiya_name: string;
  choghadiya_quality: "auspicious" | "neutral" | "inauspicious";
  hora_lord: VedicPlanetKey;
  hora_aligned: boolean;
  booster_labels: string[];
}

export interface MuhurtaPlanetSnapshotPayload {
  body: VedicPlanetKey;
  rashi: number;
  whole_sign_house: number;
  degree_in_sign: number;
  nakshatra_name: string;
  pada: number;
  is_retrograde: boolean;
  is_combust: boolean;
}

export interface MuhurtaKundliSnapshotPayload {
  midpoint_utc: string;
  ayanamsa_deg: number;
  d1_lagna_rashi: number;
  d1_lagna_longitude: number;
  d9_lagna_rashi: number;
  planets: MuhurtaPlanetSnapshotPayload[];
}

export interface MuhurtaScorecardPayload {
  layer_1_macro: MacroCalendarAuditPayload;
  layer_2_panchanga: PanchangaShuddhiAuditPayload;
  layer_3_compatibility: PartnerCompatibilityAuditPayload[];
  layer_4_lagna: LagnaShuddhiAuditPayload;
  layer_5_mahadosha: MahadoshaAuditPayload;
  layer_6_boosters: MicroTimingBoostersPayload;
  bala_traya?: BalaTrayaSummaryPayload | null;
  dosha_bhangas?: DoshaBhangaEntryPayload[];
}

export interface MuhurtaWindowPayload {
  start_utc: string;
  end_utc: string;
  start_local_iso: string;
  end_local_iso: string;
  local_date: string;
  duration_minutes: number;
  period: "day" | "night";
  verdict: MuhurtaVerdict;
  score: number;
  lagna_rashi: number;
  lagna_start_deg_in_sign: number;
  lagna_end_deg_in_sign: number;
  d9_lagna_rashi: number;
  panchaka_rahita: PanchakaRahitaAuditPayload;
  pushkara_navamsha: PushkaraNavamshaInfoPayload;
  pushkara_bhaga: PushkaraBhagaInfoPayload;
  cautions: string[];
  disqualifiers: string[];
  boosters: string[];
  scorecard: MuhurtaScorecardPayload;
  kundli_snapshot: MuhurtaKundliSnapshotPayload;
  tarabala_paryaya?: number | null;
  bala_traya?: BalaTrayaSummaryPayload | null;
  bhadra_vasa?: BhadraVasaLocation;
  special_yogas?: string[];
  mahadosha_flags?: string[];
  dosha_bhangas?: DoshaBhangaEntryPayload[];
  is_abhijit_fallback?: boolean;
  gulika_kalam_overlap?: boolean;
  applied_rule_provenance_ids?: string[];
  conflict_resolutions?: string[];
  priest_tier?: PriestTier | null;
  auspicious_highlights?: string[];
  curated_rank?: number | null;
}

export interface MuhurtaDailyOverviewPayload {
  local_date: string;
  best_verdict: MuhurtaVerdict;
  window_count: number;
  most_favourable_count: number;
  favourable_count: number;
  caution_count: number;
  vara: string;
  vara_name: string;
  tithi_number: number;
  tithi_name: string;
  paksha: string;
  nakshatra_number: number;
  nakshatra_name: string;
  yoga_name: string;
  karana_name: string;
  macro_flags: string[];
  top_reasons: string[];
}

export interface MuhurtaSearchSummaryPayload {
  total_days: number;
  total_windows: number;
  most_favourable_windows: number;
  favourable_windows: number;
  caution_windows: number;
  not_considerable_windows: number;
  most_favourable_days: number;
  favourable_days: number;
  caution_days: number;
  not_considerable_days: number;
}

export interface MuhurtaDateRangePayload {
  from_date: string;
  to_date: string;
  total_days: number;
}

export interface MuhurtaLocationPayload {
  name: string | null;
  latitude: number;
  longitude: number;
  iana_timezone: string;
}

export interface MuhurtaNativeSummaryPayload {
  profile_id: string;
  name: string;
  janma_rashi: string;
  janma_nakshatra: string;
}

export interface MuhurtaSearchResponsePayload {
  engine_version: string;
  cache_status: "redis_hit" | "computed";
  etag: string;
  computed_at: string;
  event_type: MuhurtaEventType;
  event_title: string;
  sanskrit_name: string;
  mode?: MuhurtaSearchMode;
  date_verdict?: MuhurtaDateVerdict | null;
  avoid_reasons_plain?: string[];
  nearest_good_window?: MuhurtaWindowPayload | null;
  curated_windows?: MuhurtaWindowPayload[];
  strictness_mode?: MuhurtaStrictnessMode;
  methodology_id?: MethodologyId;
  methodology_version?: string;
  calendar_system?: string;
  methodology_stamp?: MethodologyStampPayload | null;
  house_entry_type?: HouseEntryType;
  door_facing?: DoorFacingDirection | null;
  date_range: MuhurtaDateRangePayload;
  location: MuhurtaLocationPayload;
  primary_profile: MuhurtaNativeSummaryPayload | null;
  secondary_profile: MuhurtaNativeSummaryPayload | null;
  summary: MuhurtaSearchSummaryPayload;
  daily_overview: MuhurtaDailyOverviewPayload[];
  windows: MuhurtaWindowPayload[];
}

export interface MuhurtaPatrikaPdfDownloadResult {
  blob: Blob;
  filename: string;
  contentType: string;
}
