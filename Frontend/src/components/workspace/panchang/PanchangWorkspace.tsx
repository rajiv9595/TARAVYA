"use client";

import { LocationAutocompleteInput } from "@/components/workspace/shared/LocationAutocompleteInput";
import { mapSuggestionToFormFields } from "@/lib/location-helpers";

import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import {
  SystemErrorBanner,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import type { SystemErrorBannerState } from "@/hooks/useSystemChartCache";
import { fetchStandalonePanchang } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import { buildPanchangRequestPayload } from "@/lib/milestone4-helpers";
import { buildSystemCacheKey } from "@/lib/multi-system-helpers";
import {
  PLANET_DISPLAY,
  SIDEREAL_AYANAMSA_OPTIONS,
  SUNRISE_CONVENTION_OPTIONS,
  formatCivilMomentWithWeekday,
  formatLabelToken,
  formatUtcWithWeekdayInTimezone,
  formatVaraDisplay,
  getCalendarDateKeyInTimezone,
  getCurrentDateTimeInTimezone,
  julianDayUtToIsoUtc,
} from "@/lib/vedic-helpers";
import type {
  PanchangInputMode,
  StandalonePanchangEnvelope,
} from "@/types/milestone4";
import type { DstAmbiguityPolicy, ProfileResponse } from "@/types/taravya";
import type {
  AyanamsaOption,
  NodeTypeOption,
  SunriseConventionOption,
} from "@/types/vedic";

interface PanchangWorkspaceProps {
  profiles: readonly ProfileResponse[];
  activeProfile: ProfileResponse | null;
}

interface CachedPanchangResult {
  key: string;
  envelope: StandalonePanchangEnvelope;
  headerCacheStatus: string | null;
  clientCached: boolean;
  displayTimezone: string;
  evaluatedDate: string;
  evaluatedTime: string;
  sourceMode: "profile" | "adhoc";
}

function buildInitialInput(
  activeProfile: ProfileResponse | null,
  localNow: { localDate: string; localTime: string },
): PanchangInputMode {
  if (activeProfile) {
    return {
      mode: "profile",
      profileId: activeProfile.id,
      dstPolicy: (activeProfile.dst_ambiguity_policy as DstAmbiguityPolicy) || "raise",
      ayanamsa: "lahiri",
      nodeType: "mean",
      sunriseConvention: "hindu_geometric",
    };
  }
  return {
    mode: "adhoc",
    localDate: localNow.localDate,
    localTime: localNow.localTime,
    latitude: 28.6139,
    longitude: 77.209,
    ianaTimezone: "Asia/Kolkata",
    dstPolicy: "raise",
    ayanamsa: "lahiri",
    nodeType: "mean",
    sunriseConvention: "hindu_geometric",
  };
}

export function PanchangWorkspace({
  profiles,
  activeProfile,
}: PanchangWorkspaceProps) {
  const { apiAuth } = useAuth();
  const [initialClock] = useState(() =>
    getCurrentDateTimeInTimezone(activeProfile?.iana_timezone ?? "Asia/Kolkata"),
  );

  const [bootInput] = useState<PanchangInputMode>(() =>
    buildInitialInput(activeProfile, initialClock),
  );
  const [mode, setMode] = useState<"profile" | "adhoc">(bootInput.mode);
  const [selectedProfileId, setSelectedProfileId] = useState<string>(
    activeProfile?.id ?? profiles[0]?.id ?? "",
  );
  const [localDate, setLocalDate] = useState<string>(initialClock.localDate);
  const [localTime, setLocalTime] = useState<string>("12:00:00");
  const [latitudeText, setLatitudeText] = useState<string>(
    activeProfile ? String(activeProfile.latitude) : "28.6139",
  );
  const [longitudeText, setLongitudeText] = useState<string>(
    activeProfile ? String(activeProfile.longitude) : "77.209",
  );
  const [ianaTimezone, setIanaTimezone] = useState<string>(
    activeProfile?.iana_timezone ?? "Asia/Kolkata",
  );
  const [searchPlaceText, setSearchPlaceText] = useState<string>(
    activeProfile?.place_name ?? "",
  );
  const [resolvedPlaceHint, setResolvedPlaceHint] = useState<string | null>(
    activeProfile?.place_name
      ? `${activeProfile.place_name} · ${activeProfile.iana_timezone}`
      : null,
  );
  const [dstPolicy, setDstPolicy] = useState<DstAmbiguityPolicy>("raise");
  const [ayanamsa, setAyanamsa] = useState<AyanamsaOption>("lahiri");
  const [nodeType, setNodeType] = useState<NodeTypeOption>("mean");
  const [sunriseConvention, setSunriseConvention] =
    useState<SunriseConventionOption>("hindu_geometric");

  const [validationError, setValidationError] = useState<string | null>(null);
  const [resultState, setResultState] = useState<CachedPanchangResult | null>(null);
  const [isFetching, setIsFetching] = useState<boolean>(false);
  const [errorBanner, setErrorBanner] = useState<SystemErrorBannerState | null>(null);

  const memoryCacheRef = useRef<
    Map<string, Omit<CachedPanchangResult, "clientCached">>
  >(new Map());
  const latestSeqRef = useRef<number>(0);

  const resolveMomentMeta = useCallback(
    (input: PanchangInputMode) => {
      if (input.mode === "profile") {
        const match = profiles.find((p) => p.id === input.profileId);
        return {
          displayTimezone: match?.iana_timezone ?? "UTC",
          evaluatedDate: match?.birth_date ?? "",
          evaluatedTime: match?.birth_time ?? "",
          sourceMode: "profile" as const,
        };
      }
      return {
        displayTimezone: input.ianaTimezone?.trim() || "UTC",
        evaluatedDate: input.localDate,
        evaluatedTime: input.localTime,
        sourceMode: "adhoc" as const,
      };
    },
    [profiles],
  );

  const executePanchang = useCallback(
    async (
      input: PanchangInputMode,
      options: { bypassCache?: boolean } = {},
    ) => {
      const reqPayload = buildPanchangRequestPayload(input);
      const cacheKey = buildSystemCacheKey(reqPayload);
      const meta = resolveMomentMeta(input);

      if (!options.bypassCache) {
        const cached = memoryCacheRef.current.get(cacheKey);
        if (cached) {
          setErrorBanner(null);
          setIsFetching(false);
          setResultState({ ...cached, clientCached: true });
          return;
        }
      }

      const seq = latestSeqRef.current + 1;
      latestSeqRef.current = seq;
      setErrorBanner(null);
      setIsFetching(true);

      try {
        const { chart, headerCacheStatus } = await fetchStandalonePanchang(
          apiAuth,
          reqPayload,
        );
        if (latestSeqRef.current !== seq) {
          return;
        }
        const entry = {
          key: cacheKey,
          envelope: chart,
          headerCacheStatus,
          ...meta,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setResultState({ ...entry, clientCached: false });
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
            message: "Unable to compute standalone Panchang from FastAPI backend.",
            code: "PANCHANG_FETCH_ERROR",
            correlationId: null,
          });
        }
      } finally {
        if (latestSeqRef.current === seq) {
          setIsFetching(false);
        }
      }
    },
    [apiAuth, resolveMomentMeta],
  );

  // Initial computation on mount
  useEffect(() => {
    let active = true;
    const reqPayload = buildPanchangRequestPayload(bootInput);
    const cacheKey = buildSystemCacheKey(reqPayload);
    const meta = resolveMomentMeta(bootInput);
    const seq = latestSeqRef.current + 1;
    latestSeqRef.current = seq;

    void (async () => {
      try {
        const { chart, headerCacheStatus } = await fetchStandalonePanchang(
          apiAuth,
          reqPayload,
        );
        if (!active || latestSeqRef.current !== seq) {
          return;
        }
        const entry = {
          key: cacheKey,
          envelope: chart,
          headerCacheStatus,
          ...meta,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setErrorBanner(null);
        setResultState({ ...entry, clientCached: false });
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
            message: "Unable to load initial Panchang.",
            code: "PANCHANG_INIT_ERROR",
            correlationId: null,
          });
        }
      }
    })();

    return () => {
      active = false;
    };
  }, [apiAuth, bootInput, resolveMomentMeta]);

  const buildInputFromForm = (): PanchangInputMode | null => {
    setValidationError(null);
    if (mode === "profile") {
      if (!selectedProfileId) {
        setValidationError("Select a Birth Profile or switch to Custom Location mode.");
        return null;
      }
      return {
        mode: "profile",
        profileId: selectedProfileId,
        dstPolicy,
        ayanamsa,
        nodeType,
        sunriseConvention,
      };
    }

    const lat = Number.parseFloat(latitudeText);
    const lon = Number.parseFloat(longitudeText);
    if (Number.isNaN(lat) || lat < -90 || lat > 90) {
      setValidationError("Latitude must be between -90 and +90 degrees.");
      return null;
    }
    if (Number.isNaN(lon) || lon < -180 || lon > 180) {
      setValidationError("Longitude must be between -180 and +180 degrees.");
      return null;
    }
    if (!localDate || !localTime) {
      setValidationError("Local date and time are required in Custom Location mode.");
      return null;
    }
    const normalizedTime = localTime.length === 5 ? `${localTime}:00` : localTime;

    return {
      mode: "adhoc",
      localDate,
      localTime: normalizedTime,
      latitude: lat,
      longitude: lon,
      ianaTimezone: ianaTimezone.trim() || null,
      dstPolicy,
      ayanamsa,
      nodeType,
      sunriseConvention,
    };
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const input = buildInputFromForm();
    if (input) {
      void executePanchang(input);
    }
  };

  const handleRefresh = () => {
    const input = buildInputFromForm();
    if (input) {
      void executePanchang(input, { bypassCache: true });
    }
  };

  const applyPresetNativeBirthMoment = () => {
    if (!activeProfile) return;
    setMode("profile");
    setSelectedProfileId(activeProfile.id);
    setValidationError(null);
    void executePanchang({
      mode: "profile",
      profileId: activeProfile.id,
      dstPolicy: (activeProfile.dst_ambiguity_policy as DstAmbiguityPolicy) || "raise",
      ayanamsa,
      nodeType,
      sunriseConvention,
    });
  };

  const applyPresetNowAtNativeLocation = () => {
    if (!activeProfile) return;
    const liveClock = getCurrentDateTimeInTimezone(activeProfile.iana_timezone);
    setMode("adhoc");
    setLocalDate(liveClock.localDate);
    setLocalTime(liveClock.localTime);
    setLatitudeText(String(activeProfile.latitude));
    setLongitudeText(String(activeProfile.longitude));
    setIanaTimezone(activeProfile.iana_timezone);
    setSearchPlaceText(activeProfile.place_name ?? "");
    setResolvedPlaceHint(
      activeProfile.place_name
        ? `${activeProfile.place_name} · ${activeProfile.iana_timezone}`
        : null,
    );
    setValidationError(null);
    void executePanchang({
      mode: "adhoc",
      localDate: liveClock.localDate,
      localTime: liveClock.localTime,
      latitude: activeProfile.latitude,
      longitude: activeProfile.longitude,
      ianaTimezone: activeProfile.iana_timezone,
      dstPolicy,
      ayanamsa,
      nodeType,
      sunriseConvention,
    });
  };

  const applyAdhocNoonOnDate = (targetDate: string) => {
    const lat = Number.parseFloat(latitudeText) || (activeProfile?.latitude ?? 28.6139);
    const lon = Number.parseFloat(longitudeText) || (activeProfile?.longitude ?? 77.209);
    const tz = ianaTimezone.trim() || activeProfile?.iana_timezone || "Asia/Kolkata";
    setMode("adhoc");
    setLocalDate(targetDate);
    setLocalTime("12:00:00");
    setLatitudeText(String(lat));
    setLongitudeText(String(lon));
    setIanaTimezone(tz);
    setValidationError(null);
    void executePanchang({
      mode: "adhoc",
      localDate: targetDate,
      localTime: "12:00:00",
      latitude: lat,
      longitude: lon,
      ianaTimezone: tz,
      dstPolicy,
      ayanamsa,
      nodeType,
      sunriseConvention,
    });
  };

  const payload = resultState?.envelope.payload ?? null;
  const tzDisplay = resultState?.displayTimezone ?? "UTC";
  const sunriseDateKey = payload
    ? getCalendarDateKeyInTimezone(payload.sunrise_utc, tzDisplay)
    : "";
  const isPreSunriseMoment = Boolean(
    resultState &&
      resultState.evaluatedDate &&
      sunriseDateKey &&
      sunriseDateKey !== resultState.evaluatedDate,
  );

  return (
    <div className="space-y-5">
      {/* Control Header & Mutually Exclusive Query Form */}
      <header className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#D8CFC0] pb-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
                Daily Panchang
              </span>
            </div>
            <h1 className="mt-1 font-serif text-[21px] font-semibold text-[#1E1B18]">
              Sunrise-Anchored Classical Panchang
            </h1>
            <p className="text-[12px] text-[#5C5449]">
              View sunrise timings, Tithi, Vara, Nakshatra, Nitya Yoga, and Karana for a saved
              profile or any custom date and location.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {activeProfile && (
              <>
                <button
                  type="button"
                  onClick={applyPresetNativeBirthMoment}
                  disabled={isFetching}
                  className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[11px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
                >
                  Use Active Profile&apos;s Birth Time
                </button>
                <button
                  type="button"
                  onClick={applyPresetNowAtNativeLocation}
                  disabled={isFetching}
                  className="border border-[#9A6B26] bg-[#F5F0E6] px-2.5 py-1.5 text-[11px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
                >
                  Today at Profile&apos;s Location
                </button>
              </>
            )}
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

        <form onSubmit={handleSubmit} className="space-y-3">
          {/* Anchor Mode Switch + Ephemeris Conventions */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
            <div className="flex flex-col gap-1">
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
                Location Source
              </span>
              <div
                role="group"
                aria-label="Panchang Input Mode"
                className="inline-flex border border-[#D8CFC0] rounded-[2px] overflow-hidden"
              >
                <button
                  type="button"
                  disabled={profiles.length === 0}
                  onClick={() => setMode("profile")}
                  className={`flex-1 px-2.5 py-1.5 text-[11px] font-medium cursor-pointer disabled:opacity-50 ${
                    mode === "profile"
                      ? "bg-[#7C241D] text-[#FAF7F0]"
                      : "bg-[#F5F0E6] text-[#5C5449]"
                  }`}
                >
                  Birth Profile
                </button>
                <button
                  type="button"
                  onClick={() => setMode("adhoc")}
                  className={`flex-1 px-2.5 py-1.5 text-[11px] font-medium border-l border-[#D8CFC0] cursor-pointer ${
                    mode === "adhoc"
                      ? "bg-[#7C241D] text-[#FAF7F0]"
                      : "bg-[#F5F0E6] text-[#5C5449]"
                  }`}
                >
                  Custom Location
                </button>
              </div>
            </div>

            <label className="flex flex-col gap-1">
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
                Ayanamsa (Sidereal)
              </span>
              <select
                value={ayanamsa}
                onChange={(e) => setAyanamsa(e.target.value as AyanamsaOption)}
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
                Sunrise Convention
              </span>
              <select
                value={sunriseConvention}
                onChange={(e) =>
                  setSunriseConvention(e.target.value as SunriseConventionOption)
                }
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              >
                {SUNRISE_CONVENTION_OPTIONS.map((opt) => (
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
                value={nodeType}
                onChange={(e) => setNodeType(e.target.value as NodeTypeOption)}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              >
                <option value="mean">Mean Node</option>
                <option value="true">True Node</option>
              </select>
            </label>
          </div>

          {/* Mutually Exclusive Input Sub-Form */}
          {mode === "profile" ? (
            <div className="border-t border-[#D8CFC0] pt-3 flex flex-wrap items-end gap-3">
              <label className="flex-1 min-w-[260px] flex flex-col gap-1">
                <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
                  Birth Profile Moment
                </span>
                <select
                  value={selectedProfileId}
                  onChange={(e) => setSelectedProfileId(e.target.value)}
                  className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
                >
                  {profiles.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} · {p.birth_date} {p.birth_time} ({p.iana_timezone})
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="submit"
                disabled={isFetching}
                className="border border-[#7C241D] bg-[#7C241D] px-4 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 cursor-pointer"
              >
                Compute Panchang
              </button>
            </div>
          ) : (
            <div className="border-t border-[#D8CFC0] pt-3 space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-start">
                <div className="md:col-span-8">
                  <LocationAutocompleteInput
                    id="panchang-location-search"
                    compact
                    label="Place Search"
                    placeholder="Search city, town, or village"
                    value={searchPlaceText}
                    onValueChange={(val) => {
                      setSearchPlaceText(val);
                      if (!val.trim()) {
                        setResolvedPlaceHint(null);
                      }
                    }}
                    onResolved={(resolved) => {
                      const mapped = mapSuggestionToFormFields(resolved);
                      setSearchPlaceText(mapped.place_name);
                      setResolvedPlaceHint(
                        `${mapped.place_name} · ${mapped.iana_timezone}`,
                      );
                      setLatitudeText(mapped.latitude);
                      setLongitudeText(mapped.longitude);
                      setIanaTimezone(mapped.iana_timezone);
                      setValidationError(null);
                    }}
                  />
                </div>
                <div className="md:col-span-4 rounded-[2px] border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-2 text-[11px]">
                  <span className="block font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                    Selected Location
                  </span>
                  <span className="mt-0.5 block font-mono text-[#1E1B18] truncate">
                    {resolvedPlaceHint ??
                      (ianaTimezone.trim()
                        ? `${latitudeText || "—"}, ${longitudeText || "—"} · ${ianaTimezone.trim()}`
                        : "Manual coordinates")}
                  </span>
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
                <label className="flex flex-col gap-1">
                  <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                    Local Date
                  </span>
                  <input
                    type="date"
                    required
                    value={localDate}
                    onChange={(e) => setLocalDate(e.target.value)}
                    className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] font-mono tabular-nums rounded-[2px]"
                  />
                </label>

                <div className="flex flex-col gap-1">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                      Local Time
                    </span>
                    <div className="flex items-center gap-1 font-mono text-[9px]">
                      <button
                        type="button"
                        onClick={() => {
                          const tz =
                            ianaTimezone.trim() ||
                            activeProfile?.iana_timezone ||
                            "Asia/Kolkata";
                          const nowClock = getCurrentDateTimeInTimezone(tz);
                          setLocalDate(nowClock.localDate);
                          setLocalTime(nowClock.localTime);
                        }}
                        className="text-[#7C241D] hover:underline cursor-pointer"
                      >
                        Now
                      </button>
                      <span className="text-[#D8CFC0]">·</span>
                      <button
                        type="button"
                        onClick={() => setLocalTime("12:00:00")}
                        className="text-[#9A6B26] hover:underline cursor-pointer"
                      >
                        12:00
                      </button>
                    </div>
                  </div>
                  <input
                    aria-label="Local Time"
                    type="time"
                    step="1"
                    required
                    value={localTime}
                    onChange={(e) => setLocalTime(e.target.value)}
                    className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] font-mono tabular-nums rounded-[2px]"
                  />
                </div>

                <label className="flex flex-col gap-1">
                  <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                    Latitude
                  </span>
                  <input
                    type="number"
                    step="any"
                    required
                    value={latitudeText}
                    onChange={(e) => setLatitudeText(e.target.value)}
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
                    required
                    value={longitudeText}
                    onChange={(e) => setLongitudeText(e.target.value)}
                    className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] font-mono tabular-nums rounded-[2px]"
                  />
                </label>

                <label className="flex flex-col gap-1">
                  <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                    IANA Timezone
                  </span>
                  <input
                    type="text"
                    placeholder="Auto-resolve from coords"
                    value={ianaTimezone}
                    onChange={(e) => setIanaTimezone(e.target.value)}
                    className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] font-mono rounded-[2px]"
                  />
                </label>

                <label className="flex flex-col gap-1">
                  <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                    DST Policy
                  </span>
                  <select
                    value={dstPolicy}
                    onChange={(e) => setDstPolicy(e.target.value as DstAmbiguityPolicy)}
                    className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] font-mono rounded-[2px]"
                  >
                    <option value="raise">Strict (Raise)</option>
                    <option value="earlier">Earlier Offset</option>
                    <option value="later">Later Offset</option>
                  </select>
                </label>
              </div>

              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={isFetching}
                  className="border border-[#7C241D] bg-[#7C241D] px-4 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 cursor-pointer"
                >
                  Compute Panchang
                </button>
              </div>
            </div>
          )}

          {validationError && (
            <p className="font-mono text-[12px] text-[#7C241D]">{validationError}</p>
          )}
        </form>
      </header>

      {errorBanner && <SystemErrorBanner error={errorBanner} onRetry={handleRefresh} />}

      {resultState === null && !errorBanner && (
        <SystemLoadingPanel
          label="Calculating Panchang..."
          detail="Computing sunrise, sunset, Tithi, Vara, Nakshatra, Nitya Yoga, and Karana."
        />
      )}

      {payload && resultState && (
        <div className="space-y-4">
          {/* Evaluated Moment & Vedic Solar Day Context Strip */}
          <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] px-4 py-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-3 text-[12px]">
              <div className="font-mono tabular-nums">
                <span className="text-[#5C5449]">Evaluated Moment: </span>
                <strong className="text-[#1E1B18]">
                  {resultState.evaluatedDate
                    ? formatCivilMomentWithWeekday(
                        resultState.evaluatedDate,
                        resultState.evaluatedTime,
                      )
                    : "—"}
                </strong>{" "}
                <span className="text-[#5C5449]">({tzDisplay})</span>
              </div>
              <div className="font-mono tabular-nums">
                <span className="text-[#5C5449]">Vedic Solar Day: </span>
                <strong className="text-[#7C241D]">
                  {formatVaraDisplay(payload.vara)}
                </strong>
              </div>
            </div>

            {isPreSunriseMoment && (
              <div className="border border-[#9A6B26] bg-[#F5F0E6] px-3 py-2 rounded-[2px] flex flex-wrap items-center justify-between gap-3 text-[12px]">
                <p className="text-[#1E1B18]">
                  <strong>Pre-sunrise boundary:</strong>{" "}
                  <span className="font-mono">{resultState.evaluatedTime}</span> falls
                  before dawn on{" "}
                  <span className="font-mono">{resultState.evaluatedDate}</span>. In
                  classical sunrise-to-sunrise Panchang, hours before sunrise belong to{" "}
                  <strong>{formatVaraDisplay(payload.vara)}</strong> (sunrise{" "}
                  <span className="font-mono">
                    {formatUtcWithWeekdayInTimezone(payload.sunrise_utc, tzDisplay)}
                  </span>
                  ).
                </p>
                {resultState.evaluatedDate && (
                  <button
                    type="button"
                    onClick={() => applyAdhocNoonOnDate(resultState.evaluatedDate)}
                    className="border border-[#7C241D] bg-[#FAF7F0] px-2.5 py-1 text-[11px] font-medium text-[#7C241D] rounded-[2px] hover:bg-[#7C241D] hover:text-[#FAF7F0] cursor-pointer shrink-0"
                  >
                    Evaluate {resultState.evaluatedDate} @ 12:00 Noon
                  </button>
                )}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Five Limbs (Panchanga) Primary Ledger */}
            <section
              aria-label="Five Panchang Limbs"
              className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 space-y-4"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
                <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
                  Panchanga — Five Vedic Limbs
                </h2>
                <span className="font-mono text-[11px] text-[#9A6B26] uppercase">
                  {resultState.envelope.ayanamsa}
                </span>
              </div>

              <div className="divide-y divide-[#D8CFC0]/70 text-[13px]">
                {/* 1. Vara */}
                <div className="py-3 flex flex-wrap items-baseline justify-between gap-2">
                  <div>
                    <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                      1 · Vara (Vedic Solar Weekday)
                    </div>
                    <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                      {formatVaraDisplay(payload.vara)}
                    </div>
                  </div>
                  <div className="text-right font-mono text-[12px] text-[#5C5449]">
                    Lord: <strong className="text-[#1E1B18]">{PLANET_DISPLAY[payload.vara_lord].name}</strong>
                  </div>
                </div>

              {/* 2. Tithi */}
              <div className="py-3 space-y-1.5">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div>
                    <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                      2 · Tithi (Lunar Day)
                    </div>
                    <div className="font-serif text-[16px] font-semibold text-[#1E1B18] capitalize">
                      {formatLabelToken(payload.tithi.paksha)} · {payload.tithi.name}{" "}
                      <span className="font-mono text-[12px] text-[#9A6B26]">
                        (#{payload.tithi.number})
                      </span>
                    </div>
                  </div>
                  <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                    Elapsed {payload.tithi.elapsed_percent.toFixed(1)}% · Rem.{" "}
                    {payload.tithi.remaining_percent.toFixed(1)}%
                  </div>
                </div>
                <div className="h-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] overflow-hidden">
                  <div
                    className="h-full bg-[#9A6B26]"
                    style={{
                      width: `${Math.min(100, Math.max(0, payload.tithi.elapsed_percent))}%`,
                    }}
                  />
                </div>
              </div>

              {/* 3. Nakshatra */}
              <div className="py-3 space-y-1.5">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div>
                    <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                      3 · Nakshatra (Lunar Mansion)
                    </div>
                    <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                      {payload.nakshatra.name} · Pada {payload.nakshatra_pada}{" "}
                      <span className="font-mono text-[12px] text-[#5C5449]">
                        (Lord: {PLANET_DISPLAY[payload.nakshatra.lord].name})
                      </span>
                    </div>
                  </div>
                  <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                    Elapsed {payload.nakshatra_elapsed_percent.toFixed(1)}%
                  </div>
                </div>
                <div className="h-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] overflow-hidden">
                  <div
                    className="h-full bg-[#7C241D]"
                    style={{
                      width: `${Math.min(100, Math.max(0, payload.nakshatra_elapsed_percent))}%`,
                    }}
                  />
                </div>
              </div>

              {/* 4. Yoga */}
              <div className="py-3 space-y-1.5">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div>
                    <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                      4 · Nitya Yoga
                    </div>
                    <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                      {payload.yoga.name}{" "}
                      <span className="font-mono text-[12px] text-[#9A6B26]">
                        (#{payload.yoga.number})
                      </span>
                    </div>
                  </div>
                  <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                    Elapsed {payload.yoga.elapsed_percent.toFixed(1)}% · Rem.{" "}
                    {payload.yoga.remaining_percent.toFixed(1)}%
                  </div>
                </div>
                <div className="h-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] overflow-hidden">
                  <div
                    className="h-full bg-[#9A6B26]"
                    style={{
                      width: `${Math.min(100, Math.max(0, payload.yoga.elapsed_percent))}%`,
                    }}
                  />
                </div>
              </div>

              {/* 5. Karana */}
              <div className="pt-3 space-y-1.5">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div>
                    <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                      5 · Karana (Half-Tithi)
                    </div>
                    <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                      {payload.karana.name}{" "}
                      <span className="font-mono text-[11px] text-[#5C5449]">
                        ({payload.karana.is_fixed ? "Fixed" : "Movable"} · #
                        {payload.karana.half_tithi_number})
                      </span>
                    </div>
                  </div>
                  <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                    Elapsed {payload.karana.elapsed_percent.toFixed(1)}%
                  </div>
                </div>
                <div className="h-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] overflow-hidden">
                  <div
                    className="h-full bg-[#9A6B26]"
                    style={{
                      width: `${Math.min(100, Math.max(0, payload.karana.elapsed_percent))}%`,
                    }}
                  />
                </div>
              </div>
            </div>
          </section>

          {/* Solar Anchors, Hora & Nakshatra Attributes */}
          <section
            aria-label="Solar Anchors and Attributes"
            className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 space-y-4"
          >
            <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
              <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
                Solar Anchors, Hora &amp; Lunar Attributes
              </h2>
              <span className="font-mono text-[11px] text-[#5C5449]">{tzDisplay}</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[12px]">
              <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
                <div className="font-mono text-[10px] uppercase text-[#9A6B26]">
                  Sunrise ({tzDisplay})
                </div>
                <div className="mt-1 font-mono text-[13px] font-semibold text-[#1E1B18] tabular-nums">
                  {formatUtcWithWeekdayInTimezone(payload.sunrise_utc, tzDisplay)}
                </div>
                <div className="mt-0.5 font-mono text-[10px] text-[#5C5449] tabular-nums">
                  JD {payload.sunrise_jd_ut.toFixed(5)}
                </div>
              </div>

              <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
                <div className="font-mono text-[10px] uppercase text-[#9A6B26]">
                  Sunset ({tzDisplay})
                </div>
                <div className="mt-1 font-mono text-[13px] font-semibold text-[#1E1B18] tabular-nums">
                  {formatUtcWithWeekdayInTimezone(payload.sunset_utc, tzDisplay)}
                </div>
                <div className="mt-0.5 font-mono text-[10px] text-[#5C5449] tabular-nums">
                  JD {payload.sunset_jd_ut.toFixed(5)}
                </div>
              </div>

              <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
                <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                  Diurnal Cycle &amp; Hora
                </div>
                <div className="mt-1 font-serif text-[15px] font-semibold text-[#1E1B18]">
                  Hora #{payload.hora_index} · {PLANET_DISPLAY[payload.hora_lord].name}
                </div>
                <div className="mt-0.5 font-mono text-[11px] text-[#7C241D]">
                  {payload.is_daytime ? "Daytime (Dinamana)" : "Nighttime (Ratrimana)"}
                </div>
              </div>

              <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
                <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                  Next Sunrise ({tzDisplay})
                </div>
                <div className="mt-1 font-mono text-[13px] font-semibold text-[#1E1B18] tabular-nums">
                  {formatUtcWithWeekdayInTimezone(
                    julianDayUtToIsoUtc(payload.next_sunrise_jd_ut),
                    tzDisplay,
                  )}
                </div>
                <div className="mt-0.5 font-mono text-[10px] text-[#5C5449] tabular-nums">
                  JD {payload.next_sunrise_jd_ut.toFixed(5)}
                </div>
              </div>
            </div>

            <div className="border-t border-[#D8CFC0] pt-3 space-y-2">
              <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
                Natal / Epoch Nakshatra Qualities
              </div>
              <div className="grid grid-cols-3 gap-2 font-mono text-[12px]">
                <div className="border border-[#D8CFC0] bg-[#FAF7F0] p-2.5 rounded-[2px]">
                  <span className="block text-[10px] text-[#5C5449] uppercase">Gana</span>
                  <span className="font-semibold text-[#1E1B18] capitalize">
                    {payload.nakshatra.gana}
                  </span>
                </div>
                <div className="border border-[#D8CFC0] bg-[#FAF7F0] p-2.5 rounded-[2px]">
                  <span className="block text-[10px] text-[#5C5449] uppercase">Nadi</span>
                  <span className="font-semibold text-[#1E1B18] capitalize">
                    {payload.nakshatra.nadi}
                  </span>
                </div>
                <div className="border border-[#D8CFC0] bg-[#FAF7F0] p-2.5 rounded-[2px]">
                  <span className="block text-[10px] text-[#5C5449] uppercase">Yoni</span>
                  <span className="font-semibold text-[#1E1B18]">
                    {payload.nakshatra.yoni_animal} ({payload.nakshatra.yoni_gender})
                  </span>
                </div>
              </div>
            </div>
          </section>
          </div>
        </div>
      )}
    </div>
  );
}
