"use client";

import { useState } from "react";
import { WesternWheelSvg } from "@/components/charts/WesternWheelSvg";
import {
  NoActiveProfileCard,
  SystemErrorBanner,
  SystemLedgerHeader,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import { useSystemChartCache } from "@/hooks/useSystemChartCache";
import { fetchWesternChart } from "@/lib/api-client";
import {
  WESTERN_ASPECT_STYLE,
  WESTERN_BODY_DISPLAY,
  WESTERN_BODY_ORDER,
  WESTERN_SIGNS_ORDER,
  buildDefaultWesternRequest,
  getWesternSignMeta,
} from "@/lib/multi-system-helpers";
import { HOUSE_SYSTEM_OPTIONS, formatDms } from "@/lib/vedic-helpers";
import type {
  WesternAspectBodyKey,
  WesternAspectPayload,
  WesternAspectTypeOption,
  WesternChartEnvelope,
  WesternChartRequestPayload,
} from "@/types/multi-system";
import type { ProfileResponse } from "@/types/taravya";
import type { HouseSystemOption, NodeTypeOption } from "@/types/vedic";

interface WesternWorkspaceProps {
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
}

type WesternSubTabId = "aspects" | "planets" | "cusps";
type AspectDisplayMode = "ledger" | "matrix";
type AspectNatureFilter = "all" | "hard" | "soft";

const EDITABLE_MAJOR_ASPECTS: readonly WesternAspectTypeOption[] = [
  "conjunction",
  "opposition",
  "trine",
  "square",
  "sextile",
];

function findMatrixAspect(
  aspects: readonly WesternAspectPayload[],
  rowBody: WesternAspectBodyKey,
  colBody: WesternAspectBodyKey,
): { aspect: WesternAspectPayload; index: number } | null {
  for (let idx = 0; idx < aspects.length; idx += 1) {
    const a = aspects[idx];
    if (
      (a.body_a === rowBody && a.body_b === colBody) ||
      (a.body_a === colBody && a.body_b === rowBody)
    ) {
      return { aspect: a, index: idx };
    }
  }
  return null;
}

export function WesternWorkspace({
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
}: WesternWorkspaceProps) {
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
  } = useSystemChartCache<WesternChartRequestPayload, WesternChartEnvelope>(
    profileId,
    buildDefaultWesternRequest(profileId),
    fetchWesternChart,
  );

  const [rulesExpanded, setRulesExpanded] = useState<boolean>(false);
  const [activeSubTab, setActiveSubTab] = useState<WesternSubTabId>("aspects");
  const [aspectDisplayMode, setAspectDisplayMode] = useState<AspectDisplayMode>("ledger");
  const [aspectFilter, setAspectFilter] = useState<AspectNatureFilter>("all");
  const [highlightedBody, setHighlightedBody] = useState<WesternAspectBodyKey | null>(null);
  const [highlightedAspectIdx, setHighlightedAspectIdx] = useState<number | null>(null);

  if (!activeProfile) {
    return (
      <NoActiveProfileCard
        systemTitle="Western Tropical"
        description="Tropical horoscope wheel, Placidus/Equal house cusps, Chiron, element/modality tallies, and Ptolemaic aspect matrices require a Birth Profile."
        onOpenNewProfileDrawer={onOpenNewProfileDrawer}
        onSelectProfilesTab={onSelectProfilesTab}
      />
    );
  }

  const payload = chartState?.chart.payload ?? null;

  const handleSelectBody = (body: WesternAspectBodyKey | null) => {
    setHighlightedAspectIdx(null);
    setHighlightedBody(body);
  };

  const handleOrbChange = (aspectKey: WesternAspectTypeOption, value: number) => {
    const currentOrbs = { ...(requestConfig.aspect_orbs ?? {}) };
    currentOrbs[aspectKey] = value;
    applyConfig({ aspect_orbs: currentOrbs });
  };

  // Build list of active bodies (for tables & matrix) matching backend flags
  const activePlanetKeys = payload
    ? WESTERN_BODY_ORDER.filter((k) => Boolean(payload.planets[k]))
    : [];
  const matrixBodies: WesternAspectBodyKey[] = payload
    ? [
        ...activePlanetKeys,
        ...(payload.config.include_angles_in_aspects
          ? (["ascendant", "midheaven"] as const)
          : []),
      ]
    : [];

  const filteredAspectsWithIndex = payload
    ? payload.aspects
        .map((aspect, index) => ({ aspect, index }))
        .filter(({ aspect }) => {
          if (highlightedBody) {
            if (aspect.body_a !== highlightedBody && aspect.body_b !== highlightedBody) {
              return false;
            }
          }
          if (aspectFilter === "hard") {
            return WESTERN_ASPECT_STYLE[aspect.aspect_type].isHard;
          }
          if (aspectFilter === "soft") {
            return !WESTERN_ASPECT_STYLE[aspect.aspect_type].isHard;
          }
          return true;
        })
    : [];

  return (
    <div className="space-y-5">
      <SystemLedgerHeader
        eyebrow="Western Tropical Zodiac · Ptolemaic Reference"
        profile={activeProfile}
        engineVersion={payload?.engine_version}
        cacheBadgeLabel={cacheBadgeLabel}
        accentReadout={
          payload
            ? `ASC ${getWesternSignMeta(payload.ascendant_sign).abbr} ${formatDms(payload.houses.ascendant % 30)} · MC ${getWesternSignMeta(payload.midheaven_sign).abbr} ${formatDms(payload.houses.midheaven % 30)}`
            : null
        }
        isFetching={isFetching}
        onRefresh={refresh}
        rulesExpanded={rulesExpanded}
        onToggleRules={() => setRulesExpanded((prev) => !prev)}
        rulesButtonLabel="Body & Orb Rules"
      >
        {/* Primary Controls */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              House System (Tropical)
            </span>
            <select
              aria-label="Western House System"
              value={requestConfig.house_system}
              onChange={(e) =>
                applyConfig({ house_system: e.target.value as HouseSystemOption })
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
              Lunar Node Convention
            </span>
            <select
              aria-label="Western Node Type"
              value={requestConfig.node_type}
              onChange={(e) =>
                applyConfig({ node_type: e.target.value as NodeTypeOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              <option value="true">True Node (Western Standard)</option>
              <option value="mean">Mean Node</option>
            </select>
          </label>

          <div className="flex flex-col justify-end gap-1.5 pb-1">
            <label className="inline-flex items-center gap-2 text-[12px] text-[#1E1B18] cursor-pointer">
              <input
                type="checkbox"
                checked={requestConfig.include_minor_aspects}
                onChange={(e) =>
                  applyConfig({ include_minor_aspects: e.target.checked })
                }
                className="accent-[#7C241D]"
              />
              <span>Include Minor Harmonic Aspects</span>
            </label>
          </div>
        </div>

        {/* Collapsible Body & Orb Options */}
        {rulesExpanded && (
          <div className="border-t border-[#D8CFC0] pt-3 space-y-3 bg-[#F5F0E6]/60 p-3 rounded-[2px]">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Included Celestial Points &amp; Aspect Orbs
              </span>
              <button
                type="button"
                onClick={() => replaceConfig(buildDefaultWesternRequest(profileId))}
                className="font-mono text-[11px] text-[#7C241D] hover:underline cursor-pointer"
              >
                Reset Western Defaults
              </button>
            </div>

            <div className="flex flex-wrap gap-x-5 gap-y-2 text-[12px] text-[#1E1B18]">
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={requestConfig.include_chiron}
                  onChange={(e) => applyConfig({ include_chiron: e.target.checked })}
                  className="accent-[#7C241D]"
                />
                <span>Include Chiron</span>
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={requestConfig.include_lunar_nodes}
                  onChange={(e) =>
                    applyConfig({ include_lunar_nodes: e.target.checked })
                  }
                  className="accent-[#7C241D]"
                />
                <span>Include North/South Nodes</span>
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={requestConfig.include_angles_in_aspects}
                  onChange={(e) =>
                    applyConfig({ include_angles_in_aspects: e.target.checked })
                  }
                  className="accent-[#7C241D]"
                />
                <span>Include ASC &amp; MC in Aspects</span>
              </label>
            </div>

            {payload && (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-1">
                {EDITABLE_MAJOR_ASPECTS.map((aspKey) => {
                  const activeOrb =
                    requestConfig.aspect_orbs?.[aspKey] ??
                    payload.config.aspect_orbs[aspKey] ??
                    8;
                  return (
                    <label key={aspKey} className="flex flex-col gap-1">
                      <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                        {WESTERN_ASPECT_STYLE[aspKey].label} Orb
                      </span>
                      <input
                        type="number"
                        min={0.5}
                        max={12}
                        step={0.5}
                        value={activeOrb}
                        onChange={(e) => {
                          const v = Number.parseFloat(e.target.value);
                          if (!Number.isNaN(v) && v >= 0.5 && v <= 12) {
                            handleOrbChange(aspKey, v);
                          }
                        }}
                        className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1 text-[11px] font-mono tabular-nums rounded-[2px]"
                      />
                    </label>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </SystemLedgerHeader>

      {errorBanner && <SystemErrorBanner error={errorBanner} onRetry={refresh} />}

      {isWaitingFirstPayload && (
        <SystemLoadingPanel
          label="Computing Western Tropical Wheel..."
          detail="Calculating Tropical planetary longitudes, Placidus/selected cusps, and Ptolemaic aspect orbs via POST /api/v1/charts/western."
        />
      )}

      {payload && (
        <div className="grid grid-cols-1 xl:grid-cols-[minmax(440px,510px)_1fr] gap-6 items-start">
          {/* Left Column: Pure-SVG Wheel + Element/Modality Tallies */}
          <div className="space-y-4">
            <WesternWheelSvg
              chart={payload}
              highlightedBody={highlightedBody}
              highlightedAspectIdx={highlightedAspectIdx}
              onSelectBody={handleSelectBody}
            />

            {/* Element & Modality Summary Card */}
            <section
              aria-label="Element and Modality Counts"
              className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3"
            >
              <h2 className="font-serif text-[15px] font-semibold text-[#1E1B18] border-b border-[#D8CFC0] pb-1.5">
                Classical Temperament Balance
              </h2>

              <div className="grid grid-cols-2 gap-3 text-[12px]">
                <div className="space-y-1.5">
                  <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
                    Elements
                  </div>
                  <div className="grid grid-cols-2 gap-1.5 font-mono tabular-nums">
                    {(["fire", "earth", "air", "water"] as const).map((el) => (
                      <div
                        key={el}
                        className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1 rounded-[2px] flex justify-between"
                      >
                        <span className="capitalize text-[#5C5449]">{el}</span>
                        <span className="font-semibold text-[#1E1B18]">
                          {payload.element_counts[el]}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="space-y-1.5">
                  <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
                    Modalities
                  </div>
                  <div className="space-y-1.5 font-mono tabular-nums">
                    {(["cardinal", "fixed", "mutable"] as const).map((mod) => (
                      <div
                        key={mod}
                        className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1 rounded-[2px] flex justify-between"
                      >
                        <span className="capitalize text-[#5C5449]">{mod}</span>
                        <span className="font-semibold text-[#1E1B18]">
                          {payload.modality_counts[mod]}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </section>
          </div>

          {/* Right Column: Aspects Ledger/Matrix, Planets & Cusps */}
          <section
            aria-label="Western Reference Tables"
            className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] min-w-0"
          >
            <div className="border-b border-[#D8CFC0] px-3 pt-2.5 flex flex-wrap items-center justify-between gap-2 bg-[#F5F0E6]/70">
              <div role="tablist" aria-label="Western Sections" className="flex flex-wrap gap-1">
                {(
                  [
                    { id: "aspects", label: `Aspects (${payload.aspects.length})` },
                    { id: "planets", label: `Planets (${activePlanetKeys.length})` },
                    { id: "cusps", label: "House Cusps & Angles" },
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
                  Recalculating Tropical Wheel...
                </span>
              )}
            </div>

            <div className="p-4">
              {/* Tab 1: Aspects Ledger + Matrix Toggle */}
              {activeSubTab === "aspects" && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {(["all", "hard", "soft"] as const).map((flt) => (
                        <button
                          key={flt}
                          type="button"
                          onClick={() => setAspectFilter(flt)}
                          className={`px-2 py-1 font-mono text-[11px] rounded-[2px] border cursor-pointer capitalize ${
                            aspectFilter === flt
                              ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
                              : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449] hover:text-[#1E1B18]"
                          }`}
                        >
                          {flt}
                        </button>
                      ))}
                      {highlightedBody && (
                        <button
                          type="button"
                          onClick={() => setHighlightedBody(null)}
                          className="ml-1 px-2 py-1 font-mono text-[11px] rounded-[2px] border border-[#9A6B26] bg-[#FAF7F0] text-[#7C241D] cursor-pointer"
                        >
                          Body: {WESTERN_BODY_DISPLAY[highlightedBody].abbr} ×
                        </button>
                      )}
                    </div>

                    <div
                      role="group"
                      aria-label="Aspect View"
                      className="inline-flex border border-[#D8CFC0] rounded-[2px] overflow-hidden"
                    >
                      <button
                        type="button"
                        onClick={() => setAspectDisplayMode("ledger")}
                        className={`px-2.5 py-1 text-[11px] font-medium cursor-pointer ${
                          aspectDisplayMode === "ledger"
                            ? "bg-[#7C241D] text-[#FAF7F0]"
                            : "bg-[#F5F0E6] text-[#5C5449]"
                        }`}
                      >
                        Ledger
                      </button>
                      <button
                        type="button"
                        onClick={() => setAspectDisplayMode("matrix")}
                        className={`px-2.5 py-1 text-[11px] font-medium border-l border-[#D8CFC0] cursor-pointer ${
                          aspectDisplayMode === "matrix"
                            ? "bg-[#7C241D] text-[#FAF7F0]"
                            : "bg-[#F5F0E6] text-[#5C5449]"
                        }`}
                      >
                        Matrix
                      </button>
                    </div>
                  </div>

                  {aspectDisplayMode === "ledger" ? (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left border-collapse text-[12px]">
                        <thead>
                          <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                            <th className="py-2 pr-2">Body A</th>
                            <th className="py-2 px-2">Aspect</th>
                            <th className="py-2 px-2">Body B</th>
                            <th className="py-2 px-2">Exact</th>
                            <th className="py-2 px-2">Sep.</th>
                            <th className="py-2 px-2">Orb</th>
                            <th className="py-2 pl-2">Phase</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                          {filteredAspectsWithIndex.length === 0 ? (
                            <tr>
                              <td colSpan={7} className="py-4 text-center text-[#5C5449]">
                                No matching aspects within configured orb thresholds.
                              </td>
                            </tr>
                          ) : (
                            filteredAspectsWithIndex.map(({ aspect, index }) => {
                              const style = WESTERN_ASPECT_STYLE[aspect.aspect_type];
                              const selected = highlightedAspectIdx === index;
                              return (
                                <tr
                                  key={`${aspect.body_a}-${aspect.body_b}-${aspect.aspect_type}-${index}`}
                                  onClick={() =>
                                    setHighlightedAspectIdx(selected ? null : index)
                                  }
                                  className={`cursor-pointer ${
                                    selected ? "bg-[#F5F0E6]" : "hover:bg-[#F5F0E6]/60"
                                  }`}
                                >
                                  <td className="py-2 pr-2 font-medium text-[#1E1B18]">
                                    {WESTERN_BODY_DISPLAY[aspect.body_a].name}
                                  </td>
                                  <td
                                    className={`py-2 px-2 font-mono font-semibold ${
                                      style.isHard ? "text-[#7C241D]" : "text-[#9A6B26]"
                                    }`}
                                  >
                                    {style.symbol} {style.label}
                                  </td>
                                  <td className="py-2 px-2 font-medium text-[#1E1B18]">
                                    {WESTERN_BODY_DISPLAY[aspect.body_b].name}
                                  </td>
                                  <td className="py-2 px-2 font-mono text-[#5C5449]">
                                    {aspect.exact_angle_deg}°
                                  </td>
                                  <td className="py-2 px-2 font-mono text-[#5C5449]">
                                    {aspect.separation_deg.toFixed(2)}°
                                  </td>
                                  <td className="py-2 px-2 font-mono font-medium text-[#1E1B18]">
                                    {formatDms(aspect.orb_deg)}
                                  </td>
                                  <td className="py-2 pl-2 font-mono text-[11px] capitalize text-[#5C5449]">
                                    {aspect.phase}
                                  </td>
                                </tr>
                              );
                            })
                          )}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="border-collapse text-[11px] font-mono tabular-nums">
                        <thead>
                          <tr>
                            <th className="p-1 text-left text-[#5C5449]">Body</th>
                            {matrixBodies.map((colKey) => (
                              <th
                                key={`col-${colKey}`}
                                className="p-1 text-center text-[#5C5449] min-w-[30px]"
                              >
                                {WESTERN_BODY_DISPLAY[colKey].abbr}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {matrixBodies.map((rowKey, rowIdx) => (
                            <tr key={`row-${rowKey}`} className="border-t border-[#D8CFC0]/60">
                              <th className="py-1 pr-2 text-left text-[#1E1B18] font-semibold">
                                {WESTERN_BODY_DISPLAY[rowKey].abbr}
                              </th>
                              {matrixBodies.map((colKey, colIdx) => {
                                if (colIdx === rowIdx) {
                                  return (
                                    <td
                                      key={`cell-${rowKey}-${colKey}`}
                                      className="p-1 text-center bg-[#F5F0E6] text-[#9A6B26]"
                                    >
                                      ·
                                    </td>
                                  );
                                }
                                if (colIdx > rowIdx) {
                                  return (
                                    <td
                                      key={`cell-${rowKey}-${colKey}`}
                                      className="p-1 text-center text-[#D8CFC0]"
                                    />
                                  );
                                }
                                const hit = findMatrixAspect(payload.aspects, rowKey, colKey);
                                if (!hit) {
                                  return (
                                    <td
                                      key={`cell-${rowKey}-${colKey}`}
                                      className="p-1 text-center border border-[#D8CFC0]/40 text-[#D8CFC0]"
                                    >
                                      —
                                    </td>
                                  );
                                }
                                const st = WESTERN_ASPECT_STYLE[hit.aspect.aspect_type];
                                const isSel = highlightedAspectIdx === hit.index;
                                return (
                                  <td
                                    key={`cell-${rowKey}-${colKey}`}
                                    title={`${WESTERN_BODY_DISPLAY[rowKey].name} ${st.label} ${WESTERN_BODY_DISPLAY[colKey].name} (${hit.aspect.orb_deg.toFixed(2)}° ${hit.aspect.phase})`}
                                    onClick={() =>
                                      setHighlightedAspectIdx(isSel ? null : hit.index)
                                    }
                                    className={`p-1 text-center border border-[#D8CFC0] cursor-pointer font-semibold ${
                                      isSel ? "bg-[#7C241D] text-[#FAF7F0]" : "hover:bg-[#F5F0E6]"
                                    } ${
                                      !isSel
                                        ? st.isHard
                                          ? "text-[#7C241D]"
                                          : "text-[#9A6B26]"
                                        : ""
                                    }`}
                                  >
                                    {st.symbol}
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

              {/* Tab 2: Tropical Planets */}
              {activeSubTab === "planets" && (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse text-[12px]">
                    <thead>
                      <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                        <th className="py-2 pr-2">Body</th>
                        <th className="py-2 px-2">Sign</th>
                        <th className="py-2 px-2">Degree</th>
                        <th className="py-2 px-2">House</th>
                        <th className="py-2 px-2">Element / Mode</th>
                        <th className="py-2 pl-2 text-right">Speed (°/d)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                      {activePlanetKeys.map((pKey) => {
                        const p = payload.planets[pKey];
                        if (!p) return null;
                        const sMeta = getWesternSignMeta(p.sign);
                        const dMeta = WESTERN_BODY_DISPLAY[pKey];
                        const isSelected = highlightedBody === pKey;
                        return (
                          <tr
                            key={pKey}
                            onClick={() => handleSelectBody(isSelected ? null : pKey)}
                            className={`cursor-pointer ${
                              isSelected ? "bg-[#F5F0E6]" : "hover:bg-[#F5F0E6]/60"
                            }`}
                          >
                            <td className="py-2 pr-2 font-medium text-[#1E1B18]">
                              {dMeta.symbol} {dMeta.name}
                              {p.position.is_retrograde && (
                                <span className="ml-1 font-mono text-[11px] text-[#7C241D]">
                                  (R)
                                </span>
                              )}
                            </td>
                            <td className="py-2 px-2">
                              {sMeta.symbol} {sMeta.name}
                            </td>
                            <td className="py-2 px-2 font-mono">
                              {formatDms(p.degree_in_sign)}
                            </td>
                            <td className="py-2 px-2 font-mono font-semibold">H{p.house}</td>
                            <td className="py-2 px-2 text-[#5C5449] capitalize">
                              {p.element} · {p.modality}
                            </td>
                            <td className="py-2 pl-2 text-right font-mono text-[#5C5449]">
                              {p.position.speed_longitude.toFixed(3)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Tab 3: House Cusps & Angles */}
              {activeSubTab === "cusps" && (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-[12px]">
                    {[
                      { label: "Ascendant (ASC)", lon: payload.houses.ascendant },
                      { label: "Midheaven (MC)", lon: payload.houses.midheaven },
                      { label: "Vertex", lon: payload.houses.vertex },
                      { label: "ARMC", lon: payload.houses.armc },
                      { label: "Eq. Ascendant", lon: payload.houses.equatorial_ascendant },
                    ].map((pt) => {
                      const signIdx = Math.floor(((pt.lon % 360) + 360) % 360 / 30);
                      const sMeta = WESTERN_SIGNS_ORDER[signIdx] ?? WESTERN_SIGNS_ORDER[0];
                      return (
                        <div
                          key={pt.label}
                          className="border border-[#D8CFC0] bg-[#F5F0E6] p-2.5 rounded-[2px]"
                        >
                          <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                            {pt.label}
                          </div>
                          <div className="mt-1 font-mono text-[13px] font-semibold text-[#1E1B18] tabular-nums">
                            {sMeta.abbr} {formatDms(pt.lon % 30)}
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse text-[12px]">
                      <thead>
                        <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                          <th className="py-2 pr-2">Cusp</th>
                          <th className="py-2 px-2">Tropical Sign</th>
                          <th className="py-2 px-2">Degree in Sign</th>
                          <th className="py-2 pl-2 text-right">Ecliptic Lon.</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                        {payload.houses.cusps.map((cuspLon, idx) => {
                          const houseNum = idx + 1;
                          const norm = ((cuspLon % 360) + 360) % 360;
                          const signMeta =
                            WESTERN_SIGNS_ORDER[Math.floor(norm / 30)] ??
                            WESTERN_SIGNS_ORDER[0];
                          const isAngle =
                            houseNum === 1 || houseNum === 4 || houseNum === 7 || houseNum === 10;
                          return (
                            <tr
                              key={houseNum}
                              className={isAngle ? "bg-[#F5F0E6]/70" : "hover:bg-[#F5F0E6]/50"}
                            >
                              <td className="py-2 pr-2 font-mono font-semibold text-[#1E1B18]">
                                H{String(houseNum).padStart(2, "0")}
                                {houseNum === 1
                                  ? " (ASC)"
                                  : houseNum === 4
                                    ? " (IC)"
                                    : houseNum === 7
                                      ? " (DSC)"
                                      : houseNum === 10
                                        ? " (MC)"
                                        : ""}
                              </td>
                              <td className="py-2 px-2">
                                {signMeta.symbol} {signMeta.name}
                              </td>
                              <td className="py-2 px-2 font-mono font-medium">
                                {formatDms(norm % 30)}
                              </td>
                              <td className="py-2 pl-2 text-right font-mono text-[#5C5449]">
                                {formatDms(norm)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
