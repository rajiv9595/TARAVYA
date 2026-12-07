"use client";

import { useState } from "react";
import {
  NoActiveProfileCard,
  SystemErrorBanner,
  SystemLedgerHeader,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import { useSystemChartCache } from "@/hooks/useSystemChartCache";
import { fetchJaiminiChart } from "@/lib/api-client";
import {
  JAIMINI_DASHA_RULE_OPTIONS,
  JAIMINI_DUAL_LORD_OPTIONS,
  JAIMINI_EXCEPTION_RULE_OPTIONS,
  JAIMINI_KARAKA_SCHEME_OPTIONS,
  KARAKA_ROLE_TITLES,
  buildDefaultJaiminiRequest,
  findActiveCharaDashaKey,
  getCharaDashaKey,
} from "@/lib/multi-system-helpers";
import {
  DASHA_YEAR_LENGTH_OPTIONS,
  PLANET_DISPLAY,
  RASHI_LIST,
  SIDEREAL_AYANAMSA_OPTIONS,
  formatDms,
  formatLabelToken,
  formatShortDateUtc,
  getRashiMeta,
} from "@/lib/vedic-helpers";
import type {
  ArgalaEntryPayload,
  ArudhaExceptionRuleOption,
  CharaDashaRuleOption,
  CharaKarakaSchemeOption,
  DualLordRuleOption,
  JaiminiChartEnvelope,
  JaiminiChartRequestPayload,
} from "@/types/multi-system";
import type { ProfileResponse } from "@/types/taravya";
import type {
  AyanamsaOption,
  DashaYearLengthOption,
  NodeTypeOption,
} from "@/types/vedic";

interface JaiminiWorkspaceProps {
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
}

type JaiminiSubTabId = "karakas_arudhas" | "drishti_argala" | "chara_dasha";

function ArgalaTable({
  title,
  subtitle,
  rows,
}: {
  title: string;
  subtitle: string;
  rows: readonly ArgalaEntryPayload[];
}) {
  return (
    <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
        <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">{title}</h3>
        <span className="font-mono text-[11px] text-[#5C5449]">{subtitle}</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse text-[12px]">
          <thead>
            <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
              <th className="py-1.5 pr-2">Category</th>
              <th className="py-1.5 px-2">Argala (H / Rashi)</th>
              <th className="py-1.5 px-2">Planets</th>
              <th className="py-1.5 px-2">Virodha (H / Rashi)</th>
              <th className="py-1.5 px-2">Obstruction</th>
              <th className="py-1.5 pl-2">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
            {rows.map((row) => {
              const aRashi = getRashiMeta(row.argala_rashi);
              const vRashi = getRashiMeta(row.virodhargala_rashi);
              return (
                <tr key={row.category} className="hover:bg-[#F5F0E6]/60">
                  <td className="py-2 pr-2 font-medium text-[#1E1B18]">
                    {formatLabelToken(row.category)}
                  </td>
                  <td className="py-2 px-2 font-mono">
                    H{row.argala_house} · {aRashi.short}
                  </td>
                  <td className="py-2 px-2 font-mono">
                    {row.argala_planets.length > 0
                      ? row.argala_planets.map((p) => PLANET_DISPLAY[p].abbr).join(", ")
                      : "—"}
                  </td>
                  <td className="py-2 px-2 font-mono text-[#5C5449]">
                    H{row.virodhargala_house} · {vRashi.short}
                  </td>
                  <td className="py-2 px-2 font-mono text-[#5C5449]">
                    {row.virodhargala_planets.length > 0
                      ? row.virodhargala_planets.map((p) => PLANET_DISPLAY[p].abbr).join(", ")
                      : "—"}
                  </td>
                  <td className="py-2 pl-2 font-mono text-[11px]">
                    {row.is_active ? (
                      <span className="border border-[#9A6B26] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] text-[#9A6B26] font-semibold">
                        Active
                      </span>
                    ) : row.is_obstructed ? (
                      <span className="border border-[#7C241D]/40 bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] text-[#7C241D]">
                        Obstructed
                      </span>
                    ) : (
                      <span className="text-[#5C5449]">Vacant</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function JaiminiWorkspace({
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
}: JaiminiWorkspaceProps) {
  const profileId = activeProfile?.id ?? "";
  const {
    requestConfig,
    chartState,
    isFetching,
    isWaitingFirstPayload,
    isUpdatingExisting,
    cacheBadgeLabel,
    errorBanner,
    applyConfig,
    replaceConfig,
    refresh,
  } = useSystemChartCache<JaiminiChartRequestPayload, JaiminiChartEnvelope>(
    profileId,
    buildDefaultJaiminiRequest(profileId),
    fetchJaiminiChart,
  );

  const [activeSubTab, setActiveSubTab] = useState<JaiminiSubTabId>("karakas_arudhas");
  const [rulesExpanded, setRulesExpanded] = useState<boolean>(false);
  const [manualToggleMap, setManualToggleMap] = useState<Record<string, boolean>>({});
  const [mountNowMs] = useState<number>(() => Date.now());

  if (!activeProfile) {
    return (
      <NoActiveProfileCard
        systemTitle="Jaimini Sutras"
        description="Chara Karakas, Karakamsha, Arudha Padas (AL–UL), Rashi Drishti, Argala, and Chara Dasha timelines require an immutable Birth Profile."
        onOpenNewProfileDrawer={onOpenNewProfileDrawer}
        onSelectProfilesTab={onSelectProfilesTab}
      />
    );
  }

  const payload = chartState?.chart.payload ?? null;
  const activeMahadashaKey = payload
    ? findActiveCharaDashaKey(payload.chara_dasha.mahadashas, mountNowMs)
    : null;

  const isMahadashaExpanded = (key: string): boolean => {
    if (key in manualToggleMap) {
      return manualToggleMap[key];
    }
    return key === activeMahadashaKey;
  };

  const toggleMahadasha = (key: string) => {
    setManualToggleMap((prev) => ({
      ...prev,
      [key]: !(key in prev ? prev[key] : key === activeMahadashaKey),
    }));
  };

  return (
    <div className="space-y-5">
      <SystemLedgerHeader
        eyebrow="Jaimini Sutras · Rashi & Karaka System"
        profile={activeProfile}
        engineVersion={payload?.engine_version}
        cacheBadgeLabel={cacheBadgeLabel}
        accentReadout={
          payload
            ? `Lagna: ${getRashiMeta(payload.lagna_rashi).english} · Karakamsha: ${getRashiMeta(payload.chara_karakas.karakamsha_rashi).english}`
            : null
        }
        isFetching={isFetching}
        onRefresh={refresh}
        rulesExpanded={rulesExpanded}
        onToggleRules={() => setRulesExpanded((prev) => !prev)}
        rulesButtonLabel="Jaimini Rules"
      >
        {/* Primary Controls */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Ayanamsa (Sidereal)
            </span>
            <select
              aria-label="Jaimini Ayanamsa"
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
              Chara Karaka Scheme
            </span>
            <select
              aria-label="Chara Karaka Scheme"
              value={requestConfig.karaka_scheme}
              onChange={(e) =>
                applyConfig({
                  karaka_scheme: e.target.value as CharaKarakaSchemeOption,
                })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {JAIMINI_KARAKA_SCHEME_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Chara Dasha School
            </span>
            <select
              aria-label="Chara Dasha School"
              value={requestConfig.chara_dasha_rule}
              onChange={(e) =>
                applyConfig({
                  chara_dasha_rule: e.target.value as CharaDashaRuleOption,
                })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {JAIMINI_DASHA_RULE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        {/* Collapsible Jaimini Rules */}
        {rulesExpanded && (
          <div className="border-t border-[#D8CFC0] pt-3 space-y-3 bg-[#F5F0E6]/60 p-3 rounded-[2px]">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Arudha &amp; Dasha Calculation Conventions
              </span>
              <button
                type="button"
                onClick={() => replaceConfig(buildDefaultJaiminiRequest(profileId))}
                className="font-mono text-[11px] text-[#7C241D] hover:underline cursor-pointer"
              >
                Reset Jaimini Defaults
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[#5C5449]">Dual-Lord Rule (Sc / Aq)</span>
                <select
                  value={requestConfig.arudha_dual_lord_rule}
                  onChange={(e) =>
                    applyConfig({
                      arudha_dual_lord_rule: e.target.value as DualLordRuleOption,
                    })
                  }
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono text-[#1E1B18] rounded-[2px]"
                >
                  {JAIMINI_DUAL_LORD_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[#5C5449]">Arudha 1st/7th Exception</span>
                <select
                  value={requestConfig.arudha_exception_rule}
                  onChange={(e) =>
                    applyConfig({
                      arudha_exception_rule: e.target.value as ArudhaExceptionRuleOption,
                    })
                  }
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono text-[#1E1B18] rounded-[2px]"
                >
                  {JAIMINI_EXCEPTION_RULE_OPTIONS.map((opt) => (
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
                    applyConfig({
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
                <span className="text-[11px] text-[#5C5449]">Lunar Node Type</span>
                <select
                  value={requestConfig.node_type}
                  onChange={(e) =>
                    applyConfig({ node_type: e.target.value as NodeTypeOption })
                  }
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono text-[#1E1B18] rounded-[2px]"
                >
                  <option value="mean">Mean Node</option>
                  <option value="true">True Node</option>
                </select>
              </label>
            </div>

            <label className="inline-flex items-center gap-2 text-[12px] text-[#1E1B18] cursor-pointer">
              <input
                type="checkbox"
                checked={requestConfig.include_antardasha}
                onChange={(e) =>
                  applyConfig({ include_antardasha: e.target.checked })
                }
                className="accent-[#7C241D]"
              />
              <span>Include 12 Rashi Antardashas under each Chara Mahadasha</span>
            </label>
          </div>
        )}
      </SystemLedgerHeader>

      {errorBanner && <SystemErrorBanner error={errorBanner} onRetry={refresh} />}

      {isWaitingFirstPayload && (
        <SystemLoadingPanel
          label="Computing Jaimini Sutras Ledger..."
          detail="Resolving Chara Karakas, Arudha Padas, Rashi Drishti, Argala, and Chara Dasha via POST /api/v1/charts/jaimini."
        />
      )}

      {payload && (
        <section
          aria-label="Jaimini Reference Ledger"
          className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] min-w-0"
        >
          {/* Sub-Tabs Strip */}
          <div className="border-b border-[#D8CFC0] px-3 pt-2.5 flex flex-wrap items-center justify-between gap-2 bg-[#F5F0E6]/70">
            <div role="tablist" aria-label="Jaimini Sections" className="flex flex-wrap gap-1">
              {(
                [
                  { id: "karakas_arudhas", label: "Karakas & Arudhas" },
                  { id: "drishti_argala", label: "Rashi Drishti & Argala" },
                  { id: "chara_dasha", label: "Chara Dasha" },
                ] as const
              ).map((tab) => {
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
            {isUpdatingExisting && (
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26] pb-1">
                Updating Jaimini Ledger...
              </span>
            )}
          </div>

          <div className="p-4 md:p-5">
            {/* Sub-Tab 1: Chara Karakas + Arudha Padas */}
            {activeSubTab === "karakas_arudhas" && (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
                {/* Chara Karakas Table */}
                <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
                    <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                      Chara Karakas
                    </h2>
                    <span className="font-mono text-[11px] text-[#7C241D] font-medium">
                      Karakamsha: {getRashiMeta(payload.chara_karakas.karakamsha_rashi).english}{" "}
                      ({getRashiMeta(payload.chara_karakas.karakamsha_rashi).sanskrit})
                    </span>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse text-[12px]">
                      <thead>
                        <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                          <th className="py-1.5 pr-2">Role</th>
                          <th className="py-1.5 px-2">Signification</th>
                          <th className="py-1.5 px-2">Planet</th>
                          <th className="py-1.5 px-2">Rashi</th>
                          <th className="py-1.5 px-2">Raw Deg</th>
                          <th className="py-1.5 pl-2">Eff. Deg</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                        {payload.chara_karakas.entries.map((entry) => {
                          const rMeta = getRashiMeta(entry.rashi);
                          const isAK = entry.role === "AK";
                          return (
                            <tr
                              key={entry.role}
                              className={isAK ? "bg-[#F5F0E6]" : "hover:bg-[#F5F0E6]/60"}
                            >
                              <td className="py-2 pr-2 font-mono font-semibold text-[#7C241D]">
                                {entry.role}
                              </td>
                              <td className="py-2 px-2 text-[#5C5449]">
                                {KARAKA_ROLE_TITLES[entry.role] ?? entry.role}
                              </td>
                              <td className="py-2 px-2 font-medium text-[#1E1B18]">
                                {PLANET_DISPLAY[entry.body].name}
                              </td>
                              <td className="py-2 px-2">{rMeta.english}</td>
                              <td className="py-2 px-2 font-mono text-[#5C5449]">
                                {formatDms(entry.raw_degree_in_sign)}
                              </td>
                              <td className="py-2 pl-2 font-mono font-semibold text-[#1E1B18]">
                                {formatDms(entry.effective_degree)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Arudha Padas Ledger (AL .. UL) */}
                <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
                    <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                      Arudha Padas (AL &amp; UL)
                    </h2>
                    <span className="font-mono text-[11px] text-[#9A6B26]">
                      AL: {getRashiMeta(payload.arudha_padas.arudha_lagna.pada_rashi).short} ·
                      UL: {getRashiMeta(payload.arudha_padas.upapada_lagna.pada_rashi).short}
                    </span>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse text-[12px]">
                      <thead>
                        <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                          <th className="py-1.5 pr-2">Code</th>
                          <th className="py-1.5 px-2">Base Rashi</th>
                          <th className="py-1.5 px-2">Lord (Sign)</th>
                          <th className="py-1.5 px-2">Pada Rashi</th>
                          <th className="py-1.5 pl-2">Rule Note</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                        {Array.from({ length: 12 }, (_, idx) => String(idx + 1)).map(
                          (hKey) => {
                            const pada = payload.arudha_padas.padas[hKey];
                            if (!pada) return null;
                            const isPrimary = pada.code === "AL" || pada.code === "UL";
                            const baseMeta = getRashiMeta(pada.base_rashi);
                            const lordMeta = getRashiMeta(pada.lord_rashi);
                            const padaMeta = getRashiMeta(pada.pada_rashi);
                            return (
                              <tr
                                key={hKey}
                                className={
                                  isPrimary ? "bg-[#F5F0E6]" : "hover:bg-[#F5F0E6]/60"
                                }
                              >
                                <td className="py-2 pr-2 font-mono font-semibold text-[#7C241D]">
                                  {pada.code}
                                </td>
                                <td className="py-2 px-2 text-[#5C5449]">
                                  H{pada.house_number} · {baseMeta.short}
                                </td>
                                <td className="py-2 px-2 font-mono">
                                  {PLANET_DISPLAY[pada.lord_used].abbr} ({lordMeta.short})
                                </td>
                                <td className="py-2 px-2 font-medium text-[#1E1B18]">
                                  {padaMeta.english}{" "}
                                  <span className="font-mono text-[11px] text-[#5C5449]">
                                    ({padaMeta.sanskrit})
                                  </span>
                                </td>
                                <td className="py-2 pl-2 font-mono text-[11px]">
                                  {pada.exception_applied ? (
                                    <span className="border border-[#9A6B26]/60 bg-[#FAF7F0] px-1.5 py-0.5 rounded-[2px] text-[#9A6B26]">
                                      10th Exception
                                    </span>
                                  ) : (
                                    <span className="text-[#5C5449]">Direct</span>
                                  )}
                                </td>
                              </tr>
                            );
                          },
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}

            {/* Sub-Tab 2: Rashi Drishti & Argala */}
            {activeSubTab === "drishti_argala" && (
              <div className="space-y-6">
                {/* Rashi Drishti Table */}
                <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
                    <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                      Rashi Drishti (Sign Aspects)
                    </h2>
                    <span className="font-mono text-[11px] text-[#5C5449]">
                      Movable ↔ Fixed (non-adjacent) · Dual ↔ Dual
                    </span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                    {RASHI_LIST.map((rMeta) => {
                      const targets = payload.rashi_drishti[String(rMeta.num)] ?? [];
                      const isLagna = payload.lagna_rashi === rMeta.num;
                      const isKarakamsha =
                        payload.chara_karakas.karakamsha_rashi === rMeta.num;
                      return (
                        <div
                          key={rMeta.num}
                          className={`border rounded-[2px] p-3 space-y-1.5 ${
                            isLagna || isKarakamsha
                              ? "border-[#7C241D]/50 bg-[#F5F0E6]"
                              : "border-[#D8CFC0] bg-[#FAF7F0]"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-serif text-[14px] font-semibold text-[#1E1B18]">
                              {rMeta.num}. {rMeta.english} ({rMeta.sanskrit})
                            </span>
                            <div className="flex gap-1 font-mono text-[10px]">
                              {isLagna && (
                                <span className="border border-[#7C241D] px-1 rounded-[2px] text-[#7C241D]">
                                  LAGNA
                                </span>
                              )}
                              {isKarakamsha && (
                                <span className="border border-[#9A6B26] px-1 rounded-[2px] text-[#9A6B26]">
                                  KM
                                </span>
                              )}
                            </div>
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-mono text-[#5C5449]">
                            <span>Aspects →</span>
                            {targets.map((tNum) => {
                              const tMeta = getRashiMeta(tNum);
                              return (
                                <span
                                  key={tNum}
                                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-1.5 py-0.5 rounded-[2px] text-[#1E1B18]"
                                >
                                  {tMeta.num} {tMeta.short}
                                </span>
                              );
                            })}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Argala & Virodhargala Tables */}
                <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                  <ArgalaTable
                    title="Argala from Lagna"
                    subtitle={`Anchor: ${getRashiMeta(payload.lagna_rashi).english}`}
                    rows={payload.argala_from_lagna}
                  />
                  <ArgalaTable
                    title="Argala from Karakamsha"
                    subtitle={`Anchor: ${getRashiMeta(payload.chara_karakas.karakamsha_rashi).english}`}
                    rows={payload.argala_from_karakamsha}
                  />
                </div>
              </div>
            )}

            {/* Sub-Tab 3: Chara Dasha Timeline */}
            {activeSubTab === "chara_dasha" && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2.5 text-[12px]">
                  <div className="font-mono text-[#5C5449]">
                    School:{" "}
                    <strong className="text-[#1E1B18]">
                      {formatLabelToken(payload.chara_dasha.rule)}
                    </strong>{" "}
                    · Progression:{" "}
                    <strong className="text-[#1E1B18]">
                      {payload.chara_dasha.is_forward_from_lagna
                        ? "Forward (Zodiacal)"
                        : "Reverse (Anti-Zodiacal)"}
                    </strong>{" "}
                    · Lagna:{" "}
                    <strong className="text-[#1E1B18]">
                      {getRashiMeta(payload.chara_dasha.lagna_rashi).english}
                    </strong>
                  </div>
                  <span className="font-mono text-[11px] text-[#9A6B26]">
                    Active Mahadasha expanded by default
                  </span>
                </div>

                <div className="space-y-2">
                  {payload.chara_dasha.mahadashas.map((maha) => {
                    const key = getCharaDashaKey(maha);
                    const isActive = key === activeMahadashaKey;
                    const expanded = isMahadashaExpanded(key);
                    const rashiMeta = getRashiMeta(maha.rashi);
                    const hasSubs = maha.sub_periods.length > 0;

                    return (
                      <div
                        key={key}
                        className={`border rounded-[2px] ${
                          isActive
                            ? "border-[#7C241D] bg-[#F5F0E6]/80"
                            : "border-[#D8CFC0] bg-[#FAF7F0]"
                        }`}
                      >
                        <button
                          type="button"
                          disabled={!hasSubs}
                          onClick={() => hasSubs && toggleMahadasha(key)}
                          className={`w-full px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-3 text-left ${
                            hasSubs ? "cursor-pointer" : "cursor-default"
                          }`}
                        >
                          <div className="flex items-center gap-2.5">
                            {hasSubs && (
                              <span className="font-mono text-[12px] text-[#7C241D] w-3">
                                {expanded ? "▾" : "▸"}
                              </span>
                            )}
                            <span className="font-serif text-[15px] font-semibold text-[#1E1B18]">
                              {rashiMeta.english} ({rashiMeta.sanskrit})
                            </span>
                            <span className="font-mono text-[11px] text-[#5C5449]">
                              Lord: {PLANET_DISPLAY[maha.lord_used].abbr}
                            </span>
                            {isActive && (
                              <span className="font-mono text-[10px] uppercase px-1.5 py-0.5 rounded-[2px] bg-[#7C241D] text-[#FAF7F0]">
                                Current
                              </span>
                            )}
                          </div>

                          <div className="flex items-center gap-4 font-mono text-[12px] tabular-nums">
                            <span className="text-[#9A6B26] font-medium">
                              {maha.duration_years} yr{maha.duration_years === 1 ? "" : "s"}
                            </span>
                            <span className="text-[#5C5449]">
                              {formatShortDateUtc(maha.start_utc)} →{" "}
                              {formatShortDateUtc(maha.end_utc)}
                            </span>
                          </div>
                        </button>

                        {expanded && hasSubs && (
                          <div className="border-t border-[#D8CFC0] bg-[#FAF7F0] p-3">
                            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                              {maha.sub_periods.map((sub) => {
                                const subMeta = getRashiMeta(sub.rashi);
                                const subStart = Date.parse(sub.start_utc);
                                const subEnd = Date.parse(sub.end_utc);
                                const subActive =
                                  !Number.isNaN(subStart) &&
                                  !Number.isNaN(subEnd) &&
                                  mountNowMs >= subStart &&
                                  mountNowMs < subEnd;

                                return (
                                  <div
                                    key={getCharaDashaKey(sub)}
                                    className={`border px-2.5 py-1.5 rounded-[2px] flex items-center justify-between gap-2 text-[11px] font-mono tabular-nums ${
                                      subActive
                                        ? "border-[#7C241D] bg-[#F5F0E6] text-[#7C241D] font-semibold"
                                        : "border-[#D8CFC0] bg-[#FAF7F0] text-[#1E1B18]"
                                    }`}
                                  >
                                    <span>
                                      {subMeta.short} ({PLANET_DISPLAY[sub.lord_used].abbr})
                                    </span>
                                    <span className="text-[#5C5449]">
                                      {formatShortDateUtc(sub.start_utc)}
                                    </span>
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
