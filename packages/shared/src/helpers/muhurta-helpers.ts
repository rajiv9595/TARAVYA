import type {
  BalaTrayaSummaryPayload,
  BhadraVasaLocation,
  DoorFacingDirection,
  DoshaBhangaEntryPayload,
  HouseEntryType,
  MethodologyId,
  MuhurtaEventType,
  MuhurtaKundliSnapshotPayload,
  MuhurtaSearchMode,
  MuhurtaSearchRequestPayload,
  MuhurtaStrictnessMode,
  MuhurtaVerdict,
  MuhurtaWindowPayload,
  PatrikaChartStyle,
  PatrikaPdfRequestPayload,
  PatrikaScript,
  PriestTier,
  PrimaryPartnerRole,
} from "../types/muhurta.ts";
import type {
  AyanamsaOption,
  VargaChartPayload,
  VargaPositionPayload,
  VedicPlanetKey,
  VedicPlanetStatePayload,
} from "../types/vedic.ts";
import { VEDIC_PLANET_ORDER } from "./vedic-helpers.ts";

export const MAX_MUHURTA_SEARCH_DAYS = 60;
export const DEFAULT_MUHURTA_SEARCH_DAYS = 14;
export const DEFAULT_MIN_WINDOW_MINUTES = 10;

export interface MuhurtaEventMeta {
  event_type: MuhurtaEventType;
  title: string;
  sanskrit_name: string;
  short_label: string;
  description: string;
  focus_houses: readonly number[];
  supports_secondary_partner: boolean;
}

export const MUHURTA_EVENTS_META: readonly MuhurtaEventMeta[] = [
  {
    event_type: "new_vehicle",
    title: "New Vehicle Purchase",
    sanskrit_name: "Vahana Kraya",
    short_label: "Vehicle",
    description:
      "4th house & Venus karaka purity with movable/swift nakshatras and Agni/Mrityu/Chora Panchaka exclusion.",
    focus_houses: [4],
    supports_secondary_partner: false,
  },
  {
    event_type: "griha_pravesh",
    title: "Housewarming Ceremony",
    sanskrit_name: "Griha Pravesh",
    short_label: "Griha Pravesh",
    description:
      "Fixed/dual Lagna stability, Dhruva/Mridu nakshatras, and strict Chaturmas, Kharmas & Moudhya exclusion.",
    focus_houses: [4],
    supports_secondary_partner: true,
  },
  {
    event_type: "land_property",
    title: "Land & Property Purchase",
    sanskrit_name: "Bhumi Kraya",
    short_label: "Land / Bhoomi",
    description:
      "4th & 11th house gains anchored by Mars and stable Sthira (fixed) Lagnas free of Raja/Agni/Mrityu Panchaka.",
    focus_houses: [4, 11],
    supports_secondary_partner: true,
  },
  {
    event_type: "business_opening",
    title: "Business Opening & Trade",
    sanskrit_name: "Vyapara Arambha",
    short_label: "Business",
    description:
      "10th & 11th karma/labha emphasis with 11th-over-12th planetary dominance and Mercury/Jupiter Hora alignment.",
    focus_houses: [10, 11],
    supports_secondary_partner: true,
  },
  {
    event_type: "gold_jewelry",
    title: "Gold & Precious Purchase",
    sanskrit_name: "Suvarna Kraya",
    short_label: "Gold / Suvarna",
    description:
      "2nd & 11th wealth houses, Pushya/Swati/Hasta/Rohini nakshatras, and Jupiter/Venus Hora purity.",
    focus_houses: [2, 11],
    supports_secondary_partner: false,
  },
  {
    event_type: "marriage",
    title: "Sacred Marriage Union",
    sanskrit_name: "Vivaha",
    short_label: "Marriage",
    description:
      "Joint Bride & Groom Tarabala/Chandrabala, Shuddha Saptama (7th house purity), and strict Moudhya/Bhrigu Shatka checks.",
    focus_houses: [7],
    supports_secondary_partner: true,
  },
  {
    event_type: "general_auspicious",
    title: "General Auspicious Action",
    sanskrit_name: "Shubha Karya",
    short_label: "General Shubha",
    description:
      "Balanced 6-layer Panchanga, Lagna Shuddhi, Mahadosha exclusion, and Abhijit/Pushkara micro-boosters for any sacred beginning.",
    focus_houses: [1, 9, 10],
    supports_secondary_partner: true,
  },
] as const;

export const MUHURTA_VERDICT_STYLES: Record<
  MuhurtaVerdict,
  {
    label: string;
    shortLabel: string;
    badgeBg: string;
    badgeBorder: string;
    badgeText: string;
    accentHex: string;
  }
> = {
  most_favourable: {
    label: "Most Favourable (Sumuhurtam)",
    shortLabel: "Sumuhurtam",
    badgeBg: "#EDF6F0",
    badgeBorder: "#9A6B26",
    badgeText: "#1F6E4A",
    accentHex: "#1F6E4A",
  },
  favourable: {
    label: "Favourable",
    shortLabel: "Favourable",
    badgeBg: "#F2F7F3",
    badgeBorder: "#4B7F5E",
    badgeText: "#2F6F4E",
    accentHex: "#2F6F4E",
  },
  caution: {
    label: "Caution (Madhyama)",
    shortLabel: "Caution",
    badgeBg: "#FDF6E7",
    badgeBorder: "#9A6B26",
    badgeText: "#8C5A12",
    accentHex: "#9A6B26",
  },
  not_considerable: {
    label: "Not Considerable (Varjya)",
    shortLabel: "Avoid",
    badgeBg: "#FAF0EE",
    badgeBorder: "#7C241D",
    badgeText: "#7C241D",
    accentHex: "#7C241D",
  },
};

export const PRIEST_TIER_STYLES: Record<
  PriestTier,
  {
    label: string;
    shortLabel: string;
    subtitle: string;
    badgeBg: string;
    badgeBorder: string;
    badgeText: string;
  }
> = {
  uttama: {
    label: "Uttama Sumuhurtam",
    shortLabel: "Uttama",
    subtitle: "Best Classical Alignment",
    badgeBg: "#EDF6F0",
    badgeBorder: "#9A6B26",
    badgeText: "#1F6E4A",
  },
  shubha: {
    label: "Shubha Sumuhurtam",
    shortLabel: "Shubha",
    subtitle: "Good & Approved",
    badgeBg: "#F2F7F3",
    badgeBorder: "#4B7F5E",
    badgeText: "#2F6F4E",
  },
};

export interface PatrikaScriptCopy {
  script: PatrikaScript;
  label: string;
  nativeLabel: string;
  invocation: string;
  title: string;
  subtitle: string;
  downloadLabel: string;
  uttamaSeal: string;
  shubhaSeal: string;
  avoidSeal: string;
}

export const PATRIKA_SCRIPT_COPY: Record<PatrikaScript, PatrikaScriptCopy> = {
  en: {
    script: "en",
    label: "English",
    nativeLabel: "English",
    invocation: "Sri Ganesaya Namah",
    title: "Sumuhurtam Patrika",
    subtitle: "Six-Layer Vedic Electional Certificate",
    downloadLabel: "Download Patrika (English)",
    uttamaSeal: "Uttama Sumuhurtam",
    shubhaSeal: "Shubha Sumuhurtam",
    avoidSeal: "Varjya (Avoid)",
  },
  te: {
    script: "te",
    label: "Telugu",
    nativeLabel: "తెలుగు",
    invocation: "శ్రీ గణేశాయ నమః",
    title: "శుభ ముహూర్త పత్రిక",
    subtitle: "షడ్-స్తర వేద జ్యోతిష ముహూర్త నిర్ధారణ",
    downloadLabel: "పత్రిక డౌన్‌లోడ్ (తెలుగు)",
    uttamaSeal: "ఉత్తమ సుముహూర్తం",
    shubhaSeal: "శుభ ముహూర్తం",
    avoidSeal: "వర్జ్య కాలం",
  },
  hi: {
    script: "hi",
    label: "Hindi",
    nativeLabel: "हिन्दी",
    invocation: "श्री गणेशाय नमः",
    title: "शुभ मुहूर्त पत्रिका",
    subtitle: "षड्-स्तरीय वैदिक ज्योतिष मुहूर्त निर्णय",
    downloadLabel: "पत्रिका डाउनलोड (हिन्दी)",
    uttamaSeal: "उत्तम सुमुहूर्त",
    shubhaSeal: "शुभ मुहूर्त",
    avoidSeal: "वर्ज्य काल",
  },
  sa: {
    script: "sa",
    label: "Sanskrit",
    nativeLabel: "संस्कृतम्",
    invocation: "श्री गणेशाय नमः",
    title: "शुभ मुहूर्त पत्रिका",
    subtitle: "षड्वर्ग ज्योतिषशास्त्र मुहूर्त निर्णयः",
    downloadLabel: "पत्रिका (संस्कृतम्)",
    uttamaSeal: "उत्तम सुमुहूर्तः",
    shubhaSeal: "शुभ मुहूर्तः",
    avoidSeal: "वर्ज्य कालः",
  },
};

export function resolveWindowPriestTier(
  slot: Pick<MuhurtaWindowPayload, "priest_tier" | "verdict">,
): PriestTier {
  if (slot.priest_tier === "uttama" || slot.priest_tier === "shubha") {
    return slot.priest_tier;
  }
  return slot.verdict === "most_favourable" ? "uttama" : "shubha";
}

export function getWindowHighlights(slot: MuhurtaWindowPayload): string[] {
  if (slot.auspicious_highlights && slot.auspicious_highlights.length > 0) {
    return slot.auspicious_highlights.slice(0, 4);
  }
  const l2 = slot.scorecard.layer_2_panchanga;
  const l4 = slot.scorecard.layer_4_lagna;
  const items: string[] = [
    `${l2.nakshatra_name} Nakshatra · ${capitalizeWord(l2.paksha)} ${l2.tithi_name}`,
  ];
  if (l4.eighth_house_planets.length === 0) {
    items.push("Empty 8th House (Ashtama Shuddhi)");
  }
  for (const label of [...l2.special_yogas, ...slot.boosters]) {
    if (items.length >= 4) {
      break;
    }
    if (!items.includes(label)) {
      items.push(label);
    }
  }
  return items.slice(0, 4);
}

export const PATRIKA_SCRIPT_OPTIONS: readonly {
  value: PatrikaScript;
  label: string;
  nativeLabel: string;
}[] = [
  { value: "en", label: "English", nativeLabel: "English" },
  { value: "te", label: "Telugu", nativeLabel: "తెలుగు" },
  { value: "hi", label: "Hindi", nativeLabel: "हिन्दी" },
  { value: "sa", label: "Sanskrit", nativeLabel: "संस्कृतम्" },
] as const;

export function getMuhurtaEventMeta(eventType: MuhurtaEventType): MuhurtaEventMeta {
  const found = MUHURTA_EVENTS_META.find((item) => item.event_type === eventType);
  return found ?? MUHURTA_EVENTS_META[MUHURTA_EVENTS_META.length - 1];
}

function addDaysToIsoDate(isoDate: string, daysToAdd: number): string {
  const [yStr, mStr, dStr] = isoDate.split("-");
  const y = Number(yStr);
  const m = Number(mStr);
  const d = Number(dStr);
  if (!Number.isInteger(y) || !Number.isInteger(m) || !Number.isInteger(d)) {
    return isoDate;
  }
  const utc = new Date(Date.UTC(y, m - 1, d + daysToAdd));
  return utc.toISOString().slice(0, 10);
}

export function buildDefaultMuhurtaRequest(params?: {
  event_type?: MuhurtaEventType;
  profile_id?: string | null;
  secondary_profile_id?: string | null;
  from_date?: string;
  to_date?: string;
  days?: number;
  latitude?: number | null;
  longitude?: number | null;
  iana_timezone?: string | null;
  location_name?: string | null;
  ayanamsa?: AyanamsaOption;
  daytime_only?: boolean;
  include_caution_windows?: boolean;
  include_rejected_windows?: boolean;
  primary_partner_role?: PrimaryPartnerRole;
  strictness_mode?: MuhurtaStrictnessMode;
  methodology_id?: MethodologyId;
  house_entry_type?: HouseEntryType;
  door_facing?: DoorFacingDirection | null;
  mode?: MuhurtaSearchMode;
}): MuhurtaSearchRequestPayload {
  const mode = params?.mode ?? "find_best";
  const fromDate = params?.from_date ?? new Date().toISOString().slice(0, 10);
  const spanDays = Math.max(
    1,
    Math.min(MAX_MUHURTA_SEARCH_DAYS, Math.trunc(params?.days ?? DEFAULT_MUHURTA_SEARCH_DAYS)),
  );
  const toDate = mode === "check_date" ? fromDate : (params?.to_date ?? addDaysToIsoDate(fromDate, spanDays - 1));
  const methodologyId = params?.methodology_id ?? "telugu_amanta_purohita_v1";

  return {
    event_type: params?.event_type ?? "general_auspicious",
    from_date: fromDate,
    to_date: toDate,
    profile_id: params?.profile_id ?? null,
    secondary_profile_id: params?.secondary_profile_id ?? null,
    latitude: params?.latitude ?? null,
    longitude: params?.longitude ?? null,
    iana_timezone: params?.iana_timezone ?? null,
    location_name: params?.location_name ?? null,
    ayanamsa: params?.ayanamsa ?? "lahiri",
    daytime_only: params?.daytime_only ?? false,
    min_window_minutes: DEFAULT_MIN_WINDOW_MINUTES,
    include_caution_windows: params?.include_caution_windows ?? true,
    include_rejected_windows: params?.include_rejected_windows ?? false,
    primary_partner_role: params?.primary_partner_role ?? "bride",
    strictness_mode:
      params?.strictness_mode ??
      (methodologyId === "telugu_amanta_conservative_v1" ? "strict_purohita" : "standard"),
    methodology_id: methodologyId,
    house_entry_type: params?.house_entry_type ?? "nutan",
    door_facing: params?.door_facing ?? null,
    mode,
  };
}

export function buildPatrikaPdfRequestFromWindow(params: {
  slot: Pick<MuhurtaWindowPayload, "start_utc" | "end_utc">;
  searchRequest: Pick<
    MuhurtaSearchRequestPayload,
    | "event_type"
    | "profile_id"
    | "secondary_profile_id"
    | "latitude"
    | "longitude"
    | "iana_timezone"
    | "location_name"
    | "ayanamsa"
    | "primary_partner_role"
    | "strictness_mode"
    | "methodology_id"
    | "house_entry_type"
    | "door_facing"
  >;
  script?: PatrikaScript;
  chart_style?: PatrikaChartStyle;
}): PatrikaPdfRequestPayload {
  const methodologyId = params.searchRequest.methodology_id ?? "telugu_amanta_purohita_v1";
  return {
    event_type: params.searchRequest.event_type,
    start_utc: params.slot.start_utc,
    end_utc: params.slot.end_utc,
    profile_id: params.searchRequest.profile_id ?? null,
    secondary_profile_id: params.searchRequest.secondary_profile_id ?? null,
    latitude: params.searchRequest.latitude ?? null,
    longitude: params.searchRequest.longitude ?? null,
    iana_timezone: params.searchRequest.iana_timezone ?? null,
    location_name: params.searchRequest.location_name ?? null,
    ayanamsa: params.searchRequest.ayanamsa ?? "lahiri",
    script: params.script ?? "en",
    chart_style: params.chart_style ?? "south",
    primary_partner_role: params.searchRequest.primary_partner_role ?? "bride",
    strictness_mode:
      params.searchRequest.strictness_mode ??
      (methodologyId === "telugu_amanta_conservative_v1" ? "strict_purohita" : "standard"),
    methodology_id: methodologyId,
    house_entry_type: params.searchRequest.house_entry_type ?? "nutan",
    door_facing: params.searchRequest.door_facing ?? null,
  };
}

export function formatTarabalaParyayaBadge(paryaya?: number | null): string | null {
  if (paryaya === 1) {
    return "1st Paryaya (Strict)";
  }
  if (paryaya === 2) {
    return "2nd Paryaya";
  }
  if (paryaya === 3) {
    return "3rd Paryaya";
  }
  return null;
}

export function formatBhadraVasaLabel(vasa?: BhadraVasaLocation): string | null {
  if (vasa === "mrityuloka") {
    return "Mrityuloka Bhadra (Earth - Fatal)";
  }
  if (vasa === "swarga") {
    return "Swarga Bhadra (Heaven)";
  }
  if (vasa === "patala") {
    return "Patala Bhadra (Nether)";
  }
  return null;
}

export function summarizeBalaTraya(balaTraya?: BalaTrayaSummaryPayload | null): string[] {
  if (!balaTraya) {
    return [];
  }
  const lines: string[] = [...balaTraya.notes];
  if (lines.length === 0) {
    if (balaTraya.guru_bala_partner && balaTraya.guru_bala_house !== null) {
      lines.push(
        `Guru Bala (${balaTraya.guru_bala_partner}): H${balaTraya.guru_bala_house} (${balaTraya.guru_bala_status ?? "moderate"})`,
      );
    }
    if (balaTraya.surya_bala_partner && balaTraya.surya_bala_house !== null) {
      lines.push(
        `Surya Bala (${balaTraya.surya_bala_partner}): H${balaTraya.surya_bala_house} (${balaTraya.surya_bala_status ?? "moderate"})`,
      );
    }
  }
  return lines;
}

export function summarizeDoshaBhangas(
  entries?: readonly DoshaBhangaEntryPayload[] | null,
): string[] {
  if (!entries || entries.length === 0) {
    return [];
  }
  return entries.map((item) => `${item.rule_name}: ${item.mitigated_issue}`);
}

export interface MuhurtaM6ProofItem {
  key: string;
  label: string;
  value: string;
  status: "good" | "caution" | "rejected" | "info";
}

function capitalizeWord(word: string): string {
  return word.length > 0 ? word[0].toUpperCase() + word.slice(1) : word;
}

export function summarizeM6AuditProofs(
  win: MuhurtaWindowPayload,
  opts?: {
    strictness_mode?: MuhurtaStrictnessMode;
    house_entry_type?: HouseEntryType;
    door_facing?: DoorFacingDirection | null;
  },
): MuhurtaM6ProofItem[] {
  const items: MuhurtaM6ProofItem[] = [];
  const l1 = win.scorecard.layer_1_macro;
  const l2 = win.scorecard.layer_2_panchanga;
  const l4 = win.scorecard.layer_4_lagna;

  if (win.is_abhijit_fallback) {
    items.push({
      key: "abhijit_fallback",
      label: "Abhijit Fallback",
      value: "Universal Solar-Midday Window",
      status: "caution",
    });
  }

  if (l2.abujha_muhurta) {
    items.push({
      key: "abujha_muhurta",
      label: "Abujha Muhurta",
      value: l2.abujha_muhurta,
      status: "good",
    });
  }

  if (opts?.strictness_mode === "strict_purohita") {
    items.push({
      key: "strictness_mode",
      label: "Audit Standard",
      value: "Strict Purohita",
      status: "info",
    });
  }

  if (l1.simhastha_guru) {
    const blocked = l1.fatal_reasons.some((reason) => /simhastha/i.test(reason));
    items.push({
      key: "simhastha_guru",
      label: "Simhastha Guru",
      value: blocked ? "Jupiter in Leo (Blocked)" : "Jupiter in Leo",
      status: blocked ? "rejected" : "caution",
    });
  }

  if (l1.vivaha_masa_tier && l1.vivaha_masa_tier !== "not_applicable") {
    const statusMap = {
      uttama: "good",
      madhyama: "caution",
      prohibited: "rejected",
    } as const;
    items.push({
      key: "vivaha_masa",
      label: "Vivaha Masa",
      value: capitalizeWord(l1.vivaha_masa_tier),
      status: statusMap[l1.vivaha_masa_tier],
    });
  }

  if (l1.karaka_health_ok === false || (l1.karaka_health_notes && l1.karaka_health_notes.length > 0)) {
    items.push({
      key: "karaka_health",
      label: "Karaka Strength",
      value: l1.karaka_health_notes?.[0] ?? (l1.karaka_health_ok === false ? "Weak / Afflicted" : "Shuddha"),
      status: l1.karaka_health_ok === false ? "caution" : "good",
    });
  }

  if (l2.kalasha_chakra_ok !== undefined && l2.kalasha_chakra_ok !== null) {
    items.push({
      key: "kalasha_chakra",
      label: "Kalasha Chakra",
      value: `${l2.kalasha_chakra_count ?? "—"} (${l2.kalasha_chakra_ok ? "Shuddha" : "Visha/Rikta"})`,
      status: l2.kalasha_chakra_ok ? "good" : "rejected",
    });
  }

  if (l2.bhumi_shayana_active || l2.bhumi_shayana_sankranti_caution) {
    items.push({
      key: "bhumi_shayana",
      label: "Bhumi Shayana",
      value: l2.bhumi_shayana_active ? "Earth Sleeping (Blocked)" : "Post-Sankranti Caution",
      status: l2.bhumi_shayana_active ? "rejected" : "caution",
    });
  }

  if (l2.latta_planets && l2.latta_planets.length > 0) {
    items.push({
      key: "latta_dosha",
      label: "Latta Dosha",
      value: `${l2.has_malefic_latta ? "Malefic" : "Benefic"} (${l2.latta_planets.map(capitalizeWord).join(", ")})`,
      status: l2.has_malefic_latta ? "rejected" : "caution",
    });
  }

  if (l2.agnivasa) {
    const agniLabel =
      l2.agnivasa === "prithvi"
        ? "Prithvi (Shuddha)"
        : `${capitalizeWord(l2.agnivasa)}${l2.agnivasa_exempted_by_shastra ? " (Exempted)" : ""}`;
    items.push({
      key: "agnivasa",
      label: "Agnivasa",
      value: agniLabel,
      status: l2.agnivasa === "prithvi" ? "good" : l2.agnivasa_exempted_by_shastra ? "info" : "caution",
    });
  }

  if (l4.lagna_lord) {
    const lordLabel = `${capitalizeWord(l4.lagna_lord)} H${l4.lagna_lord_house ?? "?"}`;
    const stateLabel = l4.lagna_lord_weak
      ? l4.lagna_lord_neecha_bhanga
        ? `${lordLabel} (Neecha Bhanga)`
        : `${lordLabel} (Dusthana/Weak)`
      : `${lordLabel} (Strong)`;
    items.push({
      key: "lagna_lord",
      label: "Lagna Lord",
      value: stateLabel,
      status: l4.lagna_lord_weak ? (l4.lagna_lord_neecha_bhanga ? "info" : "caution") : "good",
    });
  }

  if (l4.door_facing_alignment && l4.door_facing_alignment !== "not_applicable") {
    items.push({
      key: "door_facing",
      label: "Door Facing",
      value: l4.door_facing_note ?? (l4.door_facing_alignment === "aligned" ? "Aligned" : "Mismatch"),
      status:
        l4.door_facing_alignment === "aligned"
          ? "good"
          : opts?.strictness_mode === "strict_purohita"
            ? "rejected"
            : "caution",
    });
  }

  const houseAlerts: string[] = [];
  if (l4.fourth_house_malefics && l4.fourth_house_malefics.length > 0) {
    houseAlerts.push(`H4: ${l4.fourth_house_malefics.join(", ")}`);
  }
  if (l4.seventh_house_moon_malefics && l4.seventh_house_moon_malefics.length > 0) {
    houseAlerts.push(`Moon H7: ${l4.seventh_house_moon_malefics.join(", ")}`);
  }
  if (l4.second_house_malefics && l4.second_house_malefics.length > 0) {
    houseAlerts.push(`H2: ${l4.second_house_malefics.join(", ")}`);
  }
  if (l4.twelfth_house_malefics && l4.twelfth_house_malefics.length > 0) {
    houseAlerts.push(`H12: ${l4.twelfth_house_malefics.join(", ")}`);
  }
  if (houseAlerts.length > 0) {
    items.push({
      key: "house_purity",
      label: "House Purity",
      value: houseAlerts.join(" · "),
      status: "caution",
    });
  }

  return items;
}

export function formatMuhurtaDuration(durationMinutes: number): string {
  if (!Number.isFinite(durationMinutes) || durationMinutes < 0) {
    return "—";
  }
  const rounded = Math.round(durationMinutes);
  const hours = Math.floor(rounded / 60);
  const mins = rounded % 60;
  if (hours <= 0) {
    return `${mins}m`;
  }
  if (mins === 0) {
    return `${hours}h`;
  }
  return `${hours}h ${mins}m`;
}

export function formatMuhurtaLocalTimeRange(
  slot: Pick<MuhurtaWindowPayload, "start_local_iso" | "end_local_iso">,
): string {
  const extractHm = (iso: string): string => {
    const match = /T(\d{2}:\d{2})/.exec(iso);
    return match ? match[1] : iso;
  };
  return `${extractHm(slot.start_local_iso)} - ${extractHm(slot.end_local_iso)}`;
}

/**
 * Adapt a Muhurta slot midpoint Kundli snapshot into the canonical `VargaChartPayload`
 * + `basePlanets` structure consumed by Web `VedicChartSvg` and Mobile `NativeVedicChart`.
 */
export function buildMuhurtaVargaAdapter(snapshot: MuhurtaKundliSnapshotPayload): {
  varga: VargaChartPayload;
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
} {
  const emptyWar = {
    in_war: false,
    opponent: null,
    is_winner: null,
    separation_deg: null,
  };

  const adaptedPlanets = {} as Record<VedicPlanetKey, VargaPositionPayload>;
  const basePlanets = {} as Record<VedicPlanetKey, VedicPlanetStatePayload>;

  for (const key of VEDIC_PLANET_ORDER) {
    const snap = snapshot.planets.find((item) => item.body === key);
    const rashi = snap?.rashi ?? snapshot.d1_lagna_rashi;
    const degreeInSign = snap?.degree_in_sign ?? 0;
    const longitude = ((rashi - 1) * 30 + degreeInSign) % 360;
    const house = snap?.whole_sign_house ?? 1;
    const isRetrograde = key === "rahu" || key === "ketu" ? false : Boolean(snap?.is_retrograde);
    const isCombust = Boolean(snap?.is_combust);

    adaptedPlanets[key] = {
      division: "D1",
      body: key,
      rashi,
      degree_in_sign: degreeInSign,
      longitude,
      whole_sign_house: house,
      is_vargottama: false,
      shashtiamsa_deity: null,
    };

    basePlanets[key] = {
      body: key,
      longitude,
      latitude: 0,
      speed_longitude: isRetrograde ? -0.1 : 0.1,
      rashi,
      degree_in_sign: degreeInSign,
      nakshatra: {
        number: 1,
        name: snap?.nakshatra_name ?? "",
        lord: "ketu",
        gana: "",
        nadi: "",
        yoni_animal: "",
        yoni_gender: "",
      },
      pada: snap?.pada ?? 1,
      nakshatra_elapsed_fraction: 0,
      whole_sign_house: house,
      bhava_chalit_house: house,
      motion_state: isRetrograde ? "retrograde" : "direct",
      is_retrograde: isRetrograde,
      is_combust: isCombust,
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
        rashi: snapshot.d1_lagna_rashi,
        degree_in_sign: ((snapshot.d1_lagna_longitude % 30) + 30) % 30,
        longitude: snapshot.d1_lagna_longitude,
        whole_sign_house: 1,
        is_vargottama: snapshot.d1_lagna_rashi === snapshot.d9_lagna_rashi,
        shashtiamsa_deity: null,
      },
      planets: adaptedPlanets,
    },
    basePlanets,
  };
}
