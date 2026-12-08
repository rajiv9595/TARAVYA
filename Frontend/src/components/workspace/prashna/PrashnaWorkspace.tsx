"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { NorthIndianChartSvg } from "@/components/charts/NorthIndianChartSvg";
import { SouthIndianChartSvg } from "@/components/charts/SouthIndianChartSvg";
import { LocationAutocompleteInput } from "@/components/workspace/shared/LocationAutocompleteInput";
import {
  SystemErrorBanner,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import type { SystemErrorBannerState } from "@/hooks/useSystemChartCache";
import { validateKpHoraryInput } from "@/lib/ai-helpers";
import { fetchPrashnaChart } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import { formatResolvedCoord, mapSuggestionToFormFields } from "@/lib/location-helpers";
import {
  buildDefaultPrashnaRequest,
  buildPrashnaKpVargaAdapter,
  extractPrashnaKpBlock,
  generateRandomKpHorarySeed,
} from "@/lib/m6-helpers";
import { buildKpHouseSignOverrides } from "@/lib/multi-system-helpers";
import {
  PLANET_DISPLAY,
  SIDEREAL_AYANAMSA_OPTIONS,
  formatDms,
  formatVaraDisplay,
  getCurrentDateTimeInTimezone,
  getRashiMeta,
} from "@/lib/vedic-helpers";
import type { PrashnaEnvelope, PrashnaRequestPayload } from "@/types/m6-engines";
import type { DstAmbiguityPolicy, ProfileResponse } from "@/types/taravya";
import type { AyanamsaOption, NodeTypeOption, VedicPlanetKey } from "@/types/vedic";

interface PrashnaWorkspaceProps {
  activeProfile: ProfileResponse | null;
  onInterpretInAi?: (kpHoraryNumber: number | null, question: string) => void;
}

type PrashnaSubTabId = "kp_cusps" | "kp_significators" | "vedic_panchang";

function PlanetChips({ planets }: { planets: readonly VedicPlanetKey[] }) {
  if (planets.length === 0) {
    return <span className="text-[#5C5449]/60">—</span>;
  }
  return (
    <span className="inline-flex flex-wrap gap-1">
      {planets.map((pKey, idx) => (
        <span
          key={`${pKey}-${idx}`}
          className="border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] font-mono text-[10px] text-[#1E1B18]"
        >
          {PLANET_DISPLAY[pKey].abbr}
        </span>
      ))}
    </span>
  );
}

export function PrashnaWorkspace({
  activeProfile,
  onInterpretInAi,
}: PrashnaWorkspaceProps) {
  const { apiAuth } = useAuth();
  const initialReq = buildDefaultPrashnaRequest(activeProfile);
  const initialMoment = getCurrentDateTimeInTimezone(initialReq.iana_timezone ?? "Asia/Kolkata");

  const [questionText, setQuestionText] = useState<string>("");
  const [kpSeedInput, setKpSeedInput] = useState<string>(String(initialReq.kp_horary_number ?? 108));
  const [seedError, setSeedError] = useState<string | null>(null);

  const [placeLabel, setPlaceLabel] = useState<string>(
    activeProfile?.place_name || "New Delhi, India",
  );
  const [latitude, setLatitude] = useState<number>(initialReq.latitude);
  const [longitude, setLongitude] = useState<number>(initialReq.longitude);
  const [ianaTimezone, setIanaTimezone] = useState<string>(
    initialReq.iana_timezone ?? "Asia/Kolkata",
  );
  const [useLiveMoment, setUseLiveMoment] = useState<boolean>(true);
  const [customDate, setCustomDate] = useState<string>(initialMoment.localDate);
  const [customTime, setCustomTime] = useState<string>(initialMoment.localTime);
  const [ayanamsa, setAyanamsa] = useState<AyanamsaOption>(initialReq.ayanamsa);
  const [nodeType, setNodeType] = useState<NodeTypeOption>(initialReq.node_type);
  const [dstPolicy] = useState<DstAmbiguityPolicy>("raise");

  const [resultEnvelope, setResultEnvelope] = useState<PrashnaEnvelope | null>(null);
  const [cacheHeader, setCacheHeader] = useState<string | null>(null);
  const [isFetching, setIsFetching] = useState<boolean>(false);
  const [errorBanner, setErrorBanner] = useState<SystemErrorBannerState | null>(null);
  const [activeSubTab, setActiveSubTab] = useState<PrashnaSubTabId>("kp_cusps");
  const [chartStyle, setChartStyle] = useState<"north" | "south">("north");

  const executeCast = useCallback(
    async (reqPayload: PrashnaRequestPayload) => {
      setErrorBanner(null);
      setIsFetching(true);
      try {
        const { chart, headerCacheStatus } = await fetchPrashnaChart(apiAuth, reqPayload);
        setResultEnvelope(chart);
        setCacheHeader(headerCacheStatus);
      } catch (err) {
        if (err instanceof TaravyaApiError) {
          setErrorBanner({
            message: err.message,
            code: err.code,
            correlationId: err.correlationId,
          });
        } else {
          setErrorBanner({
            message: "Unable to compute Prashna chart right now.",
            code: "PRASHNA_FETCH_ERROR",
            correlationId: null,
          });
        }
      } finally {
        setIsFetching(false);
      }
    },
    [apiAuth],
  );

  // Initial mount fetch (no synchronous setState before await to keep React 19 lint clean).
  useEffect(() => {
    let active = true;
    const bootReq = buildDefaultPrashnaRequest(activeProfile);
    fetchPrashnaChart(apiAuth, bootReq)
      .then(({ chart, headerCacheStatus }) => {
        if (!active) {
          return;
        }
        setResultEnvelope(chart);
        setCacheHeader(headerCacheStatus);
      })
      .catch((err: unknown) => {
        if (!active) {
          return;
        }
        if (err instanceof TaravyaApiError) {
          setErrorBanner({
            message: err.message,
            code: err.code,
            correlationId: err.correlationId,
          });
        } else {
          setErrorBanner({
            message: "Unable to compute initial Prashna chart.",
            code: "PRASHNA_INIT_ERROR",
            correlationId: null,
          });
        }
      });
    return () => {
      active = false;
    };
  }, [activeProfile, apiAuth]);

  const handleCastSubmit = (overrideKpSeed?: string) => {
    const rawSeed = overrideKpSeed !== undefined ? overrideKpSeed : kpSeedInput;
    const seedCheck = validateKpHoraryInput(rawSeed);
    if (!seedCheck.ok) {
      setSeedError(seedCheck.error);
      return;
    }
    setSeedError(null);
    const reqPayload: PrashnaRequestPayload = {
      local_date: useLiveMoment ? null : customDate,
      local_time: useLiveMoment ? null : customTime,
      latitude,
      longitude,
      iana_timezone: ianaTimezone.trim() || null,
      dst_ambiguity_policy: dstPolicy,
      ayanamsa,
      node_type: nodeType,
      kp_horary_number: seedCheck.value,
    };
    void executeCast(reqPayload);
  };

  const payload = resultEnvelope?.payload ?? null;
  const kpExtracted = payload ? extractPrashnaKpBlock(payload) : null;
  const kpBlock = kpExtracted?.block ?? null;
  const adaptedKpVarga = kpBlock ? buildPrashnaKpVargaAdapter(kpBlock) : null;
  const houseOverrides = kpBlock ? buildKpHouseSignOverrides(kpBlock.cusps) : undefined;
  const seedParsed = validateKpHoraryInput(kpSeedInput);
  const currentValidSeed = seedParsed.ok ? seedParsed.value : null;

  return (
    <div className="space-y-5">
      {/* Header & Casting Form */}
      <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#D8CFC0] pb-3">
          <div>
            <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
              Prashna Shastra &amp; KP 1–249 Horary
            </span>
            <h1 className="mt-1 font-serif text-[21px] font-semibold text-[#1E1B18]">
              Horary Question &amp; Ruling Planets Desk
            </h1>
            <p className="text-[12px] text-[#5C5449]">
              Cast either a KP 1–249 seed horary chart or exact query-moment Vedic Prashna paired with Placidus cusp sub-lords.
            </p>
          </div>
          {cacheHeader && (
            <span className="font-mono text-[10px] uppercase tracking-[0.06em] border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 text-[#5C5449] rounded-[2px]">
              {cacheHeader}
            </span>
          )}
        </div>

        {/* Question + KP 249 Seed Row */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-start">
          <label className="lg:col-span-6 flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Querent Question / Topic (For Reference &amp; AI Handoff)
            </span>
            <input
              type="text"
              value={questionText}
              onChange={(e) => setQuestionText(e.target.value)}
              maxLength={300}
              placeholder="e.g., Will the new role offer materialize within 3 months?"
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[13px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            />
          </label>

          <div className="lg:col-span-6 flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              KP Horary Seed Number (1–249 · Leave Blank for Moment Prashna)
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <input
                aria-label="KP Horary Number"
                type="text"
                inputMode="numeric"
                value={kpSeedInput}
                onChange={(e) => {
                  setKpSeedInput(e.target.value);
                  setSeedError(null);
                }}
                placeholder="108"
                className="w-24 border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-2 font-mono text-[13px] tabular-nums text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              />
              <button
                type="button"
                onClick={() => {
                  const nextSeed = String(generateRandomKpHorarySeed());
                  setKpSeedInput(nextSeed);
                  setSeedError(null);
                }}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-2 font-mono text-[11px] text-[#1E1B18] rounded-[2px] hover:border-[#9A6B26] cursor-pointer"
              >
                Random Seed
              </button>
              <button
                type="button"
                onClick={() => {
                  setKpSeedInput("");
                  setSeedError(null);
                }}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-2 font-mono text-[11px] text-[#5C5449] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
              >
                Moment Mode
              </button>
            </div>
            {seedError && <span className="text-[11px] text-[#7C241D]">{seedError}</span>}
          </div>
        </div>

        {/* Location Picker & Moment Controls */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-end">
          <div className="lg:col-span-5">
            <LocationAutocompleteInput
              id="prashna-location-search"
              compact
              label="Horary Location (Geoapify City Search)"
              placeholder="Search querent or astrologer city"
              value={placeLabel}
              onValueChange={setPlaceLabel}
              onResolved={(suggestion) => {
                const mapped = mapSuggestionToFormFields(suggestion);
                setPlaceLabel(mapped.place_name);
                setLatitude(suggestion.latitude);
                setLongitude(suggestion.longitude);
                setIanaTimezone(suggestion.iana_timezone);
              }}
            />
          </div>

          <div className="lg:col-span-2 flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Coordinates &amp; TZ
            </span>
            <div className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[11px] text-[#5C5449] rounded-[2px] tabular-nums truncate">
              {formatResolvedCoord(latitude)}, {formatResolvedCoord(longitude)} · {ianaTimezone}
            </div>
          </div>

          <label className="lg:col-span-3 flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Ayanamsa
            </span>
            <select
              aria-label="Prashna Ayanamsa"
              value={ayanamsa}
              onChange={(e) => setAyanamsa(e.target.value as AyanamsaOption)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {SIDEREAL_AYANAMSA_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="lg:col-span-2 flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Nodes
            </span>
            <select
              aria-label="Prashna Node Type"
              value={nodeType}
              onChange={(e) => setNodeType(e.target.value as NodeTypeOption)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              <option value="mean">Mean</option>
              <option value="true">True</option>
            </select>
          </label>
        </div>

        {/* Moment Selector & Submit Action Row */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#D8CFC0] pt-3">
          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex items-center gap-2 text-[12px] text-[#1E1B18] cursor-pointer">
              <input
                type="checkbox"
                checked={useLiveMoment}
                onChange={(e) => setUseLiveMoment(e.target.checked)}
                className="accent-[#7C241D]"
              />
              <span>Cast for Current Moment (Now)</span>
            </label>
            {!useLiveMoment && (
              <div className="flex flex-wrap items-center gap-2">
                <input
                  aria-label="Prashna Local Date"
                  type="date"
                  value={customDate}
                  onChange={(e) => setCustomDate(e.target.value)}
                  className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1 font-mono text-[12px] rounded-[2px]"
                />
                <input
                  aria-label="Prashna Local Time"
                  type="time"
                  step={1}
                  value={customTime}
                  onChange={(e) => setCustomTime(e.target.value)}
                  className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1 font-mono text-[12px] rounded-[2px]"
                />
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {onInterpretInAi && (
              <button
                type="button"
                disabled={!activeProfile}
                onClick={() => onInterpretInAi(currentValidSeed, questionText.trim())}
                title={
                  activeProfile
                    ? "Open AI Astrologer with this KP Horary Seed"
                    : "Select an active Birth Profile first to open AI Astrologer"
                }
                className="border border-[#9A6B26] bg-[#FAF3E3] px-3 py-1.5 text-[12px] font-medium text-[#9A6B26] rounded-[2px] hover:bg-[#F3E6C8] disabled:opacity-45 cursor-pointer"
              >
                Interpret in AI Astrologer &rarr;
              </button>
            )}
            <button
              type="button"
              onClick={() => handleCastSubmit()}
              disabled={isFetching}
              className="border border-[#7C241D] bg-[#7C241D] px-4 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 cursor-pointer"
            >
              {isFetching ? "Casting Chart..." : "Cast Prashna & Horary"}
            </button>
          </div>
        </div>
      </section>

      {errorBanner && (
        <SystemErrorBanner error={errorBanner} onRetry={() => handleCastSubmit()} />
      )}

      {!payload && !errorBanner ? (
        <SystemLoadingPanel
          label="Casting Prashna Chart"
          detail="Computing Sidereal Horary cusps, Ruling Planets, Day Lord, and 4-Level Significators..."
        />
      ) : null}

      {payload && kpBlock && adaptedKpVarga && (
        <>
          {/* Summary Banner */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1">
              <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Horary / Mode
              </div>
              <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                {kpExtracted?.mode === "horary_249" && kpBlock.horary_entry
                  ? `KP Seed #${kpBlock.horary_entry.number}`
                  : "Moment Prashna KP"}
              </div>
              {kpBlock.horary_entry ? (
                <div className="font-mono text-[11px] text-[#5C5449]">
                  {getRashiMeta(kpBlock.horary_entry.rashi).english} ·{" "}
                  {PLANET_DISPLAY[kpBlock.horary_entry.star_lord].abbr}-
                  {PLANET_DISPLAY[kpBlock.horary_entry.sub_lord].abbr}
                </div>
              ) : (
                <div className="font-mono text-[11px] text-[#5C5449]">
                  True Ascendant Moment Cusp
                </div>
              )}
            </div>

            <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1">
              <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Vedic Prashna Lagna
              </div>
              <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                {getRashiMeta(payload.vedic_lagna_rashi).english}
              </div>
              <div className="font-mono text-[11px] tabular-nums text-[#5C5449]">
                {formatDms(payload.vedic_lagna_longitude)} · {formatVaraDisplay(payload.panchang.vara)}
              </div>
            </div>

            <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1">
              <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Query Timestamp
              </div>
              <div className="font-mono text-[12px] font-semibold tabular-nums text-[#1E1B18]">
                {payload.localized_query.local_datetime.slice(0, 19).replace("T", " ")}
              </div>
              <div className="font-mono text-[10px] text-[#5C5449]">
                {payload.localized_query.iana_timezone}
              </div>
            </div>

            <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1">
              <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Ordered Ruling Planets
              </div>
              <div className="pt-0.5">
                <PlanetChips planets={kpBlock.ruling_planets.ordered_ruling_planets} />
              </div>
              <div className="font-mono text-[10px] text-[#5C5449]">
                Day Lord: {PLANET_DISPLAY[kpBlock.ruling_planets.day_lord].name}
              </div>
            </div>
          </div>

          {/* Ruling Planets Detailed Bar + Chart SVG */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-5 border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                  Horary KP Kundli
                </span>
                <div className="inline-flex border border-[#D8CFC0] rounded-[2px] overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setChartStyle("north")}
                    className={`px-2.5 py-1 font-mono text-[10px] cursor-pointer ${
                      chartStyle === "north"
                        ? "bg-[#7C241D] text-[#FAF7F0]"
                        : "bg-[#F5F0E6] text-[#5C5449]"
                    }`}
                  >
                    North
                  </button>
                  <button
                    type="button"
                    onClick={() => setChartStyle("south")}
                    className={`px-2.5 py-1 font-mono text-[10px] cursor-pointer ${
                      chartStyle === "south"
                        ? "bg-[#7C241D] text-[#FAF7F0]"
                        : "bg-[#F5F0E6] text-[#5C5449]"
                    }`}
                  >
                    South
                  </button>
                </div>
              </div>

              {chartStyle === "north" ? (
                <NorthIndianChartSvg
                  varga={adaptedKpVarga}
                  basePlanets={payload.planets}
                  houseSignOverrides={houseOverrides}
                  title={
                    kpBlock.horary_number
                      ? `KP Horary #${kpBlock.horary_number}`
                      : "Prashna Moment Chart"
                  }
                />
              ) : (
                <SouthIndianChartSvg
                  varga={adaptedKpVarga}
                  basePlanets={payload.planets}
                  title={
                    kpBlock.horary_number
                      ? `KP Horary #${kpBlock.horary_number}`
                      : "Prashna Moment Chart"
                  }
                />
              )}

              {/* Ruling Planets Table */}
              <div className="border-t border-[#D8CFC0] pt-3 space-y-1.5 text-[11px]">
                <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
                  KP Ruling Planets Ledger
                </div>
                <div className="grid grid-cols-2 gap-2 font-mono">
                  <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2 rounded-[2px]">
                    <div className="text-[9px] text-[#5C5449] uppercase">Lagna Sign / Star / Sub</div>
                    <div className="text-[#1E1B18] mt-0.5">
                      {PLANET_DISPLAY[kpBlock.ruling_planets.lagna_lords.sign_lord].name} /{" "}
                      {PLANET_DISPLAY[kpBlock.ruling_planets.lagna_lords.star_lord].name} /{" "}
                      {PLANET_DISPLAY[kpBlock.ruling_planets.lagna_lords.sub_lord].name}
                    </div>
                  </div>
                  <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2 rounded-[2px]">
                    <div className="text-[9px] text-[#5C5449] uppercase">Moon Sign / Star / Sub</div>
                    <div className="text-[#1E1B18] mt-0.5">
                      {PLANET_DISPLAY[kpBlock.ruling_planets.moon_lords.sign_lord].name} /{" "}
                      {PLANET_DISPLAY[kpBlock.ruling_planets.moon_lords.star_lord].name} /{" "}
                      {PLANET_DISPLAY[kpBlock.ruling_planets.moon_lords.sub_lord].name}
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Right Pane Sub-Tabs */}
            <div className="lg:col-span-7 space-y-3">
              <div
                role="tablist"
                aria-label="Prashna Result Sections"
                className="flex flex-wrap gap-1 border-b border-[#D8CFC0]"
              >
                {[
                  { id: "kp_cusps" as const, label: "KP Cusp Sub-Lords (C1–C12)" },
                  { id: "kp_significators" as const, label: "4-Level Significators (A–D)" },
                  { id: "vedic_panchang" as const, label: "Vedic Prashna & Dasha" },
                ].map((tab) => {
                  const selected = activeSubTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={selected}
                      onClick={() => setActiveSubTab(tab.id)}
                      className={`px-3.5 py-2 text-[12px] font-medium border border-b-0 rounded-t-[2px] cursor-pointer ${
                        selected
                          ? "border-[#D8CFC0] bg-[#FAF7F0] text-[#7C241D] -mb-[1px] pb-[9px]"
                          : "border-transparent text-[#5C5449] hover:text-[#1E1B18]"
                      }`}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              {activeSubTab === "kp_cusps" && (
                <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 overflow-x-auto">
                  <table className="w-full text-left border-collapse text-[12px]">
                    <thead>
                      <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase text-[#5C5449]">
                        <th className="py-2 pr-2">Cusp</th>
                        <th className="py-2 px-2">Sign</th>
                        <th className="py-2 px-2 text-right">Longitude</th>
                        <th className="py-2 px-2">Sign / Star</th>
                        <th className="py-2 px-2">Sub Lord</th>
                        <th className="py-2 pl-2 text-right">249#</th>
                      </tr>
                    </thead>
                    <tbody>
                      {kpBlock.cusps.map((cusp) => (
                        <tr key={cusp.house_number} className="border-b border-[#D8CFC0]/60">
                          <td className="py-1.5 pr-2 font-mono font-semibold text-[#1E1B18]">
                            C{cusp.house_number}
                          </td>
                          <td className="py-1.5 px-2 text-[#1E1B18]">
                            {getRashiMeta(cusp.lords.rashi).english}
                          </td>
                          <td className="py-1.5 px-2 text-right font-mono text-[11px] tabular-nums text-[#5C5449]">
                            {formatDms(cusp.longitude)}
                          </td>
                          <td className="py-1.5 px-2 font-mono text-[11px] text-[#5C5449]">
                            {PLANET_DISPLAY[cusp.lords.sign_lord].abbr} /{" "}
                            {PLANET_DISPLAY[cusp.lords.star_lord].abbr}
                          </td>
                          <td className="py-1.5 px-2 font-mono text-[11px] font-semibold text-[#7C241D]">
                            {PLANET_DISPLAY[cusp.lords.sub_lord].name}
                          </td>
                          <td className="py-1.5 pl-2 text-right font-mono text-[11px] tabular-nums text-[#9A6B26]">
                            {cusp.lords.division_249_number}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {activeSubTab === "kp_significators" && (
                <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 overflow-x-auto">
                  <table className="w-full text-left border-collapse text-[12px]">
                    <thead>
                      <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase text-[#5C5449]">
                        <th className="py-2 pr-2">House</th>
                        <th className="py-2 px-2">A (Occ. Star)</th>
                        <th className="py-2 px-2">B (Occ)</th>
                        <th className="py-2 px-2">C (Lord Star)</th>
                        <th className="py-2 pl-2">D (Lord)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Array.from({ length: 12 }, (_, idx) => idx + 1).map((hNum) => {
                        const row = kpBlock.significators.by_house[String(hNum)];
                        if (!row) {
                          return null;
                        }
                        return (
                          <tr key={hNum} className="border-b border-[#D8CFC0]/60">
                            <td className="py-2 pr-2 font-mono font-semibold text-[#1E1B18]">
                              H{hNum} ({PLANET_DISPLAY[row.cusp_lord].abbr})
                            </td>
                            <td className="py-2 px-2">
                              <PlanetChips planets={row.level_a} />
                            </td>
                            <td className="py-2 px-2">
                              <PlanetChips planets={row.level_b} />
                            </td>
                            <td className="py-2 px-2">
                              <PlanetChips planets={row.level_c} />
                            </td>
                            <td className="py-2 pl-2">
                              <PlanetChips planets={row.level_d} />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              {activeSubTab === "vedic_panchang" && (
                <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-4">
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-[12px]">
                    <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2.5 rounded-[2px]">
                      <div className="font-mono text-[10px] uppercase text-[#5C5449]">D1 Lagna</div>
                      <div className="font-semibold text-[#1E1B18]">
                        {getRashiMeta(payload.d1.lagna.rashi).english}
                      </div>
                    </div>
                    <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2.5 rounded-[2px]">
                      <div className="font-mono text-[10px] uppercase text-[#5C5449]">D9 Lagna</div>
                      <div className="font-semibold text-[#1E1B18]">
                        {getRashiMeta(payload.d9.lagna.rashi).english}
                      </div>
                    </div>
                    <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2.5 rounded-[2px]">
                      <div className="font-mono text-[10px] uppercase text-[#5C5449]">Tithi</div>
                      <div className="font-semibold text-[#1E1B18]">
                        {payload.panchang.tithi.name} ({payload.panchang.tithi.paksha})
                      </div>
                    </div>
                    <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2.5 rounded-[2px]">
                      <div className="font-mono text-[10px] uppercase text-[#5C5449]">Nakshatra</div>
                      <div className="font-semibold text-[#1E1B18]">
                        {payload.panchang.nakshatra.name} P{payload.panchang.nakshatra_pada}
                      </div>
                    </div>
                  </div>

                  {payload.active_vimshottari_chain.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
                        Prashna Active Vimshottari Window
                      </div>
                      <div className="space-y-1.5">
                        {payload.active_vimshottari_chain.map((period, idx) => {
                          const levelLabel =
                            period.level === 1
                              ? "Mahadasha"
                              : period.level === 2
                                ? "Antardasha"
                                : "Pratyantardasha";
                          return (
                            <div
                              key={`${period.level}-${period.lord}-${idx}`}
                              className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 rounded-[2px] flex flex-wrap items-center justify-between gap-2 text-[12px]"
                            >
                              <div className="font-medium text-[#1E1B18]">
                                <span className="font-mono text-[10px] uppercase text-[#9A6B26] mr-2">
                                  {levelLabel}
                                </span>
                                {PLANET_DISPLAY[period.lord].name}
                              </div>
                              <div className="font-mono text-[11px] tabular-nums text-[#5C5449]">
                                {period.start_utc.slice(0, 10)} to {period.end_utc.slice(0, 10)} (
                                {period.duration_days.toFixed(1)} d)
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
