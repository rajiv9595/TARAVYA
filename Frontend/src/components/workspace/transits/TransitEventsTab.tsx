"use client";

import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import {
  SystemErrorBanner,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import type { SystemErrorBannerState } from "@/hooks/useSystemChartCache";
import { fetchTransitEvents } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import { buildSystemCacheKey } from "@/lib/multi-system-helpers";
import {
  SLOW_TRANSIT_PLANETS,
  TRANSIT_EVENTS_PRESETS,
  addDaysToIsoDate,
  buildDefaultTransitEventsRequest,
  formatSiderealLongitudeWithRashi,
  formatTransitEventTypeLabel,
  formatTransitEventUtc,
  validateTransitEventsDateRange,
} from "@/lib/transits-helpers";
import {
  PLANET_DISPLAY,
  SIDEREAL_AYANAMSA_OPTIONS,
  VEDIC_PLANET_ORDER,
  getCurrentDateTimeInTimezone,
  getRashiMeta,
} from "@/lib/vedic-helpers";
import type { ProfileResponse } from "@/types/taravya";
import type {
  TransitEventPayload,
  TransitEventsEnvelope,
  TransitEventsRequestPayload,
} from "@/types/transits";
import type { AyanamsaOption, NodeTypeOption, VedicPlanetKey } from "@/types/vedic";

interface TransitEventsTabProps {
  activeProfile: ProfileResponse | null;
}

interface CachedEventsResult {
  key: string;
  envelope: TransitEventsEnvelope;
  displayTimezone: string;
}

const DISPLAY_TZ_OPTIONS: readonly string[] = [
  "Asia/Kolkata",
  "America/New_York",
  "America/Los_Angeles",
  "Europe/London",
  "Asia/Tokyo",
  "UTC",
] as const;

function renderEventBadge(ev: TransitEventPayload) {
  const label = formatTransitEventTypeLabel(ev.event_type);
  if (ev.event_type === "station_retrograde") {
    return (
      <span className="border border-[#7C241D] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#7C241D]">
        {label}
      </span>
    );
  }
  if (ev.event_type === "station_direct") {
    return (
      <span className="border border-[#9A6B26] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#9A6B26]">
        {label}
      </span>
    );
  }
  if (ev.event_type === "rashi_ingress") {
    return (
      <span className="border border-[#9A6B26]/60 bg-[#FAF7F0] px-2 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#1E1B18]">
        {label}
      </span>
    );
  }
  return (
    <span className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#5C5449]">
      {label}
    </span>
  );
}

function renderTransitionDetail(ev: TransitEventPayload) {
  if (
    ev.event_type === "rashi_ingress" &&
    ev.from_sign !== null &&
    ev.to_sign !== null
  ) {
    const fromMeta = getRashiMeta(ev.from_sign);
    const toMeta = getRashiMeta(ev.to_sign);
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-[#1E1B18]">
          {fromMeta.english} ({fromMeta.sanskrit}) → {toMeta.english} ({toMeta.sanskrit})
        </span>
        {ev.is_retrograde_crossing && (
          <span className="border border-[#7C241D] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] font-mono text-[9px] uppercase text-[#7C241D]">
            (R) Retrograde Re-entry
          </span>
        )}
      </div>
    );
  }

  if (
    ev.event_type === "nakshatra_ingress" &&
    ev.from_nakshatra_name &&
    ev.to_nakshatra_name
  ) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-[#1E1B18]">
          {ev.from_nakshatra_name} (#{ev.from_nakshatra_number}) →{" "}
          {ev.to_nakshatra_name} (#{ev.to_nakshatra_number})
        </span>
        {ev.is_retrograde_crossing && (
          <span className="border border-[#7C241D] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] font-mono text-[9px] uppercase text-[#7C241D]">
            (R) Retrograde Crossing
          </span>
        )}
      </div>
    );
  }

  return (
    <span className="font-medium text-[#1E1B18]">
      {ev.event_type === "station_retrograde" ? "Turns Retrograde in " : "Turns Direct in "}
      {formatSiderealLongitudeWithRashi(ev.longitude_deg)}
    </span>
  );
}

export function TransitEventsTab({ activeProfile }: TransitEventsTabProps) {
  const { apiAuth } = useAuth();
  const initialTz = activeProfile?.iana_timezone ?? "Asia/Kolkata";
  const [initialDate] = useState(
    () => getCurrentDateTimeInTimezone(initialTz).localDate,
  );
  const [bootPayload] = useState<TransitEventsRequestPayload>(() =>
    buildDefaultTransitEventsRequest(initialDate),
  );

  const [startDate, setStartDate] = useState<string>(bootPayload.start_date);
  const [endDate, setEndDate] = useState<string>(bootPayload.end_date);
  const [selectedBodies, setSelectedBodies] = useState<VedicPlanetKey[]>(
    bootPayload.bodies,
  );
  const [includeRashi, setIncludeRashi] = useState<boolean>(
    bootPayload.include_rashi_ingress,
  );
  const [includeNakshatra, setIncludeNakshatra] = useState<boolean>(
    bootPayload.include_nakshatra_ingress,
  );
  const [includeStations, setIncludeStations] = useState<boolean>(
    bootPayload.include_retrograde_stations,
  );
  const [ayanamsa, setAyanamsa] = useState<AyanamsaOption>(bootPayload.ayanamsa);
  const [nodeType, setNodeType] = useState<NodeTypeOption>(bootPayload.node_type);
  const [displayTimezone, setDisplayTimezone] = useState<string>(initialTz);

  const [validationError, setValidationError] = useState<string | null>(null);
  const [eventsState, setEventsState] = useState<CachedEventsResult | null>(null);
  const [isFetching, setIsFetching] = useState<boolean>(false);
  const [errorBanner, setErrorBanner] = useState<SystemErrorBannerState | null>(null);

  const memoryCacheRef = useRef<Map<string, CachedEventsResult>>(new Map());
  const latestSeqRef = useRef<number>(0);

  const runEventsFetch = useCallback(
    async (
      reqPayload: TransitEventsRequestPayload,
      tz: string,
      options: { bypassCache?: boolean } = {},
    ) => {
      const cacheKey = buildSystemCacheKey(reqPayload);
      if (!options.bypassCache) {
        const hit = memoryCacheRef.current.get(cacheKey);
        if (hit) {
          setErrorBanner(null);
          setIsFetching(false);
          setEventsState({ ...hit, displayTimezone: tz });
          return;
        }
      }

      const seq = latestSeqRef.current + 1;
      latestSeqRef.current = seq;
      setErrorBanner(null);
      setIsFetching(true);

      try {
        const { chart } = await fetchTransitEvents(apiAuth, reqPayload);
        if (latestSeqRef.current !== seq) {
          return;
        }
        const entry: CachedEventsResult = {
          key: cacheKey,
          envelope: chart,
          displayTimezone: tz,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setEventsState(entry);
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
            message: "Unable to load planetary ingress & station events.",
            code: "TRANSIT_EVENTS_ERROR",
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

  // Initial load on tab mount
  useEffect(() => {
    let active = true;
    const seq = latestSeqRef.current + 1;
    latestSeqRef.current = seq;
    const cacheKey = buildSystemCacheKey(bootPayload);

    void (async () => {
      try {
        const { chart } = await fetchTransitEvents(apiAuth, bootPayload);
        if (!active || latestSeqRef.current !== seq) {
          return;
        }
        const entry: CachedEventsResult = {
          key: cacheKey,
          envelope: chart,
          displayTimezone: initialTz,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setErrorBanner(null);
        setEventsState(entry);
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
            message: "Unable to load initial planetary events.",
            code: "TRANSIT_EVENTS_INIT_ERROR",
            correlationId: null,
          });
        }
      }
    })();

    return () => {
      active = false;
    };
  }, [apiAuth, bootPayload, initialTz]);

  const rangeCheck = validateTransitEventsDateRange(startDate, endDate);

  const buildPayloadFromForm = (
    overrideStart?: string,
    overrideEnd?: string,
  ): TransitEventsRequestPayload | null => {
    setValidationError(null);
    const s = overrideStart ?? startDate;
    const e = overrideEnd ?? endDate;
    const check = validateTransitEventsDateRange(s, e);
    if (!check.valid) {
      setValidationError(check.error);
      return null;
    }
    if (selectedBodies.length === 0) {
      setValidationError("Select at least one Vedic planet to inspect.");
      return null;
    }
    if (!includeRashi && !includeNakshatra && !includeStations) {
      setValidationError(
        "Enable at least one event category (Rashi Ingress, Nakshatra Ingress, or Stations).",
      );
      return null;
    }
    return {
      start_date: s,
      end_date: e,
      ayanamsa,
      node_type: nodeType,
      bodies: selectedBodies,
      include_rashi_ingress: includeRashi,
      include_nakshatra_ingress: includeNakshatra,
      include_retrograde_stations: includeStations,
    };
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const built = buildPayloadFromForm();
    if (built) {
      void runEventsFetch(built, displayTimezone);
    }
  };

  const applyPresetDays = (days: number) => {
    const nextEnd = addDaysToIsoDate(startDate, days);
    setEndDate(nextEnd);
    const built = buildPayloadFromForm(startDate, nextEnd);
    if (built) {
      void runEventsFetch(built, displayTimezone);
    }
  };

  const togglePlanet = (body: VedicPlanetKey) => {
    setSelectedBodies((prev) => {
      if (prev.includes(body)) {
        if (prev.length === 1) {
          return prev;
        }
        return prev.filter((item) => item !== body);
      }
      return VEDIC_PLANET_ORDER.filter((b) => b === body || prev.includes(b));
    });
  };

  const tzOptions = DISPLAY_TZ_OPTIONS.includes(initialTz)
    ? DISPLAY_TZ_OPTIONS
    : [initialTz, ...DISPLAY_TZ_OPTIONS];

  const payload = eventsState?.envelope.payload ?? null;
  const activeTz = eventsState?.displayTimezone ?? displayTimezone;
  const eventsList = payload?.events ?? [];
  const rashiCount = eventsList.filter((e) => e.event_type === "rashi_ingress").length;
  const nakshatraCount = eventsList.filter(
    (e) => e.event_type === "nakshatra_ingress",
  ).length;
  const stationCount = eventsList.filter(
    (e) => e.event_type === "station_retrograde" || e.event_type === "station_direct",
  ).length;

  return (
    <div className="space-y-5">
      <form
        onSubmit={handleSubmit}
        className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-4"
      >
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#D8CFC0] pb-3">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
              Universal Ephemeris Ledger
            </div>
            <h2 className="mt-1 font-serif text-[20px] font-semibold text-[#1E1B18]">
              Planetary Rashi / Nakshatra Ingresses &amp; Stations
            </h2>
            <p className="text-[12px] text-[#5C5449]">
              Sub-second sidereal sign crossings, Nakshatra boundaries, and retrograde or
              direct stations across any window up to 730 days.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {TRANSIT_EVENTS_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                disabled={isFetching}
                onClick={() => applyPresetDays(preset.days)}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 text-[11px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#9A6B26] cursor-pointer disabled:opacity-50"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        {/* Date Span & Ephemeris Selectors */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase text-[#5C5449]">
              Start Date
            </span>
            <input
              type="date"
              required
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono tabular-nums rounded-[2px]"
            />
          </label>

          <label className="flex flex-col gap-1">
            <div className="flex items-center justify-between gap-1">
              <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                End Date
              </span>
              {rangeCheck.spanDays !== null && (
                <span
                  className={`font-mono text-[10px] tabular-nums ${
                    rangeCheck.valid ? "text-[#9A6B26]" : "text-[#7C241D] font-semibold"
                  }`}
                >
                  {rangeCheck.spanDays} / 730d
                </span>
              )}
            </div>
            <input
              type="date"
              required
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono tabular-nums rounded-[2px]"
            />
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase text-[#5C5449]">
              Ayanamsa
            </span>
            <select
              value={ayanamsa}
              onChange={(e) => setAyanamsa(e.target.value as AyanamsaOption)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono rounded-[2px]"
            >
              {SIDEREAL_AYANAMSA_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase text-[#5C5449]">
              Lunar Node
            </span>
            <select
              value={nodeType}
              onChange={(e) => setNodeType(e.target.value as NodeTypeOption)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono rounded-[2px]"
            >
              <option value="mean">Mean Node</option>
              <option value="true">True Node</option>
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase text-[#5C5449]">
              Display Timezone
            </span>
            <select
              value={displayTimezone}
              onChange={(e) => setDisplayTimezone(e.target.value)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono rounded-[2px]"
            >
              {tzOptions.map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </select>
          </label>
        </div>

        {/* Planet Filter Pills */}
        <div className="border-t border-[#D8CFC0] pt-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Planets ({selectedBodies.length}/9)
            </span>
            <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
              <button
                type="button"
                onClick={() => setSelectedBodies([...VEDIC_PLANET_ORDER])}
                className="text-[#9A6B26] hover:underline cursor-pointer"
              >
                All 9 Planets
              </button>
              <span className="text-[#D8CFC0]">·</span>
              <button
                type="button"
                onClick={() => setSelectedBodies([...SLOW_TRANSIT_PLANETS])}
                className="text-[#7C241D] hover:underline cursor-pointer"
              >
                Slow Movers Only (Ma, Ju, Sa, Ra, Ke)
              </button>
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {VEDIC_PLANET_ORDER.map((body) => {
              const active = selectedBodies.includes(body);
              return (
                <button
                  key={body}
                  type="button"
                  aria-pressed={active}
                  onClick={() => togglePlanet(body)}
                  className={`border px-2.5 py-1 text-[12px] font-medium rounded-[2px] cursor-pointer ${
                    active
                      ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
                      : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449] hover:text-[#1E1B18]"
                  }`}
                >
                  {PLANET_DISPLAY[body].name}
                </button>
              );
            })}
          </div>
        </div>

        {/* Event Types + Submit */}
        <div className="border-t border-[#D8CFC0] pt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-4 text-[12px] text-[#1E1B18]">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={includeRashi}
                onChange={(e) => setIncludeRashi(e.target.checked)}
                className="accent-[#7C241D]"
              />
              <span>Rashi Ingresses</span>
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={includeNakshatra}
                onChange={(e) => setIncludeNakshatra(e.target.checked)}
                className="accent-[#7C241D]"
              />
              <span>Nakshatra Ingresses</span>
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={includeStations}
                onChange={(e) => setIncludeStations(e.target.checked)}
                className="accent-[#7C241D]"
              />
              <span>Retrograde &amp; Direct Stations</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={isFetching || !rangeCheck.valid}
            className="border border-[#7C241D] bg-[#7C241D] px-4 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 cursor-pointer"
          >
            {isFetching ? "Scanning..." : "Scan Ingresses & Stations"}
          </button>
        </div>

        {(validationError || (!rangeCheck.valid && rangeCheck.error)) && (
          <p className="font-mono text-[12px] text-[#7C241D]">
            {validationError ?? rangeCheck.error}
          </p>
        )}
      </form>

      {errorBanner && (
        <SystemErrorBanner
          error={errorBanner}
          onRetry={() => {
            const built = buildPayloadFromForm();
            if (built) {
              void runEventsFetch(built, displayTimezone, { bypassCache: true });
            }
          }}
        />
      )}

      {payload === null && !errorBanner && (
        <SystemLoadingPanel
          label="Scanning Ephemeris Crossings..."
          detail="Detecting sub-second Rashi boundaries, Nakshatra transitions, and planetary stations."
        />
      )}

      {payload && (
        <div className="space-y-4">
          {/* Event Summary Bar */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[12px]">
            <div className="border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-2.5 rounded-[2px]">
              <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                Total Events
              </div>
              <div className="mt-0.5 font-mono text-[16px] font-semibold text-[#1E1B18] tabular-nums">
                {eventsList.length}
              </div>
            </div>
            <div className="border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-2.5 rounded-[2px]">
              <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                Rashi Ingresses
              </div>
              <div className="mt-0.5 font-mono text-[16px] font-semibold text-[#9A6B26] tabular-nums">
                {rashiCount}
              </div>
            </div>
            <div className="border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-2.5 rounded-[2px]">
              <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                Nakshatra Ingresses
              </div>
              <div className="mt-0.5 font-mono text-[16px] font-semibold text-[#1E1B18] tabular-nums">
                {nakshatraCount}
              </div>
            </div>
            <div className="border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-2.5 rounded-[2px]">
              <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                Stations (R / D)
              </div>
              <div className="mt-0.5 font-mono text-[16px] font-semibold text-[#7C241D] tabular-nums">
                {stationCount}
              </div>
            </div>
          </div>

          {/* Chronological Ledger */}
          <section
            aria-label="Chronological Transit Events Ledger"
            className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden"
          >
            <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2.5 flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                Chronological Ingress &amp; Station Ledger
              </h3>
              <span className="font-mono text-[11px] text-[#5C5449]">
                Timestamps in {activeTz} · {payload.ayanamsa}
              </span>
            </div>

            {eventsList.length === 0 ? (
              <p className="p-5 text-[13px] text-[#5C5449]">
                No planetary ingresses or stations occurred for the selected filters within
                this date window.
              </p>
            ) : (
              <div className="overflow-x-auto max-h-[540px] overflow-y-auto">
                <table className="w-full text-left border-collapse text-[12px]">
                  <thead className="sticky top-0 bg-[#F5F0E6]">
                    <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                      <th className="px-3 py-2.5">Local Date &amp; Time ({activeTz})</th>
                      <th className="px-3 py-2.5">Planet</th>
                      <th className="px-3 py-2.5">Event Type</th>
                      <th className="px-3 py-2.5">Transition / Station Detail</th>
                      <th className="px-3 py-2.5 text-right">Sidereal Longitude</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#D8CFC0]/70">
                    {eventsList.map((ev, idx) => (
                      <tr
                        key={`${ev.event_type}-${ev.body}-${ev.event_utc}-${idx}`}
                        className="hover:bg-[#F5F0E6]/45"
                      >
                        <td className="px-3 py-2.5 font-mono tabular-nums text-[#1E1B18] whitespace-nowrap">
                          {formatTransitEventUtc(ev.event_utc, activeTz)}
                        </td>
                        <td className="px-3 py-2.5 font-serif font-semibold text-[#1E1B18]">
                          {PLANET_DISPLAY[ev.body]?.name ?? ev.body}
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          {renderEventBadge(ev)}
                        </td>
                        <td className="px-3 py-2.5">{renderTransitionDetail(ev)}</td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums text-[#5C5449] whitespace-nowrap">
                          {formatSiderealLongitudeWithRashi(ev.longitude_deg)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
