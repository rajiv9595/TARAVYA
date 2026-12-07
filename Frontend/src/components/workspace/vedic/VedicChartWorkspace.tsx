"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { NorthIndianChartSvg } from "@/components/charts/NorthIndianChartSvg";
import { SouthIndianChartSvg } from "@/components/charts/SouthIndianChartSvg";
import { AshtakavargaTab } from "@/components/workspace/vedic/AshtakavargaTab";
import { PanchangTab } from "@/components/workspace/vedic/PanchangTab";
import { PlanetsAndHousesTab } from "@/components/workspace/vedic/PlanetsAndHousesTab";
import { ShadbalaTab } from "@/components/workspace/vedic/ShadbalaTab";
import { VimshottariDashaTab } from "@/components/workspace/vedic/VimshottariDashaTab";
import { YogasTab } from "@/components/workspace/vedic/YogasTab";
import { fetchVedicChart } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import {
  ALL_VARGA_META,
  BHAVA_SYSTEM_OPTIONS,
  DASHA_YEAR_LENGTH_OPTIONS,
  HOUSE_SYSTEM_OPTIONS,
  QUICK_VARGA_DIVISIONS,
  SIDEREAL_AYANAMSA_OPTIONS,
  SUNRISE_CONVENTION_OPTIONS,
  buildDefaultVedicRequest,
  buildVedicCacheKey,
  formatDms,
  getRashiMeta,
} from "@/lib/vedic-helpers";
import type { ProfileResponse } from "@/types/taravya";
import type {
  AyanamsaOption,
  BhavaChalitSystemOption,
  DashaYearLengthOption,
  HouseSystemOption,
  NodeTypeOption,
  SunriseConventionOption,
  VargaDivisionKey,
  VedicChartEnvelope,
  VedicChartRequestPayload,
} from "@/types/vedic";

interface VedicChartWorkspaceProps {
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
}

type ChartStyleMode = "north" | "south";
type VedicSubTabId =
  | "planets"
  | "vimshottari"
  | "panchang"
  | "ashtakavarga"
  | "shadbala"
  | "yogas";

interface CachedChartResult {
  key: string;
  chart: VedicChartEnvelope;
  headerCacheStatus: string | null;
  clientCached: boolean;
}

interface ChartErrorBanner {
  message: string;
  code: string;
  correlationId: string | null;
}

const SUB_TABS: readonly { id: VedicSubTabId; label: string }[] = [
  { id: "planets", label: "Planets & Bhava" },
  { id: "vimshottari", label: "Vimshottari Dasha" },
  { id: "panchang", label: "Panchang" },
  { id: "ashtakavarga", label: "Ashtakavarga" },
  { id: "shadbala", label: "Shadbala" },
  { id: "yogas", label: "Yogas" },
];

export function VedicChartWorkspace({
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
}: VedicChartWorkspaceProps) {
  const { apiAuth } = useAuth();
  const profileId = activeProfile?.id ?? "";

  const [requestConfig, setRequestConfig] = useState<VedicChartRequestPayload>(() =>
    buildDefaultVedicRequest(profileId),
  );
  const [chartStyle, setChartStyle] = useState<ChartStyleMode>("north");
  const [selectedVarga, setSelectedVarga] = useState<VargaDivisionKey>("D1");
  const [compareMode, setCompareMode] = useState<boolean>(false);
  const [activeSubTab, setActiveSubTab] = useState<VedicSubTabId>("planets");
  const [rulesExpanded, setRulesExpanded] = useState<boolean>(false);

  const [chartState, setChartState] = useState<CachedChartResult | null>(null);
  const [isFetching, setIsFetching] = useState<boolean>(false);
  const [loadingDepth, setLoadingDepth] = useState<number | null>(null);
  const [errorBanner, setErrorBanner] = useState<ChartErrorBanner | null>(null);

  const memoryCacheRef = useRef<Map<string, Omit<CachedChartResult, "clientCached">>>(
    new Map(),
  );
  const latestReqSeqRef = useRef<number>(0);

  const runVedicFetch = useCallback(
    async (
      nextConfig: VedicChartRequestPayload,
      options: { bypassCache?: boolean; depthOverride?: 2 | 3 | 4 } = {},
    ) => {
      if (!nextConfig.profile_id) {
        return;
      }
      const cacheKey = buildVedicCacheKey(nextConfig);

      if (!options.bypassCache) {
        const cached = memoryCacheRef.current.get(cacheKey);
        if (cached) {
          setErrorBanner(null);
          setLoadingDepth(null);
          setIsFetching(false);
          setChartState({ ...cached, clientCached: true });
          return;
        }
      }

      const seq = latestReqSeqRef.current + 1;
      latestReqSeqRef.current = seq;
      setErrorBanner(null);
      if (options.depthOverride) {
        setLoadingDepth(options.depthOverride);
      } else {
        setIsFetching(true);
      }

      try {
        const { chart, headerCacheStatus } = await fetchVedicChart(apiAuth, nextConfig);
        if (latestReqSeqRef.current !== seq) {
          return;
        }
        const entry: Omit<CachedChartResult, "clientCached"> = {
          key: cacheKey,
          chart,
          headerCacheStatus,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setChartState({ ...entry, clientCached: false });
      } catch (err) {
        if (latestReqSeqRef.current !== seq) {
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
            message: "Unable to calculate Vedic chart from FastAPI backend.",
            code: "CHART_FETCH_ERROR",
            correlationId: null,
          });
        }
      } finally {
        if (latestReqSeqRef.current === seq) {
          setIsFetching(false);
          setLoadingDepth(null);
        }
      }
    },
    [apiAuth],
  );

  // Initial load on mount (workspace passes key={activeProfile?.id ?? "none"}).
  useEffect(() => {
    if (!profileId) {
      return;
    }
    let active = true;
    const initialConfig = buildDefaultVedicRequest(profileId);
    const cacheKey = buildVedicCacheKey(initialConfig);
    const seq = latestReqSeqRef.current + 1;
    latestReqSeqRef.current = seq;

    void (async () => {
      try {
        const { chart, headerCacheStatus } = await fetchVedicChart(apiAuth, initialConfig);
        if (!active || latestReqSeqRef.current !== seq) {
          return;
        }
        const entry: Omit<CachedChartResult, "clientCached"> = {
          key: cacheKey,
          chart,
          headerCacheStatus,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setErrorBanner(null);
        setChartState({ ...entry, clientCached: false });
      } catch (err) {
        if (!active || latestReqSeqRef.current !== seq) {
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
            message: "Unable to load initial Vedic chart.",
            code: "CHART_INIT_ERROR",
            correlationId: null,
          });
        }
      }
    })();

    return () => {
      active = false;
    };
  }, [apiAuth, profileId]);

  const applyConfigChange = (patch: Partial<VedicChartRequestPayload>) => {
    const nextConfig: VedicChartRequestPayload = {
      ...requestConfig,
      ...patch,
      profile_id: profileId,
    };
    setRequestConfig(nextConfig);
    void runVedicFetch(nextConfig);
  };

  const handleChangeDepth = (depth: 2 | 3 | 4) => {
    if (requestConfig.vimshottari_max_level === depth) {
      return;
    }
    const nextConfig: VedicChartRequestPayload = {
      ...requestConfig,
      vimshottari_max_level: depth,
      profile_id: profileId,
    };
    setRequestConfig(nextConfig);
    void runVedicFetch(nextConfig, { depthOverride: depth });
  };

  const handleRefresh = () => {
    void runVedicFetch(requestConfig, { bypassCache: true });
  };

  const handleResetRules = () => {
    const defaults = buildDefaultVedicRequest(profileId);
    const nextConfig: VedicChartRequestPayload = {
      ...defaults,
      ayanamsa: requestConfig.ayanamsa,
      house_system: requestConfig.house_system,
      node_type: requestConfig.node_type,
      vimshottari_max_level: requestConfig.vimshottari_max_level,
    };
    setRequestConfig(nextConfig);
    void runVedicFetch(nextConfig);
  };

  if (!activeProfile) {
    return (
      <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-6 space-y-4">
        <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-[#9A6B26]">
          Vedic Parashari Ledger · No Active Native
        </p>
        <h1 className="font-serif text-[22px] font-semibold text-[#1E1B18]">
          Select or Record a Birth Profile First
        </h1>
        <p className="text-[13px] text-[#5C5449] max-w-xl leading-relaxed">
          All Parashari Kundli calculations, Shodashvarga divisions, Bindu matrices, and
          Vimshottari Dasha timelines bind strictly to an immutable native birth record.
        </p>
        <div className="flex flex-wrap gap-3 pt-1">
          <button
            type="button"
            onClick={onOpenNewProfileDrawer}
            className="border border-[#7C241D] bg-[#7C241D] px-4 py-2 text-[13px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
          >
            + New Birth Profile
          </button>
          <button
            type="button"
            onClick={onSelectProfilesTab}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2 text-[13px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
          >
            Browse Birth Profiles Registry
          </button>
        </div>
      </section>
    );
  }

  const payload = chartState?.chart.payload ?? null;
  const activeVargaTitle =
    ALL_VARGA_META.find((m) => m.key === selectedVarga)?.title ?? selectedVarga;
  const compareDivision: VargaDivisionKey = selectedVarga === "D9" ? "D1" : "D9";
  const compareVargaTitle =
    ALL_VARGA_META.find((m) => m.key === compareDivision)?.title ?? compareDivision;
  const ayanamsaLabel =
    SIDEREAL_AYANAMSA_OPTIONS.find((opt) => opt.value === requestConfig.ayanamsa)?.label ??
    requestConfig.ayanamsa;

  const isWaitingFirstPayload = payload === null && !errorBanner;
  const currentConfigKey = buildVedicCacheKey(requestConfig);
  const isStaleDuringFetch =
    isFetching || (chartState !== null && chartState.key !== currentConfigKey && !errorBanner);

  const cacheBadgeLabel = chartState
    ? chartState.clientCached
      ? "client_cache"
      : (chartState.headerCacheStatus ?? "computed")
    : "pending";

  const selectedVargaData = payload?.vargas[selectedVarga];
  const compareVargaData = payload?.vargas[compareDivision];
  const lagnaMeta = selectedVargaData ? getRashiMeta(selectedVargaData.lagna.rashi) : null;

  return (
    <div className="space-y-5">
      {/* Native Identity & Primary Ephemeris Control Strip */}
      <header className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#D8CFC0] pb-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
                Parashari Ephemeris Ledger
              </span>
              {payload && (
                <span className="font-mono text-[10px] text-[#5C5449] border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] tabular-nums">
                  Engine v{payload.engine_version}
                </span>
              )}
              <span className="font-mono text-[10px] text-[#5C5449] border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px]">
                {cacheBadgeLabel}
              </span>
              {payload && (
                <span className="font-mono text-[10px] text-[#7C241D] border border-[#7C241D]/30 bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] tabular-nums">
                  Ayanamsa {formatDms(payload.ayanamsa_deg)}
                </span>
              )}
            </div>
            <h1 className="mt-1 font-serif text-[21px] font-semibold text-[#1E1B18]">
              {activeProfile.name}
            </h1>
            <p className="font-mono text-[11px] text-[#5C5449] tabular-nums">
              {activeProfile.birth_date} · {activeProfile.birth_time} ·{" "}
              {activeProfile.iana_timezone}
              {activeProfile.place_name ? ` · ${activeProfile.place_name}` : ""}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setRulesExpanded((prev) => !prev)}
              aria-expanded={rulesExpanded}
              className={`border px-3 py-1.5 text-[12px] font-medium rounded-[2px] cursor-pointer ${
                rulesExpanded
                  ? "border-[#9A6B26] bg-[#F5F0E6] text-[#1E1B18]"
                  : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449] hover:border-[#7C241D] hover:text-[#1E1B18]"
              }`}
            >
              {rulesExpanded ? "Hide Parashari Rules" : "Parashari Rules"}
            </button>
            <button
              type="button"
              onClick={handleRefresh}
              disabled={isFetching}
              className="border border-[#7C241D] bg-[#FAF7F0] px-3 py-1.5 text-[12px] font-medium text-[#7C241D] rounded-[2px] hover:bg-[#7C241D] hover:text-[#FAF7F0] disabled:opacity-50 cursor-pointer"
            >
              {isFetching ? "Refreshing..." : "Refresh"}
            </button>
          </div>
        </div>

        {/* Primary Calculation Controls */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Ayanamsa (Sidereal)
            </span>
            <select
              aria-label="Ayanamsa"
              value={requestConfig.ayanamsa}
              onChange={(e) =>
                applyConfigChange({ ayanamsa: e.target.value as AyanamsaOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {SIDEREAL_AYANAMSA_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              House System
            </span>
            <select
              aria-label="House System"
              value={requestConfig.house_system}
              onChange={(e) =>
                applyConfigChange({ house_system: e.target.value as HouseSystemOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {HOUSE_SYSTEM_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Lunar Node Type
            </span>
            <select
              aria-label="Lunar Node Type"
              value={requestConfig.node_type}
              onChange={(e) =>
                applyConfigChange({ node_type: e.target.value as NodeTypeOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              <option value="mean">Mean Node (Rahu/Ketu)</option>
              <option value="true">True Node (Oscillating)</option>
            </select>
          </label>
        </div>

        {/* Collapsible Advanced Parashari Rules Strip */}
        {rulesExpanded && (
          <div className="border-t border-[#D8CFC0] pt-3 space-y-3 bg-[#F5F0E6]/60 p-3 rounded-[2px]">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Classical School Parameters
              </span>
              <button
                type="button"
                onClick={handleResetRules}
                className="font-mono text-[11px] text-[#7C241D] hover:underline cursor-pointer"
              >
                Reset to BPHS Defaults
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[#5C5449]">Sunrise Convention</span>
                <select
                  value={requestConfig.sunrise_convention}
                  onChange={(e) =>
                    applyConfigChange({
                      sunrise_convention: e.target.value as SunriseConventionOption,
                    })
                  }
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono text-[#1E1B18] rounded-[2px]"
                >
                  {SUNRISE_CONVENTION_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[#5C5449]">Bhava Chalit System</span>
                <select
                  value={requestConfig.bhava_system}
                  onChange={(e) =>
                    applyConfigChange({
                      bhava_system: e.target.value as BhavaChalitSystemOption,
                    })
                  }
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono text-[#1E1B18] rounded-[2px]"
                >
                  {BHAVA_SYSTEM_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[#5C5449]">Dasha Year Length</span>
                <select
                  value={requestConfig.dasha_year_length}
                  onChange={(e) =>
                    applyConfigChange({
                      dasha_year_length: e.target.value as DashaYearLengthOption,
                    })
                  }
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono text-[#1E1B18] rounded-[2px]"
                >
                  {DASHA_YEAR_LENGTH_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[#5C5449]">Graha Yuddha Orb (deg)</span>
                <input
                  type="number"
                  min={0}
                  max={5}
                  step={0.25}
                  value={requestConfig.graha_yuddha_orb_deg}
                  onChange={(e) => {
                    const parsed = Number.parseFloat(e.target.value);
                    if (!Number.isNaN(parsed) && parsed >= 0 && parsed <= 5) {
                      applyConfigChange({ graha_yuddha_orb_deg: parsed });
                    }
                  }}
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono text-[#1E1B18] tabular-nums rounded-[2px]"
                />
              </label>
            </div>

            <div className="flex flex-wrap gap-x-5 gap-y-2 text-[12px] text-[#1E1B18]">
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(requestConfig.include_house_2_manglik)}
                  onChange={(e) =>
                    applyConfigChange({ include_house_2_manglik: e.target.checked })
                  }
                  className="accent-[#7C241D]"
                />
                <span>Include House 2 in Manglik</span>
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(requestConfig.manglik_from_moon)}
                  onChange={(e) =>
                    applyConfigChange({ manglik_from_moon: e.target.checked })
                  }
                  className="accent-[#7C241D]"
                />
                <span>Evaluate from Moon</span>
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(requestConfig.manglik_from_venus)}
                  onChange={(e) =>
                    applyConfigChange({ manglik_from_venus: e.target.checked })
                  }
                  className="accent-[#7C241D]"
                />
                <span>Evaluate from Venus</span>
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(requestConfig.manglik_apply_cancellations)}
                  onChange={(e) =>
                    applyConfigChange({ manglik_apply_cancellations: e.target.checked })
                  }
                  className="accent-[#7C241D]"
                />
                <span>Apply Manglik Cancellations</span>
              </label>
            </div>
          </div>
        )}
      </header>

      {/* Error Envelope Display */}
      {errorBanner && (
        <div
          role="alert"
          className="border border-[#7C241D] bg-[#FAF7F0] rounded-[3px] p-4 flex flex-wrap items-center justify-between gap-3"
        >
          <div className="space-y-0.5">
            <div className="font-mono text-[11px] uppercase tracking-[0.08em] text-[#7C241D]">
              Backend Error · {errorBanner.code}
            </div>
            <p className="text-[13px] text-[#1E1B18]">{errorBanner.message}</p>
            {errorBanner.correlationId && (
              <p className="font-mono text-[11px] text-[#5C5449]">
                correlation_id: {errorBanner.correlationId}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={handleRefresh}
            className="border border-[#7C241D] bg-[#7C241D] px-3 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
          >
            Retry Calculation
          </button>
        </div>
      )}

      {/* Initial Loading State */}
      {isWaitingFirstPayload && (
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-8 text-center space-y-2">
          <div className="font-mono text-[12px] uppercase tracking-[0.1em] text-[#9A6B26]">
            Computing Swiss Ephemeris Ledger...
          </div>
          <p className="text-[13px] text-[#5C5449]">
            Resolving Sidereal longitudes, 16 Shodashvarga divisions, Bindu matrices, and
            Vimshottari Dashas via POST /api/v1/charts/vedic.
          </p>
        </div>
      )}

      {/* Main Chart + Reference Ledger Workspace */}
      {payload && selectedVargaData && (
        <div
          className={
            compareMode
              ? "space-y-6"
              : "grid grid-cols-1 xl:grid-cols-[minmax(400px,460px)_1fr] gap-6 items-start"
          }
        >
          {/* Left / Top Kundli Chart Column */}
          <section
            aria-label="Kundli Divisional Diagrams"
            className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3"
          >
            {/* Chart Style & Split Comparison Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2.5">
              <div
                role="group"
                aria-label="Chart Geometry"
                className="inline-flex border border-[#D8CFC0] rounded-[2px] overflow-hidden"
              >
                <button
                  type="button"
                  onClick={() => setChartStyle("north")}
                  className={`px-2.5 py-1 text-[11px] font-medium cursor-pointer ${
                    chartStyle === "north"
                      ? "bg-[#7C241D] text-[#FAF7F0]"
                      : "bg-[#F5F0E6] text-[#5C5449] hover:text-[#1E1B18]"
                  }`}
                >
                  North Indian
                </button>
                <button
                  type="button"
                  onClick={() => setChartStyle("south")}
                  className={`px-2.5 py-1 text-[11px] font-medium border-l border-[#D8CFC0] cursor-pointer ${
                    chartStyle === "south"
                      ? "bg-[#7C241D] text-[#FAF7F0]"
                      : "bg-[#F5F0E6] text-[#5C5449] hover:text-[#1E1B18]"
                  }`}
                >
                  South Indian
                </button>
              </div>

              <button
                type="button"
                onClick={() => setCompareMode((prev) => !prev)}
                aria-pressed={compareMode}
                className={`border px-2.5 py-1 text-[11px] font-mono rounded-[2px] cursor-pointer ${
                  compareMode
                    ? "border-[#7C241D] bg-[#F5F0E6] text-[#7C241D] font-semibold"
                    : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449] hover:border-[#7C241D] hover:text-[#1E1B18]"
                }`}
              >
                {compareMode
                  ? `Close Split (${selectedVarga} + ${compareDivision})`
                  : `Compare with ${compareDivision}`}
              </button>
            </div>

            {/* Shodashvarga Quick Tabs + Full 16-Varga Dropdown */}
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-1">
                {QUICK_VARGA_DIVISIONS.map((divKey) => {
                  const active = selectedVarga === divKey;
                  return (
                    <button
                      key={divKey}
                      type="button"
                      onClick={() => setSelectedVarga(divKey)}
                      className={`px-2 py-1 font-mono text-[11px] rounded-[2px] border cursor-pointer ${
                        active
                          ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0] font-semibold"
                          : "border-[#D8CFC0] bg-[#F5F0E6] text-[#1E1B18] hover:border-[#7C241D]"
                      }`}
                    >
                      {divKey}
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center justify-between gap-2">
                <label
                  htmlFor="all-varga-select"
                  className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]"
                >
                  All 16 Vargas
                </label>
                <select
                  id="all-varga-select"
                  value={selectedVarga}
                  onChange={(e) => setSelectedVarga(e.target.value as VargaDivisionKey)}
                  className="flex-1 border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1 text-[11px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
                >
                  {ALL_VARGA_META.map((meta) => (
                    <option key={meta.key} value={meta.key}>
                      {meta.title}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Active SVG Chart(s) */}
            <div
              className={
                compareMode && compareVargaData
                  ? "grid grid-cols-1 lg:grid-cols-2 gap-4 pt-1"
                  : "pt-1"
              }
            >
              <div className="space-y-1.5">
                {chartStyle === "north" ? (
                  <NorthIndianChartSvg
                    varga={selectedVargaData}
                    basePlanets={payload.planets}
                    title={activeVargaTitle}
                    compact={compareMode}
                  />
                ) : (
                  <SouthIndianChartSvg
                    varga={selectedVargaData}
                    basePlanets={payload.planets}
                    ayanamsaLabel={ayanamsaLabel}
                    title={activeVargaTitle}
                    compact={compareMode}
                  />
                )}
              </div>

              {compareMode && compareVargaData && (
                <div className="space-y-1.5">
                  {chartStyle === "north" ? (
                    <NorthIndianChartSvg
                      varga={compareVargaData}
                      basePlanets={payload.planets}
                      title={compareVargaTitle}
                      compact
                    />
                  ) : (
                    <SouthIndianChartSvg
                      varga={compareVargaData}
                      basePlanets={payload.planets}
                      ayanamsaLabel={ayanamsaLabel}
                      title={compareVargaTitle}
                      compact
                    />
                  )}
                </div>
              )}
            </div>

            {/* Chart Notation & Lagna Footer */}
            <div className="border-t border-[#D8CFC0] pt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5C5449]">
              <span className="font-mono">
                (R) Retrograde · ^ Combust · * Vargottama
              </span>
              {lagnaMeta && (
                <span className="font-mono text-[#7C241D] font-medium tabular-nums">
                  {selectedVarga} Lagna: {lagnaMeta.english} ({lagnaMeta.sanskrit}{" "}
                  {formatDms(selectedVargaData.lagna.degree_in_sign)})
                </span>
              )}
            </div>
          </section>

          {/* Right / Bottom Parashari Reference Sub-Tab Ledger */}
          <section
            aria-label="Parashari Analytical Ledger"
            className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] min-w-0"
          >
            {/* Sub-Tab Strip */}
            <div className="border-b border-[#D8CFC0] px-3 pt-2.5 flex flex-wrap items-center justify-between gap-2 bg-[#F5F0E6]/70">
              <div role="tablist" aria-label="Vedic Reference Sections" className="flex flex-wrap gap-1">
                {SUB_TABS.map((tab) => {
                  const active = activeSubTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      role="tab"
                      type="button"
                      aria-selected={active}
                      onClick={() => setActiveSubTab(tab.id)}
                      className={`px-3 py-2 text-[12px] font-medium border-b-2 cursor-pointer transition-colors ${
                        active
                          ? "border-[#7C241D] text-[#7C241D] bg-[#FAF7F0]"
                          : "border-transparent text-[#5C5449] hover:text-[#1E1B18]"
                      }`}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              {isStaleDuringFetch && (
                <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26] pb-1">
                  Updating Ephemeris...
                </span>
              )}
            </div>

            {/* Active Sub-Tab Body */}
            <div className="p-4">
              {activeSubTab === "planets" && (
                <PlanetsAndHousesTab
                  division={selectedVarga}
                  varga={selectedVargaData}
                  basePlanets={payload.planets}
                  dignities={payload.dignities}
                  bhavaBoundaries={payload.bhava_boundaries}
                />
              )}

              {activeSubTab === "vimshottari" && (
                <VimshottariDashaTab
                  timeline={payload.vimshottari}
                  currentDepth={requestConfig.vimshottari_max_level}
                  loadingDepth={loadingDepth}
                  onChangeDepth={handleChangeDepth}
                />
              )}

              {activeSubTab === "panchang" && (
                <PanchangTab
                  panchang={payload.panchang}
                  ayanamsaDeg={payload.ayanamsa_deg}
                  ayanamsaName={requestConfig.ayanamsa}
                  lagnaLongitude={payload.lagna_longitude}
                  lagnaRashi={payload.lagna_rashi}
                  ianaTimezone={activeProfile.iana_timezone}
                />
              )}

              {activeSubTab === "ashtakavarga" && (
                <AshtakavargaTab
                  ashtakavarga={payload.ashtakavarga}
                  lagnaRashi={payload.lagna_rashi}
                />
              )}

              {activeSubTab === "shadbala" && <ShadbalaTab shadbala={payload.shadbala} />}

              {activeSubTab === "yogas" && <YogasTab yogas={payload.yogas} />}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
