"use client";

import { useState } from "react";
import { NorthIndianChartSvg } from "@/components/charts/NorthIndianChartSvg";
import { SouthIndianChartSvg } from "@/components/charts/SouthIndianChartSvg";
import {
  NoActiveProfileCard,
  SystemErrorBanner,
  SystemLedgerHeader,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import { useSystemChartCache } from "@/hooks/useSystemChartCache";
import { fetchKPChart } from "@/lib/api-client";
import {
  KP_NODE_AGENT_OPTIONS,
  buildDefaultKPRequest,
  buildKpHouseSignOverrides,
  buildKpVargaAdapter,
  extractKpCuspsOwned,
} from "@/lib/multi-system-helpers";
import {
  PLANET_DISPLAY,
  SIDEREAL_AYANAMSA_OPTIONS,
  SUNRISE_CONVENTION_OPTIONS,
  VEDIC_PLANET_ORDER,
  formatDms,
  formatLabelToken,
  getRashiMeta,
} from "@/lib/vedic-helpers";
import type {
  KPChartEnvelope,
  KPChartRequestPayload,
  KPNodeAgentRuleOption,
} from "@/types/multi-system";
import type { ProfileResponse } from "@/types/taravya";
import type {
  AyanamsaOption,
  NodeTypeOption,
  SunriseConventionOption,
  VedicPlanetKey,
} from "@/types/vedic";

interface KPWorkspaceProps {
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
}

type KPSubTabId = "cusps" | "planets" | "significators";
type KPSigViewMode = "by_house" | "by_planet";

function PlanetPillList({ planets }: { planets: readonly VedicPlanetKey[] }) {
  if (planets.length === 0) {
    return <span className="text-[#5C5449]/60">—</span>;
  }
  return (
    <span className="inline-flex flex-wrap gap-1">
      {planets.map((pKey, idx) => (
        <span
          key={`${pKey}-${idx}`}
          className="border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] font-mono text-[11px] text-[#1E1B18]"
        >
          {PLANET_DISPLAY[pKey].abbr}
        </span>
      ))}
    </span>
  );
}

export function KPWorkspace({
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
}: KPWorkspaceProps) {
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
  } = useSystemChartCache<KPChartRequestPayload, KPChartEnvelope>(
    profileId,
    buildDefaultKPRequest(profileId),
    fetchKPChart,
  );

  const [chartStyle, setChartStyle] = useState<"north" | "south">("north");
  const [activeSubTab, setActiveSubTab] = useState<KPSubTabId>("cusps");
  const [sigMode, setSigMode] = useState<KPSigViewMode>("by_house");
  const [rulesExpanded, setRulesExpanded] = useState<boolean>(false);

  if (!activeProfile) {
    return (
      <NoActiveProfileCard
        systemTitle="Krishnamurti Paddhati (KP)"
        description="Placidus sub-lord tables, 249 Nadi divisions, 4-level house/planet significators, and Ruling Planets require an immutable Birth Profile."
        onOpenNewProfileDrawer={onOpenNewProfileDrawer}
        onSelectProfilesTab={onSelectProfilesTab}
      />
    );
  }

  const payload = chartState?.chart.payload ?? null;
  const ayanamsaLabel =
    SIDEREAL_AYANAMSA_OPTIONS.find((o) => o.value === requestConfig.ayanamsa)?.label ??
    requestConfig.ayanamsa;

  const adaptedChart = payload ? buildKpVargaAdapter(payload) : null;
  const houseSignOverrides = payload ? buildKpHouseSignOverrides(payload.cusps) : undefined;
  const cuspsOwnedByPlanet = payload ? extractKpCuspsOwned(payload.cusps) : null;

  return (
    <div className="space-y-5">
      <SystemLedgerHeader
        eyebrow="Krishnamurti Paddhati (KP) · 249 Sub-Lord System"
        profile={activeProfile}
        engineVersion={payload?.engine_version}
        cacheBadgeLabel={cacheBadgeLabel}
        accentReadout={payload ? `KP Ayanamsa ${formatDms(payload.ayanamsa_deg)}` : null}
        isFetching={isFetching}
        onRefresh={refresh}
        rulesExpanded={rulesExpanded}
        onToggleRules={() => setRulesExpanded((prev) => !prev)}
        rulesButtonLabel="KP Rules"
      >
        {/* Primary KP Controls */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Ayanamsa (KP / Sidereal)
            </span>
            <select
              aria-label="KP Ayanamsa"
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
              Node Agent Rule (Rahu/Ketu)
            </span>
            <select
              aria-label="KP Node Agent Rule"
              value={requestConfig.node_agent_rule}
              onChange={(e) =>
                applyConfig({ node_agent_rule: e.target.value as KPNodeAgentRuleOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {KP_NODE_AGENT_OPTIONS.map((opt) => (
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
              aria-label="KP Node Type"
              value={requestConfig.node_type}
              onChange={(e) =>
                applyConfig({ node_type: e.target.value as NodeTypeOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              <option value="mean">Mean Node (Standard KP)</option>
              <option value="true">True Node</option>
            </select>
          </label>
        </div>

        {/* Collapsible KP Rules Strip */}
        {rulesExpanded && (
          <div className="border-t border-[#D8CFC0] pt-3 space-y-3 bg-[#F5F0E6]/60 p-3 rounded-[2px]">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                KP Sunrise &amp; Node Conjunction Parameters
              </span>
              <button
                type="button"
                onClick={() => replaceConfig(buildDefaultKPRequest(profileId))}
                className="font-mono text-[11px] text-[#7C241D] hover:underline cursor-pointer"
              >
                Reset KP Defaults
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[#5C5449]">Sunrise Convention</span>
                <select
                  value={requestConfig.sunrise_convention}
                  onChange={(e) =>
                    applyConfig({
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
                <span className="text-[11px] text-[#5C5449]">
                  Node Conjunction Orb (deg · default 3°20&apos; = 3.33°)
                </span>
                <input
                  type="number"
                  min={0.5}
                  max={30}
                  step={0.1}
                  value={Number(requestConfig.node_conjunction_orb_deg.toFixed(2))}
                  onChange={(e) => {
                    const parsed = Number.parseFloat(e.target.value);
                    if (!Number.isNaN(parsed) && parsed > 0 && parsed <= 30) {
                      applyConfig({ node_conjunction_orb_deg: parsed });
                    }
                  }}
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono text-[#1E1B18] tabular-nums rounded-[2px]"
                />
              </label>
            </div>
          </div>
        )}
      </SystemLedgerHeader>

      {errorBanner && <SystemErrorBanner error={errorBanner} onRetry={refresh} />}

      {isWaitingFirstPayload && (
        <SystemLoadingPanel
          label="Computing KP Sub-Lord Ledger..."
          detail="Resolving Placidus house cusps, 249 divisions, ABCD significators, and Ruling Planets via POST /api/v1/charts/kp."
        />
      )}

      {payload && adaptedChart && (
        <div className="grid grid-cols-1 xl:grid-cols-[minmax(400px,460px)_1fr] gap-6 items-start">
          {/* Left Column: Nirayana Bhava Chart + Ruling Planets */}
          <div className="space-y-4">
            <section
              aria-label="KP Nirayana Bhava Chart"
              className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3"
            >
              <div className="flex items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2.5">
                <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                  KP Chart View
                </span>
                <div
                  role="group"
                  aria-label="KP Chart Style"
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
                    North Indian (Bhava)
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
                    South Indian (Rashi)
                  </button>
                </div>
              </div>

              {chartStyle === "north" ? (
                <NorthIndianChartSvg
                  varga={adaptedChart.varga}
                  basePlanets={adaptedChart.basePlanets}
                  houseSignOverrides={houseSignOverrides}
                  title="KP Nirayana Bhava · Placidus"
                  legendText="(R) Retrograde · Placidus Cusp House Placements"
                  footerRightText={`Cusp 1: ${getRashiMeta(adaptedChart.varga.lagna.rashi).short} ${formatDms(adaptedChart.varga.lagna.degree_in_sign)}`}
                />
              ) : (
                <SouthIndianChartSvg
                  varga={adaptedChart.varga}
                  basePlanets={adaptedChart.basePlanets}
                  ayanamsaLabel={ayanamsaLabel}
                  title="KP Sidereal Rashi Positions"
                />
              )}
            </section>

            {/* Ruling Planets Reference Card */}
            <section
              aria-label="KP Ruling Planets"
              className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3"
            >
              <div className="flex items-baseline justify-between border-b border-[#D8CFC0] pb-2">
                <h2 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                  Ruling Planets (Natal Epoch)
                </h2>
                <span className="font-mono text-[11px] text-[#9A6B26] capitalize">
                  {payload.ruling_planets.vara}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-3 text-[12px]">
                <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2.5 rounded-[2px]">
                  <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                    Day Lord (Vara)
                  </div>
                  <div className="mt-1 font-serif text-[14px] font-semibold text-[#1E1B18]">
                    {PLANET_DISPLAY[payload.ruling_planets.day_lord].name}
                  </div>
                </div>
                <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-2.5 rounded-[2px]">
                  <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                    Ordered Ruling Stack
                  </div>
                  <div className="mt-1">
                    <PlanetPillList planets={payload.ruling_planets.ordered_ruling_planets} />
                  </div>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[12px]">
                  <thead>
                    <tr className="border-b border-[#D8CFC0] text-[10px] font-mono uppercase text-[#5C5449]">
                      <th className="py-1.5 pr-2">Point</th>
                      <th className="py-1.5 px-2">Sign Lord</th>
                      <th className="py-1.5 px-2">Star Lord</th>
                      <th className="py-1.5 px-2">Sub Lord</th>
                      <th className="py-1.5 pl-2">Sub-Sub</th>
                    </tr>
                  </thead>
                  <tbody className="font-mono divide-y divide-[#D8CFC0]/60">
                    <tr>
                      <td className="py-2 pr-2 font-sans font-medium text-[#1E1B18]">
                        Lagna (Cusp 1)
                      </td>
                      <td className="py-2 px-2">
                        {PLANET_DISPLAY[payload.ruling_planets.lagna_lords.sign_lord].abbr}
                      </td>
                      <td className="py-2 px-2">
                        {PLANET_DISPLAY[payload.ruling_planets.lagna_lords.star_lord].abbr}
                      </td>
                      <td className="py-2 px-2 font-semibold text-[#7C241D]">
                        {PLANET_DISPLAY[payload.ruling_planets.lagna_lords.sub_lord].abbr}
                      </td>
                      <td className="py-2 pl-2 text-[#5C5449]">
                        {PLANET_DISPLAY[payload.ruling_planets.lagna_lords.sub_sub_lord].abbr}
                      </td>
                    </tr>
                    <tr>
                      <td className="py-2 pr-2 font-sans font-medium text-[#1E1B18]">
                        Moon
                      </td>
                      <td className="py-2 px-2">
                        {PLANET_DISPLAY[payload.ruling_planets.moon_lords.sign_lord].abbr}
                      </td>
                      <td className="py-2 px-2">
                        {PLANET_DISPLAY[payload.ruling_planets.moon_lords.star_lord].abbr}
                      </td>
                      <td className="py-2 px-2 font-semibold text-[#7C241D]">
                        {PLANET_DISPLAY[payload.ruling_planets.moon_lords.sub_lord].abbr}
                      </td>
                      <td className="py-2 pl-2 text-[#5C5449]">
                        {PLANET_DISPLAY[payload.ruling_planets.moon_lords.sub_sub_lord].abbr}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          {/* Right Column: Cusps, Planets & 4-Level Significators */}
          <section
            aria-label="KP Sub-Lord Analytical Tables"
            className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] min-w-0"
          >
            <div className="border-b border-[#D8CFC0] px-3 pt-2.5 flex flex-wrap items-center justify-between gap-2 bg-[#F5F0E6]/70">
              <div role="tablist" aria-label="KP Sections" className="flex flex-wrap gap-1">
                {(
                  [
                    { id: "cusps", label: "Placidus Cusps (1–12)" },
                    { id: "planets", label: "KP Planets (9)" },
                    { id: "significators", label: "4-Level Significators" },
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
                  Updating KP Ledger...
                </span>
              )}
            </div>

            <div className="p-4">
              {/* Sub-Tab 1: 12 Placidus Cusps */}
              {activeSubTab === "cusps" && (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse text-[12px]">
                    <thead>
                      <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                        <th className="py-2 pr-2">Cusp</th>
                        <th className="py-2 px-2">Sign</th>
                        <th className="py-2 px-2">Degree</th>
                        <th className="py-2 px-2">249#</th>
                        <th className="py-2 px-2">Nakshatra</th>
                        <th className="py-2 px-2">Sign L.</th>
                        <th className="py-2 px-2">Star L.</th>
                        <th className="py-2 px-2 text-[#7C241D]">Sub L.</th>
                        <th className="py-2 pl-2">Sub-Sub</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                      {payload.cusps.map((cusp) => {
                        const rashiMeta = getRashiMeta(cusp.lords.rashi);
                        const degInSign = ((cusp.longitude % 30) + 30) % 30;
                        return (
                          <tr key={cusp.house_number} className="hover:bg-[#F5F0E6]/60">
                            <td className="py-2 pr-2 font-mono font-semibold text-[#1E1B18]">
                              {String(cusp.house_number).padStart(2, "0")}
                            </td>
                            <td className="py-2 px-2 text-[#1E1B18]">
                              {rashiMeta.english}
                            </td>
                            <td className="py-2 px-2 font-mono text-[#1E1B18]">
                              {formatDms(degInSign)}
                            </td>
                            <td className="py-2 px-2 font-mono text-[#5C5449]">
                              {cusp.lords.division_249_number}
                            </td>
                            <td className="py-2 px-2 text-[#5C5449]">
                              {cusp.lords.nakshatra.name}
                            </td>
                            <td className="py-2 px-2 font-mono">
                              {PLANET_DISPLAY[cusp.lords.sign_lord].abbr}
                            </td>
                            <td className="py-2 px-2 font-mono">
                              {PLANET_DISPLAY[cusp.lords.star_lord].abbr}
                            </td>
                            <td className="py-2 px-2 font-mono font-semibold text-[#7C241D]">
                              {PLANET_DISPLAY[cusp.lords.sub_lord].abbr}
                            </td>
                            <td className="py-2 pl-2 font-mono text-[#5C5449]">
                              {PLANET_DISPLAY[cusp.lords.sub_sub_lord].abbr}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Sub-Tab 2: KP Planets */}
              {activeSubTab === "planets" && cuspsOwnedByPlanet && (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse text-[12px]">
                    <thead>
                      <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                        <th className="py-2 pr-2">Planet</th>
                        <th className="py-2 px-2">Sign</th>
                        <th className="py-2 px-2">Degree</th>
                        <th className="py-2 px-2">Occ. H</th>
                        <th className="py-2 px-2">Cusps Owned</th>
                        <th className="py-2 px-2">Sign L.</th>
                        <th className="py-2 px-2">Star L.</th>
                        <th className="py-2 px-2 text-[#7C241D]">Sub L.</th>
                        <th className="py-2 pl-2">Sub-Sub</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                      {VEDIC_PLANET_ORDER.map((pKey) => {
                        const planet = payload.planets[pKey];
                        const rashiMeta = getRashiMeta(planet.lords.rashi);
                        const degInSign = ((planet.longitude % 30) + 30) % 30;
                        const owned = cuspsOwnedByPlanet[pKey];
                        return (
                          <tr key={pKey} className="hover:bg-[#F5F0E6]/60">
                            <td className="py-2 pr-2 font-medium text-[#1E1B18]">
                              {PLANET_DISPLAY[pKey].name}
                              {planet.is_retrograde && (
                                <span className="ml-1 font-mono text-[11px] text-[#7C241D]">
                                  (R)
                                </span>
                              )}
                            </td>
                            <td className="py-2 px-2">{rashiMeta.english}</td>
                            <td className="py-2 px-2 font-mono">{formatDms(degInSign)}</td>
                            <td className="py-2 px-2 font-mono font-semibold text-[#1E1B18]">
                              H{planet.house}
                            </td>
                            <td className="py-2 px-2 font-mono text-[#5C5449]">
                              {owned.length > 0 ? owned.join(", ") : "—"}
                            </td>
                            <td className="py-2 px-2 font-mono">
                              {PLANET_DISPLAY[planet.lords.sign_lord].abbr}
                            </td>
                            <td className="py-2 px-2 font-mono">
                              {PLANET_DISPLAY[planet.lords.star_lord].abbr}
                            </td>
                            <td className="py-2 px-2 font-mono font-semibold text-[#7C241D]">
                              {PLANET_DISPLAY[planet.lords.sub_lord].abbr}
                            </td>
                            <td className="py-2 pl-2 font-mono text-[#5C5449]">
                              {PLANET_DISPLAY[planet.lords.sub_sub_lord].abbr}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Sub-Tab 3: 4-Level Significators */}
              {activeSubTab === "significators" && (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2.5">
                    <div className="font-mono text-[11px] text-[#5C5449]">
                      Node Rule:{" "}
                      <span className="text-[#1E1B18] font-medium">
                        {formatLabelToken(payload.significators.node_agent_rule)}
                      </span>
                    </div>
                    <div
                      role="group"
                      aria-label="Significator View Mode"
                      className="inline-flex border border-[#D8CFC0] rounded-[2px] overflow-hidden"
                    >
                      <button
                        type="button"
                        onClick={() => setSigMode("by_house")}
                        className={`px-3 py-1 text-[11px] font-medium cursor-pointer ${
                          sigMode === "by_house"
                            ? "bg-[#7C241D] text-[#FAF7F0]"
                            : "bg-[#F5F0E6] text-[#5C5449] hover:text-[#1E1B18]"
                        }`}
                      >
                        By House (1–12)
                      </button>
                      <button
                        type="button"
                        onClick={() => setSigMode("by_planet")}
                        className={`px-3 py-1 text-[11px] font-medium border-l border-[#D8CFC0] cursor-pointer ${
                          sigMode === "by_planet"
                            ? "bg-[#7C241D] text-[#FAF7F0]"
                            : "bg-[#F5F0E6] text-[#5C5449] hover:text-[#1E1B18]"
                        }`}
                      >
                        By Planet
                      </button>
                    </div>
                  </div>

                  {sigMode === "by_house" ? (
                    <div className="space-y-2">
                      <p className="text-[11px] text-[#5C5449]">
                        KP Hierarchy: <strong className="text-[#1E1B18]">A</strong> =
                        Planets in occupants&apos; star ·{" "}
                        <strong className="text-[#1E1B18]">B</strong> = Occupants ·{" "}
                        <strong className="text-[#1E1B18]">C</strong> = Planets in cusp lord&apos;s
                        star · <strong className="text-[#1E1B18]">D</strong> = Cusp lord.
                      </p>
                      <div className="overflow-x-auto">
                        <table className="w-full text-left border-collapse text-[12px]">
                          <thead>
                            <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                              <th className="py-2 pr-2">House</th>
                              <th className="py-2 px-2">Cusp L.</th>
                              <th className="py-2 px-2">Level A</th>
                              <th className="py-2 px-2">Level B</th>
                              <th className="py-2 px-2">Level C</th>
                              <th className="py-2 px-2">Level D</th>
                              <th className="py-2 pl-2">All Ordered</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                            {Array.from({ length: 12 }, (_, idx) => String(idx + 1)).map(
                              (hKey) => {
                                const sig = payload.significators.by_house[hKey];
                                if (!sig) return null;
                                return (
                                  <tr key={hKey} className="hover:bg-[#F5F0E6]/60">
                                    <td className="py-2 pr-2 font-mono font-semibold text-[#1E1B18]">
                                      H{String(sig.house_number).padStart(2, "0")}
                                    </td>
                                    <td className="py-2 px-2 font-mono text-[#9A6B26] font-semibold">
                                      {PLANET_DISPLAY[sig.cusp_lord].abbr}
                                    </td>
                                    <td className="py-2 px-2">
                                      <PlanetPillList planets={sig.level_a} />
                                    </td>
                                    <td className="py-2 px-2">
                                      <PlanetPillList planets={sig.level_b} />
                                    </td>
                                    <td className="py-2 px-2">
                                      <PlanetPillList planets={sig.level_c} />
                                    </td>
                                    <td className="py-2 px-2">
                                      <PlanetPillList planets={sig.level_d} />
                                    </td>
                                    <td className="py-2 pl-2">
                                      <PlanetPillList planets={sig.all_significators} />
                                    </td>
                                  </tr>
                                );
                              },
                            )}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left border-collapse text-[12px]">
                        <thead>
                          <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                            <th className="py-2 pr-2">Planet</th>
                            <th className="py-2 px-2">Direct Houses</th>
                            <th className="py-2 px-2">Node Agent For</th>
                            <th className="py-2 pl-2">Combined Signified Houses</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                          {VEDIC_PLANET_ORDER.map((pKey) => {
                            const row = payload.significators.by_planet[pKey];
                            if (!row) return null;
                            return (
                              <tr key={pKey} className="hover:bg-[#F5F0E6]/60">
                                <td className="py-2 pr-2 font-medium text-[#1E1B18]">
                                  {PLANET_DISPLAY[pKey].name}
                                </td>
                                <td className="py-2 px-2 font-mono text-[#5C5449]">
                                  {row.direct_houses.length > 0
                                    ? row.direct_houses.join(", ")
                                    : "—"}
                                </td>
                                <td className="py-2 px-2">
                                  <PlanetPillList planets={row.agent_for_planets} />
                                </td>
                                <td className="py-2 pl-2 font-mono font-semibold text-[#7C241D]">
                                  {row.combined_houses.length > 0
                                    ? row.combined_houses.join(", ")
                                    : "—"}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
