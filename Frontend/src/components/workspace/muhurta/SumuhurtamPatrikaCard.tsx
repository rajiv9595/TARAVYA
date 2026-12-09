"use client";

import { useState } from "react";
import { NorthIndianChartSvg } from "@/components/charts/NorthIndianChartSvg";
import { SouthIndianChartSvg } from "@/components/charts/SouthIndianChartSvg";
import { useAuth } from "@/components/providers/AuthProvider";
import { downloadMuhurtaPatrikaPdf } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import {
  buildMuhurtaVargaAdapter,
  buildPatrikaPdfRequestFromWindow,
  formatMuhurtaDuration,
  formatMuhurtaLocalTimeRange,
  getWindowHighlights,
  PATRIKA_SCRIPT_OPTIONS,
  PRIEST_TIER_STYLES,
  resolveWindowPriestTier,
  summarizeBalaTraya,
  summarizeDoshaBhangas,
  summarizeM6AuditProofs,
} from "@/lib/muhurta-helpers";
import {
  formatTraditionLabel,
  getLayer6BoosterChips,
  getLocalizedPatrikaLabels,
  getMuhurtaM6ProofChipClass,
  getPatrikaScriptFontFamily,
} from "@/lib/muhurta-ui-helpers";
import { formatLabelToken, getRashiMeta, PLANET_DISPLAY } from "@/lib/vedic-helpers";
import type {
  MuhurtaSearchRequestPayload,
  MuhurtaSearchResponsePayload,
  MuhurtaWindowPayload,
  PatrikaChartStyle,
  PatrikaScript,
} from "@/types/muhurta";
import type { VedicPlanetKey } from "@/types/vedic";

interface SumuhurtamPatrikaCardProps {
  searchRequest: MuhurtaSearchRequestPayload;
  searchResponse: MuhurtaSearchResponsePayload;
  slot: MuhurtaWindowPayload;
}

type CornerPosition = "top-left" | "top-right" | "bottom-left" | "bottom-right";

function PasupuCornerSvg({ corner }: { corner: CornerPosition }) {
  const isRight = corner.endsWith("right");
  const isBottom = corner.startsWith("bottom");
  const gradId = `pasupu-grad-${corner}`;
  const transformParts: string[] = [];
  if (isRight) {
    transformParts.push("scale(-1, 1)");
  }
  if (isBottom) {
    transformParts.push("scale(1, -1)");
  }

  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 110 110"
      className={`pointer-events-none absolute h-20 w-20 sm:h-24 sm:w-24 ${
        isBottom ? "bottom-0" : "top-0"
      } ${isRight ? "right-0" : "left-0"}`}
      style={
        transformParts.length > 0
          ? { transform: `${isRight ? "scaleX(-1)" : ""} ${isBottom ? "scaleY(-1)" : ""}`.trim() }
          : undefined
      }
    >
      <defs>
        <radialGradient id={gradId} cx="0%" cy="0%" r="100%" fx="6%" fy="6%">
          <stop offset="0%" stopColor="#D4A005" stopOpacity="0.58" />
          <stop offset="38%" stopColor="#E2B007" stopOpacity="0.34" />
          <stop offset="70%" stopColor="#F4D03F" stopOpacity="0.14" />
          <stop offset="100%" stopColor="#F4D03F" stopOpacity="0" />
        </radialGradient>
      </defs>
      {/* Organic turmeric corner stain */}
      <path d="M 0 0 L 106 0 C 86 24 66 56 36 74 C 20 84 8 96 0 106 Z" fill={`url(#${gradId})`} />
      <ellipse cx="22" cy="18" rx="34" ry="20" fill="#E2B007" opacity="0.22" />
      <ellipse cx="14" cy="30" rx="18" ry="26" fill="#F4D03F" opacity="0.18" />
      {/* Ceremonial Kumkum Tilak dot */}
      <circle cx="19" cy="19" r="4.6" fill="#8E1B1B" opacity="0.92" />
      <circle cx="18" cy="17.8" r="1.3" fill="#FAF0EE" opacity="0.65" />
    </svg>
  );
}

export function SumuhurtamPatrikaCard({
  searchRequest,
  searchResponse,
  slot,
}: SumuhurtamPatrikaCardProps) {
  const { apiAuth } = useAuth();

  const [script, setScript] = useState<PatrikaScript>("en");
  const [chartStyle, setChartStyle] = useState<PatrikaChartStyle>("south");
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const labels = getLocalizedPatrikaLabels(script);
  const scriptFontFamily = getPatrikaScriptFontFamily(script);
  const priestTier = resolveWindowPriestTier(slot);
  const tierStyle = PRIEST_TIER_STYLES[priestTier];
  const lagnaMeta = getRashiMeta(slot.lagna_rashi);
  const d9Meta = getRashiMeta(slot.d9_lagna_rashi);
  const timeRange = formatMuhurtaLocalTimeRange(slot);
  const boosters = getLayer6BoosterChips(slot);
  const highlights = getWindowHighlights(slot);
  const { varga, basePlanets } = buildMuhurtaVargaAdapter(slot.kundli_snapshot);

  const l2 = slot.scorecard.layer_2_panchanga;
  const l1 = slot.scorecard.layer_1_macro;
  const l3 = slot.scorecard.layer_3_compatibility;
  const l4 = slot.scorecard.layer_4_lagna;
  const balaLines = summarizeBalaTraya(slot.bala_traya ?? slot.scorecard.bala_traya);
  const doshaBhangaLines = summarizeDoshaBhangas(
    slot.dosha_bhangas ?? slot.scorecard.dosha_bhangas,
  );
  const m6Proofs = summarizeM6AuditProofs(slot, {
    strictness_mode: searchRequest.strictness_mode,
    house_entry_type: searchRequest.house_entry_type,
    door_facing: searchRequest.door_facing,
  }).filter((p) => p.key !== "strictness_mode" && p.status !== "caution");

  const formatBodies = (bodies: readonly VedicPlanetKey[]) =>
    bodies.length === 0 ? "Clean (Empty)" : bodies.map((b) => PLANET_DISPLAY[b].abbr).join(", ");

  const handleDownloadPdf = async () => {
    setDownloading(true);
    setDownloadError(null);
    let objectUrl: string | null = null;
    try {
      const payload = buildPatrikaPdfRequestFromWindow({
        slot,
        searchRequest,
        script,
        chart_style: chartStyle,
      });
      const fallbackName = `taravya-sumuhurtam-patrika-${searchResponse.event_type}-${slot.local_date}-${script}.pdf`;
      const result = await downloadMuhurtaPatrikaPdf(apiAuth, payload, fallbackName);
      objectUrl = URL.createObjectURL(result.blob);
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = result.filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
    } catch (err) {
      if (err instanceof TaravyaApiError) {
        setDownloadError(`${err.message} (${err.code})`);
      } else {
        setDownloadError("Unable to download Sumuhurtam Patrika PDF right now.");
      }
    } finally {
      if (objectUrl !== null) {
        URL.revokeObjectURL(objectUrl);
      }
      setDownloading(false);
    }
  };

  return (
    <section
      aria-label="Sumuhurtam Patrika Certificate"
      className="space-y-3"
    >
      {/* Outside Control Strip */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          {/* 4-Script Switcher */}
          <div className="flex flex-wrap items-center gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449] mr-1">
              Patrika Script
            </span>
            {PATRIKA_SCRIPT_OPTIONS.map((opt) => {
              const active = script === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setScript(opt.value)}
                  aria-pressed={active}
                  className={`border px-2.5 py-1 text-[12px] rounded-[2px] cursor-pointer transition-colors ${
                    active
                      ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0] font-semibold"
                      : "border-[#D8CFC0] bg-[#F5F0E6] text-[#1E1B18] hover:border-[#9A6B26]"
                  }`}
                  style={{ fontFamily: getPatrikaScriptFontFamily(opt.value) }}
                >
                  {opt.nativeLabel}
                </button>
              );
            })}
          </div>

          {/* North / South Chart Style Toggle */}
          <div className="flex items-center gap-1 border-l border-[#D8CFC0] pl-3">
            {(["south", "north"] as const).map((styleOption) => {
              const active = chartStyle === styleOption;
              return (
                <button
                  key={styleOption}
                  type="button"
                  onClick={() => setChartStyle(styleOption)}
                  aria-pressed={active}
                  className={`border px-2.5 py-1 font-mono text-[11px] rounded-[2px] cursor-pointer ${
                    active
                      ? "border-[#9A6B26] bg-[#F5F0E6] text-[#1E1B18] font-semibold"
                      : "border-[#D8CFC0] bg-[#FAF7F0] text-[#5C5449] hover:border-[#9A6B26]"
                  }`}
                >
                  {styleOption === "south" ? "South Indian" : "North Indian"}
                </button>
              );
            })}
          </div>
        </div>

        <button
          type="button"
          onClick={() => void handleDownloadPdf()}
          disabled={downloading}
          className="border border-[#9A6B26] bg-[#9A6B26] px-4 py-1.5 text-[12px] font-semibold text-[#FAF7F0] rounded-[2px] hover:bg-[#82581E] disabled:opacity-50 cursor-pointer"
        >
          {downloading ? "Generating Multi-Script Patrika PDF..." : "Download Patrika PDF"}
        </button>
      </div>

      {downloadError && (
        <div
          role="alert"
          className="border border-[#9E1B1B] bg-[#FAF0EE] px-3.5 py-2 rounded-[2px] text-[12px] text-[#7C241D]"
        >
          {downloadError}
        </div>
      )}

      {/* Realistic Handmade Cotton Paper Patrika Sheet */}
      <div
        id="sumuhurtam-patrika-sheet"
        className="relative overflow-hidden rounded-[4px] bg-[#FBF6E8] p-1.5 shadow-[0_6px_22px_rgba(30,27,24,0.08)] border-2 border-[#9A6B26]"
      >
        {/* Pure Inline SVG Cotton-Paper Grain Texture */}
        <svg
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.045]"
        >
          <filter id="patrika-cotton-grain">
            <feTurbulence
              type="fractalNoise"
              baseFrequency="0.82"
              numOctaves="3"
              stitchTiles="stitch"
            />
          </filter>
          <rect width="100%" height="100%" filter="url(#patrika-cotton-grain)" />
        </svg>

        {/* Four Turmeric (Pasupu) & Kumkum Corners */}
        <PasupuCornerSvg corner="top-left" />
        <PasupuCornerSvg corner="top-right" />
        <PasupuCornerSvg corner="bottom-left" />
        <PasupuCornerSvg corner="bottom-right" />

        {/* Inner Vermilion Ceremonial Frame */}
        <div className="relative z-10 border border-[#7C241D] px-5 py-6 sm:px-8 sm:py-7 space-y-5">
          {/* Sacred Invocation Header */}
          <header
            className="text-center space-y-1.5 border-b border-[#9A6B26]/50 pb-4"
            style={{ fontFamily: scriptFontFamily }}
          >
            <div
              className="text-[28px] leading-none text-[#7C241D]"
              style={{ fontFamily: getPatrikaScriptFontFamily("sa") }}
            >
              ॐ
            </div>
            <div className="text-[14px] font-semibold tracking-wide text-[#9A6B26]">
              {labels.invocation}
            </div>
            <h3 className="text-[24px] sm:text-[27px] font-bold tracking-tight text-[#1E1B18]">
              {labels.title}
            </h3>
            <p className="text-[12px] text-[#5C5449]">{labels.subtitle}</p>
            <div className="pt-1.5 flex justify-center">
              <span
                className="inline-block border px-3.5 py-1 text-[12px] font-bold tracking-wide rounded-[2px]"
                style={{
                  backgroundColor: tierStyle.badgeBg,
                  borderColor: tierStyle.badgeBorder,
                  color: tierStyle.badgeText,
                }}
              >
                {labels.priestSeals[priestTier]}
              </span>
            </div>
          </header>

          {/* Sankalpam & Highlighted Timing Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Sankalpam Identity Box */}
            <div className="lg:col-span-6 border border-[#D8CFC0] bg-[#FAF7F0]/85 rounded-[2px] p-3.5 space-y-2">
              <div
                className="text-[12px] font-semibold text-[#7C241D] border-b border-[#D8CFC0] pb-1"
                style={{ fontFamily: scriptFontFamily }}
              >
                {labels.sankalpam}
              </div>

              <div className="space-y-1.5 text-[12px]">
                <div>
                  <span className="font-mono text-[10px] uppercase text-[#5C5449] block">
                    {labels.event}
                  </span>
                  <span className="font-semibold text-[#1E1B18]" style={{ fontFamily: scriptFontFamily }}>
                    {labels.eventNames[searchResponse.event_type]}
                  </span>
                </div>

                {searchResponse.primary_profile ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                    <div className="border-l-2 border-[#9A6B26] pl-2">
                      <div className="font-serif font-semibold text-[#1E1B18]">
                        {searchResponse.primary_profile.name}
                      </div>
                      <div className="font-mono text-[11px] text-[#5C5449]">
                        Janma Rashi: {searchResponse.primary_profile.janma_rashi}
                      </div>
                      <div className="font-mono text-[11px] text-[#5C5449]">
                        {searchResponse.primary_profile.janma_nakshatra}
                      </div>
                    </div>
                    {searchResponse.secondary_profile && (
                      <div className="border-l-2 border-[#7C241D] pl-2">
                        <div className="font-serif font-semibold text-[#1E1B18]">
                          {searchResponse.secondary_profile.name}
                        </div>
                        <div className="font-mono text-[11px] text-[#5C5449]">
                          Janma Rashi: {searchResponse.secondary_profile.janma_rashi}
                        </div>
                        <div className="font-mono text-[11px] text-[#5C5449]">
                          {searchResponse.secondary_profile.janma_nakshatra}
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="font-mono text-[11px] text-[#5C5449]">
                    Location-anchored electional Muhurta (no specific Janma Rashi bound).
                  </div>
                )}

                <div className="pt-1 border-t border-[#D8CFC0]/70 font-mono text-[11px] text-[#5C5449]">
                  <strong className="text-[#1E1B18]">{labels.location}:</strong>{" "}
                  {searchResponse.location.name ??
                    `${searchResponse.location.latitude.toFixed(4)}, ${searchResponse.location.longitude.toFixed(4)}`}{" "}
                  ({searchResponse.location.iana_timezone})
                </div>
              </div>
            </div>

            {/* Sumuhurtam Timing Highlight Box */}
            <div className="lg:col-span-6 border border-[#9A6B26] bg-[#FAF7F0] rounded-[2px] p-3.5 space-y-2">
              <div
                className="text-[12px] font-semibold text-[#9A6B26] border-b border-[#D8CFC0] pb-1"
                style={{ fontFamily: scriptFontFamily }}
              >
                {labels.timing}
              </div>

              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <span className="font-mono text-[10px] uppercase text-[#5C5449] block">
                    {labels.date} ({l2.vara_name})
                  </span>
                  <span className="font-mono text-[15px] font-semibold text-[#1E1B18] tabular-nums">
                    {slot.local_date}
                  </span>
                </div>
                <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 font-mono text-[11px] text-[#5C5449] rounded-[2px] tabular-nums">
                  {slot.period === "day" ? "Daytime" : "Night"} ·{" "}
                  {formatMuhurtaDuration(slot.duration_minutes)}
                </span>
              </div>

              <div className="border border-[#7C241D]/30 bg-[#FAF0EE]/55 px-3 py-2 rounded-[2px]">
                <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#7C241D]">
                  {labels.window}
                </div>
                <div className="font-mono text-[24px] font-bold text-[#7C241D] tabular-nums tracking-tight">
                  {timeRange}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2 text-[11px] font-mono text-[#1E1B18] tabular-nums">
                <div>
                  <span className="text-[#5C5449] block">{labels.lagna}</span>
                  <strong>
                    {lagnaMeta.english} ({lagnaMeta.sanskrit})
                  </strong>
                  <div className="text-[#5C5449]">
                    {slot.lagna_start_deg_in_sign.toFixed(1)}°–{slot.lagna_end_deg_in_sign.toFixed(1)}° ·
                    D9: {d9Meta.english}
                  </div>
                </div>
                <div>
                  <span className="text-[#5C5449] block">{labels.panchaka}</span>
                  <strong>
                    {slot.panchaka_rahita.label} (rem {slot.panchaka_rahita.remainder})
                  </strong>
                  <div className="text-[#5C5449]">
                    Ayanamsa: {(searchRequest.ayanamsa ?? "lahiri").toUpperCase()}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Classical Panchanga, Compatibility & Embedded Kundli Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
            {/* Panchanga & Classical Verification Ledger */}
            <div className="lg:col-span-6 space-y-3">
              <div className="border border-[#D8CFC0] bg-[#FAF7F0]/90 rounded-[2px] p-3 space-y-1.5 text-[12px]">
                <div
                  className="text-[12px] font-semibold text-[#7C241D] border-b border-[#D8CFC0] pb-1"
                  style={{ fontFamily: scriptFontFamily }}
                >
                  {labels.panchanga}
                </div>
                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] font-mono text-[#1E1B18]">
                  <div>
                    <span className="text-[#5C5449]">Masa:</span> {l1.amanta_masa}
                  </div>
                  <div>
                    <span className="text-[#5C5449]">Paksha:</span> {formatLabelToken(l2.paksha)}
                  </div>
                  <div>
                    <span className="text-[#5C5449]">Tithi:</span> {l2.tithi_name} (#{l2.tithi_number})
                  </div>
                  <div>
                    <span className="text-[#5C5449]">Vara:</span> {l2.vara_name}
                  </div>
                  <div>
                    <span className="text-[#5C5449]">Nakshatra:</span> {l2.nakshatra_name}
                  </div>
                  <div>
                    <span className="text-[#5C5449]">Yoga / Karana:</span> {l2.yoga_name} /{" "}
                    {l2.karana_name}
                  </div>
                </div>
              </div>

              {l3.length > 0 && (
                <div className="border border-[#D8CFC0] bg-[#FAF7F0]/90 rounded-[2px] p-3 space-y-1.5">
                  <div
                    className="text-[12px] font-semibold text-[#7C241D] border-b border-[#D8CFC0] pb-1"
                    style={{ fontFamily: scriptFontFamily }}
                  >
                    {labels.compat}
                  </div>
                  <div className="space-y-1 font-mono text-[11px] text-[#1E1B18] tabular-nums">
                    {l3.map((row) => (
                      <div key={row.label} className="flex flex-wrap justify-between gap-2">
                        <span className="font-semibold">{row.label}:</span>
                        <span>
                          Tara {row.tara_name} P{row.tarabala_paryaya ?? 1} ({row.tara_status}) ·
                          Chandra H{row.moon_house_from_natal_moon} ({row.chandrabala_status})
                        </span>
                      </div>
                    ))}
                    {balaLines.length > 0 && (
                      <div className="pt-1 border-t border-[#D8CFC0]/70 text-[#7C241D]">
                        Bala Traya: {balaLines.join(" · ")}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Recommended Embedded 8th / 7th House Purity Callout Ledger */}
              <div className="border border-[#D8CFC0] bg-[#FAF7F0]/90 rounded-[2px] p-3 space-y-1.5">
                <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
                  Muhurta Lagna Purity Callouts
                </div>
                <div className="flex flex-wrap gap-1.5 font-mono text-[11px]">
                  <span
                    className={`border px-2 py-0.5 rounded-[2px] ${
                      l4.eighth_house_planets.length === 0
                        ? "border-[#1F6E4A]/40 bg-[#EDF6F0] text-[#1F6E4A]"
                        : "border-[#9E1B1B]/40 bg-[#FAF0EE] text-[#9E1B1B]"
                    }`}
                  >
                    8th House (Randhra): {formatBodies(l4.eighth_house_planets)}
                  </span>
                  <span
                    className={`border px-2 py-0.5 rounded-[2px] ${
                      l4.seventh_house_planets.length === 0
                        ? "border-[#1F6E4A]/40 bg-[#EDF6F0] text-[#1F6E4A]"
                        : "border-[#9A6B26]/50 bg-[#FDF6E7] text-[#8C5A12]"
                    }`}
                  >
                    7th House: {formatBodies(l4.seventh_house_planets)}
                  </span>
                  <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px] text-[#1E1B18]">
                    Kendra Benefics: {formatBodies(l4.kendra_benefics)}
                  </span>
                </div>
                {(boosters.length > 0 || highlights.length > 0) && (
                  <div className="pt-1 flex flex-wrap gap-1.5">
                    {(boosters.length > 0 ? boosters : highlights).map((chip) => (
                      <span
                        key={chip}
                        className="border border-[#9A6B26]/45 bg-[#FDF6E7] px-2 py-0.5 font-mono text-[10px] text-[#8C5A12] rounded-[2px]"
                      >
                        {chip}
                      </span>
                    ))}
                  </div>
                )}
                {doshaBhangaLines.length > 0 && (
                  <div className="pt-1 text-[11px] font-mono text-[#1F6E4A]">
                    Dosha Bhanga: {doshaBhangaLines.join(" · ")}
                  </div>
                )}
                {m6Proofs.length > 0 && (
                  <div className="pt-1 flex flex-wrap gap-1.5">
                    {m6Proofs.map((proof) => (
                      <span
                        key={proof.key}
                        className={`border px-2 py-0.5 font-mono text-[10px] rounded-[2px] ${getMuhurtaM6ProofChipClass(proof.status)}`}
                      >
                        {proof.label}: {proof.value}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Embedded Reused Kundli SVG */}
            <div className="lg:col-span-6">
              {chartStyle === "south" ? (
                <SouthIndianChartSvg
                  varga={varga}
                  basePlanets={basePlanets}
                  ayanamsaLabel={(searchRequest.ayanamsa ?? "lahiri").toUpperCase()}
                  title={labels.chartSouth}
                  compact
                  centerLabel={`${lagnaMeta.english} · ${timeRange}`}
                  showAnchorDegree
                />
              ) : (
                <NorthIndianChartSvg
                  varga={varga}
                  basePlanets={basePlanets}
                  title={labels.chartNorth}
                  compact
                  footerRightText={`D9: ${d9Meta.english}`}
                  showAnchorDegree
                />
              )}
            </div>
          </div>

          {/* Footer Verification Stamp */}
          <footer className="border-t border-[#9A6B26]/45 pt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-[#5C5449]">
            <span style={{ fontFamily: scriptFontFamily }}>
              {labels.footerVerifiedPrefix} v{searchResponse.engine_version} ·{" "}
              {searchResponse.calendar_system === "amanta" || !searchResponse.calendar_system
                ? "Telugu Amanta"
                : formatLabelToken(searchResponse.calendar_system)}
            </span>
            <span className="tabular-nums">
              {formatTraditionLabel(searchResponse.methodology_id)} · Swiss Ephemeris Deterministic
            </span>
          </footer>
        </div>
      </div>
    </section>
  );
}
