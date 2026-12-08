"use client";

import { useState } from "react";
import { NorthIndianChartSvg } from "@/components/charts/NorthIndianChartSvg";
import { SouthIndianChartSvg } from "@/components/charts/SouthIndianChartSvg";
import { LocationAutocompleteInput } from "@/components/workspace/shared/LocationAutocompleteInput";
import {
  NoActiveProfileCard,
  SystemErrorBanner,
  SystemLedgerHeader,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import { useSystemChartCache } from "@/hooks/useSystemChartCache";
import { fetchVarshaphalChart } from "@/lib/api-client";
import { mapSuggestionToFormFields } from "@/lib/location-helpers";
import {
  buildDefaultVarshaphalRequest,
  buildVarshaphalD1Adapter,
  clampVarshaYear,
  computeActiveTajikaYear,
  isMuddaDashaActive,
} from "@/lib/m6-helpers";
import {
  CLASSICAL_SEVEN_ORDER,
  PLANET_DISPLAY,
  SIDEREAL_AYANAMSA_OPTIONS,
  formatDms,
  formatUtcWithWeekdayInTimezone,
  getRashiMeta,
} from "@/lib/vedic-helpers";
import type { VarshaphalEnvelope, VarshaphalRequestPayload } from "@/types/m6-engines";
import type { ProfileResponse } from "@/types/taravya";
import type { AyanamsaOption, NodeTypeOption } from "@/types/vedic";

interface VarshaphalWorkspaceProps {
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
}

type VarshaphalSubTabId = "overview" | "yogas_sahams" | "mudda_dasha";

const VARSHAPHAL_SUB_TABS: readonly { id: VarshaphalSubTabId; label: string }[] = [
  { id: "overview", label: "Varsha Chart & Pancha-Vargiya" },
  { id: "yogas_sahams", label: "Tajika Yogas & Sahams" },
  { id: "mudda_dasha", label: "Mudda Dasha Timeline" },
];

export function VarshaphalWorkspace({
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
}: VarshaphalWorkspaceProps) {
  const profileId = activeProfile?.id ?? "";
  const birthYear = activeProfile
    ? Number.parseInt(activeProfile.birth_date.slice(0, 4), 10) || 2000
    : 2000;
  const fallbackProfile: Pick<ProfileResponse, "id" | "birth_date"> = activeProfile ?? {
    id: "",
    birth_date: "2000-01-01",
  };

  const {
    requestConfig,
    chartState,
    isFetching,
    cacheBadgeLabel,
    errorBanner,
    applyConfig,
    refresh,
  } = useSystemChartCache<VarshaphalRequestPayload, VarshaphalEnvelope>(
    profileId,
    buildDefaultVarshaphalRequest(fallbackProfile),
    fetchVarshaphalChart,
  );

  const [chartStyle, setChartStyle] = useState<"north" | "south">("north");
  const [activeSubTab, setActiveSubTab] = useState<VarshaphalSubTabId>("overview");
  const [yearInput, setYearInput] = useState<string>(String(requestConfig.varsha_year));
  const [showRelocation, setShowRelocation] = useState<boolean>(false);
  const [relocationQuery, setRelocationQuery] = useState<string>("");
  const [relocatedPlaceLabel, setRelocatedPlaceLabel] = useState<string | null>(null);

  if (!activeProfile) {
    return (
      <NoActiveProfileCard
        systemTitle="Tajika Varshaphal"
        description="Annual Solar Return computation, Muntha placement, Varsheshwar selection, Pancha-Vargiya Bala, Sahams, and Mudda Dasha require an immutable Birth Profile."
        onOpenNewProfileDrawer={onOpenNewProfileDrawer}
        onSelectProfilesTab={onSelectProfilesTab}
      />
    );
  }

  const payload = chartState?.chart.payload ?? null;
  const adaptedVarshaD1 = payload ? buildVarshaphalD1Adapter(payload) : null;

  const handleStepYear = (delta: number) => {
    const targetYear = clampVarshaYear(requestConfig.varsha_year + delta, birthYear);
    setYearInput(String(targetYear));
    applyConfig({ varsha_year: targetYear });
  };

  const handleApplyTypedYear = () => {
    const parsed = Number.parseInt(yearInput.trim(), 10);
    const targetYear = clampVarshaYear(
      Number.isFinite(parsed) ? parsed : requestConfig.varsha_year,
      birthYear,
    );
    setYearInput(String(targetYear));
    applyConfig({ varsha_year: targetYear });
  };

  const handleJumpActiveYear = () => {
    const activeYr = computeActiveTajikaYear(activeProfile.birth_date);
    setYearInput(String(activeYr));
    applyConfig({ varsha_year: activeYr });
  };

  const isRelocated =
    requestConfig.varsha_latitude !== null &&
    requestConfig.varsha_latitude !== undefined &&
    requestConfig.varsha_longitude !== null &&
    requestConfig.varsha_longitude !== undefined;

  return (
    <div className="space-y-5">
      <SystemLedgerHeader
        eyebrow="Tajika Varshaphal · Annual Solar Return & Mudda Dasha"
        profile={activeProfile}
        engineVersion={payload?.engine_version}
        cacheBadgeLabel={cacheBadgeLabel}
        accentReadout={
          payload
            ? `Year ${payload.varsha_year} · Age ${payload.completed_years} · ${formatDms(payload.ayanamsa_deg)}`
            : null
        }
        isFetching={isFetching}
        onRefresh={refresh}
      >
        {/* Year Selector Bar & Core Settings */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-end">
          <div className="lg:col-span-5 space-y-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Solar Return Year ({Math.max(1800, birthYear)}–2399)
            </span>
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={() => handleStepYear(-1)}
                disabled={requestConfig.varsha_year <= Math.max(1800, birthYear) || isFetching}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] disabled:opacity-40 cursor-pointer"
              >
                &larr; Prev
              </button>
              <input
                aria-label="Varshaphal Year"
                type="number"
                min={Math.max(1800, birthYear)}
                max={2399}
                value={yearInput}
                onChange={(e) => setYearInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleApplyTypedYear();
                  }
                }}
                className="w-24 border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] tabular-nums text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              />
              <button
                type="button"
                onClick={handleApplyTypedYear}
                disabled={isFetching}
                className="border border-[#7C241D] bg-[#7C241D] px-2.5 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 cursor-pointer"
              >
                Cast Year
              </button>
              <button
                type="button"
                onClick={() => handleStepYear(1)}
                disabled={requestConfig.varsha_year >= 2399 || isFetching}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] disabled:opacity-40 cursor-pointer"
              >
                Next &rarr;
              </button>
              <button
                type="button"
                onClick={handleJumpActiveYear}
                disabled={isFetching}
                className="border border-[#9A6B26] bg-[#FAF3E3] px-2.5 py-1.5 font-mono text-[11px] text-[#9A6B26] rounded-[2px] hover:bg-[#F5E8CA] cursor-pointer"
              >
                Active Year
              </button>
            </div>
          </div>

          <label className="lg:col-span-3 flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Ayanamsa
            </span>
            <select
              aria-label="Varshaphal Ayanamsa"
              value={requestConfig.ayanamsa}
              onChange={(e) => applyConfig({ ayanamsa: e.target.value as AyanamsaOption })}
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
              Lunar Nodes
            </span>
            <select
              aria-label="Varshaphal Node Type"
              value={requestConfig.node_type}
              onChange={(e) => applyConfig({ node_type: e.target.value as NodeTypeOption })}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              <option value="mean">Mean Nodes</option>
              <option value="true">True Nodes</option>
            </select>
          </label>

          <div className="lg:col-span-2 flex justify-end">
            <button
              type="button"
              onClick={() => setShowRelocation((prev) => !prev)}
              className={`w-full border px-2.5 py-1.5 font-mono text-[11px] rounded-[2px] cursor-pointer ${
                isRelocated
                  ? "border-[#9A6B26] bg-[#FAF3E3] text-[#9A6B26]"
                  : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449] hover:border-[#7C241D]"
              }`}
            >
              {showRelocation ? "Hide Relocation" : isRelocated ? "Relocated City" : "Relocate City"}
            </button>
          </div>
        </div>

        {showRelocation && (
          <div className="border-t border-[#D8CFC0] pt-3 grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
            <div className="md:col-span-2">
              <LocationAutocompleteInput
                id="varshaphal-relocation-input"
                compact
                label="Relocated Annual City (Optional · Overrides Birth Place)"
                placeholder="Search city where native spends solar return"
                value={relocationQuery}
                onValueChange={setRelocationQuery}
                onResolved={(suggestion) => {
                  const mapped = mapSuggestionToFormFields(suggestion);
                  setRelocationQuery(mapped.place_name);
                  setRelocatedPlaceLabel(mapped.place_name);
                  applyConfig({
                    varsha_latitude: suggestion.latitude,
                    varsha_longitude: suggestion.longitude,
                    iana_timezone: suggestion.iana_timezone,
                  });
                }}
              />
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] text-[#5C5449] truncate">
                {isRelocated ? `Using: ${relocatedPlaceLabel ?? requestConfig.iana_timezone}` : "Birth Location Active"}
              </span>
              {isRelocated && (
                <button
                  type="button"
                  onClick={() => {
                    setRelocationQuery("");
                    setRelocatedPlaceLabel(null);
                    applyConfig({
                      varsha_latitude: null,
                      varsha_longitude: null,
                      iana_timezone: null,
                    });
                  }}
                  className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 font-mono text-[11px] text-[#7C241D] rounded-[2px] hover:border-[#7C241D] cursor-pointer shrink-0"
                >
                  Reset
                </button>
              )}
            </div>
          </div>
        )}
      </SystemLedgerHeader>

      {errorBanner && <SystemErrorBanner error={errorBanner} onRetry={refresh} />}

      {!payload && !errorBanner ? (
        <SystemLoadingPanel
          label="Computing Tajika Solar Return"
          detail={`Converging exact Sun return to ${activeProfile.name}'s natal longitude via Swiss Ephemeris...`}
        />
      ) : null}

      {payload && adaptedVarshaD1 && (
        <>
          {/* Annual Header Ledger Summary Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1">
              <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Solar Return Moment
              </div>
              <div className="font-mono text-[12px] font-semibold text-[#1E1B18] tabular-nums">
                {formatUtcWithWeekdayInTimezone(payload.solar_return_utc, payload.iana_timezone)}
              </div>
              <div className="font-mono text-[10px] text-[#5C5449] tabular-nums">
                {payload.solar_return_utc.slice(0, 19).replace("T", " ")} UTC ·{" "}
                {payload.is_daytime_return ? "Day Return" : "Night Return"}
              </div>
            </div>

            <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1">
              <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Varsha Lagna
              </div>
              <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                {getRashiMeta(payload.varsha_lagna_rashi).english}{" "}
                <span className="text-[12px] font-normal text-[#5C5449]">
                  ({getRashiMeta(payload.varsha_lagna_rashi).sanskrit})
                </span>
              </div>
              <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                {formatDms(payload.varsha_lagna_longitude)} · Lord:{" "}
                {PLANET_DISPLAY[payload.panchadhikari.varsha_lagna_lord].name}
              </div>
            </div>

            <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1">
              <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Muntha Placement
              </div>
              <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                {getRashiMeta(payload.muntha_rashi).english}{" "}
                <span className="font-mono text-[12px] text-[#7C241D]">
                  · House {payload.muntha_house_from_varsha_lagna}
                </span>
              </div>
              <div className="font-mono text-[11px] text-[#5C5449]">
                Muntha Lord: {PLANET_DISPLAY[payload.panchadhikari.muntha_lord].name}
              </div>
            </div>

            <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1">
              <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Varsheshwar (Year Lord)
              </div>
              <div className="font-serif text-[16px] font-semibold text-[#7C241D]">
                {PLANET_DISPLAY[payload.panchadhikari.varsheshwar].name}{" "}
                <span className="font-mono text-[12px] text-[#1E1B18] tabular-nums">
                  ({payload.panchadhikari.varsheshwar_biswas.toFixed(2)} Biswas)
                </span>
              </div>
              <div className="text-[11px] text-[#5C5449] leading-snug">
                House {payload.panchadhikari.varsheshwar_house_from_lagna} from Varsha Lagna
                {payload.panchadhikari.varsheshwar_aspects_lagna ? " · Aspects Lagna" : ""}
              </div>
            </div>
          </div>

          {/* Sub-Tabs */}
          <div
            role="tablist"
            aria-label="Varshaphal Sections"
            className="flex flex-wrap gap-1 border-b border-[#D8CFC0]"
          >
            {VARSHAPHAL_SUB_TABS.map((tab) => {
              const selected = activeSubTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => setActiveSubTab(tab.id)}
                  className={`px-4 py-2 text-[13px] font-medium border border-b-0 rounded-t-[2px] cursor-pointer transition-colors ${
                    selected
                      ? "border-[#D8CFC0] bg-[#FAF7F0] text-[#7C241D] -mb-[1px] pb-[9px]"
                      : "border-transparent text-[#5C5449] hover:text-[#1E1B18] hover:bg-[#FAF7F0]/60"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          {activeSubTab === "overview" && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              {/* Annual Chart SVG */}
              <div className="lg:col-span-5 border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                    Varshaphal D1 Chart ({payload.varsha_year})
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
                    varga={adaptedVarshaD1}
                    basePlanets={payload.planets}
                    title={`Varsha Kundli · ${payload.varsha_year}`}
                    legendText={`Muntha in H${payload.muntha_house_from_varsha_lagna} (${getRashiMeta(payload.muntha_rashi).short})`}
                    footerRightText={`Varsheshwar: ${PLANET_DISPLAY[payload.panchadhikari.varsheshwar].abbr}`}
                  />
                ) : (
                  <SouthIndianChartSvg
                    varga={adaptedVarshaD1}
                    basePlanets={payload.planets}
                    title={`Varsha Kundli · ${payload.varsha_year}`}
                    centerLabel={`Muntha H${payload.muntha_house_from_varsha_lagna} (${getRashiMeta(payload.muntha_rashi).short})`}
                  />
                )}

                <div className="border-t border-[#D8CFC0] pt-2.5 text-[11px] text-[#5C5449] space-y-1">
                  <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
                    Panchadhikari Contenders
                  </div>
                  <div className="grid grid-cols-2 gap-1 font-mono text-[11px]">
                    <span>Muntha Lord: {PLANET_DISPLAY[payload.panchadhikari.muntha_lord].name}</span>
                    <span>Birth Lagna: {PLANET_DISPLAY[payload.panchadhikari.birth_lagna_lord].name}</span>
                    <span>Varsha Lagna: {PLANET_DISPLAY[payload.panchadhikari.varsha_lagna_lord].name}</span>
                    <span>Tri-Rashi: {PLANET_DISPLAY[payload.panchadhikari.tri_rashi_pati].name}</span>
                    <span>Din-Ratri: {PLANET_DISPLAY[payload.panchadhikari.din_ratri_pati].name}</span>
                  </div>
                  <p className="text-[11px] italic pt-1">{payload.panchadhikari.selection_reason}</p>
                </div>
              </div>

              {/* Pancha-Vargiya Bala Table */}
              <div className="lg:col-span-7 border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3 overflow-x-auto">
                <div>
                  <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                    Pancha-Vargiya Bala (Max 20 Biswas)
                  </span>
                  <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                    Annual Strength Table
                  </h2>
                </div>
                <table className="w-full text-left border-collapse text-[12px]">
                  <thead>
                    <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase text-[#5C5449]">
                      <th className="py-2 pr-3">Graha</th>
                      <th className="py-2 px-2 text-right">Kshetra</th>
                      <th className="py-2 px-2 text-right">Uchcha</th>
                      <th className="py-2 px-2 text-right">Hadda</th>
                      <th className="py-2 px-2 text-right">Drekkana</th>
                      <th className="py-2 px-2 text-right">Navamsha</th>
                      <th className="py-2 pl-2 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {CLASSICAL_SEVEN_ORDER.map((planet) => {
                      const row = payload.panchavargiya_bala[planet];
                      const isVarshesh = payload.panchadhikari.varsheshwar === planet;
                      return (
                        <tr
                          key={planet}
                          className={`border-b border-[#D8CFC0]/60 ${
                            isVarshesh ? "bg-[#FAF3E3]" : ""
                          }`}
                        >
                          <td className="py-2 pr-3 font-medium text-[#1E1B18]">
                            {PLANET_DISPLAY[planet].name}
                            {isVarshesh && (
                              <span className="ml-2 border border-[#7C241D] bg-[#FAF0EE] px-1.5 py-0.5 font-mono text-[9px] text-[#7C241D] rounded-[2px]">
                                VARSHESH
                              </span>
                            )}
                          </td>
                          <td className="py-2 px-2 text-right font-mono tabular-nums text-[#5C5449]">
                            {row.kshetra_bala.toFixed(2)}
                          </td>
                          <td className="py-2 px-2 text-right font-mono tabular-nums text-[#5C5449]">
                            {row.uchcha_bala.toFixed(2)}
                          </td>
                          <td className="py-2 px-2 text-right font-mono tabular-nums text-[#5C5449]">
                            {row.hadda_bala.toFixed(2)}
                          </td>
                          <td className="py-2 px-2 text-right font-mono tabular-nums text-[#5C5449]">
                            {row.drekkana_bala.toFixed(2)}
                          </td>
                          <td className="py-2 px-2 text-right font-mono tabular-nums text-[#5C5449]">
                            {row.navamsha_bala.toFixed(2)}
                          </td>
                          <td className="py-2 pl-2 text-right font-mono font-semibold tabular-nums text-[#1E1B18]">
                            {row.total_biswas.toFixed(2)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {activeSubTab === "yogas_sahams" && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              {/* Tajika Yogas */}
              <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
                <div>
                  <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                    Tajika Planetary Aspects ({payload.tajika_yogas.length})
                  </span>
                  <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                    Active Tajika Yogas
                  </h2>
                </div>
                {payload.tajika_yogas.length === 0 ? (
                  <p className="text-[12px] text-[#5C5449] py-4">
                    No applying or separating Tajika aspect pairs fall within Deeptamsha orb at this solar return.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse text-[12px]">
                      <thead>
                        <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase text-[#5C5449]">
                          <th className="py-2 pr-2">Yoga</th>
                          <th className="py-2 px-2">Pair</th>
                          <th className="py-2 px-2 text-right">Gap / Orb</th>
                          <th className="py-2 pl-2">Note</th>
                        </tr>
                      </thead>
                      <tbody>
                        {payload.tajika_yogas.map((yoga, idx) => (
                          <tr
                            key={`${yoga.yoga_type}-${yoga.faster_planet}-${yoga.slower_planet}-${idx}`}
                            className="border-b border-[#D8CFC0]/60 align-top"
                          >
                            <td className="py-2 pr-2 font-mono text-[11px] uppercase text-[#7C241D]">
                              {yoga.yoga_type}
                            </td>
                            <td className="py-2 px-2 whitespace-nowrap text-[#1E1B18]">
                              {PLANET_DISPLAY[yoga.faster_planet].abbr} &rarr;{" "}
                              {PLANET_DISPLAY[yoga.slower_planet].abbr}
                            </td>
                            <td className="py-2 px-2 text-right font-mono tabular-nums text-[#5C5449] whitespace-nowrap">
                              {yoga.degree_gap_in_sign.toFixed(2)}&deg; / {yoga.effective_orb_deg.toFixed(1)}&deg;
                            </td>
                            <td className="py-2 pl-2 text-[#5C5449] leading-snug">
                              {yoga.description}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Sahams Grid */}
              <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3 overflow-x-auto">
                <div>
                  <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                    Sensitive Annual Arabic/Tajika Parts
                  </span>
                  <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                    Computed Sahams ({payload.sahams.length})
                  </h2>
                </div>
                <table className="w-full text-left border-collapse text-[12px]">
                  <thead>
                    <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase text-[#5C5449]">
                      <th className="py-2 pr-2">Saham</th>
                      <th className="py-2 px-2">Sign &amp; Degree</th>
                      <th className="py-2 px-2 text-right">Longitude</th>
                      <th className="py-2 pl-2">Formula</th>
                    </tr>
                  </thead>
                  <tbody>
                    {payload.sahams.map((saham) => (
                      <tr key={saham.code} className="border-b border-[#D8CFC0]/60">
                        <td className="py-2 pr-2 font-medium text-[#1E1B18]">{saham.name}</td>
                        <td className="py-2 px-2 font-mono text-[11px] tabular-nums text-[#1E1B18]">
                          {getRashiMeta(saham.rashi).english} {formatDms(saham.degree_in_sign)}
                        </td>
                        <td className="py-2 px-2 text-right font-mono text-[11px] tabular-nums text-[#5C5449]">
                          {formatDms(saham.longitude)}
                        </td>
                        <td className="py-2 pl-2 font-mono text-[11px] text-[#5C5449]">
                          {saham.formula_used}
                          {saham.added_30_deg_adjustment ? " (+30°)" : ""}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {activeSubTab === "mudda_dasha" && (
            <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3 overflow-x-auto">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                    365.25-Day Compressed Vimshottari Partition
                  </span>
                  <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                    Mudda Dasha Timeline ({payload.varsha_year}–{payload.varsha_year + 1})
                  </h2>
                </div>
                <span className="font-mono text-[11px] tabular-nums text-[#5C5449]">
                  Total Solar Year: {payload.solar_year_duration_days.toFixed(4)} days
                </span>
              </div>
              <table className="w-full text-left border-collapse text-[12px]">
                <thead>
                  <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase text-[#5C5449]">
                    <th className="py-2 pr-2">#</th>
                    <th className="py-2 px-2">Lord</th>
                    <th className="py-2 px-2">Start ({payload.iana_timezone})</th>
                    <th className="py-2 px-2">End ({payload.iana_timezone})</th>
                    <th className="py-2 pl-2 text-right">Duration</th>
                  </tr>
                </thead>
                <tbody>
                  {payload.mudda_dasha.map((period) => {
                    const active = isMuddaDashaActive(period);
                    return (
                      <tr
                        key={`${period.index}-${period.lord}`}
                        className={`border-b border-[#D8CFC0]/60 ${
                          active ? "bg-[#EDF5F0]" : ""
                        }`}
                      >
                        <td className="py-2 pr-2 font-mono text-[11px] tabular-nums text-[#5C5449]">
                          {period.index}
                        </td>
                        <td className="py-2 px-2 font-medium text-[#1E1B18]">
                          {PLANET_DISPLAY[period.lord].name}
                          {period.is_partial_balance && (
                            <span className="ml-1.5 font-mono text-[10px] text-[#9A6B26]">
                              (Balance)
                            </span>
                          )}
                          {active && (
                            <span className="ml-2 border border-[#2D6A4F] bg-[#FAF7F0] px-1.5 py-0.5 font-mono text-[9px] text-[#2D6A4F] rounded-[2px]">
                              ACTIVE NOW
                            </span>
                          )}
                        </td>
                        <td className="py-2 px-2 font-mono text-[11px] tabular-nums text-[#1E1B18]">
                          {formatUtcWithWeekdayInTimezone(period.start_utc, payload.iana_timezone)}
                        </td>
                        <td className="py-2 px-2 font-mono text-[11px] tabular-nums text-[#1E1B18]">
                          {formatUtcWithWeekdayInTimezone(period.end_utc, payload.iana_timezone)}
                        </td>
                        <td className="py-2 pl-2 text-right font-mono text-[11px] tabular-nums text-[#5C5449]">
                          {period.duration_days.toFixed(2)} d
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
