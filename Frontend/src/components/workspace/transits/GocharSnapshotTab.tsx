"use client";

import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { NorthIndianChartSvg } from "@/components/charts/NorthIndianChartSvg";
import { SouthIndianChartSvg } from "@/components/charts/SouthIndianChartSvg";
import { LocationAutocompleteInput } from "@/components/workspace/shared/LocationAutocompleteInput";
import {
  NoActiveProfileCard,
  SystemErrorBanner,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import type { SystemErrorBannerState } from "@/hooks/useSystemChartCache";
import { fetchTransitSnapshot } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import { mapSuggestionToFormFields } from "@/lib/location-helpers";
import {
  WESTERN_ASPECT_STYLE,
  buildSystemCacheKey,
} from "@/lib/multi-system-helpers";
import {
  buildDefaultTransitSnapshotRequest,
  buildGocharVargaAdapter,
  formatDhaiyaType,
  formatSadeSatiPhase,
  formatTransitTargetName,
  formatWesternTransitBodyName,
} from "@/lib/transits-helpers";
import {
  PLANET_DISPLAY,
  SIDEREAL_AYANAMSA_OPTIONS,
  VEDIC_PLANET_ORDER,
  formatDms,
  formatLabelToken,
  formatUtcWithWeekdayInTimezone,
  getCurrentDateTimeInTimezone,
  getRashiMeta,
} from "@/lib/vedic-helpers";
import type { DstAmbiguityPolicy, ProfileResponse } from "@/types/taravya";
import type {
  GocharAnchorMode,
  TransitPlanetAssessmentPayload,
  TransitSnapshotEnvelope,
  TransitSnapshotRequestPayload,
} from "@/types/transits";
import type { AyanamsaOption, NodeTypeOption } from "@/types/vedic";

interface GocharSnapshotTabProps {
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
  onSwitchToEventsTab: () => void;
}

interface CachedSnapshotResult {
  key: string;
  envelope: TransitSnapshotEnvelope;
  displayTimezone: string;
  headerCacheStatus: string | null;
}

function GocharStatusBadge({ item }: { item: TransitPlanetAssessmentPayload }) {
  if (item.net_favorable_from_moon && item.is_vipareeta_vedha) {
    return (
      <div className="space-y-0.5">
        <span className="inline-block border border-[#9A6B26] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#9A6B26]">
          Net Favorable · Vipareeta Vedha
        </span>
        <div className="font-mono text-[10px] text-[#5C5449]">
          Counteracted by{" "}
          {item.vipareeta_vedha_by
            .map((b) => PLANET_DISPLAY[b]?.name ?? b)
            .join(", ")}
        </div>
      </div>
    );
  }
  if (item.net_favorable_from_moon) {
    return (
      <div className="space-y-0.5">
        <span className="inline-block border border-[#9A6B26] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#9A6B26]">
          Favorable
        </span>
        {item.vedha_house !== null && (
          <div className="font-mono text-[10px] text-[#5C5449]">
            Vedha H{item.vedha_house} Clear
          </div>
        )}
      </div>
    );
  }
  if (item.gochar_favorable_from_moon && item.is_vedha_obstructed) {
    return (
      <div className="space-y-0.5">
        <span className="inline-block border border-[#7C241D] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#7C241D]">
          Vedha Obstructed
        </span>
        <div className="font-mono text-[10px] text-[#7C241D]">
          H{item.vedha_house ?? "?"} blocked by{" "}
          {item.vedha_obstructed_by
            .map((b) => PLANET_DISPLAY[b]?.name ?? b)
            .join(", ")}
        </div>
      </div>
    );
  }
  return (
    <span className="inline-block border border-[#D8CFC0] bg-[#FAF7F0] px-1.5 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#5C5449]">
      Unfavorable
    </span>
  );
}

export function GocharSnapshotTab({
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
  onSwitchToEventsTab,
}: GocharSnapshotTabProps) {
  const { apiAuth } = useAuth();
  const profileTz = activeProfile?.iana_timezone ?? "Asia/Kolkata";
  const [initialClock] = useState(() => getCurrentDateTimeInTimezone(profileTz));

  const [bootPayload] = useState<TransitSnapshotRequestPayload | null>(() =>
    activeProfile
      ? buildDefaultTransitSnapshotRequest(activeProfile.id, {
          transitDate: initialClock.localDate,
          transitTime: initialClock.localTime,
        })
      : null,
  );

  const [transitDate, setTransitDate] = useState<string>(initialClock.localDate);
  const [transitTime, setTransitTime] = useState<string>(initialClock.localTime);
  const [isCustomLocation, setIsCustomLocation] = useState<boolean>(false);
  const [searchPlaceText, setSearchPlaceText] = useState<string>(
    activeProfile?.place_name ?? "",
  );
  const [latitudeText, setLatitudeText] = useState<string>(
    activeProfile ? String(activeProfile.latitude) : "",
  );
  const [longitudeText, setLongitudeText] = useState<string>(
    activeProfile ? String(activeProfile.longitude) : "",
  );
  const [ianaTimezone, setIanaTimezone] = useState<string>(profileTz);
  const [dstPolicy, setDstPolicy] = useState<DstAmbiguityPolicy>("raise");
  const [ayanamsa, setAyanamsa] = useState<AyanamsaOption>("lahiri");
  const [nodeType, setNodeType] = useState<NodeTypeOption>("mean");
  const [includeWesternAspects, setIncludeWesternAspects] = useState<boolean>(true);

  const [chartStyle, setChartStyle] = useState<"north" | "south">("north");
  const [anchorMode, setAnchorMode] = useState<GocharAnchorMode>("moon");

  const [validationError, setValidationError] = useState<string | null>(null);
  const [snapshotState, setSnapshotState] = useState<CachedSnapshotResult | null>(null);
  const [isFetching, setIsFetching] = useState<boolean>(false);
  const [errorBanner, setErrorBanner] = useState<SystemErrorBannerState | null>(null);

  const memoryCacheRef = useRef<Map<string, CachedSnapshotResult>>(new Map());
  const latestSeqRef = useRef<number>(0);

  const runSnapshotFetch = useCallback(
    async (
      reqPayload: TransitSnapshotRequestPayload,
      displayTimezone: string,
      options: { bypassCache?: boolean } = {},
    ) => {
      const cacheKey = buildSystemCacheKey(reqPayload);
      if (!options.bypassCache) {
        const hit = memoryCacheRef.current.get(cacheKey);
        if (hit) {
          setErrorBanner(null);
          setIsFetching(false);
          setSnapshotState(hit);
          return;
        }
      }

      const seq = latestSeqRef.current + 1;
      latestSeqRef.current = seq;
      setErrorBanner(null);
      setIsFetching(true);

      try {
        const { chart, headerCacheStatus } = await fetchTransitSnapshot(
          apiAuth,
          reqPayload,
        );
        if (latestSeqRef.current !== seq) {
          return;
        }
        const entry: CachedSnapshotResult = {
          key: cacheKey,
          envelope: chart,
          displayTimezone,
          headerCacheStatus,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setSnapshotState(entry);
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
            message: "Unable to evaluate Gochar transit snapshot.",
            code: "TRANSIT_SNAPSHOT_ERROR",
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

  // Initial load of Gochar Snapshot when active profile exists
  useEffect(() => {
    if (!bootPayload) {
      return;
    }
    let active = true;
    const seq = latestSeqRef.current + 1;
    latestSeqRef.current = seq;
    const cacheKey = buildSystemCacheKey(bootPayload);

    void (async () => {
      try {
        const { chart, headerCacheStatus } = await fetchTransitSnapshot(
          apiAuth,
          bootPayload,
        );
        if (!active || latestSeqRef.current !== seq) {
          return;
        }
        const entry: CachedSnapshotResult = {
          key: cacheKey,
          envelope: chart,
          displayTimezone: profileTz,
          headerCacheStatus,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setErrorBanner(null);
        setSnapshotState(entry);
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
            message: "Unable to load initial Gochar transit snapshot.",
            code: "TRANSIT_INIT_ERROR",
            correlationId: null,
          });
        }
      }
    })();

    return () => {
      active = false;
    };
  }, [apiAuth, bootPayload, profileTz]);

  if (!activeProfile) {
    return (
      <div className="space-y-4">
        <NoActiveProfileCard
          systemTitle="Gochar Transits Overlay"
          description="Gochar evaluates live planetary transits against a native's Birth Moon, Lagna, Ashtakavarga bindus, and Vedha obstructions. Select or record a Birth Profile first, or inspect planetary Ingresses & Stations."
          onOpenNewProfileDrawer={onOpenNewProfileDrawer}
          onSelectProfilesTab={onSelectProfilesTab}
        />
        <div className="flex justify-end">
          <button
            type="button"
            onClick={onSwitchToEventsTab}
            className="border border-[#9A6B26] bg-[#FAF7F0] px-3 py-1.5 text-[12px] font-medium text-[#9A6B26] rounded-[2px] hover:bg-[#F5F0E6] cursor-pointer"
          >
            Open Ingresses &amp; Stations Without a Profile →
          </button>
        </div>
      </div>
    );
  }

  const buildPayloadFromForm = (
    overrideDate?: string,
    overrideTime?: string,
    forceProfileLocation?: boolean,
  ): { payload: TransitSnapshotRequestPayload; displayTimezone: string } | null => {
    setValidationError(null);
    const d = overrideDate ?? transitDate;
    const t = overrideTime ?? transitTime;
    if (!d) {
      setValidationError("Target transit date is required.");
      return null;
    }
    const normalizedTime = t ? (t.length === 5 ? `${t}:00` : t) : "12:00:00";

    const useCustom = forceProfileLocation ? false : isCustomLocation;
    if (useCustom) {
      const lat = Number.parseFloat(latitudeText);
      const lon = Number.parseFloat(longitudeText);
      if (Number.isNaN(lat) || lat < -90 || lat > 90) {
        setValidationError("Transit latitude must be between -90 and +90 degrees.");
        return null;
      }
      if (Number.isNaN(lon) || lon < -180 || lon > 180) {
        setValidationError("Transit longitude must be between -180 and +180 degrees.");
        return null;
      }
      const trimmedTz = ianaTimezone.trim();
      return {
        payload: {
          profile_id: activeProfile.id,
          transit_date: d,
          transit_time: normalizedTime,
          iana_timezone: trimmedTz || null,
          latitude: lat,
          longitude: lon,
          dst_ambiguity_policy: dstPolicy,
          ayanamsa,
          node_type: nodeType,
          include_western_aspects: includeWesternAspects,
        },
        displayTimezone: trimmedTz || activeProfile.iana_timezone,
      };
    }

    return {
      payload: {
        profile_id: activeProfile.id,
        transit_date: d,
        transit_time: normalizedTime,
        iana_timezone: null,
        latitude: null,
        longitude: null,
        dst_ambiguity_policy: dstPolicy,
        ayanamsa,
        node_type: nodeType,
        include_western_aspects: includeWesternAspects,
      },
      displayTimezone: activeProfile.iana_timezone,
    };
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const built = buildPayloadFromForm();
    if (built) {
      void runSnapshotFetch(built.payload, built.displayTimezone);
    }
  };

  const handleNowReset = () => {
    const activeTz = isCustomLocation
      ? ianaTimezone.trim() || activeProfile.iana_timezone
      : activeProfile.iana_timezone;
    const nowClock = getCurrentDateTimeInTimezone(activeTz);
    setTransitDate(nowClock.localDate);
    setTransitTime(nowClock.localTime);
    const built = buildPayloadFromForm(nowClock.localDate, nowClock.localTime);
    if (built) {
      void runSnapshotFetch(built.payload, built.displayTimezone, {
        bypassCache: true,
      });
    }
  };

  const handleRefresh = () => {
    const built = buildPayloadFromForm();
    if (built) {
      void runSnapshotFetch(built.payload, built.displayTimezone, {
        bypassCache: true,
      });
    }
  };

  const handleResetToBirthLocation = () => {
    setIsCustomLocation(false);
    setSearchPlaceText(activeProfile.place_name ?? "");
    setLatitudeText(String(activeProfile.latitude));
    setLongitudeText(String(activeProfile.longitude));
    setIanaTimezone(activeProfile.iana_timezone);
    const built = buildPayloadFromForm(undefined, undefined, true);
    if (built) {
      void runSnapshotFetch(built.payload, built.displayTimezone);
    }
  };

  const payload = snapshotState?.envelope.payload ?? null;
  const tzDisplay = snapshotState?.displayTimezone ?? activeProfile.iana_timezone;
  const chartAdapter = payload ? buildGocharVargaAdapter(payload, anchorMode) : null;
  const natalLagnaMeta = payload ? getRashiMeta(payload.natal_lagna_rashi) : null;
  const natalMoonMeta = payload ? getRashiMeta(payload.natal_moon_rashi) : null;

  const netFavorablePlanets = payload
    ? VEDIC_PLANET_ORDER.filter((b) => payload.planets[b].net_favorable_from_moon)
    : [];
  const vedhaObstructedPlanets = payload
    ? VEDIC_PLANET_ORDER.filter(
        (b) =>
          payload.planets[b].gochar_favorable_from_moon &&
          payload.planets[b].is_vedha_obstructed,
      )
    : [];
  const vipareetaPlanets = payload
    ? VEDIC_PLANET_ORDER.filter((b) => payload.planets[b].is_vipareeta_vedha)
    : [];

  return (
    <div className="space-y-5">
      {/* Query Controls Card */}
      <form
        onSubmit={handleSubmit}
        className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-4"
      >
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#D8CFC0] pb-3">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
              Gochar Overlay · Natal Anchor
            </div>
            <h2 className="mt-1 font-serif text-[20px] font-semibold text-[#1E1B18]">
              {activeProfile.name}
            </h2>
            <p className="font-mono text-[11px] text-[#5C5449] tabular-nums">
              Birth: {activeProfile.birth_date} · {activeProfile.birth_time} ·{" "}
              {activeProfile.iana_timezone}
              {activeProfile.place_name ? ` · ${activeProfile.place_name}` : ""}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleNowReset}
              disabled={isFetching}
              className="border border-[#9A6B26] bg-[#F5F0E6] px-3 py-1.5 text-[12px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer disabled:opacity-50"
            >
              Now (Live)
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

        {/* Target Moment & Rules */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase text-[#5C5449]">
              Transit Date
            </span>
            <input
              type="date"
              required
              value={transitDate}
              onChange={(e) => setTransitDate(e.target.value)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono tabular-nums rounded-[2px]"
            />
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase text-[#5C5449]">
              Transit Time ({isCustomLocation ? ianaTimezone || "UTC" : activeProfile.iana_timezone})
            </span>
            <input
              type="time"
              step="1"
              required
              value={transitTime}
              onChange={(e) => setTransitTime(e.target.value)}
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
              DST Policy
            </span>
            <select
              value={dstPolicy}
              onChange={(e) => setDstPolicy(e.target.value as DstAmbiguityPolicy)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono rounded-[2px]"
            >
              <option value="raise">Strict (Raise)</option>
              <option value="earlier">Earlier Offset</option>
              <option value="later">Later Offset</option>
            </select>
          </label>
        </div>

        {/* Transit Location Override & Western Aspects Toggle */}
        <div className="border-t border-[#D8CFC0] pt-3 space-y-3">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-start">
            <div className="lg:col-span-5">
              <LocationAutocompleteInput
                id="transits-location-search"
                compact
                label="Transit Location Override (Optional)"
                placeholder="Search city, town, or village"
                value={searchPlaceText}
                onValueChange={(val) => {
                  setSearchPlaceText(val);
                }}
                onResolved={(resolved) => {
                  const mapped = mapSuggestionToFormFields(resolved);
                  setSearchPlaceText(mapped.place_name);
                  setLatitudeText(mapped.latitude);
                  setLongitudeText(mapped.longitude);
                  setIanaTimezone(mapped.iana_timezone);
                  setIsCustomLocation(true);
                  setValidationError(null);
                }}
              />
            </div>

            <div className="lg:col-span-7 grid grid-cols-1 sm:grid-cols-3 gap-2">
              <label className="flex flex-col gap-1">
                <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                  Latitude
                </span>
                <input
                  type="number"
                  step="any"
                  value={latitudeText}
                  onChange={(e) => {
                    setLatitudeText(e.target.value);
                    setIsCustomLocation(true);
                  }}
                  className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] font-mono tabular-nums rounded-[2px]"
                />
              </label>

              <label className="flex flex-col gap-1">
                <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                  Longitude
                </span>
                <input
                  type="number"
                  step="any"
                  value={longitudeText}
                  onChange={(e) => {
                    setLongitudeText(e.target.value);
                    setIsCustomLocation(true);
                  }}
                  className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] font-mono tabular-nums rounded-[2px]"
                />
              </label>

              <label className="flex flex-col gap-1">
                <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                  IANA Timezone
                </span>
                <input
                  type="text"
                  value={ianaTimezone}
                  onChange={(e) => {
                    setIanaTimezone(e.target.value);
                    setIsCustomLocation(true);
                  }}
                  className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] font-mono rounded-[2px]"
                />
              </label>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-4">
              <label className="inline-flex items-center gap-2 text-[12px] text-[#1E1B18] cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeWesternAspects}
                  onChange={(e) => setIncludeWesternAspects(e.target.checked)}
                  className="accent-[#7C241D]"
                />
                <span>Include Western Tropical Cross-Aspects</span>
              </label>

              {isCustomLocation && (
                <button
                  type="button"
                  onClick={handleResetToBirthLocation}
                  className="font-mono text-[11px] text-[#7C241D] hover:underline cursor-pointer"
                >
                  Reset to Native&apos;s Birth Location
                </button>
              )}
            </div>

            <button
              type="submit"
              disabled={isFetching}
              className="border border-[#7C241D] bg-[#7C241D] px-4 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 cursor-pointer"
            >
              Compute Gochar
            </button>
          </div>
        </div>

        {validationError && (
          <p className="font-mono text-[12px] text-[#7C241D]">{validationError}</p>
        )}
      </form>

      {errorBanner && <SystemErrorBanner error={errorBanner} onRetry={handleRefresh} />}

      {payload === null && !errorBanner && (
        <SystemLoadingPanel
          label="Computing Gochar Overlay..."
          detail="Calculating sidereal transit longitudes, Vedha obstructions, BAV/Kakshya scores, Sade Sati, Tarabala, and aspects."
        />
      )}

      {payload && chartAdapter && natalLagnaMeta && natalMoonMeta && (
        <div className="space-y-5">
          {/* Evaluated Moment & Natal Reference Strip */}
          <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-[12px] font-mono tabular-nums">
            <div>
              <span className="text-[#5C5449]">Transit Moment ({tzDisplay}): </span>
              <strong className="text-[#1E1B18]">
                {formatUtcWithWeekdayInTimezone(payload.transit_utc, tzDisplay)}
              </strong>
              <span className="ml-2 text-[#5C5449]">· JD {payload.transit_jd_ut.toFixed(5)}</span>
            </div>
            <div className="flex flex-wrap items-center gap-4">
              <span>
                <span className="text-[#5C5449]">Natal Moon: </span>
                <strong className="text-[#7C241D]">
                  {natalMoonMeta.english} ({natalMoonMeta.sanskrit})
                </strong>
              </span>
              <span>
                <span className="text-[#5C5449]">Natal Lagna: </span>
                <strong className="text-[#1E1B18]">
                  {natalLagnaMeta.english} ({natalLagnaMeta.sanskrit})
                </strong>
              </span>
            </div>
          </div>

          {/* 4 Special Conditions Summary Cards */}
          <section
            aria-label="Special Gochar Conditions"
            className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3"
          >
            {/* Sade Sati */}
            <div
              className={`border bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1 ${
                payload.sade_sati.is_active
                  ? "border-[#7C241D] border-l-4 border-l-[#7C241D]"
                  : "border-[#D8CFC0]"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
                  Sade Sati (7.5 Yr Saturn)
                </span>
                <span
                  className={`px-1.5 py-0.5 rounded-[2px] font-mono text-[9px] uppercase border ${
                    payload.sade_sati.is_active
                      ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
                      : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449]"
                  }`}
                >
                  {payload.sade_sati.is_active ? "Active" : "Inactive"}
                </span>
              </div>
              <div className="font-serif text-[15px] font-semibold text-[#1E1B18]">
                {formatSadeSatiPhase(payload.sade_sati.phase)}
              </div>
              <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                Saturn in H{payload.sade_sati.saturn_house_from_moon} from Natal Moon
              </div>
            </div>

            {/* Dhaiya */}
            <div
              className={`border bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1 ${
                payload.dhaiya.is_active
                  ? "border-[#7C241D] border-l-4 border-l-[#7C241D]"
                  : "border-[#D8CFC0]"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
                  Saturn Dhaiya (4th / 8th)
                </span>
                <span
                  className={`px-1.5 py-0.5 rounded-[2px] font-mono text-[9px] uppercase border ${
                    payload.dhaiya.is_active
                      ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
                      : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449]"
                  }`}
                >
                  {payload.dhaiya.is_active ? "Active" : "Inactive"}
                </span>
              </div>
              <div className="font-serif text-[15px] font-semibold text-[#1E1B18]">
                {formatDhaiyaType(payload.dhaiya.dhaiya_type)}
              </div>
              <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                Saturn in H{payload.dhaiya.saturn_house_from_moon} from Natal Moon
              </div>
            </div>

            {/* Tarabala */}
            <div
              className={`border bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1 ${
                payload.tarabala.is_favorable
                  ? "border-[#9A6B26] border-l-4 border-l-[#9A6B26]"
                  : "border-[#D8CFC0] border-l-4 border-l-[#7C241D]"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
                  Tarabala (Star Alignment)
                </span>
                <span
                  className={`px-1.5 py-0.5 rounded-[2px] font-mono text-[9px] uppercase border ${
                    payload.tarabala.is_favorable
                      ? "border-[#9A6B26] bg-[#F5F0E6] text-[#9A6B26]"
                      : "border-[#7C241D] bg-[#F5F0E6] text-[#7C241D]"
                  }`}
                >
                  {payload.tarabala.is_favorable ? "Auspicious" : "Caution"}
                </span>
              </div>
              <div className="font-serif text-[15px] font-semibold text-[#1E1B18]">
                Tara {payload.tarabala.tara_number} · {payload.tarabala.tara_name}
              </div>
              <div className="font-mono text-[11px] text-[#5C5449]">
                Transit {payload.tarabala.transit_moon_nakshatra.name} vs Natal{" "}
                {payload.tarabala.natal_moon_nakshatra.name}
              </div>
            </div>

            {/* Chandrabala */}
            <div
              className={`border bg-[#FAF7F0] rounded-[3px] p-3.5 space-y-1 ${
                payload.chandrabala.is_ashtama_chandra
                  ? "border-[#7C241D] border-l-4 border-l-[#7C241D]"
                  : payload.chandrabala.is_favorable
                    ? "border-[#9A6B26] border-l-4 border-l-[#9A6B26]"
                    : "border-[#D8CFC0]"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
                  Chandrabala (Moon Transit)
                </span>
                <span
                  className={`px-1.5 py-0.5 rounded-[2px] font-mono text-[9px] uppercase border ${
                    payload.chandrabala.is_ashtama_chandra
                      ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
                      : payload.chandrabala.is_favorable
                        ? "border-[#9A6B26] bg-[#F5F0E6] text-[#9A6B26]"
                        : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449]"
                  }`}
                >
                  {payload.chandrabala.is_ashtama_chandra
                    ? "Ashtama Chandra"
                    : payload.chandrabala.is_favorable
                      ? "Favorable"
                      : "Neutral"}
                </span>
              </div>
              <div className="font-serif text-[15px] font-semibold text-[#1E1B18]">
                House {payload.chandrabala.house_from_natal_moon} from Natal Moon
              </div>
              <div className="font-mono text-[11px] text-[#5C5449]">
                {payload.chandrabala.is_ashtama_chandra
                  ? "8th house Moon transit (Ashtama Chandra)"
                  : payload.chandrabala.is_favorable
                    ? "Favorable lunar strength (1/3/6/7/10/11)"
                    : "Non-upachaya Moon house placement"}
              </div>
            </div>
          </section>

          {/* Pure-SVG Gochar Chart + High-Level Synthesis Card */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
            <div className="lg:col-span-5 space-y-2.5">
              {/* Chart Display Toggles */}
              <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-2.5 flex flex-wrap items-center justify-between gap-2">
                <div
                  role="group"
                  aria-label="Gochar Chart Layout Style"
                  className="inline-flex border border-[#D8CFC0] rounded-[2px] overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => setChartStyle("north")}
                    className={`px-2.5 py-1 text-[11px] font-medium cursor-pointer ${
                      chartStyle === "north"
                        ? "bg-[#7C241D] text-[#FAF7F0]"
                        : "bg-[#F5F0E6] text-[#5C5449]"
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
                        : "bg-[#F5F0E6] text-[#5C5449]"
                    }`}
                  >
                    South Indian
                  </button>
                </div>

                <div
                  role="group"
                  aria-label="Gochar Reference Point"
                  className="inline-flex border border-[#D8CFC0] rounded-[2px] overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => setAnchorMode("moon")}
                    className={`px-2.5 py-1 text-[11px] font-medium cursor-pointer ${
                      anchorMode === "moon"
                        ? "bg-[#9A6B26] text-[#FAF7F0]"
                        : "bg-[#F5F0E6] text-[#5C5449]"
                    }`}
                  >
                    From Natal Moon
                  </button>
                  <button
                    type="button"
                    onClick={() => setAnchorMode("lagna")}
                    className={`px-2.5 py-1 text-[11px] font-medium border-l border-[#D8CFC0] cursor-pointer ${
                      anchorMode === "lagna"
                        ? "bg-[#9A6B26] text-[#FAF7F0]"
                        : "bg-[#F5F0E6] text-[#5C5449]"
                    }`}
                  >
                    From Natal Lagna
                  </button>
                </div>
              </div>

              {chartStyle === "north" ? (
                <NorthIndianChartSvg
                  varga={chartAdapter.varga}
                  basePlanets={chartAdapter.basePlanets}
                  title={`Gochar Chart · ${
                    anchorMode === "moon" ? "Chandra Lagna" : "Natal Lagna"
                  }`}
                  anchorBadge={anchorMode === "moon" ? "Mo" : "ASC"}
                  anchorTitlePrefix={anchorMode === "moon" ? "Natal Moon:" : "Natal Lagna:"}
                  showAnchorDegree={false}
                  legendText="(R) Retrograde Transit Planet"
                  footerRightText={
                    anchorMode === "moon"
                      ? `H1: Natal Moon (${natalMoonMeta.short})`
                      : `H1: Natal Lagna (${natalLagnaMeta.short})`
                  }
                />
              ) : (
                <SouthIndianChartSvg
                  varga={chartAdapter.varga}
                  basePlanets={chartAdapter.basePlanets}
                  title={`Gochar Chart · ${
                    anchorMode === "moon" ? "Chandra Anchor" : "Lagna Anchor"
                  }`}
                  ayanamsaLabel={payload.ayanamsa}
                  anchorBadge={anchorMode === "moon" ? "Mo" : "Asc"}
                  anchorTitlePrefix={anchorMode === "moon" ? "Natal Moon:" : "Natal Lagna:"}
                  centerLabel="Gochar"
                  showAnchorDegree={false}
                />
              )}
            </div>

            {/* Gochar & Vedha Diagnostic Summary */}
            <section
              aria-label="Gochar Favorability Summary"
              className="lg:col-span-7 border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 space-y-4"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
                <h3 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
                  Gochar &amp; Vedha Diagnostic Summary
                </h3>
                <span className="font-mono text-[11px] text-[#9A6B26] uppercase">
                  {payload.ayanamsa} · {payload.node_type}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-[12px]">
                <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
                  <div className="font-mono text-[10px] uppercase text-[#9A6B26]">
                    Net Favorable ({netFavorablePlanets.length}/9)
                  </div>
                  <div className="mt-1.5 font-serif font-semibold text-[#1E1B18]">
                    {netFavorablePlanets.length > 0
                      ? netFavorablePlanets.map((b) => PLANET_DISPLAY[b].name).join(", ")
                      : "None"}
                  </div>
                </div>

                <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
                  <div className="font-mono text-[10px] uppercase text-[#7C241D]">
                    Vedha Obstructed ({vedhaObstructedPlanets.length})
                  </div>
                  <div className="mt-1.5 font-serif font-semibold text-[#1E1B18]">
                    {vedhaObstructedPlanets.length > 0
                      ? vedhaObstructedPlanets.map((b) => PLANET_DISPLAY[b].name).join(", ")
                      : "None"}
                  </div>
                </div>

                <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
                  <div className="font-mono text-[10px] uppercase text-[#9A6B26]">
                    Vipareeta Vedha ({vipareetaPlanets.length})
                  </div>
                  <div className="mt-1.5 font-serif font-semibold text-[#1E1B18]">
                    {vipareetaPlanets.length > 0
                      ? vipareetaPlanets.map((b) => PLANET_DISPLAY[b].name).join(", ")
                      : "None"}
                  </div>
                </div>
              </div>

              <div className="border-t border-[#D8CFC0] pt-3 space-y-2 text-[12px] text-[#5C5449]">
                <p>
                  Classical Gochar measures each planet&apos;s transit house from Natal
                  Moon, applies Phaladeepika Vedha &amp; Vipareeta Vedha (preserving
                  mutual Sun–Saturn and Moon–Mercury exemptions), and scores the
                  occupied sign &amp; Kakshya against the native&apos;s Bhinna and
                  Sarvashtakavarga charts.
                </p>
                <div className="flex flex-wrap gap-4 font-mono text-[11px]">
                  <span>
                    Vedic Graha Aspects:{" "}
                    <strong className="text-[#1E1B18] tabular-nums">
                      {payload.vedic_aspects.length}
                    </strong>
                  </span>
                  <span>
                    Western Cross-Aspects:{" "}
                    <strong className="text-[#1E1B18] tabular-nums">
                      {includeWesternAspects ? payload.western_aspects.length : "Disabled"}
                    </strong>
                  </span>
                </div>
              </div>
            </section>
          </div>

          {/* 9-Planet Gochar Ledger */}
          <section
            aria-label="9-Planet Gochar Ledger"
            className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden"
          >
            <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-3 flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
                Nine-Planet Gochar, Vedha, Kakshya &amp; Ashtakavarga Ledger
              </h3>
              <span className="font-mono text-[11px] text-[#5C5449]">
                Sidereal Positions · Whole-Sign Houses
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-[12px]">
                <thead>
                  <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6]/60 font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                    <th className="px-3 py-2.5">Planet</th>
                    <th className="px-3 py-2.5">Sign &amp; Degree</th>
                    <th className="px-3 py-2.5">Nakshatra · Pada</th>
                    <th className="px-3 py-2.5">Motion</th>
                    <th className="px-3 py-2.5 text-center">H (Moon)</th>
                    <th className="px-3 py-2.5 text-center">H (Lagna)</th>
                    <th className="px-3 py-2.5">Gochar &amp; Vedha Status</th>
                    <th className="px-3 py-2.5 text-center">Natal BAV</th>
                    <th className="px-3 py-2.5">Kakshya · Bindu</th>
                    <th className="px-3 py-2.5 text-center">SAV</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#D8CFC0]/70">
                  {VEDIC_PLANET_ORDER.map((bodyKey) => {
                    const row = payload.planets[bodyKey];
                    const disp = PLANET_DISPLAY[bodyKey];
                    const signMeta = getRashiMeta(row.rashi);
                    return (
                      <tr key={bodyKey} className="hover:bg-[#F5F0E6]/50">
                        <td className="px-3 py-2.5">
                          <div className="font-serif font-semibold text-[#1E1B18]">
                            {disp.name}
                          </div>
                          <div className="font-mono text-[10px] text-[#5C5449]">
                            {disp.sanskrit}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 font-mono tabular-nums">
                          <div className="font-semibold text-[#1E1B18]">
                            {signMeta.english} ({signMeta.short})
                          </div>
                          <div className="text-[11px] text-[#5C5449]">
                            {formatDms(row.degree_in_sign)}
                          </div>
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="font-medium text-[#1E1B18]">
                            {row.nakshatra.name}
                          </div>
                          <div className="font-mono text-[10px] text-[#5C5449]">
                            Pada {row.pada}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 font-mono">
                          {row.is_retrograde ? (
                            <span className="border border-[#7C241D] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] text-[10px] font-semibold text-[#7C241D]">
                              (R) Retrograde
                            </span>
                          ) : (
                            <span className="text-[11px] text-[#5C5449]">Direct</span>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-center font-mono font-semibold text-[#1E1B18] tabular-nums">
                          H{row.house_from_natal_moon}
                        </td>
                        <td className="px-3 py-2.5 text-center font-mono font-semibold text-[#5C5449] tabular-nums">
                          H{row.house_from_natal_lagna}
                        </td>
                        <td className="px-3 py-2.5">
                          <GocharStatusBadge item={row} />
                        </td>
                        <td className="px-3 py-2.5 text-center font-mono font-semibold tabular-nums text-[#1E1B18]">
                          {row.natal_bav_bindus !== null ? `${row.natal_bav_bindus} / 8` : "—"}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px]">
                          <div>
                            K{row.kakshya_number} ·{" "}
                            <span className="capitalize text-[#1E1B18]">
                              {formatLabelToken(row.kakshya_lord)}
                            </span>
                          </div>
                          <div>
                            {row.kakshya_bindu === null ? (
                              <span className="text-[#5C5449]">—</span>
                            ) : row.kakshya_bindu ? (
                              <span className="text-[#9A6B26] font-semibold">
                                Contributor Bindu
                              </span>
                            ) : (
                              <span className="text-[#5C5449]">No Bindu</span>
                            )}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 text-center font-mono font-semibold tabular-nums text-[#9A6B26]">
                          {row.natal_sav_bindus}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* Transit-to-Natal Aspects (Parashari Graha Drishti & Western Cross Aspects) */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Vedic Graha Aspects */}
            <section
              aria-label="Parashari Graha Drishti Aspects"
              className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden"
            >
              <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2.5 flex items-baseline justify-between gap-2">
                <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                  Parashari Graha Drishti (Transit → Natal)
                </h3>
                <span className="font-mono text-[11px] text-[#9A6B26] tabular-nums">
                  {payload.vedic_aspects.length} active
                </span>
              </div>

              {payload.vedic_aspects.length === 0 ? (
                <p className="p-4 text-[12px] text-[#5C5449]">
                  No Vedic transit-to-natal Graha aspects found.
                </p>
              ) : (
                <div className="overflow-x-auto max-h-[380px] overflow-y-auto">
                  <table className="w-full text-left border-collapse text-[12px]">
                    <thead>
                      <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6]/60 font-mono text-[10px] uppercase text-[#5C5449]">
                        <th className="px-3 py-2">Transiting</th>
                        <th className="px-3 py-2">Aspect</th>
                        <th className="px-3 py-2">Natal Target</th>
                        <th className="px-3 py-2">Target Rashi</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#D8CFC0]/70">
                      {payload.vedic_aspects.map((asp, idx) => {
                        const trDisp = PLANET_DISPLAY[asp.transiting_body];
                        const trRashi = getRashiMeta(asp.transiting_rashi);
                        const tgtRashi = getRashiMeta(asp.target_rashi);
                        return (
                          <tr
                            key={`${asp.transiting_body}-${asp.target_name}-${idx}`}
                            className="hover:bg-[#F5F0E6]/40"
                          >
                            <td className="px-3 py-2 font-medium text-[#1E1B18]">
                              {trDisp?.name ?? asp.transiting_body}{" "}
                              <span className="font-mono text-[10px] text-[#5C5449]">
                                ({trRashi.short})
                              </span>
                            </td>
                            <td className="px-3 py-2 font-mono text-[11px] text-[#9A6B26] tabular-nums">
                              {asp.aspect_house_distance}th Drishti
                            </td>
                            <td className="px-3 py-2 font-medium text-[#1E1B18]">
                              {formatTransitTargetName(asp.target_name)}
                            </td>
                            <td className="px-3 py-2 font-mono text-[11px] text-[#5C5449]">
                              {tgtRashi.english} ({tgtRashi.short})
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* Western Cross Aspects */}
            <section
              aria-label="Western Cross Aspects"
              className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden"
            >
              <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2.5 flex items-baseline justify-between gap-2">
                <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                  Western Cross-Aspects (Tight Orb)
                </h3>
                <span className="font-mono text-[11px] text-[#9A6B26] tabular-nums">
                  {includeWesternAspects
                    ? `${payload.western_aspects.length} active`
                    : "Disabled"}
                </span>
              </div>

              {!includeWesternAspects ? (
                <p className="p-4 text-[12px] text-[#5C5449]">
                  Enable &ldquo;Include Western Tropical Cross-Aspects&rdquo; above and click
                  Compute Gochar to inspect tight-orb Western transit-to-natal aspects.
                </p>
              ) : payload.western_aspects.length === 0 ? (
                <p className="p-4 text-[12px] text-[#5C5449]">
                  No tight-orb Western transit-to-natal aspects are within orb at this moment.
                </p>
              ) : (
                <div className="overflow-x-auto max-h-[380px] overflow-y-auto">
                  <table className="w-full text-left border-collapse text-[12px]">
                    <thead>
                      <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6]/60 font-mono text-[10px] uppercase text-[#5C5449]">
                        <th className="px-3 py-2">Transit Body</th>
                        <th className="px-3 py-2">Aspect</th>
                        <th className="px-3 py-2">Natal Point</th>
                        <th className="px-3 py-2 text-right">Orb</th>
                        <th className="px-3 py-2">Phase</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#D8CFC0]/70">
                      {payload.western_aspects.map((asp, idx) => {
                        const style = WESTERN_ASPECT_STYLE[asp.aspect_type];
                        return (
                          <tr
                            key={`${asp.body_a}-${asp.body_b}-${asp.aspect_type}-${idx}`}
                            className="hover:bg-[#F5F0E6]/40"
                          >
                            <td className="px-3 py-2 font-medium text-[#1E1B18]">
                              {formatWesternTransitBodyName(asp.body_a)}
                            </td>
                            <td className="px-3 py-2">
                              <span
                                className={`font-mono text-[11px] font-semibold ${
                                  style?.isHard ? "text-[#7C241D]" : "text-[#9A6B26]"
                                }`}
                              >
                                {style ? `${style.symbol} ${style.label}` : asp.aspect_type}
                              </span>
                            </td>
                            <td className="px-3 py-2 font-medium text-[#1E1B18]">
                              {formatWesternTransitBodyName(asp.body_b)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono text-[11px] tabular-nums text-[#1E1B18]">
                              {formatDms(asp.orb_deg)}
                            </td>
                            <td className="px-3 py-2 font-mono text-[10px] uppercase text-[#5C5449]">
                              {asp.phase}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
