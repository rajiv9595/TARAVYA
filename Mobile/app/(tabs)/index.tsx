import AsyncStorage from "@react-native-async-storage/async-storage";
import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import { buildPanchangRequestPayload } from "@taravya/shared/helpers/milestone4-helpers";
import {
  buildDefaultTransitSnapshotRequest,
  formatDhaiyaType,
  formatSadeSatiPhase,
  formatTimeWindowInTimezone,
} from "@taravya/shared/helpers/transits-helpers";
import {
  buildDefaultVedicRequest,
  formatLabelToken,
  formatShortDateUtc,
  formatVaraDisplay,
  getCurrentDateTimeInTimezone,
  PLANET_DISPLAY,
  SIDEREAL_AYANAMSA_OPTIONS,
} from "@taravya/shared/helpers/vedic-helpers";
import type { LocationSuggestion } from "@taravya/shared/types/locations";
import type { DstAmbiguityPolicy } from "@taravya/shared/types/taravya";
import type { TransitSnapshotPayload } from "@taravya/shared/types/transits";
import type { PanchangPayload, VedicChartPayload } from "@taravya/shared/types/vedic";
import { router } from "expo-router";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { GocharTransitsSheet } from "@/components/today/GocharTransitsSheet";
import { PanchangAlmanacSheet } from "@/components/today/PanchangAlmanacSheet";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalDivider } from "@/components/ui/ArchivalDivider";
import { ArchivalScreen } from "@/components/ui/ArchivalScreen";
import { useAuth } from "@/context/AuthContext";
import { useProfiles } from "@/context/ProfileContext";
import { mobileApi } from "@/lib/api";
import {
  buildOfflineStorageKey,
  CHARTS_OFFLINE_TTL_MS,
  readCachedEntry,
  TODAY_OFFLINE_TTL_MS,
  writeCachedEntry,
} from "@/lib/offline-cache";
import {
  buildTodayCacheKey,
  extractActiveVimshottariTriad,
  shiftIsoDate,
  summarizeGocharHighlights,
  TODAY_FALLBACK_LOCATION,
  type TodayLocationState,
} from "@/lib/today-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export default function TodayScreen() {
  const { user, healthLive } = useAuth();
  const {
    activeProfile,
    preferences,
    loadingProfiles,
    refreshProfiles,
    setChartStyle,
    setSwitcherOpen,
  } = useProfiles();
  const userId = user?.id ?? "anon";

  const [locationOverride, setLocationOverride] = useState<TodayLocationState | null>(null);
  const activeLocation: TodayLocationState = useMemo(() => {
    if (locationOverride) {
      return locationOverride;
    }
    if (activeProfile) {
      return {
        latitude: activeProfile.latitude,
        longitude: activeProfile.longitude,
        ianaTimezone: activeProfile.iana_timezone || "UTC",
        label:
          activeProfile.place_name ??
          `${activeProfile.latitude.toFixed(2)}°, ${activeProfile.longitude.toFixed(2)}°`,
        isFallbackDefault: false,
      };
    }
    return TODAY_FALLBACK_LOCATION;
  }, [locationOverride, activeProfile]);

  const panchangToday = useMemo(
    () => getCurrentDateTimeInTimezone(activeLocation.ianaTimezone),
    [activeLocation.ianaTimezone],
  );
  const gocharToday = useMemo(
    () =>
      getCurrentDateTimeInTimezone(
        activeProfile?.iana_timezone || activeLocation.ianaTimezone || "UTC",
      ),
    [activeProfile, activeLocation.ianaTimezone],
  );

  const [panchangDateState, setPanchangDateState] = useState<{
    anchorToday: string;
    date: string;
  } | null>(null);
  const panchangDate =
    panchangDateState?.anchorToday === panchangToday.localDate
      ? panchangDateState.date
      : panchangToday.localDate;

  const [gocharDateState, setGocharDateState] = useState<{
    anchorToday: string;
    date: string;
  } | null>(null);
  const gocharDate =
    gocharDateState?.anchorToday === gocharToday.localDate
      ? gocharDateState.date
      : gocharToday.localDate;

  const [almanacOpen, setAlmanacOpen] = useState(false);
  const [transitsOpen, setTransitsOpen] = useState(false);
  const [manualRefreshing, setManualRefreshing] = useState(false);

  const [panchangCache, setPanchangCache] = useState<Record<string, PanchangPayload>>({});
  const [panchangOrigin, setPanchangOrigin] = useState<
    Record<string, "revalidating" | "live" | "offline">
  >({});
  const [panchangErrors, setPanchangErrors] = useState<Record<string, string>>({});

  const [gocharCache, setGocharCache] = useState<Record<string, TransitSnapshotPayload>>({});
  const [gocharOrigin, setGocharOrigin] = useState<
    Record<string, "revalidating" | "live" | "offline">
  >({});
  const [gocharErrors, setGocharErrors] = useState<Record<string, string>>({});

  const [vedicCache, setVedicCache] = useState<Record<string, VedicChartPayload>>({});
  const [vedicOrigin, setVedicOrigin] = useState<
    Record<string, "revalidating" | "live" | "offline">
  >({});
  const [vedicErrors, setVedicErrors] = useState<Record<string, string>>({});

  const profileKey = activeProfile?.id ?? "fallback";
  const ayanamsaLabel =
    SIDEREAL_AYANAMSA_OPTIONS.find((item) => item.value === preferences.ayanamsa)?.label ??
    preferences.ayanamsa;

  const panchangCacheKey = useMemo(
    () =>
      buildTodayCacheKey({
        domain: "panchang",
        profileIdOrFallback: profileKey,
        ayanamsa: preferences.ayanamsa,
        localDate: panchangDate,
        latitude: activeLocation.latitude,
        longitude: activeLocation.longitude,
      }),
    [profileKey, preferences.ayanamsa, panchangDate, activeLocation.latitude, activeLocation.longitude],
  );

  const gocharCacheKey = useMemo(() => {
    if (!activeProfile) {
      return null;
    }
    return buildTodayCacheKey({
      domain: "gochar",
      profileIdOrFallback: activeProfile.id,
      ayanamsa: preferences.ayanamsa,
      localDate: gocharDate,
      latitude: activeProfile.latitude,
      longitude: activeProfile.longitude,
    });
  }, [activeProfile, preferences.ayanamsa, gocharDate]);

  const vedicCacheKey = useMemo(() => {
    if (!activeProfile) {
      return null;
    }
    return buildTodayCacheKey({
      domain: "vedic",
      profileIdOrFallback: activeProfile.id,
      ayanamsa: preferences.ayanamsa,
      localDate: gocharToday.localDate,
      latitude: activeProfile.latitude,
      longitude: activeProfile.longitude,
    });
  }, [activeProfile, preferences.ayanamsa, gocharToday.localDate]);

  const activePanchang = panchangCache[panchangCacheKey] ?? null;
  const activePanchangError = panchangErrors[panchangCacheKey] ?? null;

  const activeGochar = gocharCacheKey ? gocharCache[gocharCacheKey] ?? null : null;
  const activeGocharError = gocharCacheKey ? gocharErrors[gocharCacheKey] ?? null : null;

  const activeVedic = vedicCacheKey ? vedicCache[vedicCacheKey] ?? null : null;
  const activeVedicError = vedicCacheKey ? vedicErrors[vedicCacheKey] ?? null : null;

  const fetchPanchangForCurrent = useCallback(async () => {
    const key = panchangCacheKey;
    const dstPolicy: DstAmbiguityPolicy =
      (activeProfile?.dst_ambiguity_policy as DstAmbiguityPolicy) || "raise";
    const localTime =
      panchangDate === panchangToday.localDate ? panchangToday.localTime : "12:00:00";

    const res = await mobileApi.fetchStandalonePanchang(
      buildPanchangRequestPayload({
        mode: "adhoc",
        localDate: panchangDate,
        localTime,
        latitude: activeLocation.latitude,
        longitude: activeLocation.longitude,
        ianaTimezone: activeLocation.ianaTimezone,
        dstPolicy,
        ayanamsa: preferences.ayanamsa,
        nodeType: "mean",
        sunriseConvention: "hindu_geometric",
        includeAlmanac: true,
      }),
    );
    setPanchangCache((prev) => ({ ...prev, [key]: res.chart.payload }));
    setPanchangOrigin((prev) => ({ ...prev, [key]: "live" }));
    const storageKey = buildOfflineStorageKey({
      userId,
      profileId: profileKey,
      cacheKey: key,
    });
    void writeCachedEntry(
      AsyncStorage,
      storageKey,
      { userId, profileId: profileKey },
      res.chart.payload,
    );
  }, [
    panchangCacheKey,
    userId,
    profileKey,
    activeProfile,
    panchangDate,
    panchangToday.localDate,
    panchangToday.localTime,
    activeLocation.latitude,
    activeLocation.longitude,
    activeLocation.ianaTimezone,
    preferences.ayanamsa,
  ]);

  const fetchGocharForCurrent = useCallback(async () => {
    if (!activeProfile || !gocharCacheKey) {
      return;
    }
    const key = gocharCacheKey;
    const localTime =
      gocharDate === gocharToday.localDate ? gocharToday.localTime : "12:00:00";

    const res = await mobileApi.fetchTransitSnapshot({
      ...buildDefaultTransitSnapshotRequest(activeProfile.id, {
        transitDate: gocharDate,
        transitTime: localTime,
      }),
      ayanamsa: preferences.ayanamsa,
    });
    setGocharCache((prev) => ({ ...prev, [key]: res.chart.payload }));
    setGocharOrigin((prev) => ({ ...prev, [key]: "live" }));
    const storageKey = buildOfflineStorageKey({
      userId,
      profileId: activeProfile.id,
      cacheKey: key,
    });
    void writeCachedEntry(
      AsyncStorage,
      storageKey,
      { userId, profileId: activeProfile.id },
      res.chart.payload,
    );
  }, [
    userId,
    activeProfile,
    gocharCacheKey,
    gocharDate,
    gocharToday.localDate,
    gocharToday.localTime,
    preferences.ayanamsa,
  ]);

  const fetchVedicForCurrent = useCallback(async () => {
    if (!activeProfile || !vedicCacheKey) {
      return;
    }
    const key = vedicCacheKey;
    const res = await mobileApi.fetchVedicChart({
      ...buildDefaultVedicRequest(activeProfile.id),
      ayanamsa: preferences.ayanamsa,
      vimshottari_max_level: 3,
    });
    setVedicCache((prev) => ({ ...prev, [key]: res.chart.payload }));
    setVedicOrigin((prev) => ({ ...prev, [key]: "live" }));
    const storageKey = buildOfflineStorageKey({
      userId,
      profileId: activeProfile.id,
      cacheKey: key,
    });
    void writeCachedEntry(
      AsyncStorage,
      storageKey,
      { userId, profileId: activeProfile.id },
      res.chart.payload,
    );
  }, [userId, activeProfile, vedicCacheKey, preferences.ayanamsa]);

  useEffect(() => {
    if (activePanchang || activePanchangError) {
      return;
    }
    let cancelled = false;
    const storageKey = buildOfflineStorageKey({
      userId,
      profileId: profileKey,
      cacheKey: panchangCacheKey,
    });
    void (async () => {
      const stored = await readCachedEntry<PanchangPayload>(
        AsyncStorage,
        storageKey,
        { ttlMs: TODAY_OFFLINE_TTL_MS },
      );
      if (!cancelled && stored) {
        setPanchangCache((prev) => ({ ...prev, [panchangCacheKey]: stored.payload }));
        setPanchangOrigin((prev) => ({ ...prev, [panchangCacheKey]: "revalidating" }));
      }
      try {
        await fetchPanchangForCurrent();
      } catch (err) {
        if (!cancelled) {
          if (stored) {
            setPanchangOrigin((prev) => ({ ...prev, [panchangCacheKey]: "offline" }));
          }
          setPanchangErrors((prev) => ({
            ...prev,
            [panchangCacheKey]: extractApiErrorMessage(err, "Unable to compute Panchang."),
          }));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [
    userId,
    profileKey,
    activePanchang,
    activePanchangError,
    panchangCacheKey,
    fetchPanchangForCurrent,
  ]);

  useEffect(() => {
    if (!activeProfile || !gocharCacheKey || activeGochar || activeGocharError) {
      return;
    }
    let cancelled = false;
    const storageKey = buildOfflineStorageKey({
      userId,
      profileId: activeProfile.id,
      cacheKey: gocharCacheKey,
    });
    void (async () => {
      const stored = await readCachedEntry<TransitSnapshotPayload>(
        AsyncStorage,
        storageKey,
        { ttlMs: TODAY_OFFLINE_TTL_MS },
      );
      if (!cancelled && stored) {
        setGocharCache((prev) => ({ ...prev, [gocharCacheKey]: stored.payload }));
        setGocharOrigin((prev) => ({ ...prev, [gocharCacheKey]: "revalidating" }));
      }
      try {
        await fetchGocharForCurrent();
      } catch (err) {
        if (!cancelled) {
          if (stored) {
            setGocharOrigin((prev) => ({ ...prev, [gocharCacheKey]: "offline" }));
          }
          setGocharErrors((prev) => ({
            ...prev,
            [gocharCacheKey]: extractApiErrorMessage(err, "Unable to compute Gochar transits."),
          }));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [
    userId,
    activeProfile,
    gocharCacheKey,
    activeGochar,
    activeGocharError,
    fetchGocharForCurrent,
  ]);

  useEffect(() => {
    if (!activeProfile || !vedicCacheKey || activeVedic || activeVedicError) {
      return;
    }
    let cancelled = false;
    const storageKey = buildOfflineStorageKey({
      userId,
      profileId: activeProfile.id,
      cacheKey: vedicCacheKey,
    });
    void (async () => {
      const stored = await readCachedEntry<VedicChartPayload>(
        AsyncStorage,
        storageKey,
        { ttlMs: CHARTS_OFFLINE_TTL_MS },
      );
      if (!cancelled && stored) {
        setVedicCache((prev) => ({ ...prev, [vedicCacheKey]: stored.payload }));
        setVedicOrigin((prev) => ({ ...prev, [vedicCacheKey]: "revalidating" }));
      }
      try {
        await fetchVedicForCurrent();
      } catch (err) {
        if (!cancelled) {
          if (stored) {
            setVedicOrigin((prev) => ({ ...prev, [vedicCacheKey]: "offline" }));
          }
          setVedicErrors((prev) => ({
            ...prev,
            [vedicCacheKey]: extractApiErrorMessage(err, "Unable to load Vimshottari Dasha."),
          }));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [
    userId,
    activeProfile,
    vedicCacheKey,
    activeVedic,
    activeVedicError,
    fetchVedicForCurrent,
  ]);

  const handleRefreshAll = useCallback(async () => {
    setManualRefreshing(true);
    if (activePanchang) {
      setPanchangOrigin((prev) => ({ ...prev, [panchangCacheKey]: "revalidating" }));
    }
    if (gocharCacheKey && activeGochar) {
      setGocharOrigin((prev) => ({ ...prev, [gocharCacheKey]: "revalidating" }));
    }
    if (vedicCacheKey && activeVedic) {
      setVedicOrigin((prev) => ({ ...prev, [vedicCacheKey]: "revalidating" }));
    }

    setPanchangErrors((prev) => {
      const next = { ...prev };
      delete next[panchangCacheKey];
      return next;
    });
    if (gocharCacheKey) {
      setGocharErrors((prev) => {
        const next = { ...prev };
        delete next[gocharCacheKey];
        return next;
      });
    }
    if (vedicCacheKey) {
      setVedicErrors((prev) => {
        const next = { ...prev };
        delete next[vedicCacheKey];
        return next;
      });
    }

    try {
      await Promise.all([
        refreshProfiles(),
        fetchPanchangForCurrent().catch((err) => {
          if (activePanchang) {
            setPanchangOrigin((prev) => ({ ...prev, [panchangCacheKey]: "offline" }));
          }
          setPanchangErrors((prev) => ({
            ...prev,
            [panchangCacheKey]: extractApiErrorMessage(err, "Unable to refresh Panchang."),
          }));
        }),
        activeProfile
          ? fetchGocharForCurrent().catch((err) => {
              if (gocharCacheKey) {
                if (activeGochar) {
                  setGocharOrigin((prev) => ({ ...prev, [gocharCacheKey]: "offline" }));
                }
                setGocharErrors((prev) => ({
                  ...prev,
                  [gocharCacheKey]: extractApiErrorMessage(err, "Unable to refresh Gochar."),
                }));
              }
            })
          : Promise.resolve(),
        activeProfile
          ? fetchVedicForCurrent().catch((err) => {
              if (vedicCacheKey) {
                if (activeVedic) {
                  setVedicOrigin((prev) => ({ ...prev, [vedicCacheKey]: "offline" }));
                }
                setVedicErrors((prev) => ({
                  ...prev,
                  [vedicCacheKey]: extractApiErrorMessage(err, "Unable to refresh Dasha."),
                }));
              }
            })
          : Promise.resolve(),
      ]);
    } finally {
      setManualRefreshing(false);
    }
  }, [
    panchangCacheKey,
    gocharCacheKey,
    vedicCacheKey,
    activePanchang,
    activeGochar,
    activeVedic,
    refreshProfiles,
    fetchPanchangForCurrent,
    fetchGocharForCurrent,
    fetchVedicForCurrent,
    activeProfile,
  ]);

  const retryPanchang = useCallback(() => {
    setPanchangErrors((prev) => {
      const next = { ...prev };
      delete next[panchangCacheKey];
      return next;
    });
    if (activePanchang) {
      setPanchangOrigin((prev) => ({ ...prev, [panchangCacheKey]: "revalidating" }));
      void fetchPanchangForCurrent().catch((err) => {
        setPanchangOrigin((prev) => ({ ...prev, [panchangCacheKey]: "offline" }));
        setPanchangErrors((prev) => ({
          ...prev,
          [panchangCacheKey]: extractApiErrorMessage(err, "Unable to compute Panchang."),
        }));
      });
    }
  }, [panchangCacheKey, activePanchang, fetchPanchangForCurrent]);

  const retryGochar = useCallback(() => {
    if (!gocharCacheKey) {
      return;
    }
    setGocharErrors((prev) => {
      const next = { ...prev };
      delete next[gocharCacheKey];
      return next;
    });
    if (activeGochar) {
      setGocharOrigin((prev) => ({ ...prev, [gocharCacheKey]: "revalidating" }));
      void fetchGocharForCurrent().catch((err) => {
        setGocharOrigin((prev) => ({ ...prev, [gocharCacheKey]: "offline" }));
        setGocharErrors((prev) => ({
          ...prev,
          [gocharCacheKey]: extractApiErrorMessage(err, "Unable to compute Gochar transits."),
        }));
      });
    }
  }, [gocharCacheKey, activeGochar, fetchGocharForCurrent]);

  const activePanchangOrigin = panchangOrigin[panchangCacheKey];
  const activeGocharOrigin = gocharCacheKey ? gocharOrigin[gocharCacheKey] : undefined;
  const activeVedicOrigin = vedicCacheKey ? vedicOrigin[vedicCacheKey] : undefined;

  const dashaTriad = useMemo(
    () => (activeVedic ? extractActiveVimshottariTriad(activeVedic.vimshottari.mahadashas) : null),
    [activeVedic],
  );
  const gocharHighlights = useMemo(
    () => (activeGochar ? summarizeGocharHighlights(activeGochar) : null),
    [activeGochar],
  );

  const handleSelectPanchangCity = (suggestion: LocationSuggestion) => {
    setLocationOverride({
      latitude: suggestion.latitude,
      longitude: suggestion.longitude,
      ianaTimezone: suggestion.iana_timezone || "UTC",
      label: suggestion.place_name,
      isFallbackDefault: false,
    });
    setPanchangDateState(null);
  };

  const handleResetPanchangCity = () => {
    setLocationOverride(null);
    setPanchangDateState(null);
  };

  return (
    <ArchivalScreen
      edges={["left", "right"]}
      bottomPadding="floatingTab"
      refreshing={loadingProfiles || manualRefreshing}
      onRefresh={() => void handleRefreshAll()}
    >
      <View style={styles.titleBlock}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
          Daily Ephemeris Command Center · Engine{" "}
          {healthLive ? `v${healthLive.engine_version}` : "1.4.0"}
        </Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.pageTitle}>Today at a Glance</Text>
      </View>

      {activeProfile ? (
        <ArchivalCard style={styles.cardGap}>
          <View style={styles.rowBetween}>
            <View style={styles.flexOne}>
              <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Active Birth Record</Text>
              <Text style={styles.profileName} numberOfLines={1}>
                {activeProfile.name}
              </Text>
              <Text style={styles.ledgerMono} numberOfLines={1}>
                {activeProfile.birth_date} · {activeProfile.birth_time} · {ayanamsaLabel}
              </Text>
            </View>
            <ArchivalButton
              label="Switch"
              variant="secondary"
              compact
              onPress={() => setSwitcherOpen(true)}
            />
          </View>
        </ArchivalCard>
      ) : (
        <ArchivalCard variant="inset" style={styles.cardGap}>
          <View style={styles.rowBetween}>
            <View style={styles.flexOne}>
              <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>No Birth Record Selected</Text>
              <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Add Your Birth Profile</Text>
            </View>
            <ArchivalBadge label="Guest View" tone="gold" />
          </View>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Daily Panchang below uses New Delhi default coordinates until you select or create a Birth Profile.
          </Text>
          <ArchivalButton
            label="Open Profile Vault"
            compact
            onPress={() => router.push("/(tabs)/vault")}
          />
        </ArchivalCard>
      )}

      {/* 1. Live Panchang Summary Strip */}
      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
              Panchang Summary · {panchangDate}
            </Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
              {activeLocation.label}
            </Text>
            <Text style={styles.subMeta}>
              {activeLocation.isFallbackDefault
                ? "Default Location · Tap Full Almanac to change city"
                : activeLocation.ianaTimezone}
            </Text>
          </View>
          <ArchivalButton
            label="Full Almanac"
            variant="secondary"
            compact
            onPress={() => setAlmanacOpen(true)}
          />
        </View>

        {activePanchangOrigin === "revalidating" ||
        activePanchangOrigin === "offline" ||
        (activePanchang && activePanchangError) ? (
          <View style={styles.badgeWrap}>
            {activePanchangOrigin === "revalidating" ? (
              <ArchivalBadge label="Cached · Refreshing" tone="gold" />
            ) : (
              <ArchivalBadge label="Offline Snapshot" tone="gold" />
            )}
          </View>
        ) : null}

        {activePanchangError ? (
          <View style={styles.inlineError}>
            <Text style={styles.errorText}>{activePanchangError}</Text>
            <ArchivalButton label="Retry" variant="secondary" compact onPress={retryPanchang} />
          </View>
        ) : null}

        {!activePanchang && !activePanchangError ? (
          <View style={styles.loadingRow}>
            <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
            <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>Computing Panchang limbs…</Text>
          </View>
        ) : activePanchang ? (
          <>
            <ArchivalDivider verticalSpace="sm" />
            <View style={styles.twoColGrid}>
              <View style={styles.summaryTile}>
                <Text style={styles.tileLabel}>Tithi</Text>
                <Text style={styles.tilePrimary} numberOfLines={1}>
                  {formatLabelToken(activePanchang.tithi.paksha)} {activePanchang.tithi.name}
                </Text>
                <Text style={styles.tileMono}>
                  #{activePanchang.tithi.number} · {activePanchang.tithi.elapsed_percent.toFixed(0)}%
                </Text>
              </View>

              <View style={styles.summaryTile}>
                <Text style={styles.tileLabel}>Vara</Text>
                <Text style={styles.tilePrimary} numberOfLines={1}>
                  {formatVaraDisplay(activePanchang.vara)}
                </Text>
                <Text style={styles.tileMono}>
                  Lord: {PLANET_DISPLAY[activePanchang.vara_lord].name}
                </Text>
              </View>

              <View style={styles.summaryTile}>
                <Text style={styles.tileLabel}>Nakshatra</Text>
                <Text style={styles.tilePrimary} numberOfLines={1}>
                  {activePanchang.nakshatra.name}
                </Text>
                <Text style={styles.tileMono}>
                  Pada {activePanchang.nakshatra_pada} · {PLANET_DISPLAY[activePanchang.nakshatra.lord].abbr}
                </Text>
              </View>

              <View style={styles.summaryTile}>
                <Text style={styles.tileLabel}>Yoga & Karana</Text>
                <Text style={styles.tilePrimary} numberOfLines={1}>
                  {activePanchang.yoga.name}
                </Text>
                <Text style={styles.tileMono} numberOfLines={1}>
                  Karana: {activePanchang.karana.name}
                </Text>
              </View>
            </View>

            {activePanchang.almanac ? (
              <View style={styles.twoColGrid}>
                <View style={styles.muhurtaPill}>
                  <Text style={styles.tileLabel}>Rahu Kaal</Text>
                  <Text style={styles.pillMono}>
                    {formatTimeWindowInTimezone(
                      activePanchang.almanac.rahu_kalam.start_utc,
                      activePanchang.almanac.rahu_kalam.end_utc,
                      activeLocation.ianaTimezone,
                    )}
                  </Text>
                </View>

                <View style={styles.muhurtaPill}>
                  <Text style={styles.tileLabel}>Abhijit Muhurta</Text>
                  <Text style={styles.pillMono}>
                    {activePanchang.almanac.abhijit_muhurta.is_avoided_on_wednesday
                      ? "Avoided (Wed)"
                      : formatTimeWindowInTimezone(
                          activePanchang.almanac.abhijit_muhurta.start_utc,
                          activePanchang.almanac.abhijit_muhurta.end_utc,
                          activeLocation.ianaTimezone,
                        )}
                  </Text>
                </View>
              </View>
            ) : null}
          </>
        ) : null}
      </ArchivalCard>

      {/* 2. Active Vimshottari Dasha Card */}
      {activeProfile ? (
        <ArchivalCard style={styles.cardGap}>
          <View style={styles.rowBetween}>
            <View style={styles.flexOne}>
              <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Vimshottari Timeline</Text>
              <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Active Maha / Antar / Pratyantar</Text>
            </View>
            <ArchivalButton
              label="Charts"
              variant="secondary"
              compact
              onPress={() => router.push("/(tabs)/charts")}
            />
          </View>

          {activeVedicOrigin === "revalidating" ||
          activeVedicOrigin === "offline" ||
          (dashaTriad && activeVedicError) ? (
            <View style={styles.badgeWrap}>
              {activeVedicOrigin === "revalidating" ? (
                <ArchivalBadge label="Cached · Refreshing" tone="gold" />
              ) : (
                <ArchivalBadge label="Offline Snapshot" tone="gold" />
              )}
            </View>
          ) : null}

          {activeVedicError ? (
            <View style={styles.inlineError}>
              <Text style={styles.errorText}>{activeVedicError}</Text>
              <ArchivalButton
                label="Retry"
                variant="secondary"
                compact
                onPress={() => {
                  if (!vedicCacheKey) {
                    return;
                  }
                  setVedicErrors((prev) => {
                    const next = { ...prev };
                    delete next[vedicCacheKey];
                    return next;
                  });
                  if (activeVedic) {
                    setVedicOrigin((prev) => ({
                      ...prev,
                      [vedicCacheKey]: "revalidating",
                    }));
                    void fetchVedicForCurrent().catch((err) => {
                      setVedicOrigin((prev) => ({ ...prev, [vedicCacheKey]: "offline" }));
                      setVedicErrors((prev) => ({
                        ...prev,
                        [vedicCacheKey]: extractApiErrorMessage(
                          err,
                          "Unable to load Vimshottari Dasha.",
                        ),
                      }));
                    });
                  }
                }}
              />
            </View>
          ) : null}

          {!dashaTriad && !activeVedicError ? (
            <View style={styles.loadingRow}>
              <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
              <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>Resolving active Dasha branch…</Text>
            </View>
          ) : dashaTriad ? (
            <View style={styles.dashaList}>
              <View style={styles.dashaRow}>
                <ArchivalBadge label="Mahadasha" tone="crimson" />
                <Text style={styles.dashaLord}>
                  {dashaTriad.maha ? PLANET_DISPLAY[dashaTriad.maha.lord].name : "—"}
                </Text>
                <Text style={styles.dashaSpan}>
                  {dashaTriad.maha
                    ? `${formatShortDateUtc(dashaTriad.maha.start_utc)} → ${formatShortDateUtc(dashaTriad.maha.end_utc)}`
                    : "—"}
                </Text>
              </View>

              <View style={styles.dashaRow}>
                <ArchivalBadge label="Antardasha" tone="gold" />
                <Text style={styles.dashaLord}>
                  {dashaTriad.antar ? PLANET_DISPLAY[dashaTriad.antar.lord].name : "—"}
                </Text>
                <Text style={styles.dashaSpan}>
                  {dashaTriad.antar
                    ? `${formatShortDateUtc(dashaTriad.antar.start_utc)} → ${formatShortDateUtc(dashaTriad.antar.end_utc)}`
                    : "—"}
                </Text>
              </View>

              <View style={styles.dashaRow}>
                <ArchivalBadge label="Pratyantar" tone="sage" />
                <Text style={styles.dashaLord}>
                  {dashaTriad.pratyantar ? PLANET_DISPLAY[dashaTriad.pratyantar.lord].name : "—"}
                </Text>
                <Text style={styles.dashaSpan}>
                  {dashaTriad.pratyantar
                    ? `${formatShortDateUtc(dashaTriad.pratyantar.start_utc)} → ${formatShortDateUtc(dashaTriad.pratyantar.end_utc)}`
                    : "—"}
                </Text>
              </View>
            </View>
          ) : null}
        </ArchivalCard>
      ) : (
        <ArchivalCard variant="inset" style={styles.cardGap}>
          <View style={styles.rowBetween}>
            <View style={styles.flexOne}>
              <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Vimshottari Timeline</Text>
              <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Active Dasha Chain</Text>
            </View>
            <ArchivalBadge label="Profile Required" tone="neutral" />
          </View>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Select or create a Birth Profile in the Vault to compute your live Mahadasha, Antardasha, and Pratyantardasha periods.
          </Text>
        </ArchivalCard>
      )}

      {/* 3. Current Gochar & Sade Sati Card */}
      {activeProfile ? (
        <ArchivalCard style={styles.cardGap}>
          <View style={styles.rowBetween}>
            <View style={styles.flexOne}>
              <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Gochar Overlay · {gocharDate}</Text>
              <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Transits & Sade Sati</Text>
            </View>
            <ArchivalButton
              label="Full Transits"
              variant="secondary"
              compact
              onPress={() => setTransitsOpen(true)}
            />
          </View>

          {activeGocharOrigin === "revalidating" ||
          activeGocharOrigin === "offline" ||
          (activeGochar && activeGocharError) ? (
            <View style={styles.badgeWrap}>
              {activeGocharOrigin === "revalidating" ? (
                <ArchivalBadge label="Cached · Refreshing" tone="gold" />
              ) : (
                <ArchivalBadge label="Offline Snapshot" tone="gold" />
              )}
            </View>
          ) : null}

          {activeGocharError ? (
            <View style={styles.inlineError}>
              <Text style={styles.errorText}>{activeGocharError}</Text>
              <ArchivalButton label="Retry" variant="secondary" compact onPress={retryGochar} />
            </View>
          ) : null}

          {(!activeGochar || !gocharHighlights) && !activeGocharError ? (
            <View style={styles.loadingRow}>
              <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
              <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>Evaluating Gochar transits & Vedha…</Text>
            </View>
          ) : activeGochar && gocharHighlights ? (
            <>
              <View style={styles.badgeWrap}>
                <ArchivalBadge
                  label={
                    activeGochar.sade_sati.is_active
                      ? `Sade Sati · ${formatSadeSatiPhase(activeGochar.sade_sati.phase)}`
                      : "Sade Sati · Clear"
                  }
                  tone={activeGochar.sade_sati.is_active ? "crimson" : "sage"}
                />
                {activeGochar.dhaiya.is_active ? (
                  <ArchivalBadge
                    label={formatDhaiyaType(activeGochar.dhaiya.dhaiya_type)}
                    tone="crimson"
                  />
                ) : null}
                <ArchivalBadge
                  label={`Moon H${gocharHighlights.moonHouseFromMoon} · ${activeGochar.tarabala.tara_name}`}
                  tone={activeGochar.tarabala.is_favorable ? "gold" : "neutral"}
                />
              </View>

              <View style={styles.shiftLedger}>
                <Text style={styles.shiftText}>
                  <Text style={styles.shiftLabel}>Net Favorable: </Text>
                  {gocharHighlights.favorableBodies.length > 0
                    ? gocharHighlights.favorableBodies.map((b) => PLANET_DISPLAY[b].name).join(", ")
                    : "None today"}
                </Text>
                {gocharHighlights.obstructedBodies.length > 0 ? (
                  <Text style={styles.shiftText}>
                    <Text style={styles.shiftLabel}>Vedha Obstructed: </Text>
                    {gocharHighlights.obstructedBodies
                      .map((b) => PLANET_DISPLAY[b].name)
                      .join(", ")}
                  </Text>
                ) : null}
                <Text style={styles.shiftText}>
                  <Text style={styles.shiftLabel}>Slow Transits (from Moon): </Text>
                  Saturn H{gocharHighlights.saturnHouseFromMoon} · Jupiter H
                  {gocharHighlights.jupiterHouseFromMoon}
                  {gocharHighlights.retrogradeBodies.length > 0
                    ? ` · Retrograde: ${gocharHighlights.retrogradeBodies
                        .map((b) => PLANET_DISPLAY[b].abbr)
                        .join(", ")}`
                    : ""}
                </Text>
              </View>
            </>
          ) : null}
        </ArchivalCard>
      ) : (
        <ArchivalCard variant="inset" style={styles.cardGap}>
          <View style={styles.rowBetween}>
            <View style={styles.flexOne}>
              <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Gochar & Sade Sati</Text>
              <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Personalized Transit Overlay</Text>
            </View>
            <ArchivalBadge label="Profile Required" tone="neutral" />
          </View>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Select a Birth Profile to track live Sade Sati phases, Chandrabala, Tarabala, BAV bindus, and Vedha obstructions.
          </Text>
        </ArchivalCard>
      )}

      {/* 4. Quick Launch 2-Column Grid */}
      <Text style={[ARCHIVAL_TYPOGRAPHY.eyebrow, styles.sectionLead]}>Quick Launch</Text>
      <View style={styles.quickGrid}>
        <Pressable
          style={({ pressed }) => [styles.quickTile, pressed && styles.quickPressed]}
          onPress={() => router.push("/(tabs)/charts")}
        >
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>D1–D60 & Multi</Text>
          <Text style={styles.quickTitle}>Charts</Text>
          <Text style={styles.quickDesc}>Vedic, KP 249, Jaimini, Western & Numerology.</Text>
        </Pressable>

        <Pressable
          style={({ pressed }) => [styles.quickTile, pressed && styles.quickPressed]}
          onPress={() => router.push("/(tabs)/charts?system=varshaphal")}
        >
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Solar Return</Text>
          <Text style={styles.quickTitle}>Annual Varshaphal</Text>
          <Text style={styles.quickDesc}>Muntha, Varsheshwar, Sahams & Mudda Dasha.</Text>
        </Pressable>

        <Pressable
          style={({ pressed }) => [styles.quickTile, pressed && styles.quickPressed]}
          onPress={() => router.push("/(tabs)/ai")}
        >
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Synthesis</Text>
          <Text style={styles.quickTitle}>AI Council</Text>
          <Text style={styles.quickDesc}>Grounded Jyotish consultations & verification.</Text>
        </Pressable>

        <Pressable
          style={({ pressed }) => [styles.quickTile, pressed && styles.quickPressed]}
          onPress={() => router.push("/(tabs)/tools")}
        >
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Applied Tools</Text>
          <Text style={styles.quickTitle}>Horary & Match</Text>
          <Text style={styles.quickDesc}>KP 1–249 Prashna, Ashtakoota & Doshas.</Text>
        </Pressable>

        <Pressable
          style={({ pressed }) => [
            styles.quickTileFeatured,
            pressed && styles.quickPressed,
          ]}
          onPress={() => router.push("/(tabs)/tools?tool=muhurta")}
        >
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Electional · 6-Layer Patrika</Text>
          <Text style={styles.quickTitle}>Sumuhurtam & Patrika</Text>
          <Text style={styles.quickDesc}>
            Auspicious windows, Red Varjya blocks, Pasupu Patrika & 1-tap WhatsApp PDF Share.
          </Text>
        </Pressable>
      </View>

      <PanchangAlmanacSheet
        visible={almanacOpen}
        onClose={() => setAlmanacOpen(false)}
        panchang={activePanchang}
        loading={!activePanchang && !activePanchangError}
        error={activePanchangError}
        onRetry={retryPanchang}
        selectedDate={panchangDate}
        todayDate={panchangToday.localDate}
        onStepDate={(delta) =>
          setPanchangDateState({
            anchorToday: panchangToday.localDate,
            date: shiftIsoDate(panchangDate, delta),
          })
        }
        onResetToday={() => setPanchangDateState(null)}
        location={activeLocation}
        isLocationOverridden={locationOverride !== null}
        onSelectLocation={handleSelectPanchangCity}
        onSelectDeviceLocation={(loc) => {
          setLocationOverride({
            latitude: loc.latitude,
            longitude: loc.longitude,
            ianaTimezone: loc.ianaTimezone,
            label: loc.label,
            isFallbackDefault: false,
          });
          setPanchangDateState(null);
        }}
        onResetLocation={handleResetPanchangCity}
      />

      <GocharTransitsSheet
        visible={transitsOpen}
        onClose={() => setTransitsOpen(false)}
        snapshot={activeGochar}
        loading={!activeGochar && !activeGocharError}
        error={activeGocharError}
        onRetry={retryGochar}
        displayTimezone={activeProfile?.iana_timezone || activeLocation.ianaTimezone}
        selectedDate={gocharDate}
        todayDate={gocharToday.localDate}
        onStepDate={(delta) =>
          setGocharDateState({
            anchorToday: gocharToday.localDate,
            date: shiftIsoDate(gocharDate, delta),
          })
        }
        onResetToday={() => setGocharDateState(null)}
        chartStyle={preferences.chartStyle}
        onChangeChartStyle={(style) => void setChartStyle(style)}
      />
    </ArchivalScreen>
  );
}

const styles = StyleSheet.create({
  titleBlock: {
    gap: 3,
  },
  cardGap: {
    gap: ARCHIVAL_SPACING.sm,
  },
  rowBetween: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  flexOne: {
    flex: 1,
  },
  profileName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 18,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  ledgerMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
    marginTop: 2,
  },
  subMeta: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.inkMuted,
    marginTop: 2,
  },
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  inlineError: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  errorText: {
    flex: 1,
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.crimson,
  },
  twoColGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.sm,
  },
  summaryTile: {
    flexBasis: "47.5%",
    flexGrow: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: ARCHIVAL_SPACING.sm,
    gap: 2,
  },
  muhurtaPill: {
    flexBasis: "47.5%",
    flexGrow: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.goldSoft,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: ARCHIVAL_SPACING.xs,
    gap: 2,
  },
  tileLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  tilePrimary: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
    textTransform: "capitalize",
  },
  tileMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  pillMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  dashaList: {
    gap: ARCHIVAL_SPACING.xs,
  },
  dashaRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.xs,
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
  },
  dashaLord: {
    flex: 1,
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  dashaSpan: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  badgeWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.xs,
  },
  shiftLedger: {
    gap: 3,
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
  },
  shiftText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12.5,
    lineHeight: 18,
    color: ARCHIVAL_COLORS.ink,
  },
  shiftLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  sectionLead: {
    marginTop: ARCHIVAL_SPACING.xs,
  },
  quickGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.sm,
  },
  quickTile: {
    flexBasis: "47.5%",
    flexGrow: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.md,
    backgroundColor: ARCHIVAL_COLORS.surface,
    padding: ARCHIVAL_SPACING.md,
    gap: 4,
  },
  quickTileFeatured: {
    flexBasis: "100%",
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.gold,
    borderRadius: ARCHIVAL_RADII.md,
    backgroundColor: "#FDF6E7",
    padding: ARCHIVAL_SPACING.md,
    gap: 4,
  },
  quickPressed: {
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
    borderColor: ARCHIVAL_COLORS.crimson,
  },
  quickTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 15,
    color: ARCHIVAL_COLORS.ink,
  },
  quickDesc: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    lineHeight: 16,
    color: ARCHIVAL_COLORS.inkMuted,
  },
});
