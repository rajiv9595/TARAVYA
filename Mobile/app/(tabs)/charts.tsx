import AsyncStorage from "@react-native-async-storage/async-storage";
import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import {
  buildDefaultJaiminiRequest,
  buildDefaultKPRequest,
  buildDefaultNumerologyRequest,
  buildDefaultWesternRequest,
} from "@taravya/shared/helpers/multi-system-helpers";
import {
  buildDefaultVedicRequest,
  SIDEREAL_AYANAMSA_OPTIONS,
} from "@taravya/shared/helpers/vedic-helpers";
import {
  buildDefaultDoshasRemediesRequest,
  buildDefaultVarshaphalRequest,
  clampVarshaYear,
  computeActiveTajikaYear,
} from "@taravya/shared/helpers/m6-helpers";
import type { LocationSuggestion } from "@taravya/shared/types/locations";
import type {
  DoshasAndRemediesPayload,
  VarshaphalPayload,
} from "@taravya/shared/types/m6-engines";
import type {
  JaiminiChartPayload,
  KPChartPayload,
  NumerologyChartPayload,
  WesternChartPayload,
} from "@taravya/shared/types/multi-system";
import type {
  AyanamsaOption,
  NodeDignityRuleOption,
  VedicChartPayload,
} from "@taravya/shared/types/vedic";
import { router, useLocalSearchParams } from "expo-router";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { DoshasRemediesStudyPanel } from "@/components/charts/DoshasRemediesStudyPanel";
import { JaiminiStudyPanel } from "@/components/charts/JaiminiStudyPanel";
import { KpStudyPanel } from "@/components/charts/KpStudyPanel";
import { NumerologyStudyPanel } from "@/components/charts/NumerologyStudyPanel";
import { VarshaphalStudyPanel } from "@/components/charts/VarshaphalStudyPanel";
import { VedicStudyPanel } from "@/components/charts/VedicStudyPanel";
import { WesternStudyPanel } from "@/components/charts/WesternStudyPanel";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalScreen } from "@/components/ui/ArchivalScreen";
import { useAuth } from "@/context/AuthContext";
import { useProfiles } from "@/context/ProfileContext";
import { mobileApi } from "@/lib/api";
import {
  buildOfflineStorageKey,
  CHARTS_OFFLINE_TTL_MS,
  readCachedEntry,
  writeCachedEntry,
} from "@/lib/offline-cache";
import {
  buildMobileChartCacheKey,
  CHART_SYSTEM_TABS,
  type ChartSystemKey,
  resolveTodayIsoDate,
} from "@/lib/chart-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

type CachedChartData =
  | { system: "vedic"; payload: VedicChartPayload; cacheStatus: string | null }
  | { system: "kp"; payload: KPChartPayload; cacheStatus: string | null }
  | { system: "jaimini"; payload: JaiminiChartPayload; cacheStatus: string | null }
  | { system: "varshaphal"; payload: VarshaphalPayload; cacheStatus: string | null }
  | {
      system: "doshas";
      payload: DoshasAndRemediesPayload;
      cacheStatus: string | null;
    }
  | { system: "western"; payload: WesternChartPayload; cacheStatus: string | null }
  | {
      system: "numerology";
      chaldean: NumerologyChartPayload;
      pythagorean: NumerologyChartPayload;
      cacheStatus: string | null;
    };

interface VarshaphalConfig {
  varshaYear: number;
  latitude: number | null;
  longitude: number | null;
  ianaTimezone: string | null;
  placeLabel: string | null;
}

export default function ChartsWorkspaceScreen() {
  const { user } = useAuth();
  const { activeProfile, preferences, setChartStyle, setSwitcherOpen } = useProfiles();
  const userId = user?.id ?? "anon";
  const { system: routeSystemParam } = useLocalSearchParams<{ system?: string }>();

  const [selectedSystem, setSelectedSystem] = useState<ChartSystemKey>("vedic");
  const [nodeDignityRule, setNodeDignityRule] = useState<NodeDignityRuleOption>(
    "taurus_scorpio_exaltation",
  );
  const [chartCache, setChartCache] = useState<Record<string, CachedChartData>>({});
  const [cacheSourceByKey, setCacheSourceByKey] = useState<
    Record<string, "revalidating" | "live" | "offline">
  >({});
  const [varshaphalConfigByProfile, setVarshaphalConfigByProfile] = useState<
    Record<string, VarshaphalConfig>
  >({});
  const [errorState, setErrorState] = useState<{ key: string; message: string } | null>(
    null,
  );
  const [manualRefreshing, setManualRefreshing] = useState(false);

  const paramSystem =
    typeof routeSystemParam === "string" &&
    CHART_SYSTEM_TABS.some((tab) => tab.key === routeSystemParam)
      ? (routeSystemParam as ChartSystemKey)
      : null;
  const activeSystem = paramSystem ?? selectedSystem;

  const birthYear = activeProfile
    ? Number.parseInt(activeProfile.birth_date.slice(0, 4), 10) || 2000
    : 2000;
  const activeTajikaYear = activeProfile
    ? computeActiveTajikaYear(activeProfile.birth_date)
    : 2026;

  const currentVarshaphalConfig: VarshaphalConfig = useMemo(() => {
    if (!activeProfile) {
      return {
        varshaYear: 2026,
        latitude: null,
        longitude: null,
        ianaTimezone: null,
        placeLabel: null,
      };
    }
    return (
      varshaphalConfigByProfile[activeProfile.id] ?? {
        varshaYear: computeActiveTajikaYear(activeProfile.birth_date),
        latitude: null,
        longitude: null,
        ianaTimezone: null,
        placeLabel: null,
      }
    );
  }, [activeProfile, varshaphalConfigByProfile]);

  const updateVarshaphalConfig = useCallback(
    (updater: (prev: VarshaphalConfig) => VarshaphalConfig) => {
      if (!activeProfile) {
        return;
      }
      setVarshaphalConfigByProfile((prev) => {
        const current = prev[activeProfile.id] ?? {
          varshaYear: computeActiveTajikaYear(activeProfile.birth_date),
          latitude: null,
          longitude: null,
          ianaTimezone: null,
          placeLabel: null,
        };
        return { ...prev, [activeProfile.id]: updater(current) };
      });
    },
    [activeProfile],
  );

  const ayanamsaLabel =
    SIDEREAL_AYANAMSA_OPTIONS.find((opt) => opt.value === preferences.ayanamsa)?.label ??
    preferences.ayanamsa;

  const numerologyTargetDate = useMemo(
    () =>
      activeProfile ? resolveTodayIsoDate(activeProfile.iana_timezone || "UTC") : "",
    [activeProfile],
  );

  const activeCacheKey = useMemo(() => {
    if (!activeProfile) {
      return null;
    }
    if (activeSystem === "kp") {
      return buildMobileChartCacheKey({
        profileId: activeProfile.id,
        ayanamsa: "krishnamurti",
        system: "kp",
      });
    }
    if (activeSystem === "western") {
      return buildMobileChartCacheKey({
        profileId: activeProfile.id,
        ayanamsa: "tropical",
        system: "western",
      });
    }
    if (activeSystem === "numerology") {
      return buildMobileChartCacheKey({
        profileId: activeProfile.id,
        ayanamsa: "none",
        system: "numerology",
        subVariant: numerologyTargetDate,
      });
    }
    if (activeSystem === "varshaphal") {
      const locKey =
        currentVarshaphalConfig.latitude !== null &&
        currentVarshaphalConfig.longitude !== null
          ? `${currentVarshaphalConfig.latitude.toFixed(4)},${currentVarshaphalConfig.longitude.toFixed(4)}`
          : "birth";
      return buildMobileChartCacheKey({
        profileId: activeProfile.id,
        ayanamsa: preferences.ayanamsa,
        system: "varshaphal",
        subVariant: `${currentVarshaphalConfig.varshaYear}:${locKey}`,
      });
    }
    if (activeSystem === "doshas") {
      return buildMobileChartCacheKey({
        profileId: activeProfile.id,
        ayanamsa: preferences.ayanamsa,
        system: "doshas",
        subVariant: nodeDignityRule,
      });
    }
    return buildMobileChartCacheKey({
      profileId: activeProfile.id,
      ayanamsa: preferences.ayanamsa,
      system: activeSystem,
    });
  }, [
    activeProfile,
    activeSystem,
    preferences.ayanamsa,
    numerologyTargetDate,
    currentVarshaphalConfig,
    nodeDignityRule,
  ]);

  const fetchSystemData = useCallback(
    async (
      profile: NonNullable<typeof activeProfile>,
      system: ChartSystemKey,
      ayanamsa: AyanamsaOption,
      targetDate: string,
      varshaConfig: VarshaphalConfig,
      dignityRule: NodeDignityRuleOption,
    ): Promise<CachedChartData> => {
      const profileId = profile.id;
      if (system === "vedic") {
        const res = await mobileApi.fetchVedicChart({
          ...buildDefaultVedicRequest(profileId),
          ayanamsa,
          vimshottari_max_level: 3,
        });
        return {
          system: "vedic",
          payload: res.chart.payload,
          cacheStatus: res.headerCacheStatus ?? res.chart.cache_status,
        };
      }
      if (system === "kp") {
        const res = await mobileApi.fetchKPChart(buildDefaultKPRequest(profileId));
        return {
          system: "kp",
          payload: res.chart.payload,
          cacheStatus: res.headerCacheStatus ?? res.chart.cache_status,
        };
      }
      if (system === "jaimini") {
        const res = await mobileApi.fetchJaiminiChart({
          ...buildDefaultJaiminiRequest(profileId),
          ayanamsa,
        });
        return {
          system: "jaimini",
          payload: res.chart.payload,
          cacheStatus: res.headerCacheStatus ?? res.chart.cache_status,
        };
      }
      if (system === "varshaphal") {
        const res = await mobileApi.fetchVarshaphalChart({
          ...buildDefaultVarshaphalRequest(profile),
          varsha_year: varshaConfig.varshaYear,
          varsha_latitude: varshaConfig.latitude,
          varsha_longitude: varshaConfig.longitude,
          iana_timezone: varshaConfig.ianaTimezone,
          ayanamsa,
        });
        return {
          system: "varshaphal",
          payload: res.chart.payload,
          cacheStatus: res.headerCacheStatus ?? res.chart.cache_status,
        };
      }
      if (system === "doshas") {
        const res = await mobileApi.fetchDoshasAndRemedies({
          ...buildDefaultDoshasRemediesRequest(profileId),
          ayanamsa,
          node_dignity_rule: dignityRule,
        });
        return {
          system: "doshas",
          payload: res.chart.payload,
          cacheStatus: res.headerCacheStatus ?? res.chart.cache_status,
        };
      }
      if (system === "western") {
        const res = await mobileApi.fetchWesternChart(
          buildDefaultWesternRequest(profileId),
        );
        return {
          system: "western",
          payload: res.chart.payload,
          cacheStatus: res.headerCacheStatus ?? res.chart.cache_status,
        };
      }

      const [chRes, pyRes] = await Promise.all([
        mobileApi.fetchNumerologyChart({
          ...buildDefaultNumerologyRequest(profileId, targetDate),
          system: "chaldean",
        }),
        mobileApi.fetchNumerologyChart({
          ...buildDefaultNumerologyRequest(profileId, targetDate),
          system: "pythagorean",
        }),
      ]);
      return {
        system: "numerology",
        chaldean: chRes.chart.payload,
        pythagorean: pyRes.chart.payload,
        cacheStatus: chRes.headerCacheStatus ?? chRes.chart.cache_status,
      };
    },
    [],
  );

  const activeEntry = activeCacheKey ? chartCache[activeCacheKey] ?? null : null;
  const activeCacheSource = activeCacheKey ? cacheSourceByKey[activeCacheKey] : undefined;
  const activeError =
    activeCacheKey && errorState?.key === activeCacheKey ? errorState.message : null;
  const needsAutoFetch = Boolean(activeProfile && activeCacheKey && !activeEntry && !activeError);
  const loadingChart = manualRefreshing || needsAutoFetch;

  useEffect(() => {
    if (!activeProfile || !activeCacheKey || activeEntry || activeError) {
      return;
    }

    let cancelled = false;
    const targetKey = activeCacheKey;
    const profileSnapshot = activeProfile;
    const system = activeSystem;
    const ayanamsa = preferences.ayanamsa;
    const targetDate = numerologyTargetDate;
    const varshaConfigSnapshot = currentVarshaphalConfig;
    const dignityRuleSnapshot = nodeDignityRule;
    const storageKey = buildOfflineStorageKey({
      userId,
      profileId: profileSnapshot.id,
      cacheKey: targetKey,
    });

    void (async () => {
      const stored = await readCachedEntry<CachedChartData>(
        AsyncStorage,
        storageKey,
        { ttlMs: CHARTS_OFFLINE_TTL_MS },
      );
      if (!cancelled && stored) {
        setChartCache((prev) => ({ ...prev, [targetKey]: stored.payload }));
        setCacheSourceByKey((prev) => ({ ...prev, [targetKey]: "revalidating" }));
      }
      try {
        const fetched = await fetchSystemData(
          profileSnapshot,
          system,
          ayanamsa,
          targetDate,
          varshaConfigSnapshot,
          dignityRuleSnapshot,
        );
        if (!cancelled) {
          setChartCache((prev) => ({ ...prev, [targetKey]: fetched }));
          setCacheSourceByKey((prev) => ({ ...prev, [targetKey]: "live" }));
          void writeCachedEntry(
            AsyncStorage,
            storageKey,
            { userId, profileId: profileSnapshot.id },
            fetched,
          );
        }
      } catch (err) {
        if (!cancelled) {
          if (stored) {
            setCacheSourceByKey((prev) => ({ ...prev, [targetKey]: "offline" }));
          }
          setErrorState({
            key: targetKey,
            message: extractApiErrorMessage(err, "Unable to compute chart right now."),
          });
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [
    userId,
    activeProfile,
    activeCacheKey,
    activeEntry,
    activeError,
    activeSystem,
    preferences.ayanamsa,
    numerologyTargetDate,
    currentVarshaphalConfig,
    nodeDignityRule,
    fetchSystemData,
  ]);

  const handleRefresh = useCallback(async () => {
    if (!activeProfile || !activeCacheKey) {
      return;
    }
    setManualRefreshing(true);
    if (chartCache[activeCacheKey]) {
      setCacheSourceByKey((prev) => ({ ...prev, [activeCacheKey]: "revalidating" }));
    }
    setErrorState((prev) => (prev?.key === activeCacheKey ? null : prev));
    try {
      const fetched = await fetchSystemData(
        activeProfile,
        activeSystem,
        preferences.ayanamsa,
        numerologyTargetDate,
        currentVarshaphalConfig,
        nodeDignityRule,
      );
      setChartCache((prev) => ({ ...prev, [activeCacheKey]: fetched }));
      setCacheSourceByKey((prev) => ({ ...prev, [activeCacheKey]: "live" }));
      const storageKey = buildOfflineStorageKey({
        userId,
        profileId: activeProfile.id,
        cacheKey: activeCacheKey,
      });
      void writeCachedEntry(
        AsyncStorage,
        storageKey,
        { userId, profileId: activeProfile.id },
        fetched,
      );
    } catch (err) {
      if (chartCache[activeCacheKey]) {
        setCacheSourceByKey((prev) => ({ ...prev, [activeCacheKey]: "offline" }));
      }
      setErrorState({
        key: activeCacheKey,
        message: extractApiErrorMessage(err, "Unable to refresh chart right now."),
      });
    } finally {
      setManualRefreshing(false);
    }
  }, [
    userId,
    chartCache,
    activeProfile,
    activeCacheKey,
    activeSystem,
    preferences.ayanamsa,
    numerologyTargetDate,
    currentVarshaphalConfig,
    nodeDignityRule,
    fetchSystemData,
  ]);

  return (
    <ArchivalScreen
      edges={["left", "right"]}
      bottomPadding="floatingTab"
      refreshing={manualRefreshing}
      onRefresh={() => void handleRefresh()}
    >
      <View style={styles.headerBlock}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Native Swiss Ephemeris Suite</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.pageTitle}>Charts & Multi-System Study</Text>
      </View>

      {!activeProfile ? (
        <ArchivalCard variant="inset" style={styles.emptyCard}>
          <ArchivalBadge label="No Active Profile" tone="gold" />
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Select or Create a Birth Profile</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Native Vedic D1–D60, KP 249, Jaimini Karakas, Western Tropical wheels, and Numerology require an active Birth Profile.
          </Text>
          <ArchivalButton
            label="Open Birth Profile Vault"
            onPress={() => router.push("/(tabs)/vault")}
          />
        </ArchivalCard>
      ) : (
        <>
          <ArchivalCard style={styles.contextBar}>
            <View style={styles.contextRow}>
              <View style={styles.flexOne}>
                <Text style={styles.profileTitle} numberOfLines={1}>
                  {activeProfile.name}
                </Text>
                <Text style={styles.contextMono} numberOfLines={1}>
                  {activeProfile.birth_date} · {activeProfile.birth_time} ·{" "}
                  {activeSystem === "kp"
                    ? "KP Ayanamsa"
                    : activeSystem === "western"
                      ? "Tropical"
                      : activeSystem === "numerology"
                        ? "Name + Birth"
                        : ayanamsaLabel}
                </Text>
              </View>
              <ArchivalButton
                label="Switch"
                variant="secondary"
                compact
                onPress={() => setSwitcherOpen(true)}
              />
            </View>

            {activeCacheSource === "revalidating" ||
            activeCacheSource === "offline" ||
            (activeEntry && activeError) ? (
              <View style={styles.cacheStatusRow}>
                {activeCacheSource === "revalidating" ? (
                  <ArchivalBadge label="Cached · Refreshing" tone="gold" />
                ) : (
                  <ArchivalBadge label="Offline Snapshot" tone="gold" />
                )}
              </View>
            ) : null}

            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.railContent}
            >
              {CHART_SYSTEM_TABS.map((tab) => {
                const active = activeSystem === tab.key;
                return (
                  <Pressable
                    key={tab.key}
                    onPress={() => {
                      setSelectedSystem(tab.key);
                      if (paramSystem) {
                        router.setParams({ system: undefined });
                      }
                    }}
                    style={[styles.systemPill, active && styles.systemPillActive]}
                  >
                    <Text
                      style={[styles.systemLabel, active && styles.systemLabelActive]}
                    >
                      {tab.label}
                    </Text>
                  </Pressable>
                );
              })}
            </ScrollView>
          </ArchivalCard>

          {activeSystem !== "varshaphal" && activeSystem !== "doshas" && activeError ? (
            <ArchivalCard variant="crimson" style={styles.errorCard}>
              <Text style={styles.errorText}>{activeError}</Text>
              <ArchivalButton
                label="Retry Computation"
                variant="secondary"
                compact
                onPress={() => void handleRefresh()}
              />
            </ArchivalCard>
          ) : null}

          {activeSystem !== "varshaphal" &&
          activeSystem !== "doshas" &&
          loadingChart &&
          !activeEntry ? (
            <ArchivalCard style={styles.loadingCard}>
              <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
              <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                Computing {CHART_SYSTEM_TABS.find((t) => t.key === activeSystem)?.label} chart via Swiss Ephemeris…
              </Text>
            </ArchivalCard>
          ) : null}

          {activeSystem === "doshas" ? (
            <DoshasRemediesStudyPanel
              payload={activeEntry?.system === "doshas" ? activeEntry.payload : null}
              loading={loadingChart}
              error={activeError}
              onRetry={() => void handleRefresh()}
              nodeDignityRule={nodeDignityRule}
              onChangeNodeDignityRule={setNodeDignityRule}
              ayanamsaLabel={ayanamsaLabel}
            />
          ) : null}

          {activeSystem === "varshaphal" ? (
            <VarshaphalStudyPanel
              payload={activeEntry?.system === "varshaphal" ? activeEntry.payload : null}
              loading={loadingChart}
              error={activeError}
              onRetry={() => void handleRefresh()}
              varshaYear={currentVarshaphalConfig.varshaYear}
              birthYear={birthYear}
              activeTajikaYear={activeTajikaYear}
              onStepYear={(delta) =>
                updateVarshaphalConfig((prev) => ({
                  ...prev,
                  varshaYear: clampVarshaYear(prev.varshaYear + delta, birthYear),
                }))
              }
              onJumpActiveYear={() =>
                updateVarshaphalConfig((prev) => ({
                  ...prev,
                  varshaYear: activeTajikaYear,
                }))
              }
              relocatedPlaceLabel={currentVarshaphalConfig.placeLabel}
              isRelocated={
                currentVarshaphalConfig.latitude !== null &&
                currentVarshaphalConfig.longitude !== null
              }
              onSelectRelocation={(suggestion: LocationSuggestion) =>
                updateVarshaphalConfig((prev) => ({
                  ...prev,
                  latitude: suggestion.latitude,
                  longitude: suggestion.longitude,
                  ianaTimezone: suggestion.iana_timezone || null,
                  placeLabel: suggestion.place_name,
                }))
              }
              onResetRelocation={() =>
                updateVarshaphalConfig((prev) => ({
                  ...prev,
                  latitude: null,
                  longitude: null,
                  ianaTimezone: null,
                  placeLabel: null,
                }))
              }
              chartStyle={preferences.chartStyle}
              onChangeChartStyle={(style) => void setChartStyle(style)}
              ayanamsaLabel={ayanamsaLabel}
            />
          ) : null}

          {activeEntry?.system === "vedic" ? (
            <VedicStudyPanel
              chart={activeEntry.payload}
              ayanamsaLabel={ayanamsaLabel}
              chartStyle={preferences.chartStyle}
              onChangeChartStyle={(style) => void setChartStyle(style)}
            />
          ) : null}

          {activeEntry?.system === "kp" ? (
            <KpStudyPanel
              chart={activeEntry.payload}
              chartStyle={preferences.chartStyle}
              onChangeChartStyle={(style) => void setChartStyle(style)}
            />
          ) : null}

          {activeEntry?.system === "jaimini" ? (
            <JaiminiStudyPanel
              chart={activeEntry.payload}
              ayanamsaLabel={ayanamsaLabel}
            />
          ) : null}

          {activeEntry?.system === "western" ? (
            <WesternStudyPanel chart={activeEntry.payload} />
          ) : null}

          {activeEntry?.system === "numerology" ? (
            <NumerologyStudyPanel
              chaldean={activeEntry.chaldean}
              pythagorean={activeEntry.pythagorean}
            />
          ) : null}
        </>
      )}
    </ArchivalScreen>
  );
}

const styles = StyleSheet.create({
  headerBlock: {
    gap: 3,
  },
  emptyCard: {
    gap: ARCHIVAL_SPACING.sm,
  },
  contextBar: {
    gap: ARCHIVAL_SPACING.sm,
  },
  contextRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  flexOne: {
    flex: 1,
  },
  profileTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 16,
    color: ARCHIVAL_COLORS.ink,
  },
  contextMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
    marginTop: 2,
  },
  railContent: {
    gap: ARCHIVAL_SPACING.xs,
    paddingTop: 2,
  },
  cacheStatusRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  systemPill: {
    paddingHorizontal: 11,
    paddingVertical: 7,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  systemPillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  systemLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  systemLabelActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  loadingCard: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.md,
  },
  errorCard: {
    gap: ARCHIVAL_SPACING.sm,
  },
  errorText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 13,
    lineHeight: 18,
    color: ARCHIVAL_COLORS.crimson,
  },
});
