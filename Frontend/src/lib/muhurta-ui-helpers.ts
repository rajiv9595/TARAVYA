import {
  MAX_MUHURTA_SEARCH_DAYS,
  type MuhurtaM6ProofItem,
  PATRIKA_SCRIPT_COPY,
  resolveWindowPriestTier,
} from "./muhurta-helpers.ts";
import { formatLabelToken } from "./vedic-helpers.ts";
import type {
  MethodologyId,
  MuhurtaDailyOverviewPayload,
  MuhurtaEventType,
  MuhurtaSearchResponsePayload,
  MuhurtaVerdict,
  MuhurtaWindowPayload,
  PatrikaScript,
} from "../types/muhurta.ts";

export type MuhurtaSortMode = "best_first" | "chronological";

export type MuhurtaDateValidationResult =
  | { ok: true; totalDays: number }
  | { ok: false; message: string };

const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;

function parseIsoDateUtcMs(isoDate: string): number | null {
  const match = ISO_DATE_RE.exec(isoDate.trim());
  if (!match) {
    return null;
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const dt = new Date(Date.UTC(year, month - 1, day));
  if (
    dt.getUTCFullYear() !== year ||
    dt.getUTCMonth() + 1 !== month ||
    dt.getUTCDate() !== day
  ) {
    return null;
  }
  return dt.getTime();
}

export function validateMuhurtaDateRange(
  fromDate: string,
  toDate: string,
): MuhurtaDateValidationResult {
  const fromMs = parseIsoDateUtcMs(fromDate);
  if (fromMs === null) {
    return { ok: false, message: "Enter a valid start date (YYYY-MM-DD)." };
  }
  const toMs = parseIsoDateUtcMs(toDate);
  if (toMs === null) {
    return { ok: false, message: "Enter a valid end date (YYYY-MM-DD)." };
  }
  if (toMs < fromMs) {
    return { ok: false, message: "To Date must be on or after From Date." };
  }
  const totalDays = Math.round((toMs - fromMs) / 86_400_000) + 1;
  if (totalDays > MAX_MUHURTA_SEARCH_DAYS) {
    return {
      ok: false,
      message: `Muhurta search span cannot exceed ${MAX_MUHURTA_SEARCH_DAYS} days (selected ${totalDays} days).`,
    };
  }
  return { ok: true, totalDays };
}

export function computePresetToDate(fromDate: string, presetDays: number): string {
  const clamped = Math.max(1, Math.min(MAX_MUHURTA_SEARCH_DAYS, Math.trunc(presetDays)));
  const fromMs = parseIsoDateUtcMs(fromDate);
  if (fromMs === null) {
    const today = new Date();
    const target = new Date(
      Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() + clamped - 1),
    );
    return target.toISOString().slice(0, 10);
  }
  return new Date(fromMs + (clamped - 1) * 86_400_000).toISOString().slice(0, 10);
}

const VERDICT_RANK: Record<MuhurtaVerdict, number> = {
  most_favourable: 0,
  favourable: 1,
  caution: 2,
  not_considerable: 3,
};

export function sortMuhurtaWindows(
  windows: readonly MuhurtaWindowPayload[],
  mode: MuhurtaSortMode = "best_first",
): MuhurtaWindowPayload[] {
  const copy = [...windows];
  copy.sort((a, b) => {
    if (mode === "chronological") {
      return a.start_utc.localeCompare(b.start_utc);
    }
    const tierA = resolveWindowPriestTier(a) === "uttama" ? 0 : 1;
    const tierB = resolveWindowPriestTier(b) === "uttama" ? 0 : 1;
    if (tierA !== tierB) {
      return tierA - tierB;
    }
    const rankDiff = VERDICT_RANK[a.verdict] - VERDICT_RANK[b.verdict];
    if (rankDiff !== 0) {
      return rankDiff;
    }
    if (b.score !== a.score) {
      return b.score - a.score;
    }
    return a.start_utc.localeCompare(b.start_utc);
  });
  return copy;
}

export function pickCuratedWindows(
  response: Pick<MuhurtaSearchResponsePayload, "windows" | "curated_windows">,
): MuhurtaWindowPayload[] {
  if (response.curated_windows && response.curated_windows.length > 0) {
    return response.curated_windows.filter((w) => w.verdict !== "not_considerable");
  }
  const sorted = sortMuhurtaWindows(
    response.windows.filter((w) => w.verdict !== "not_considerable"),
    "best_first",
  );
  const perDay = new Map<string, number>();
  const curated: MuhurtaWindowPayload[] = [];
  for (const win of sorted) {
    const count = perDay.get(win.local_date) ?? 0;
    if (count >= 2) {
      continue;
    }
    perDay.set(win.local_date, count + 1);
    curated.push(win);
    if (curated.length >= 5) {
      break;
    }
  }
  return curated;
}

export function pickBestDefaultPatrikaWindow(
  response: Pick<
    MuhurtaSearchResponsePayload,
    "mode" | "date_verdict" | "windows" | "curated_windows"
  >,
): MuhurtaWindowPayload | null {
  if (response.mode === "check_date" && response.date_verdict === "avoid_date") {
    return null;
  }
  const curated = pickCuratedWindows(response);
  if (curated.length > 0) {
    return curated[0];
  }
  return pickTopMuhurtaWindow(response.windows);
}

export function formatTraditionLabel(methodologyId?: MethodologyId | null): string {
  switch (methodologyId) {
    case "telugu_amanta_conservative_v1":
      return "Conservative Telugu Family Custom";
    case "legacy_v1_7":
      return "Legacy v1.7 Baseline";
    default:
      return "Telugu Amanta Purohita (Default)";
  }
}

export function filterMuhurtaWindows(
  windows: readonly MuhurtaWindowPayload[],
  options: {
    selectedDate: string | null;
    verdictFilter: MuhurtaVerdict | "all";
    showRejected: boolean;
    sortMode?: MuhurtaSortMode;
  },
): MuhurtaWindowPayload[] {
  const filtered = windows.filter((item) => {
    if (!options.showRejected && item.verdict === "not_considerable") {
      return false;
    }
    if (options.selectedDate && item.local_date !== options.selectedDate) {
      return false;
    }
    if (options.verdictFilter !== "all" && item.verdict !== options.verdictFilter) {
      return false;
    }
    return true;
  });
  return sortMuhurtaWindows(filtered, options.sortMode ?? "best_first");
}

export function pickTopMuhurtaWindow(
  windows: readonly MuhurtaWindowPayload[],
): MuhurtaWindowPayload | null {
  const valid = windows.filter((w) => w.verdict !== "not_considerable");
  if (valid.length === 0) {
    return null;
  }
  return sortMuhurtaWindows(valid, "best_first")[0] ?? null;
}

export function extractDayDisqualificationDetails(
  day: MuhurtaDailyOverviewPayload,
  dayWindows: readonly MuhurtaWindowPayload[] = [],
): {
  headlineReasons: string[];
  macroFlags: string[];
  panchangaSummary: string;
} {
  const seen = new Set<string>();
  const headlineReasons: string[] = [];

  const pushUnique = (raw: string) => {
    const clean = raw.trim();
    if (!clean || seen.has(clean)) {
      return;
    }
    seen.add(clean);
    headlineReasons.push(clean);
  };

  for (const r of day.top_reasons) {
    pushUnique(r);
  }
  for (const win of dayWindows) {
    for (const d of win.disqualifiers) {
      pushUnique(d);
    }
    for (const m of win.scorecard.layer_1_macro.fatal_reasons) {
      pushUnique(m);
    }
    for (const p of win.scorecard.layer_2_panchanga.fatal_reasons) {
      pushUnique(p);
    }
  }

  const macroFlags = [...new Set(day.macro_flags.map((flag) => formatLabelToken(flag)))];
  const pakshaLabel = day.paksha === "shukla" ? "Shukla Paksha" : "Krishna Paksha";
  const panchangaSummary = `${day.vara_name} · ${pakshaLabel} ${day.tithi_name} · ${day.nakshatra_name} · ${day.yoga_name} · ${day.karana_name}`;

  return {
    headlineReasons,
    macroFlags,
    panchangaSummary,
  };
}

export function getPrimaryRedBlockersSummary(
  overview: readonly MuhurtaDailyOverviewPayload[],
): string[] {
  const seen = new Set<string>();
  const blockers: string[] = [];
  for (const day of overview) {
    for (const flag of day.macro_flags) {
      const label = formatLabelToken(flag);
      if (!seen.has(label)) {
        seen.add(label);
        blockers.push(label);
      }
    }
    for (const reason of day.top_reasons) {
      const clean = reason.trim();
      if (clean && !seen.has(clean)) {
        seen.add(clean);
        blockers.push(clean);
      }
    }
  }
  return blockers.slice(0, 8);
}

export function getLayer6BoosterChips(win: MuhurtaWindowPayload): string[] {
  const seen = new Set<string>();
  const chips: string[] = [];
  const push = (label: string) => {
    const trimmed = label.trim();
    if (trimmed && !seen.has(trimmed)) {
      seen.add(trimmed);
      chips.push(trimmed);
    }
  };

  if (win.pushkara_navamsha.is_active) {
    push("Pushkara Navamsha");
  }
  if (win.pushkara_bhaga.is_active) {
    push("Pushkara Bhaga");
  }
  if (win.scorecard.layer_6_boosters.abhijit_overlap) {
    push("Abhijit Muhurta");
  }
  if (win.scorecard.layer_6_boosters.hora_aligned) {
    push(`${formatLabelToken(win.scorecard.layer_6_boosters.hora_lord)} Hora`);
  }
  for (const yoga of win.scorecard.layer_2_panchanga.special_yogas) {
    push(yoga);
  }
  for (const b of win.boosters) {
    push(b);
  }
  return chips.slice(0, 5);
}

const M6_PROOF_CHIP_CLASSES: Record<MuhurtaM6ProofItem["status"], string> = {
  rejected: "border-[#9E1B1B]/45 bg-[#FAF0EE] text-[#9E1B1B]",
  caution: "border-[#9A6B26]/50 bg-[#FDF6E7] text-[#8C5A12]",
  good: "border-[#1F6E4A]/45 bg-[#EDF6F0] text-[#1F6E4A]",
  info: "border-[#D8CFC0] bg-[#F5F0E6] text-[#1E1B18]",
};

export function getMuhurtaM6ProofChipClass(status: MuhurtaM6ProofItem["status"]): string {
  return M6_PROOF_CHIP_CLASSES[status];
}

export function getPatrikaScriptFontFamily(script: PatrikaScript): string {
  switch (script) {
    case "te":
      return '"Noto Sans Telugu", "Gautami", "Vani", "Kohinoor Telugu", "Nirmala UI", "Nirmala Text", var(--font-noto-serif), sans-serif';
    case "hi":
    case "sa":
      return '"Noto Sans Devanagari", "Noto Serif Devanagari", "Kohinoor Devanagari", "Mangal", "Nirmala UI", "Devanagari Sangam MN", var(--font-noto-serif), serif';
    default:
      return 'var(--font-noto-serif), Georgia, "Times New Roman", serif';
  }
}

export interface LocalizedPatrikaLabels {
  invocation: string;
  title: string;
  subtitle: string;
  sankalpam: string;
  timing: string;
  event: string;
  date: string;
  window: string;
  lagna: string;
  location: string;
  panchanga: string;
  panchaka: string;
  compat: string;
  boosters: string;
  chartNorth: string;
  chartSouth: string;
  priestSeals: {
    uttama: string;
    shubha: string;
    avoid: string;
  };
  verdictSeals: Record<MuhurtaVerdict, string>;
  eventNames: Record<MuhurtaEventType, string>;
  footerVerifiedPrefix: string;
}

const LOCALIZED_PATRIKA_TABLE: Record<PatrikaScript, LocalizedPatrikaLabels> = {
  en: {
    invocation: PATRIKA_SCRIPT_COPY.en.invocation,
    title: PATRIKA_SCRIPT_COPY.en.title,
    subtitle: PATRIKA_SCRIPT_COPY.en.subtitle,
    sankalpam: "Sankalpam & Native Identity",
    timing: "Auspicious Sumuhurtam",
    event: "Event",
    date: "Date",
    window: "Sumuhurtam Window",
    lagna: "Rising Lagna",
    location: "Place (Desha)",
    panchanga: "Panchanga Shuddhi",
    panchaka: "Panchaka Rahita",
    compat: "Tarabala & Chandrabala",
    boosters: "Auspicious Highlights",
    chartNorth: "Muhurta Lagna Kundli (North Indian)",
    chartSouth: "Muhurta Lagna Kundli (South Indian)",
    priestSeals: {
      uttama: PATRIKA_SCRIPT_COPY.en.uttamaSeal,
      shubha: PATRIKA_SCRIPT_COPY.en.shubhaSeal,
      avoid: PATRIKA_SCRIPT_COPY.en.avoidSeal,
    },
    verdictSeals: {
      most_favourable: PATRIKA_SCRIPT_COPY.en.uttamaSeal,
      favourable: PATRIKA_SCRIPT_COPY.en.shubhaSeal,
      caution: PATRIKA_SCRIPT_COPY.en.shubhaSeal,
      not_considerable: PATRIKA_SCRIPT_COPY.en.avoidSeal,
    },
    eventNames: {
      new_vehicle: "Vahana Kraya (New Vehicle)",
      griha_pravesh: "Griha Pravesh (Housewarming)",
      land_property: "Bhumi Kraya (Land & Property)",
      business_opening: "Vyapara Arambha (Business Opening)",
      gold_jewelry: "Suvarna Kraya (Gold & Precious)",
      marriage: "Vivaha (Sacred Marriage Union)",
      general_auspicious: "Shubha Karya (General Auspicious)",
    },
    footerVerifiedPrefix: "Verified · TARAVYA Engine",
  },
  te: {
    invocation: PATRIKA_SCRIPT_COPY.te.invocation,
    title: PATRIKA_SCRIPT_COPY.te.title,
    subtitle: PATRIKA_SCRIPT_COPY.te.subtitle,
    sankalpam: "సంకల్పం & జాతక వివరాలు",
    timing: "సుముహూర్త సమయము",
    event: "శుభ కార్యము",
    date: "తేదీ",
    window: "ముహూర్త సమయం",
    lagna: "ముహూర్త లగ్నము",
    location: "ప్రదేశము (దేశం)",
    panchanga: "పంచాంగ శుద్ధి",
    panchaka: "పంచక రహిత నిర్ధారణ",
    compat: "తారాబలము & చంద్రబలము",
    boosters: "పుష్కర నవాంశ & ప్రత్యేక యోగాలు",
    chartNorth: "ముహూర్త లగ్న కుండలి (ఉత్తర భారతీయ)",
    chartSouth: "ముహూర్త లగ్న కుండలి (దక్షిణ భారతీయ)",
    priestSeals: {
      uttama: PATRIKA_SCRIPT_COPY.te.uttamaSeal,
      shubha: PATRIKA_SCRIPT_COPY.te.shubhaSeal,
      avoid: PATRIKA_SCRIPT_COPY.te.avoidSeal,
    },
    verdictSeals: {
      most_favourable: PATRIKA_SCRIPT_COPY.te.uttamaSeal,
      favourable: PATRIKA_SCRIPT_COPY.te.shubhaSeal,
      caution: PATRIKA_SCRIPT_COPY.te.shubhaSeal,
      not_considerable: PATRIKA_SCRIPT_COPY.te.avoidSeal,
    },
    eventNames: {
      new_vehicle: "వాహన క్రయము (కొత్త వాహనం)",
      griha_pravesh: "గృహ ప్రవేశము",
      land_property: "భూమి / ఆస్తి కొనుగోలు",
      business_opening: "వ్యాపార ఆరంభము",
      gold_jewelry: "సువర్ణ / ఆభరణ క్రయము",
      marriage: "వివాహ శుభ ముహూర్తము",
      general_auspicious: "సర్వ శుభ కార్యము",
    },
    footerVerifiedPrefix: "ధృవీకరించబడింది · TARAVYA Engine",
  },
  hi: {
    invocation: PATRIKA_SCRIPT_COPY.hi.invocation,
    title: PATRIKA_SCRIPT_COPY.hi.title,
    subtitle: PATRIKA_SCRIPT_COPY.hi.subtitle,
    sankalpam: "संकल्प एवं जातक विवरण",
    timing: "सुमुहूर्त समय",
    event: "संस्कार / कार्य",
    date: "दिनांक",
    window: "मुहूर्त अवधि",
    lagna: "मुहूर्त लग्न",
    location: "स्थान (देश)",
    panchanga: "पंचांग शुद्धि",
    panchaka: "पंचक रहित विचार",
    compat: "ताराबल एवं चंद्रबल",
    boosters: "पुष्कर नवांश एवं विशेष योग",
    chartNorth: "मुहूर्त लग्न कुंडली (उत्तर भारतीय)",
    chartSouth: "मुहूर्त लग्न कुंडली (दक्षिण भारतीय)",
    priestSeals: {
      uttama: PATRIKA_SCRIPT_COPY.hi.uttamaSeal,
      shubha: PATRIKA_SCRIPT_COPY.hi.shubhaSeal,
      avoid: PATRIKA_SCRIPT_COPY.hi.avoidSeal,
    },
    verdictSeals: {
      most_favourable: PATRIKA_SCRIPT_COPY.hi.uttamaSeal,
      favourable: PATRIKA_SCRIPT_COPY.hi.shubhaSeal,
      caution: PATRIKA_SCRIPT_COPY.hi.shubhaSeal,
      not_considerable: PATRIKA_SCRIPT_COPY.hi.avoidSeal,
    },
    eventNames: {
      new_vehicle: "वाहन क्रय मुहूर्त",
      griha_pravesh: "गृह प्रवेश मुहूर्त",
      land_property: "भूमि / संपत्ति क्रय मुहूर्त",
      business_opening: "व्यापार आरम्भ मुहूर्त",
      gold_jewelry: "सुवर्ण / आभूषण क्रय",
      marriage: "विवाह संस्कार मुहूर्त",
      general_auspicious: "सामान्य शुभ कार्य",
    },
    footerVerifiedPrefix: "प्रमाणित · TARAVYA Engine",
  },
  sa: {
    invocation: PATRIKA_SCRIPT_COPY.sa.invocation,
    title: PATRIKA_SCRIPT_COPY.sa.title,
    subtitle: PATRIKA_SCRIPT_COPY.sa.subtitle,
    sankalpam: "सङ्कल्पः तथा जातक विवरणम्",
    timing: "सुमुहूर्त कालः",
    event: "संस्कारः / कर्म",
    date: "दिनाङ्कः",
    window: "मुहूर्त वेला",
    lagna: "मुहूर्त लग्नम्",
    location: "स्थानम्",
    panchanga: "पञ्चाङ्ग शुद्धिः",
    panchaka: "पञ्चक रहितम्",
    compat: "ताराबलं चन्द्रबलं च",
    boosters: "पुष्कर नवांशः सिद्धियोगाः च",
    chartNorth: "मुहूर्त लग्न चक्रम् (उत्तरम्)",
    chartSouth: "मुहूर्त लग्न चक्रम् (दक्षिणम्)",
    priestSeals: {
      uttama: PATRIKA_SCRIPT_COPY.sa.uttamaSeal,
      shubha: PATRIKA_SCRIPT_COPY.sa.shubhaSeal,
      avoid: PATRIKA_SCRIPT_COPY.sa.avoidSeal,
    },
    verdictSeals: {
      most_favourable: PATRIKA_SCRIPT_COPY.sa.uttamaSeal,
      favourable: PATRIKA_SCRIPT_COPY.sa.shubhaSeal,
      caution: PATRIKA_SCRIPT_COPY.sa.shubhaSeal,
      not_considerable: PATRIKA_SCRIPT_COPY.sa.avoidSeal,
    },
    eventNames: {
      new_vehicle: "वाहन क्रय मुहूर्तम्",
      griha_pravesh: "गृहप्रवेश संस्कारः",
      land_property: "भूमि क्रय मुहूर्तम्",
      business_opening: "व्यापारारम्भ मुहूर्तम्",
      gold_jewelry: "सुवर्ण क्रय मुहूर्तम्",
      marriage: "विवाह संस्कार मुहूर्तम्",
      general_auspicious: "शुभ कार्य आरम्भः",
    },
    footerVerifiedPrefix: "प्रमाणितम् · TARAVYA Engine",
  },
};

export function getLocalizedPatrikaLabels(script: PatrikaScript): LocalizedPatrikaLabels {
  return LOCALIZED_PATRIKA_TABLE[script];
}
