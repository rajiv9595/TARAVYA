"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import {
  NoActiveProfileCard,
  SystemErrorBanner,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import type { SystemErrorBannerState } from "@/hooks/useSystemChartCache";
import { fetchMatchmaking } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import {
  KOOTA_DEFINITIONS,
  buildDefaultMatchmakingRequest,
  classifyScoreBenchmark,
} from "@/lib/milestone4-helpers";
import { buildSystemCacheKey } from "@/lib/multi-system-helpers";
import { SIDEREAL_AYANAMSA_OPTIONS } from "@/lib/vedic-helpers";
import type {
  ManglikEvaluationPayload,
  MatchmakingEnvelope,
  MatchmakingRequestPayload,
} from "@/types/milestone4";
import type { ProfileResponse } from "@/types/taravya";
import type { AyanamsaOption, NodeTypeOption } from "@/types/vedic";

interface MatchmakingWorkspaceProps {
  profiles: readonly ProfileResponse[];
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
}

interface CachedMatchResult {
  key: string;
  envelope: MatchmakingEnvelope;
  headerCacheStatus: string | null;
  clientCached: boolean;
}

function ManglikPartnerCard({
  roleTitle,
  profile,
  evaluation,
}: {
  roleTitle: string;
  profile: ProfileResponse | undefined;
  evaluation: ManglikEvaluationPayload;
}) {
  const cancelled = evaluation.is_manglik_raw && !evaluation.is_manglik_effective;
  return (
    <article className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#D8CFC0] pb-2.5">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
            {roleTitle}
          </span>
          <h3 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
            {profile?.name ?? "Selected Profile"}
          </h3>
          {profile && (
            <p className="font-mono text-[11px] text-[#5C5449] tabular-nums">
              {profile.birth_date} · {profile.birth_time} · {profile.iana_timezone}
            </p>
          )}
        </div>

        <span
          className={`font-mono text-[10px] uppercase tracking-[0.08em] px-2 py-1 rounded-[2px] border ${
            evaluation.is_manglik_effective
              ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
              : cancelled
                ? "border-[#9A6B26] bg-[#F5F0E6] text-[#9A6B26]"
                : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449]"
          }`}
        >
          {evaluation.is_manglik_effective
            ? "Manglik (Effective)"
            : cancelled
              ? "Manglik Cancelled"
              : "Non-Manglik"}
        </span>
      </div>

      {/* Mars House Positions across 3 Chart Anchors */}
      <div className="grid grid-cols-3 gap-2 text-[12px] font-mono tabular-nums">
        <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2 rounded-[2px]">
          <div className="text-[10px] uppercase text-[#5C5449]">From Lagna</div>
          <div className="mt-0.5 font-semibold text-[#1E1B18]">
            House {evaluation.mars_house_from_lagna}
          </div>
          <div
            className={`text-[10px] ${
              evaluation.is_manglik_from_lagna ? "text-[#7C241D]" : "text-[#5C5449]"
            }`}
          >
            {evaluation.is_manglik_from_lagna ? "Dosha Pos." : "Clear"}
          </div>
        </div>

        <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2 rounded-[2px]">
          <div className="text-[10px] uppercase text-[#5C5449]">From Moon</div>
          <div className="mt-0.5 font-semibold text-[#1E1B18]">
            House {evaluation.mars_house_from_moon}
          </div>
          <div
            className={`text-[10px] ${
              evaluation.is_manglik_from_moon ? "text-[#7C241D]" : "text-[#5C5449]"
            }`}
          >
            {evaluation.is_manglik_from_moon ? "Dosha Pos." : "Clear"}
          </div>
        </div>

        <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2 rounded-[2px]">
          <div className="text-[10px] uppercase text-[#5C5449]">From Venus</div>
          <div className="mt-0.5 font-semibold text-[#1E1B18]">
            House {evaluation.mars_house_from_venus}
          </div>
          <div
            className={`text-[10px] ${
              evaluation.is_manglik_from_venus ? "text-[#7C241D]" : "text-[#5C5449]"
            }`}
          >
            {evaluation.is_manglik_from_venus ? "Dosha Pos." : "Clear"}
          </div>
        </div>
      </div>

      {/* Cancellation Reasons */}
      <div className="space-y-1 text-[12px]">
        <div className="font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
          Cancellation &amp; Rule Basis
        </div>
        {evaluation.cancellation_reasons.length > 0 ? (
          <ul className="list-disc pl-4 space-y-0.5 text-[#1E1B18]">
            {evaluation.cancellation_reasons.map((reason, idx) => (
              <li key={idx}>{reason}</li>
            ))}
          </ul>
        ) : (
          <p className="text-[#5C5449]">
            {evaluation.is_manglik_raw
              ? "No classical cancellation criteria triggered."
              : "Mars is outside classical Manglik trigger houses."}
          </p>
        )}
      </div>
    </article>
  );
}

export function MatchmakingWorkspace({
  profiles,
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
}: MatchmakingWorkspaceProps) {
  const { apiAuth } = useAuth();

  const initialBrideId = activeProfile?.id ?? profiles[0]?.id ?? "";
  const initialGroomId =
    profiles.find((p) => p.id !== initialBrideId)?.id ?? initialBrideId;

  const [bootConfig] = useState<MatchmakingRequestPayload>(() =>
    buildDefaultMatchmakingRequest(initialBrideId, initialGroomId),
  );
  const [requestConfig, setRequestConfig] =
    useState<MatchmakingRequestPayload>(bootConfig);
  const [rulesExpanded, setRulesExpanded] = useState<boolean>(false);
  const [matchState, setMatchState] = useState<CachedMatchResult | null>(null);
  const [isFetching, setIsFetching] = useState<boolean>(false);
  const [errorBanner, setErrorBanner] = useState<SystemErrorBannerState | null>(null);

  const memoryCacheRef = useRef<
    Map<string, Omit<CachedMatchResult, "clientCached">>
  >(new Map());
  const latestSeqRef = useRef<number>(0);

  const runEvaluation = useCallback(
    async (
      nextConfig: MatchmakingRequestPayload,
      options: { bypassCache?: boolean } = {},
    ) => {
      if (!nextConfig.bride_profile_id || !nextConfig.groom_profile_id) {
        return;
      }
      const cacheKey = buildSystemCacheKey(nextConfig);
      if (!options.bypassCache) {
        const cached = memoryCacheRef.current.get(cacheKey);
        if (cached) {
          setErrorBanner(null);
          setIsFetching(false);
          setMatchState({ ...cached, clientCached: true });
          return;
        }
      }

      const seq = latestSeqRef.current + 1;
      latestSeqRef.current = seq;
      setErrorBanner(null);
      setIsFetching(true);

      try {
        const { chart, headerCacheStatus } = await fetchMatchmaking(apiAuth, nextConfig);
        if (latestSeqRef.current !== seq) {
          return;
        }
        const entry = {
          key: cacheKey,
          envelope: chart,
          headerCacheStatus,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setMatchState({ ...entry, clientCached: false });
      } catch (err) {
        if (latestSeqRef.current !== seq) {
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
            message: "Unable to evaluate Ashtakoota compatibility from FastAPI backend.",
            code: "MATCHMAKING_FETCH_ERROR",
            correlationId: null,
          });
        }
      } finally {
        if (latestSeqRef.current === seq) {
          setIsFetching(false);
        }
      }
    },
    [apiAuth],
  );

  // Auto-evaluate initial pair on mount if valid
  useEffect(() => {
    if (!bootConfig.bride_profile_id || !bootConfig.groom_profile_id) {
      return;
    }
    let active = true;
    const cacheKey = buildSystemCacheKey(bootConfig);
    const seq = latestSeqRef.current + 1;
    latestSeqRef.current = seq;

    void (async () => {
      try {
        const { chart, headerCacheStatus } = await fetchMatchmaking(apiAuth, bootConfig);
        if (!active || latestSeqRef.current !== seq) {
          return;
        }
        const entry = {
          key: cacheKey,
          envelope: chart,
          headerCacheStatus,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setErrorBanner(null);
        setMatchState({ ...entry, clientCached: false });
      } catch (err) {
        if (!active || latestSeqRef.current !== seq) {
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
            message: "Unable to evaluate initial Ashtakoota matchmaking.",
            code: "MATCHMAKING_INIT_ERROR",
            correlationId: null,
          });
        }
      }
    })();

    return () => {
      active = false;
    };
  }, [apiAuth, bootConfig]);

  if (profiles.length === 0) {
    return (
      <NoActiveProfileCard
        systemTitle="Ashtakoota Guna Milan"
        description="Bilateral 36-point Ashtakoota compatibility and Manglik Dosha assessment require recorded Birth Profiles in your archival registry."
        onOpenNewProfileDrawer={onOpenNewProfileDrawer}
        onSelectProfilesTab={onSelectProfilesTab}
      />
    );
  }

  const applyConfig = (patch: Partial<MatchmakingRequestPayload>) => {
    setRequestConfig((prev) => {
      const next = { ...prev, ...patch };
      void runEvaluation(next);
      return next;
    });
  };

  const handleSwapPartners = () => {
    applyConfig({
      bride_profile_id: requestConfig.groom_profile_id,
      groom_profile_id: requestConfig.bride_profile_id,
    });
  };

  const handleRefresh = () => {
    void runEvaluation(requestConfig, { bypassCache: true });
  };

  const payload = matchState?.envelope.payload ?? null;
  const cacheBadgeLabel = matchState
    ? matchState.clientCached
      ? "client_cache"
      : (matchState.headerCacheStatus ?? "computed")
    : "pending";
  const sameNativeSelected =
    requestConfig.bride_profile_id === requestConfig.groom_profile_id;

  const brideProfile = profiles.find((p) => p.id === requestConfig.bride_profile_id);
  const groomProfile = profiles.find((p) => p.id === requestConfig.groom_profile_id);
  const benchmark = payload
    ? classifyScoreBenchmark(payload.ashtakoota.total_points)
    : null;
  const scorePercent = payload
    ? Math.max(
        0,
        Math.min(
          100,
          (payload.ashtakoota.total_points / (payload.ashtakoota.max_points || 36)) * 100,
        ),
      )
    : 0;

  return (
    <div className="space-y-5">
      {/* Dual-Native Matchmaking Header & Selector Ribbon */}
      <header className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#D8CFC0] pb-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
                Ashtakoota Guna Milan · 36-Point Ledger
              </span>
              {matchState && (
                <span className="font-mono text-[10px] text-[#5C5449] border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] tabular-nums">
                  Engine v{matchState.envelope.engine_version}
                </span>
              )}
              <span className="font-mono text-[10px] text-[#5C5449] border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px]">
                {cacheBadgeLabel}
              </span>
            </div>
            <h1 className="mt-1 font-serif text-[21px] font-semibold text-[#1E1B18]">
              Bilateral Horoscope Compatibility &amp; Manglik Evaluation
            </h1>
            <p className="text-[12px] text-[#5C5449]">
              Compare any two owned Birth Profiles across the 8 Parashari Kootas and three-fold
              Manglik Dosha evaluation.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleSwapPartners}
              disabled={profiles.length < 2 || isFetching}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] disabled:opacity-50 cursor-pointer"
            >
              Swap Natives
            </button>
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
              {rulesExpanded ? "Hide Manglik Rules" : "Manglik Rules"}
            </button>
            <button
              type="button"
              onClick={handleRefresh}
              disabled={isFetching}
              className="border border-[#7C241D] bg-[#FAF7F0] px-3 py-1.5 text-[12px] font-medium text-[#7C241D] rounded-[2px] hover:bg-[#7C241D] hover:text-[#FAF7F0] disabled:opacity-50 cursor-pointer"
            >
              {isFetching ? "Evaluating..." : "Refresh"}
            </button>
          </div>
        </div>

        {/* Fewer-than-2 profiles notice */}
        {profiles.length < 2 && (
          <div className="border border-[#9A6B26] bg-[#F5F0E6] px-3.5 py-2.5 rounded-[2px] flex flex-wrap items-center justify-between gap-3 text-[12px]">
            <span className="text-[#1E1B18]">
              Only <strong>1</strong> Birth Profile is currently saved. Add a second native
              to run bilateral partner compatibility.
            </span>
            <button
              type="button"
              onClick={onOpenNewProfileDrawer}
              className="border border-[#7C241D] bg-[#7C241D] px-3 py-1 text-[11px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
            >
              + Add Second Profile
            </button>
          </div>
        )}

        {/* Dual Native + Calculation Controls */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#7C241D]">
              Native A (Bride / Partner 1)
            </span>
            <select
              aria-label="Native A (Bride)"
              value={requestConfig.bride_profile_id}
              onChange={(e) => applyConfig({ bride_profile_id: e.target.value })}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {profiles.map((p) => (
                <option key={`bride-${p.id}`} value={p.id}>
                  {p.name} ({p.birth_date})
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
              Native B (Groom / Partner 2)
            </span>
            <select
              aria-label="Native B (Groom)"
              value={requestConfig.groom_profile_id}
              onChange={(e) => applyConfig({ groom_profile_id: e.target.value })}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {profiles.map((p) => (
                <option key={`groom-${p.id}`} value={p.id}>
                  {p.name} ({p.birth_date})
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Ayanamsa (Sidereal)
            </span>
            <select
              aria-label="Matchmaking Ayanamsa"
              value={requestConfig.ayanamsa}
              onChange={(e) =>
                applyConfig({ ayanamsa: e.target.value as AyanamsaOption })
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
              Lunar Node Type
            </span>
            <select
              aria-label="Matchmaking Node Type"
              value={requestConfig.node_type}
              onChange={(e) =>
                applyConfig({ node_type: e.target.value as NodeTypeOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              <option value="mean">Mean Node</option>
              <option value="true">True Node</option>
            </select>
          </label>
        </div>

        {sameNativeSelected && profiles.length >= 2 && (
          <p className="font-mono text-[11px] text-[#9A6B26]">
            Note: Native A and Native B currently reference the same Birth Profile. Select a
            different Partner B above for distinct chart comparison.
          </p>
        )}

        {/* Collapsible Manglik Evaluation Options */}
        {rulesExpanded && (
          <div className="border-t border-[#D8CFC0] pt-3 bg-[#F5F0E6]/60 p-3 rounded-[2px] flex flex-wrap gap-x-5 gap-y-2 text-[12px] text-[#1E1B18]">
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={requestConfig.include_house_2_manglik}
                onChange={(e) =>
                  applyConfig({ include_house_2_manglik: e.target.checked })
                }
                className="accent-[#7C241D]"
              />
              <span>Include House 2 (Kutumba) in Manglik</span>
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={requestConfig.manglik_from_moon}
                onChange={(e) => applyConfig({ manglik_from_moon: e.target.checked })}
                className="accent-[#7C241D]"
              />
              <span>Evaluate from Chandra (Moon)</span>
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={requestConfig.manglik_from_venus}
                onChange={(e) => applyConfig({ manglik_from_venus: e.target.checked })}
                className="accent-[#7C241D]"
              />
              <span>Evaluate from Shukra (Venus)</span>
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={requestConfig.manglik_apply_cancellations}
                onChange={(e) =>
                  applyConfig({ manglik_apply_cancellations: e.target.checked })
                }
                className="accent-[#7C241D]"
              />
              <span>Apply Classical Cancellations</span>
            </label>
          </div>
        )}
      </header>

      {errorBanner && <SystemErrorBanner error={errorBanner} onRetry={handleRefresh} />}

      {matchState === null && !errorBanner && (
        <SystemLoadingPanel
          label="Computing Ashtakoota & Manglik Ledger..."
          detail="Evaluating 36-point Moon-Nakshatra compatibility and Manglik Dosha cancellations via POST /api/v1/matchmaking."
        />
      )}

      {payload && benchmark && (
        <div className="space-y-5">
          {/* 36-Point Summary Scorecard Banner */}
          <section
            aria-label="Ashtakoota Score Summary"
            className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 space-y-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
                  Composite Compatibility Score
                </div>
                <div className="mt-1 flex items-baseline gap-3">
                  <span className="font-mono text-[34px] leading-none font-semibold text-[#7C241D] tabular-nums">
                    {payload.ashtakoota.total_points} / {payload.ashtakoota.max_points}
                  </span>
                  <span
                    className={`font-mono text-[11px] px-2 py-0.5 rounded-[2px] border ${
                      benchmark.tone === "strong"
                        ? "border-[#9A6B26] bg-[#F5F0E6] text-[#1E1B18] font-semibold"
                        : benchmark.tone === "acceptable"
                          ? "border-[#9A6B26] bg-[#FAF7F0] text-[#9A6B26] font-semibold"
                          : "border-[#7C241D]/50 bg-[#F5F0E6] text-[#7C241D]"
                    }`}
                  >
                    {benchmark.label}
                  </span>
                </div>
              </div>

              <div className="flex flex-wrap gap-2 text-[11px] font-mono">
                <span
                  className={`border px-2.5 py-1 rounded-[2px] ${
                    payload.ashtakoota.bhakoot_dosha
                      ? "border-[#7C241D]/50 bg-[#F5F0E6] text-[#7C241D]"
                      : "border-[#D8CFC0] bg-[#F5F0E6] text-[#1E1B18]"
                  }`}
                >
                  Bhakoot Dosha:{" "}
                  {payload.ashtakoota.bhakoot_dosha ? "Detected" : "Clear"}
                </span>
                <span
                  className={`border px-2.5 py-1 rounded-[2px] ${
                    payload.ashtakoota.nadi_dosha
                      ? "border-[#7C241D]/50 bg-[#F5F0E6] text-[#7C241D]"
                      : "border-[#D8CFC0] bg-[#F5F0E6] text-[#1E1B18]"
                  }`}
                >
                  Nadi Dosha: {payload.ashtakoota.nadi_dosha ? "Detected" : "Clear"}
                </span>
              </div>
            </div>

            {/* 1px-bordered Archival Proportion Bar */}
            <div className="space-y-1">
              <div
                role="progressbar"
                aria-valuenow={payload.ashtakoota.total_points}
                aria-valuemin={0}
                aria-valuemax={payload.ashtakoota.max_points}
                className="h-3 w-full border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] overflow-hidden"
              >
                <div
                  className={`h-full ${
                    payload.ashtakoota.total_points >= 18
                      ? "bg-[#9A6B26]"
                      : "bg-[#7C241D]"
                  }`}
                  style={{ width: `${scorePercent}%` }}
                />
              </div>
              <div className="flex justify-between font-mono text-[10px] text-[#5C5449] tabular-nums">
                <span>0</span>
                <span>18 (Benchmark Threshold)</span>
                <span>{payload.ashtakoota.max_points} Max</span>
              </div>
            </div>

            {/* 8-Row Ashtakoota Table */}
            <div className="overflow-x-auto pt-2">
              <table className="w-full text-left border-collapse text-[12px]">
                <thead>
                  <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                    <th className="py-2 pr-3">Koota</th>
                    <th className="py-2 px-3">Domain</th>
                    <th className="py-2 px-3 text-right">Obtained</th>
                    <th className="py-2 px-3 text-right">Max</th>
                    <th className="py-2 pl-3">Dosha / Exceptions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                  {KOOTA_DEFINITIONS.map((def) => {
                    const score = payload.ashtakoota[def.key];
                    let note: string = "—";
                    let hasAlert = false;

                    if (def.key === "bhakoot" && payload.ashtakoota.bhakoot_dosha) {
                      hasAlert = true;
                      note =
                        payload.ashtakoota.bhakoot_exception_reasons.length > 0
                          ? `Bhakoot Dosha (Exceptions: ${payload.ashtakoota.bhakoot_exception_reasons.join("; ")})`
                          : "Bhakoot Dosha triggered (no exception)";
                    } else if (def.key === "nadi" && payload.ashtakoota.nadi_dosha) {
                      hasAlert = true;
                      note =
                        payload.ashtakoota.nadi_exception_reasons.length > 0
                          ? `Nadi Dosha (Exceptions: ${payload.ashtakoota.nadi_exception_reasons.join("; ")})`
                          : "Nadi Dosha triggered (no exception)";
                    }

                    return (
                      <tr key={def.key} className="hover:bg-[#F5F0E6]/60">
                        <td className="py-2 pr-3 font-serif text-[14px] font-semibold text-[#1E1B18]">
                          {def.label}
                        </td>
                        <td className="py-2 px-3 text-[#5C5449]">{def.domain}</td>
                        <td className="py-2 px-3 text-right font-mono font-semibold text-[#1E1B18]">
                          {score.toFixed(1)}
                        </td>
                        <td className="py-2 px-3 text-right font-mono text-[#5C5449]">
                          {def.maxPoints.toFixed(1)}
                        </td>
                        <td
                          className={`py-2 pl-3 ${
                            hasAlert ? "text-[#7C241D] font-medium" : "text-[#5C5449]"
                          }`}
                        >
                          {note}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
                <tfoot>
                  <tr className="border-t-2 border-[#D8CFC0] bg-[#F5F0E6] font-mono text-[12px] tabular-nums">
                    <td className="py-2.5 pr-3 font-semibold text-[#1E1B18]">TOTAL</td>
                    <td className="py-2.5 px-3 text-[#5C5449]">8 Classical Kootas</td>
                    <td className="py-2.5 px-3 text-right font-semibold text-[#7C241D]">
                      {payload.ashtakoota.total_points.toFixed(1)}
                    </td>
                    <td className="py-2.5 px-3 text-right font-semibold text-[#1E1B18]">
                      {payload.ashtakoota.max_points.toFixed(1)}
                    </td>
                    <td className="py-2.5 pl-3 text-[#5C5449]">
                      {scorePercent.toFixed(1)}% composite alignment
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </section>

          {/* Bilateral Manglik Dosha Cards */}
          <section
            aria-label="Bilateral Manglik Dosha Assessment"
            className="grid grid-cols-1 lg:grid-cols-2 gap-5"
          >
            <ManglikPartnerCard
              roleTitle="Native A (Bride / Partner 1)"
              profile={brideProfile}
              evaluation={payload.bride_manglik}
            />
            <ManglikPartnerCard
              roleTitle="Native B (Groom / Partner 2)"
              profile={groomProfile}
              evaluation={payload.groom_manglik}
            />
          </section>
        </div>
      )}
    </div>
  );
}
