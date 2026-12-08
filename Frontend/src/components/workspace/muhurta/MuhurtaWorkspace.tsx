"use client";

import { useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { SystemErrorBanner, SystemLoadingPanel } from "@/components/workspace/shared/SystemSharedChrome";
import type { SystemErrorBannerState } from "@/hooks/useSystemChartCache";
import { fetchMuhurtaSearch } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import { buildDefaultMuhurtaRequest } from "@/lib/muhurta-helpers";
import {
  filterMuhurtaWindows,
  getPrimaryRedBlockersSummary,
  type MuhurtaSortMode,
  pickTopMuhurtaWindow,
} from "@/lib/muhurta-ui-helpers";
import type {
  DoorFacingDirection,
  HouseEntryType,
  MuhurtaEventType,
  MuhurtaSearchRequestPayload,
  MuhurtaSearchResponsePayload,
  MuhurtaStrictnessMode,
  MuhurtaVerdict,
  MuhurtaWindowPayload,
  PrimaryPartnerRole,
} from "@/types/muhurta";
import type { ProfileResponse } from "@/types/taravya";
import type { AyanamsaOption } from "@/types/vedic";
import {
  type LocationOverrideState,
  MuhurtaSearchControls,
} from "./MuhurtaSearchControls";
import { MuhurtaVerdictHeatmap } from "./MuhurtaVerdictHeatmap";
import { MuhurtaWindowCard } from "./MuhurtaWindowCard";
import { SumuhurtamPatrikaCard } from "./SumuhurtamPatrikaCard";

interface MuhurtaWorkspaceProps {
  profiles: readonly ProfileResponse[];
  activeProfile: ProfileResponse | null;
}

interface SearchBundleState {
  request: MuhurtaSearchRequestPayload;
  response: MuhurtaSearchResponsePayload;
}

export function MuhurtaWorkspace({ profiles, activeProfile }: MuhurtaWorkspaceProps) {
  const { apiAuth } = useAuth();
  const patrikaSectionRef = useRef<HTMLDivElement | null>(null);

  const initialDefaults = buildDefaultMuhurtaRequest({
    event_type: "general_auspicious",
    profile_id: activeProfile?.id ?? null,
  });

  const [eventType, setEventType] = useState<MuhurtaEventType>(initialDefaults.event_type);
  const [fromDate, setFromDate] = useState<string>(initialDefaults.from_date);
  const [toDate, setToDate] = useState<string>(initialDefaults.to_date);
  const [secondaryProfileId, setSecondaryProfileId] = useState<string | null>(null);
  const [primaryPartnerRole, setPrimaryPartnerRole] = useState<PrimaryPartnerRole>("bride");
  const [ayanamsa, setAyanamsa] = useState<AyanamsaOption>(initialDefaults.ayanamsa ?? "lahiri");
  const [strictnessMode, setStrictnessMode] = useState<MuhurtaStrictnessMode>(
    initialDefaults.strictness_mode ?? "standard",
  );
  const [houseEntryType, setHouseEntryType] = useState<HouseEntryType>(
    initialDefaults.house_entry_type ?? "nutan",
  );
  const [doorFacing, setDoorFacing] = useState<DoorFacingDirection | null>(
    initialDefaults.door_facing ?? null,
  );
  const [daytimeOnly, setDaytimeOnly] = useState<boolean>(false);
  const [includeCautionWindows, setIncludeCautionWindows] = useState<boolean>(true);
  const [showRejectedWindows, setShowRejectedWindows] = useState<boolean>(false);
  const [locationOverride, setLocationOverride] = useState<LocationOverrideState | null>(null);

  const [isSearching, setIsSearching] = useState<boolean>(false);
  const [searchError, setSearchError] = useState<SystemErrorBannerState | null>(null);
  const [resultBundle, setResultBundle] = useState<SearchBundleState | null>(null);

  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [verdictFilter, setVerdictFilter] = useState<MuhurtaVerdict | "all">("all");
  const [sortMode, setSortMode] = useState<MuhurtaSortMode>("best_first");
  const [activePatrikaSlot, setActivePatrikaSlot] = useState<MuhurtaWindowPayload | null>(null);

  const effectiveSecondaryProfileId =
    secondaryProfileId && secondaryProfileId !== activeProfile?.id ? secondaryProfileId : null;

  const runMuhurtaSearch = async () => {
    const req: MuhurtaSearchRequestPayload = {
      event_type: eventType,
      from_date: fromDate,
      to_date: toDate,
      profile_id: activeProfile?.id ?? null,
      secondary_profile_id: activeProfile ? effectiveSecondaryProfileId : null,
      latitude: locationOverride?.latitude ?? null,
      longitude: locationOverride?.longitude ?? null,
      iana_timezone: locationOverride?.ianaTimezone ?? null,
      location_name: locationOverride?.placeName ?? null,
      ayanamsa,
      daytime_only: daytimeOnly,
      min_window_minutes: 10,
      include_caution_windows: includeCautionWindows,
      include_rejected_windows: showRejectedWindows,
      primary_partner_role: eventType === "marriage" ? primaryPartnerRole : "bride",
      strictness_mode: strictnessMode,
      house_entry_type: eventType === "griha_pravesh" ? houseEntryType : "nutan",
      door_facing: eventType === "griha_pravesh" ? doorFacing : null,
    };

    setIsSearching(true);
    setSearchError(null);
    setSelectedDate(null);
    setVerdictFilter("all");

    try {
      const response = await fetchMuhurtaSearch(apiAuth, req);
      setResultBundle({ request: req, response });
      // Auto-focus top-ranked valid window for SumuhurtamPatrikaCard
      setActivePatrikaSlot(pickTopMuhurtaWindow(response.windows));
    } catch (err) {
      if (err instanceof TaravyaApiError) {
        setSearchError({
          message: `${err.message} (${err.code})`,
          code: err.code,
          correlationId: err.correlationId ?? null,
        });
      } else {
        setSearchError({
          message: "Unable to compute Sumuhurtam windows right now.",
          code: "MUHURTA_FETCH_FAILED",
          correlationId: null,
        });
      }
    } finally {
      setIsSearching(false);
    }
  };

  const handleViewPatrika = (slot: MuhurtaWindowPayload) => {
    setActivePatrikaSlot(slot);
    patrikaSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const visibleWindows = resultBundle
    ? filterMuhurtaWindows(resultBundle.response.windows, {
        selectedDate,
        verdictFilter,
        showRejected: showRejectedWindows,
        sortMode,
      })
    : [];

  const allRedBlockers =
    resultBundle && activePatrikaSlot === null
      ? getPrimaryRedBlockersSummary(resultBundle.response.daily_overview)
      : [];

  return (
    <div className="space-y-5">
      {/* Page Title Ledger Header */}
      <header className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] px-4 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
            Classical Electional Astrology · Muhurta Shastra
          </span>
          <h1 className="font-serif text-[22px] font-semibold text-[#1E1B18]">
            Sumuhurtam &amp; Ceremonial Patrika Workspace
          </h1>
        </div>
        {resultBundle && (
          <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-[#5C5449] tabular-nums">
            <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px]">
              Engine v{resultBundle.response.engine_version}
            </span>
            <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px]">
              {resultBundle.response.cache_status === "redis_hit" ? "Cache Hit" : "Computed"}
            </span>
          </div>
        )}
      </header>

      {/* Search Controls */}
      <MuhurtaSearchControls
        profiles={profiles}
        activeProfile={activeProfile}
        eventType={eventType}
        fromDate={fromDate}
        toDate={toDate}
        secondaryProfileId={effectiveSecondaryProfileId}
        primaryPartnerRole={primaryPartnerRole}
        ayanamsa={ayanamsa}
        strictnessMode={strictnessMode}
        houseEntryType={houseEntryType}
        doorFacing={doorFacing}
        daytimeOnly={daytimeOnly}
        includeCautionWindows={includeCautionWindows}
        showRejectedWindows={showRejectedWindows}
        locationOverride={locationOverride}
        isSearching={isSearching}
        onChangeEventType={setEventType}
        onChangeDateRange={(nextFrom, nextTo) => {
          setFromDate(nextFrom);
          setToDate(nextTo);
        }}
        onChangeSecondaryProfileId={setSecondaryProfileId}
        onChangePrimaryPartnerRole={setPrimaryPartnerRole}
        onChangeAyanamsa={setAyanamsa}
        onChangeStrictnessMode={setStrictnessMode}
        onChangeHouseEntryType={setHouseEntryType}
        onChangeDoorFacing={setDoorFacing}
        onChangeDaytimeOnly={setDaytimeOnly}
        onChangeIncludeCautionWindows={setIncludeCautionWindows}
        onChangeShowRejectedWindows={setShowRejectedWindows}
        onChangeLocationOverride={setLocationOverride}
        onSubmitSearch={() => void runMuhurtaSearch()}
      />

      {searchError && <SystemErrorBanner error={searchError} onRetry={() => void runMuhurtaSearch()} />}

      {isSearching && !resultBundle && (
        <SystemLoadingPanel
          label="Computing 6-Layer Sumuhurtam Windows"
          detail="Evaluating Macro Calendar exclusions, 5-limb Panchanga Shuddhi, Tarabala & Chandrabala, Panchaka Rahita, Ekavimshati Mahadosha, and Pushkara Navamsha arcs..."
        />
      )}

      {/* Initial Pre-Search Empty State (Decision #1: explicit click required) */}
      {!isSearching && !resultBundle && !searchError && (
        <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-6 space-y-2.5">
          <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
            Ready to Scan · Deterministic 6-Layer Muhurta Engine
          </div>
          <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
            Choose Your Occasion &amp; Date Range, Then Click Calculate Sumuhurtam
          </h2>
          <p className="text-[13px] text-[#5C5449] max-w-2xl leading-relaxed">
            Every calendar window is verified deterministically across Macro Calendar gates
            (Adhika Masa, Kharmas, Chaturmas, Moudhya, Pitru Paksha), Panchanga Shuddhi, natal
            Tarabala &amp; Chandrabala, Lagna Shuddhi &amp; Panchaka Rahita, Ekavimshati Mahadosha,
            and Pushkara Navamsha / Siddhi Yoga micro-boosters.
          </p>
        </section>
      )}

      {/* Computed Results */}
      {resultBundle && (
        <div className="space-y-5">
          <MuhurtaVerdictHeatmap
            summary={resultBundle.response.summary}
            dailyOverview={resultBundle.response.daily_overview}
            windows={resultBundle.response.windows}
            selectedDate={selectedDate}
            verdictFilter={verdictFilter}
            onSelectDate={setSelectedDate}
            onSelectVerdictFilter={setVerdictFilter}
          />

          {/* Auto-focused Turmeric-Cornered Patrika OR Full Red Varjya Summary */}
          <div ref={patrikaSectionRef}>
            {activePatrikaSlot ? (
              <SumuhurtamPatrikaCard
                searchRequest={resultBundle.request}
                searchResponse={resultBundle.response}
                slot={activePatrikaSlot}
              />
            ) : (
              <section
                role="status"
                className="border-2 border-[#9E1B1B] bg-[#FAF0EE] rounded-[3px] p-5 space-y-3"
              >
                <div className="font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-[#9E1B1B]">
                  All Dates Varjya (Not Considerable) · No Auspicious Sumuhurtam Found
                </div>
                <h3 className="font-serif text-[19px] font-semibold text-[#7C241D]">
                  No Valid Window Available in {resultBundle.response.date_range.from_date} to{" "}
                  {resultBundle.response.date_range.to_date}
                </h3>
                <p className="text-[13px] text-[#7C241D]">
                  Every day in this selected scan range failed at least one classical disqualification
                  gate. Extend the date span or adjust event dates to avoid these primary blockers:
                </p>
                {allRedBlockers.length > 0 && (
                  <ul className="list-disc pl-5 space-y-1 text-[12px] text-[#7C241D]">
                    {allRedBlockers.map((blocker) => (
                      <li key={blocker}>{blocker}</li>
                    ))}
                  </ul>
                )}
              </section>
            )}
          </div>

          {/* Ranked Sumuhurtam Window Ledger */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2">
              <div>
                <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
                  Sumuhurtam Micro-Window Ledger
                </span>
                <h3 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
                  {visibleWindows.length}{" "}
                  {visibleWindows.length === 1 ? "Matching Window" : "Matching Windows"}
                  {selectedDate ? ` on ${selectedDate}` : ""}
                </h3>
              </div>

              <div className="flex items-center gap-1.5">
                <span className="font-mono text-[10px] uppercase text-[#5C5449]">Sort</span>
                {(
                  [
                    { id: "best_first", label: "Highest Score" },
                    { id: "chronological", label: "Chronological" },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setSortMode(opt.id)}
                    className={`border px-2.5 py-1 font-mono text-[11px] rounded-[2px] cursor-pointer ${
                      sortMode === opt.id
                        ? "border-[#7C241D] bg-[#F5F0E6] text-[#1E1B18] font-semibold"
                        : "border-[#D8CFC0] bg-[#FAF7F0] text-[#5C5449]"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            {visibleWindows.length === 0 ? (
              <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 text-[13px] text-[#5C5449]">
                No windows match the active date/verdict filters. Click a valid day in the calendar
                strip above or enable Caution / Rejected toggles to inspect excluded windows.
              </div>
            ) : (
              <div className="grid grid-cols-1 xl:grid-cols-2 gap-3.5">
                {visibleWindows.map((win, idx) => (
                  <MuhurtaWindowCard
                    key={`${win.start_utc}-${win.end_utc}`}
                    slot={win}
                    rankIndex={idx}
                    strictnessMode={resultBundle.request.strictness_mode}
                    isActivePatrika={
                      activePatrikaSlot !== null &&
                      activePatrikaSlot.start_utc === win.start_utc &&
                      activePatrikaSlot.end_utc === win.end_utc
                    }
                    onViewPatrika={handleViewPatrika}
                  />
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
