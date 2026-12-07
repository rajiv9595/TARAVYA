import type { DstAmbiguityPolicy } from "@/types/taravya";
import type {
  AyanamsaOption,
  ChartResponseRaw,
  NakshatraMetaPayload,
  NodeTypeOption,
  VedicPlanetKey,
} from "@/types/vedic";
import type { WesternAspectTypeOption } from "@/types/multi-system";

export type GocharAnchorMode = "moon" | "lagna";

export interface TransitSnapshotRequestPayload {
  profile_id: string;
  transit_date: string | null;
  transit_time: string | null;
  iana_timezone: string | null;
  latitude: number | null;
  longitude: number | null;
  dst_ambiguity_policy: DstAmbiguityPolicy;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  include_western_aspects: boolean;
}

export interface TransitPlanetAssessmentPayload {
  body: VedicPlanetKey;
  longitude: number;
  speed_longitude: number;
  is_retrograde: boolean;
  rashi: number;
  degree_in_sign: number;
  nakshatra: NakshatraMetaPayload;
  pada: number;
  kakshya_number: number;
  kakshya_lord: string;
  house_from_natal_moon: number;
  house_from_natal_lagna: number;
  gochar_favorable_from_moon: boolean;
  vedha_house: number | null;
  is_vedha_obstructed: boolean;
  vedha_obstructed_by: VedicPlanetKey[];
  is_vipareeta_vedha: boolean;
  vipareeta_vedha_by: VedicPlanetKey[];
  net_favorable_from_moon: boolean;
  natal_bav_bindus: number | null;
  kakshya_bindu: boolean | null;
  natal_sav_bindus: number;
}

export interface SadeSatiStatusPayload {
  is_active: boolean;
  phase: "rising_12th" | "peak_1st" | "setting_2nd" | "none";
  saturn_house_from_moon: number;
}

export interface DhaiyaStatusPayload {
  is_active: boolean;
  dhaiya_type: "kantaka_4th" | "ashtama_8th" | "none";
  saturn_house_from_moon: number;
}

export interface TarabalaStatusPayload {
  transit_moon_nakshatra: NakshatraMetaPayload;
  natal_moon_nakshatra: NakshatraMetaPayload;
  tara_number: number;
  tara_name: string;
  is_favorable: boolean;
}

export interface ChandrabalaStatusPayload {
  house_from_natal_moon: number;
  is_ashtama_chandra: boolean;
  is_favorable: boolean;
}

export interface TransitGrahaAspectPayload {
  transiting_body: VedicPlanetKey;
  target_name: string;
  aspect_house_distance: number;
  transiting_rashi: number;
  target_rashi: number;
}

export interface TransitWesternAspectPayload {
  body_a: string;
  body_b: string;
  aspect_type: WesternAspectTypeOption;
  exact_angle_deg: number;
  separation_deg: number;
  orb_deg: number;
  phase: "applying" | "separating" | "exact";
}

export interface TransitSnapshotPayload {
  engine_version: string;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  transit_utc: string;
  transit_jd_ut: number;
  transit_location: {
    latitude: number;
    longitude: number;
    elevation_m: number;
  };
  natal_lagna_rashi: number;
  natal_moon_rashi: number;
  planets: Record<VedicPlanetKey, TransitPlanetAssessmentPayload>;
  sade_sati: SadeSatiStatusPayload;
  dhaiya: DhaiyaStatusPayload;
  tarabala: TarabalaStatusPayload;
  chandrabala: ChandrabalaStatusPayload;
  vedic_aspects: TransitGrahaAspectPayload[];
  western_aspects: TransitWesternAspectPayload[];
}

export interface TransitSnapshotEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: TransitSnapshotPayload;
}

export interface TransitEventsRequestPayload {
  start_date: string;
  end_date: string;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  bodies: VedicPlanetKey[];
  include_rashi_ingress: boolean;
  include_nakshatra_ingress: boolean;
  include_retrograde_stations: boolean;
}

export type TransitEventType =
  | "rashi_ingress"
  | "nakshatra_ingress"
  | "station_retrograde"
  | "station_direct";

export interface TransitEventPayload {
  event_type: TransitEventType;
  body: VedicPlanetKey;
  event_jd_ut: number;
  event_utc: string;
  longitude_deg: number;
  is_retrograde_crossing: boolean;
  from_sign: number | null;
  to_sign: number | null;
  from_nakshatra_number: number | null;
  from_nakshatra_name: string | null;
  to_nakshatra_number: number | null;
  to_nakshatra_name: string | null;
}

export interface TransitEventsPayload {
  engine_version: string;
  ayanamsa: AyanamsaOption;
  node_type: NodeTypeOption;
  start_utc: string;
  end_utc: string;
  events: TransitEventPayload[];
}

export interface TransitEventsEnvelope extends Omit<ChartResponseRaw, "payload"> {
  payload: TransitEventsPayload;
}
