"use client";

import { useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { SystemErrorBanner, SystemLoadingPanel } from "@/components/workspace/shared/SystemSharedChrome";
import type { SystemErrorBannerState } from "@/hooks/useSystemChartCache";
import { fetchMuhurtaSearch } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import {
  buildDefaultMuhurtaRequest,
  formatMuhurtaDuration,
  formatMuhurtaLocalTimeRange,
  getWindowHighlights,
  PRIEST_TIER_STYLES,
  resolveWindowPriestTier,
} from "@/lib/muhurta-helpers";
import {
  formatTraditionLabel,
  pickBestDefaultPatrikaWindow,
  pickCuratedWindows,
  sortMuhurtaWindows,
} from "@/lib/muhurta-ui-helpers";
import { getRashiMeta } from "@/lib/vedic-helpers";
import type {
  DoorFacingDirection,
  HouseEntryType,
  MethodologyId,
  MuhurtaEventType,
  MuhurtaSearchMode,
  MuhurtaSearchRequestPayload,
  MuhurtaSearchResponsePayload,
  MuhurtaWindowPayload,
  PrimaryPartnerRole,
} from "@/types/muhurta";
import type { ProfileResponse } from "@/types/taravya";
import type { AyanamsaOption } from "@/types/vedic";
import {
  type LocationOverrideState,
  MuhurtaSearchControls,
} from "./MuhurtaSearchControls";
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
    mode: "find_best",
    methodology_id: "telugu_amanta_purohita_v1",
  });

  const [searchMode, setSearchMode] = useState<MuhurtaSearchMode>(initialDefaults.mode ?? "find_best");
  const [eventType, setEventType] = useState<MuhurtaEventType>(initialDefaults.event_type);
  const [fromDate, setFromDate] = useState<string>(initialDefaults.from_date);
  const [toDate, setToDate] = useState<string>(initialDefaults.to_date);
  const [secondaryProfileId, setSecondaryProfileId] = useState<string | null>(null);
  const [primaryPartnerRole, setPrimaryPartnerRole] = useState<PrimaryPartnerRole>("bride");
  const [methodologyId, setMethodologyId] = useState<MethodologyId>(
    initialDefaults.methodology_id ?? "telugu_amanta_purohita_v1",
  );
  const [ayanamsa, setAyanamsa] = useState<AyanamsaOption>(initialDefaults.ayanamsa ?? "lahiri");
  const [houseEntryType, setHouseEntryType] = useState<HouseEntryType>(
    initialDefaults.house_entry_type ?? "nutan",
  );
  const [doorFacing, setDoorFacing] = useState<DoorFacingDirection | null>(
    initialDefaults.door_facing ?? null,
  );
  const [daytimeOnly, setDaytimeOnly] = useState<boolean>(false);
  const [locationOverride, setLocationOverride] = useState<LocationOverrideState | null>(null);

  const [isSearching, setIsSearching] = useState<boolean>(false);
  const [searchError, setSearchError] = useState<SystemErrorBannerState | null>(null);
  const [resultBundle, setResultBundle] = useState<SearchBundleState | null>(null);

  const [showAllTimings, setShowAllTimings] = useState<boolean>(false);
  const [activePatrikaSlot, setActivePatrikaSlot] = useState<MuhurtaWindowPayload | null>(null);

  const effectiveSecondaryProfileId =
    secondaryProfileId && secondaryProfileId !== activeProfile?.id ? secondaryProfileId : null;

  const runMuhurtaSearch = async () => {
    const req = buildDefaultMuhurtaRequest({
      event_type: eventType,
      mode: searchMode,
      from_date: fromDate,
      to_date: searchMode === "check_date" ? fromDate : toDate,
      profile_id: activeProfile?.id ?? null,
      secondary_profile_id: activeProfile ? effectiveSecondaryProfileId : null,
      latitude: locationOverride?.latitude ?? null,
      longitude: locationOverride?.longitude ?? null,
      iana_timezone: locationOverride?.ianaTimezone ?? null,
      location_name: locationOverride?.placeName ?? null,
      ayanamsa,
      daytime_only: daytimeOnly,
      primary_partner_role: eventType === "marriage" ? primaryPartnerRole : "bride",
      methodology_id: methodologyId,
      house_entry_type: eventType === "griha_pravesh" ? houseEntryType : "nutan",
      door_facing: eventType === "griha_pravesh" ? doorFacing : null,
    });

    setIsSearching(true);
    setSearchError(null);
    setShowAllTimings(false);

    try {
      const response = await fetchMuhurtaSearch(apiAuth, req);
      setResultBundle({ request: req, response });
      setActivePatrikaSlot(pickBestDefaultPatrikaWindow(response));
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

  const validWindows = resultBundle
    ? sortMuhurtaWindows(
        resultBundle.response.windows.filter((w) => w.verdict !== "not_considerable"),
        "best_first",
      )
    : [];
  const curatedWindows = resultBundle ? pickCuratedWindows(resultBundle.response) : [];
  const displayedWindows =
    showAllTimings || curatedWindows.length === 0 ? validWindows : curatedWindows;

  const isCheckDateAvoid =
    resultBundle?.response.mode === "check_date" &&
    resultBundle.response.date_verdict === "avoid_date";
  const nearestGoodWindow = resultBundle?.response.nearest_good_window ?? null;
  const avoidReasons = resultBundle?.response.avoid_reasons_plain ?? [];

  return (
    <div className="space-y-5">
      {/* Page Title Header */}
      <header className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] px-4 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
            Vedic Electional Astrology · Sumuhurtam
          </span>
          <h1 className="font-serif text-[22px] font-semibold text-[#1E1B18]">
            Sumuhurtam &amp; Ceremonial Patrika Workspace
          </h1>
        </div>
        {resultBundle && (
          <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-[#5C5449] tabular-nums">
            <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-0.5 rounded-[2px]">
              {formatTraditionLabel(resultBundle.response.methodology_id)}
            </span>
            <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px]">
              v{resultBundle.response.engine_version}
            </span>
          </div>
        )}
      </header>

      {/* Search Controls */}
      <MuhurtaSearchControls
        profiles={profiles}
        activeProfile={activeProfile}
        searchMode={searchMode}
        eventType={eventType}
        fromDate={fromDate}
        toDate={toDate}
        secondaryProfileId={effectiveSecondaryProfileId}
        primaryPartnerRole={primaryPartnerRole}
        methodologyId={methodologyId}
        ayanamsa={ayanamsa}
        houseEntryType={houseEntryType}
        doorFacing={doorFacing}
        daytimeOnly={daytimeOnly}
        locationOverride={locationOverride}
        isSearching={isSearching}
        onChangeSearchMode={setSearchMode}
        onChangeEventType={setEventType}
        onChangeDateRange={(nextFrom, nextTo) => {
          setFromDate(nextFrom);
          setToDate(nextTo);
        }}
        onChangeSecondaryProfileId={setSecondaryProfileId}
        onChangePrimaryPartnerRole={setPrimaryPartnerRole}
        onChangeMethodologyId={setMethodologyId}
        onChangeAyanamsa={setAyanamsa}
        onChangeHouseEntryType={setHouseEntryType}
        onChangeDoorFacing={setDoorFacing}
        onChangeDaytimeOnly={setDaytimeOnly}
        onChangeLocationOverride={setLocationOverride}
        onSubmitSearch={() => void runMuhurtaSearch()}
      />

      {searchError && (
        <SystemErrorBanner
          error={searchError}
          onRetry={() => void runMuhurtaSearch()}
        />
      )}

      {isSearching && (
        <SystemLoadingPanel
          label={
            searchMode === "check_date"
              ? "Verifying Selected Date & Nearest Auspicious Alternatives"
              : "Evaluating Panchangam, Tarabala & Lagna Purity"
          }
          detail="Computing exact sunrise, Nakshatra boundaries, Tarabala, Chandrabala, and Muhurta Lagna windows..."
        />
      )}

      {!isSearching && !resultBundle && !searchError && (
        <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-6 text-center space-y-2">
          <div className="font-serif text-[20px] text-[#7C241D]">ॐ</div>
          <h3 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
            Ready to {searchMode === "check_date" ? "Check Your Date" : "Find Your Sumuhurtam"}
          </h3>
          <p className="mx-auto max-w-2xl text-[13px] text-[#5C5449]">
            Choose your occasion and dates above, then click{" "}
            <strong className="text-[#7C241D]">
              {searchMode === "check_date" ? "Check This Date" : "Find Muhurtam"}
            </strong>{" "}
            to receive priest-grade Uttama &amp; Shubha timings and your multi-script
            Turmeric-Cornered Sumuhurtam Patrika.
          </p>
        </section>
      )}

      {!isSearching && resultBundle && (
        <div className="space-y-6">
          {/* Check-My-Date Verdict Card (Good Date or Calm Avoid + Nearest Good Window) */}
          {resultBundle.response.mode === "check_date" && (
            <section
              className={`rounded-[3px] border p-4 space-y-3 ${
                isCheckDateAvoid
                  ? "border-[#9A6B26] bg-[#FAF0EE]"
                  : "border-[#9A6B26] bg-[#EDF6F0]"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span
                    className={`font-mono text-[10px] uppercase tracking-[0.12em] ${
                      isCheckDateAvoid ? "text-[#7C241D]" : "text-[#1F6E4A]"
                    }`}
                  >
                    {isCheckDateAvoid
                      ? "Date Check · Not Recommended"
                      : "Date Check · Auspicious Date Verified"}
                  </span>
                  <h3 className="font-serif text-[19px] font-semibold text-[#1E1B18]">
                    {isCheckDateAvoid
                      ? `${resultBundle.response.date_range.from_date} is not suitable for this occasion`
                      : `${resultBundle.response.date_range.from_date} holds ${validWindows.length} priest-approved ${validWindows.length === 1 ? "timing" : "timings"}`}
                  </h3>
                </div>
              </div>

              {isCheckDateAvoid && avoidReasons.length > 0 && (
                <ul className="space-y-1 text-[13px] text-[#7C241D]">
                  {avoidReasons.map((reason) => (
                    <li key={reason} className="flex items-start gap-2">
                      <span aria-hidden="true">•</span>
                      <span>{reason}</span>
                    </li>
                  ))}
                </ul>
              )}

              {isCheckDateAvoid && nearestGoodWindow && (
                <div className="border border-[#9A6B26]/70 bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26] block">
                        Nearest Good Date Automatically Found
                      </span>
                      <div className="font-mono text-[16px] font-semibold text-[#1E1B18] tabular-nums">
                        {nearestGoodWindow.local_date} · {formatMuhurtaLocalTimeRange(nearestGoodWindow)}{" "}
                        <span className="text-[12px] font-normal text-[#5C5449]">
                          ({formatMuhurtaDuration(nearestGoodWindow.duration_minutes)})
                        </span>
                      </div>
                    </div>

                    <span
                      className="border px-2.5 py-0.5 rounded-[2px] font-mono text-[11px] font-semibold uppercase"
                      style={{
                        backgroundColor:
                          PRIEST_TIER_STYLES[resolveWindowPriestTier(nearestGoodWindow)].badgeBg,
                        borderColor:
                          PRIEST_TIER_STYLES[resolveWindowPriestTier(nearestGoodWindow)].badgeBorder,
                        color:
                          PRIEST_TIER_STYLES[resolveWindowPriestTier(nearestGoodWindow)].badgeText,
                      }}
                    >
                      {PRIEST_TIER_STYLES[resolveWindowPriestTier(nearestGoodWindow)].shortLabel}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-[#5C5449]">
                    <span>
                      Rising Lagna:{" "}
                      <strong className="font-serif text-[#1E1B18]">
                        {getRashiMeta(nearestGoodWindow.lagna_rashi).sanskrit} (
                        {getRashiMeta(nearestGoodWindow.lagna_rashi).english})
                      </strong>
                    </span>
                    <button
                      type="button"
                      onClick={() => handleViewPatrika(nearestGoodWindow)}
                      className="border border-[#7C241D] bg-[#7C241D] px-4 py-1.5 text-[12px] font-semibold text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
                    >
                      View Nearest Good Date
                    </button>
                  </div>

                  {getWindowHighlights(nearestGoodWindow).length > 0 && (
                    <div className="text-[12px] text-[#5C5449]">
                      {getWindowHighlights(nearestGoodWindow).slice(0, 3).join(" · ")}
                    </div>
                  )}
                </div>
              )}
            </section>
          )}

          {/* Turmeric-Cornered Patrika OR Calm Empty Range Notice */}
          <div ref={patrikaSectionRef}>
            {activePatrikaSlot ? (
              <SumuhurtamPatrikaCard
                searchRequest={resultBundle.request}
                searchResponse={resultBundle.response}
                slot={activePatrikaSlot}
              />
            ) : !isCheckDateAvoid ? (
              <section
                role="status"
                className="border border-[#9A6B26] bg-[#FAF0EE] rounded-[3px] p-5 space-y-3"
              >
                <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#7C241D]">
                  No Auspicious Windows in This Date Span
                </div>
                <h3 className="font-serif text-[19px] font-semibold text-[#1E1B18]">
                  No Valid Sumuhurtam Found Between {resultBundle.response.date_range.from_date} and{" "}
                  {resultBundle.response.date_range.to_date}
                </h3>
                {avoidReasons.length > 0 ? (
                  <ul className="space-y-1 text-[13px] text-[#7C241D]">
                    {avoidReasons.map((reason) => (
                      <li key={reason} className="flex items-start gap-2">
                        <span aria-hidden="true">•</span>
                        <span>{reason}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[13px] text-[#5C5449]">
                    Try selecting Next 30 Days or adjusting your date range to discover clean Uttama and Shubha windows.
                  </p>
                )}
              </section>
            ) : null}
          </div>

          {/* Curated Recommended Timings & Expandable Full Valid List */}
          {validWindows.length > 0 && (
            <section className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2">
                <div>
                  <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
                    Priest-Approved Timings
                  </span>
                  <h3 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
                    {showAllTimings
                      ? `All ${validWindows.length} Valid Timings`
                      : `Top ${displayedWindows.length} Recommended ${
                          displayedWindows.length === 1 ? "Timing" : "Timings"
                        }`}
                  </h3>
                </div>

                {validWindows.length > curatedWindows.length && curatedWindows.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowAllTimings((prev) => !prev)}
                    className="border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-1 font-mono text-[11px] text-[#7C241D] rounded-[2px] hover:border-[#9A6B26] cursor-pointer"
                  >
                    {showAllTimings
                      ? `Show top ${curatedWindows.length} recommended`
                      : `Show all valid timings (${validWindows.length})`}
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 xl:grid-cols-2 gap-3.5">
                {displayedWindows.map((win, idx) => (
                  <MuhurtaWindowCard
                    key={`${win.start_utc}-${win.end_utc}`}
                    slot={win}
                    rankIndex={idx}
                    strictnessMode={resultBundle.request.strictness_mode}
                    methodologyStamp={resultBundle.response.methodology_stamp}
                    isActivePatrika={
                      activePatrikaSlot !== null &&
                      activePatrikaSlot.start_utc === win.start_utc &&
                      activePatrikaSlot.end_utc === win.end_utc
                    }
                    onViewPatrika={handleViewPatrika}
                  />
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
