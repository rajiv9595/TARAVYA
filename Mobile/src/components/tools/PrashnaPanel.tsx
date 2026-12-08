import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import { validateKpHoraryInput } from "@taravya/shared/helpers/ai-helpers";
import {
  buildDefaultPrashnaRequest,
  buildPrashnaKpVargaAdapter,
  extractPrashnaKpBlock,
  generateRandomKpHorarySeed,
} from "@taravya/shared/helpers/m6-helpers";
import { buildKpHouseSignOverrides } from "@taravya/shared/helpers/multi-system-helpers";
import {
  formatDms,
  formatLabelToken,
  formatShortDateUtc,
  formatVaraDisplay,
  getCurrentDateTimeInTimezone,
  getRashiMeta,
  PLANET_DISPLAY,
  VEDIC_PLANET_ORDER,
} from "@taravya/shared/helpers/vedic-helpers";
import type { LocationSuggestion } from "@taravya/shared/types/locations";
import type { PrashnaPayload, PrashnaRequestPayload } from "@taravya/shared/types/m6-engines";
import type { ProfileResponse } from "@taravya/shared/types/taravya";
import { router } from "expo-router";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { NativeNorthIndianChartSvg } from "@/components/charts/NativeNorthIndianChartSvg";
import { NativeSouthIndianChartSvg } from "@/components/charts/NativeSouthIndianChartSvg";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalInput } from "@/components/ui/ArchivalInput";
import { LocationAutocompleteField } from "@/components/vault/LocationAutocompleteField";
import { mobileApi } from "@/lib/api";
import { resolveCurrentDeviceLocation } from "@/lib/device-location";
import {
  buildPrashnaToAiParams,
  validatePrashnaCustomMoment,
} from "@/lib/m4-helpers";
import type { ChartStylePreference } from "@/lib/preferences";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export interface PrashnaPanelProps {
  activeProfile: ProfileResponse | null;
  chartStyle: ChartStylePreference;
  onChangeChartStyle: (style: ChartStylePreference) => void;
}

type PrashnaSubTabKey = "kp_cusps" | "significators" | "vedic_panchang";

const ROMAN_HOUSES = [
  "I",
  "II",
  "III",
  "IV",
  "V",
  "VI",
  "VII",
  "VIII",
  "IX",
  "X",
  "XI",
  "XII",
] as const;

const PRASHNA_SUB_TABS: readonly { key: PrashnaSubTabKey; label: string }[] = [
  { key: "kp_cusps", label: "KP Kundli & Cusps" },
  { key: "significators", label: "Significators (A–D)" },
  { key: "vedic_panchang", label: "Vedic & Panchang" },
] as const;

export function PrashnaPanel({
  activeProfile,
  chartStyle,
  onChangeChartStyle,
}: PrashnaPanelProps) {
  const defaultReq = useMemo(
    () => buildDefaultPrashnaRequest(activeProfile),
    [activeProfile],
  );
  const defaultMoment = useMemo(
    () =>
      getCurrentDateTimeInTimezone(defaultReq.iana_timezone ?? "Asia/Kolkata"),
    [defaultReq.iana_timezone],
  );

  const [questionText, setQuestionText] = useState("");
  const [kpSeedInput, setKpSeedInput] = useState(
    String(defaultReq.kp_horary_number ?? 108),
  );
  const [seedError, setSeedError] = useState<string | null>(null);

  const [momentMode, setMomentMode] = useState<"live" | "custom">("live");
  const [customDate, setCustomDate] = useState(defaultMoment.localDate);
  const [customTime, setCustomTime] = useState(defaultMoment.localTime);
  const [momentError, setMomentError] = useState<string | null>(null);

  const [cityOpen, setCityOpen] = useState(false);
  const [cityQuery, setCityQuery] = useState("");
  const [gpsLoading, setGpsLoading] = useState(false);
  const [gpsNotice, setGpsNotice] = useState<string | null>(null);
  const [placeLabel, setPlaceLabel] = useState(
    activeProfile?.place_name || "New Delhi, India (Default)",
  );
  const [latitude, setLatitude] = useState(defaultReq.latitude);
  const [longitude, setLongitude] = useState(defaultReq.longitude);
  const [ianaTimezone, setIanaTimezone] = useState(
    defaultReq.iana_timezone ?? "Asia/Kolkata",
  );

  const [subTab, setSubTab] = useState<PrashnaSubTabKey>("kp_cusps");
  const [payload, setPayload] = useState<PrashnaPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Auto-cast initial Prashna chart on mount (per M4 decision).
  useEffect(() => {
    let active = true;
    void mobileApi
      .fetchPrashnaChart(defaultReq)
      .then((res) => {
        if (active) {
          setPayload(res.chart.payload);
          setErrorMsg(null);
        }
      })
      .catch((err) => {
        if (active) {
          setErrorMsg(
            extractApiErrorMessage(err, "Unable to compute Prashna chart right now."),
          );
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [defaultReq]);

  const handleCastPrashna = useCallback(async () => {
    const seedCheck = validateKpHoraryInput(kpSeedInput);
    if (!seedCheck.ok) {
      setSeedError(seedCheck.error);
      return;
    }
    setSeedError(null);

    const momentCheck = validatePrashnaCustomMoment(
      momentMode,
      customDate,
      customTime,
    );
    if (!momentCheck.ok) {
      setMomentError(momentCheck.error);
      return;
    }
    setMomentError(null);

    setLoading(true);
    setErrorMsg(null);

    const reqPayload: PrashnaRequestPayload = {
      local_date: momentCheck.localDate,
      local_time: momentCheck.localTime,
      latitude,
      longitude,
      iana_timezone: ianaTimezone,
      dst_ambiguity_policy: "raise",
      ayanamsa: seedCheck.value !== null ? "krishnamurti" : "lahiri",
      node_type: "mean",
      kp_horary_number: seedCheck.value,
    };

    try {
      const res = await mobileApi.fetchPrashnaChart(reqPayload);
      setPayload(res.chart.payload);
    } catch (err) {
      setErrorMsg(
        extractApiErrorMessage(err, "Unable to compute Prashna chart right now."),
      );
    } finally {
      setLoading(false);
    }
  }, [kpSeedInput, momentMode, customDate, customTime, latitude, longitude, ianaTimezone]);

  const kpExtracted = useMemo(
    () => (payload ? extractPrashnaKpBlock(payload) : null),
    [payload],
  );
  const kpBlock = kpExtracted?.block ?? null;
  const adaptedKpVarga = useMemo(
    () => (kpBlock ? buildPrashnaKpVargaAdapter(kpBlock) : null),
    [kpBlock],
  );
  const houseSignOverrides = useMemo(
    () => (kpBlock ? buildKpHouseSignOverrides(kpBlock.cusps) : undefined),
    [kpBlock],
  );

  const kpAdapterBasePlanets = useMemo(() => {
    if (!payload || !kpBlock) {
      return null;
    }
    const base = { ...payload.planets };
    for (const key of VEDIC_PLANET_ORDER) {
      const kpP = kpBlock.planets[key];
      const orig = payload.planets[key];
      if (kpP && orig) {
        base[key] = {
          ...orig,
          longitude: kpP.longitude,
          rashi: kpP.lords.rashi,
          degree_in_sign: ((kpP.longitude % 30) + 30) % 30,
          whole_sign_house: kpP.house,
          is_retrograde: kpP.is_retrograde,
        };
      }
    }
    return base;
  }, [payload, kpBlock]);

  const handoffToAi = () => {
    const seedCheck = validateKpHoraryInput(kpSeedInput);
    const seedVal =
      payload?.kp_horary_number ??
      (seedCheck.ok ? seedCheck.value : null);
    const aiParams = buildPrashnaToAiParams(seedVal, questionText);
    router.push({
      pathname: "/(tabs)/ai",
      params: aiParams,
    });
  };

  return (
    <View style={styles.stack}>
      {/* Query, KP Seed, Moment & Location Controls */}
      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>KP 1–249 & Vedic Horary</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Prashna Input Controls</Text>
          </View>
          <ArchivalBadge
            label={kpSeedInput.trim() ? `Seed #${kpSeedInput.trim()}` : "Moment Mode"}
            tone="gold"
          />
        </View>

        <ArchivalInput
          label="Horary Question (Optional · Prefills AI Council)"
          placeholder="e.g. Should I pursue this leadership offer this quarter?"
          value={questionText}
          onChangeText={setQuestionText}
        />

        <View style={styles.seedSection}>
          <Text style={styles.fieldLabel}>KP HORARY SEED (1–249)</Text>
          <View style={styles.seedRow}>
            <TextInput
              value={kpSeedInput}
              onChangeText={(txt) => {
                setKpSeedInput(txt);
                setSeedError(null);
              }}
              placeholder="None (Moment)"
              placeholderTextColor={ARCHIVAL_COLORS.inkMuted}
              keyboardType="number-pad"
              maxLength={3}
              style={[styles.seedInput, seedError && styles.inputInvalid]}
            />
            <ArchivalButton
              label="Random"
              variant="secondary"
              compact
              onPress={() => {
                setKpSeedInput(String(generateRandomKpHorarySeed()));
                setSeedError(null);
              }}
            />
            <ArchivalButton
              label="Moment"
              variant="ghost"
              compact
              onPress={() => {
                setKpSeedInput("");
                setSeedError(null);
              }}
            />
          </View>
          {seedError ? <Text style={styles.fieldError}>{seedError}</Text> : null}
        </View>

        <View style={styles.toggleRow}>
          {(["live", "custom"] as const).map((mode) => {
            const active = momentMode === mode;
            return (
              <Pressable
                key={mode}
                onPress={() => {
                  setMomentMode(mode);
                  setMomentError(null);
                }}
                style={[styles.toggleBtn, active && styles.toggleBtnActive]}
              >
                <Text style={[styles.toggleLabel, active && styles.toggleLabelActive]}>
                  {mode === "live" ? "Live Moment (Now)" : "Custom Date & Time"}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {momentMode === "custom" ? (
          <View style={styles.twoColGrid}>
            <View style={styles.halfField}>
              <ArchivalInput
                label="Date (YYYY-MM-DD)"
                value={customDate}
                onChangeText={setCustomDate}
                placeholder="2026-12-08"
              />
            </View>
            <View style={styles.halfField}>
              <ArchivalInput
                label="Time (HH:MM:SS)"
                value={customTime}
                onChangeText={setCustomTime}
                placeholder="18:30:00"
              />
            </View>
          </View>
        ) : null}
        {momentError ? <Text style={styles.fieldError}>{momentError}</Text> : null}

        <View style={styles.locationBox}>
          <View style={styles.flexOne}>
            <Text style={styles.locationTitle} numberOfLines={1}>
              {placeLabel}
            </Text>
            <Text style={styles.locationMono}>
              {latitude.toFixed(4)}°, {longitude.toFixed(4)}° · {ianaTimezone}
            </Text>
          </View>
          <View style={styles.locationActions}>
            <ArchivalButton
              label={gpsLoading ? "Locating…" : "Use My Location"}
              variant="ghost"
              compact
              disabled={gpsLoading}
              onPress={() => {
                setGpsLoading(true);
                setGpsNotice(null);
                void resolveCurrentDeviceLocation()
                  .then((res) => {
                    if (res.ok) {
                      setPlaceLabel(res.label);
                      setLatitude(res.latitude);
                      setLongitude(res.longitude);
                      setIanaTimezone(res.ianaTimezone);
                      setCityOpen(false);
                    } else {
                      setGpsNotice(res.message);
                    }
                  })
                  .finally(() => setGpsLoading(false));
              }}
            />
            <ArchivalButton
              label={cityOpen ? "Close" : "City"}
              variant="secondary"
              compact
              onPress={() => setCityOpen((prev) => !prev)}
            />
          </View>
        </View>
        {gpsNotice ? <Text style={styles.fieldError}>{gpsNotice}</Text> : null}

        {cityOpen ? (
          <LocationAutocompleteField
            label="Prashna Location City"
            placeholder="e.g. Varanasi, Bengaluru, New York"
            value={cityQuery}
            onChangeText={setCityQuery}
            onSelectSuggestion={(s: LocationSuggestion) => {
              setPlaceLabel(s.place_name);
              setLatitude(s.latitude);
              setLongitude(s.longitude);
              setIanaTimezone(s.iana_timezone || "UTC");
              setCityQuery(s.place_name);
              setCityOpen(false);
            }}
          />
        ) : null}

        <ArchivalButton
          label={loading ? "Casting Prashna…" : "Cast Prashna Chart"}
          loading={loading}
          onPress={() => void handleCastPrashna()}
        />
      </ArchivalCard>

      {errorMsg ? (
        <ArchivalCard variant="crimson" style={styles.cardGap}>
          <Text style={styles.fieldError}>{errorMsg}</Text>
          <ArchivalButton
            label="Retry"
            variant="secondary"
            compact
            onPress={() => void handleCastPrashna()}
          />
        </ArchivalCard>
      ) : null}

      {loading && !payload ? (
        <ArchivalCard style={styles.loadingRow}>
          <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Casting Prashna KP-249 cusps, Ruling Planets & Vedic Panchang…
          </Text>
        </ArchivalCard>
      ) : null}

      {payload ? (
        <>
          {/* Moment Stamp + 1-Tap AI Handoff */}
          <ArchivalCard variant="inset" style={styles.cardGap}>
            <View style={styles.rowBetween}>
              <View style={styles.flexOne}>
                <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                  {kpExtracted?.mode === "horary_249" && kpBlock?.horary_number
                    ? `KP Horary Seed #${kpBlock.horary_number}`
                    : "Moment Prashna Chart"}
                </Text>
                <Text style={styles.momentText}>
                  {payload.localized_query.local_datetime} ·{" "}
                  {payload.localized_query.iana_timezone}
                </Text>
              </View>
              <ArchivalBadge label={formatLabelToken(payload.ayanamsa)} tone="gold" />
            </View>

            <ArchivalButton
              label="Interpret in AI Council"
              variant="secondary"
              onPress={handoffToAi}
            />
          </ArchivalCard>

          {/* Sub-Tabs */}
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.subTabsContent}
          >
            {PRASHNA_SUB_TABS.map((tab) => {
              const active = subTab === tab.key;
              return (
                <Pressable
                  key={tab.key}
                  onPress={() => setSubTab(tab.key)}
                  style={[styles.subTabPill, active && styles.subTabPillActive]}
                >
                  <Text style={[styles.subTabLabel, active && styles.subTabLabelActive]}>
                    {tab.label}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>

          {subTab === "kp_cusps" && kpBlock && adaptedKpVarga && kpAdapterBasePlanets ? (
            <View style={styles.stack}>
              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Prashna Kundli</Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      KP Placidus Horary Chart
                    </Text>
                  </View>
                  <ArchivalBadge
                    label={`KP ${kpBlock.ayanamsa_deg.toFixed(2)}°`}
                    tone="neutral"
                  />
                </View>

                <View style={styles.toggleRow}>
                  {(["north", "south"] as const).map((styleKey) => {
                    const active = chartStyle === styleKey;
                    return (
                      <Pressable
                        key={styleKey}
                        onPress={() => onChangeChartStyle(styleKey)}
                        style={[styles.toggleBtn, active && styles.toggleBtnActive]}
                      >
                        <Text
                          style={[styles.toggleLabel, active && styles.toggleLabelActive]}
                        >
                          {styleKey === "north" ? "North Indian" : "South Indian"}
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>

                {chartStyle === "south" ? (
                  <NativeSouthIndianChartSvg
                    varga={adaptedKpVarga}
                    basePlanets={kpAdapterBasePlanets}
                    title="Prashna KP · South Indian"
                    ayanamsaLabel="Krishnamurti"
                    centerLabel={
                      kpBlock.horary_number ? `#${kpBlock.horary_number}` : "Moment"
                    }
                  />
                ) : (
                  <NativeNorthIndianChartSvg
                    varga={adaptedKpVarga}
                    basePlanets={kpAdapterBasePlanets}
                    title="Prashna KP · North Indian"
                    houseSignOverrides={houseSignOverrides}
                    legendText={
                      kpBlock.horary_number
                        ? `Horary #${kpBlock.horary_number} · Placidus Cusps`
                        : "Moment Prashna · Placidus Cusps"
                    }
                  />
                )}
              </ArchivalCard>

              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Ruling Planets (RP)</Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      Current Cosmic Witnesses
                    </Text>
                  </View>
                  <ArchivalBadge
                    label={formatVaraDisplay(kpBlock.ruling_planets.vara)}
                    tone="neutral"
                  />
                </View>

                <View style={styles.rpGrid}>
                  <View style={styles.rpRow}>
                    <Text style={styles.rpLabel}>Day Lord</Text>
                    <Text style={styles.rpValue}>
                      {PLANET_DISPLAY[kpBlock.ruling_planets.day_lord].name}
                    </Text>
                  </View>
                  <View style={styles.rpRow}>
                    <Text style={styles.rpLabel}>Lagna S / St / Sub</Text>
                    <Text style={styles.rpMono}>
                      {PLANET_DISPLAY[kpBlock.ruling_planets.lagna_lords.sign_lord].abbr} ·{" "}
                      {PLANET_DISPLAY[kpBlock.ruling_planets.lagna_lords.star_lord].abbr} ·{" "}
                      {PLANET_DISPLAY[kpBlock.ruling_planets.lagna_lords.sub_lord].abbr}
                    </Text>
                  </View>
                  <View style={styles.rpRow}>
                    <Text style={styles.rpLabel}>Moon S / St / Sub</Text>
                    <Text style={styles.rpMono}>
                      {PLANET_DISPLAY[kpBlock.ruling_planets.moon_lords.sign_lord].abbr} ·{" "}
                      {PLANET_DISPLAY[kpBlock.ruling_planets.moon_lords.star_lord].abbr} ·{" "}
                      {PLANET_DISPLAY[kpBlock.ruling_planets.moon_lords.sub_lord].abbr}
                    </Text>
                  </View>
                </View>
              </ArchivalCard>

              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Placidus Cusps</Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      C1–C12 Cusp Sub-Lords
                    </Text>
                  </View>
                </View>

                {kpBlock.cusps.map((cusp) => {
                  const meta = getRashiMeta(cusp.lords.rashi);
                  const deg = ((cusp.longitude % 30) + 30) % 30;
                  return (
                    <View key={cusp.house_number} style={styles.cuspRow}>
                      <View style={styles.cuspLeft}>
                        <Text style={styles.cuspRoman}>
                          C{cusp.house_number} · {ROMAN_HOUSES[cusp.house_number - 1]}
                        </Text>
                        <Text style={styles.monoSmall}>
                          {meta.short} {formatDms(deg)}
                        </Text>
                      </View>
                      <Text style={styles.rpMono}>
                        {PLANET_DISPLAY[cusp.lords.sign_lord].abbr} /{" "}
                        {PLANET_DISPLAY[cusp.lords.star_lord].abbr} /{" "}
                        <Text style={styles.crimsonText}>
                          {PLANET_DISPLAY[cusp.lords.sub_lord].abbr}
                        </Text>
                      </Text>
                    </View>
                  );
                })}
              </ArchivalCard>
            </View>
          ) : null}

          {subTab === "significators" && kpBlock ? (
            <ArchivalCard style={styles.cardGap}>
              <View style={styles.rowBetween}>
                <View style={styles.flexOne}>
                  <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>4-Level KP Matrix</Text>
                  <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                    House Significators (A / B / C / D)
                  </Text>
                </View>
              </View>

              {Array.from({ length: 12 }, (_, idx) => idx + 1).map((houseNum) => {
                const sig = kpBlock.significators.by_house[String(houseNum)];
                if (!sig) {
                  return null;
                }
                const fmt = (arr: readonly string[]) =>
                  arr.length > 0
                    ? arr
                        .map(
                          (k) =>
                            PLANET_DISPLAY[k as keyof typeof PLANET_DISPLAY]?.abbr ?? k,
                        )
                        .join(", ")
                    : "—";
                return (
                  <View key={houseNum} style={styles.sigRow}>
                    <View style={styles.rowBetween}>
                      <Text style={styles.sigTitle}>
                        House {houseNum} ({ROMAN_HOUSES[houseNum - 1]})
                      </Text>
                      <Text style={styles.monoSmall}>
                        Lord: {PLANET_DISPLAY[sig.cusp_lord].name}
                      </Text>
                    </View>
                    <Text style={styles.monoSmall}>
                      A: {fmt(sig.level_a)} · B: {fmt(sig.level_b)}
                    </Text>
                    <Text style={styles.monoSmall}>
                      C: {fmt(sig.level_c)} · D: {fmt(sig.level_d)}
                    </Text>
                  </View>
                );
              })}
            </ArchivalCard>
          ) : null}

          {subTab === "vedic_panchang" ? (
            <View style={styles.stack}>
              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Prashna Panchang</Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      Five Query-Moment Limbs
                    </Text>
                  </View>
                  <ArchivalBadge
                    label={`${getRashiMeta(payload.vedic_lagna_rashi).english} Lagna`}
                    tone="gold"
                  />
                </View>

                <View style={styles.rpGrid}>
                  <View style={styles.rpRow}>
                    <Text style={styles.rpLabel}>Vara</Text>
                    <Text style={styles.rpValue}>
                      {formatVaraDisplay(payload.panchang.vara)}
                    </Text>
                  </View>
                  <View style={styles.rpRow}>
                    <Text style={styles.rpLabel}>Tithi</Text>
                    <Text style={styles.rpValue}>
                      {formatLabelToken(payload.panchang.tithi.paksha)}{" "}
                      {payload.panchang.tithi.name} (#{payload.panchang.tithi.number})
                    </Text>
                  </View>
                  <View style={styles.rpRow}>
                    <Text style={styles.rpLabel}>Nakshatra</Text>
                    <Text style={styles.rpValue}>
                      {payload.panchang.nakshatra.name} P{payload.panchang.nakshatra_pada}
                    </Text>
                  </View>
                  <View style={styles.rpRow}>
                    <Text style={styles.rpLabel}>Yoga · Karana</Text>
                    <Text style={styles.rpValue}>
                      {payload.panchang.yoga.name} · {payload.panchang.karana.name}
                    </Text>
                  </View>
                </View>
              </ArchivalCard>

              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Timing Chain</Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      Active Prashna Vimshottari
                    </Text>
                  </View>
                </View>

                {payload.active_vimshottari_chain.length === 0 ? (
                  <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                    No active Dasha chain returned.
                  </Text>
                ) : (
                  payload.active_vimshottari_chain.map((period) => (
                    <View
                      key={`${period.level}-${period.lord}`}
                      style={styles.cuspRow}
                    >
                      <View style={styles.flexOne}>
                        <Text style={styles.sigTitle}>
                          L{period.level} · {PLANET_DISPLAY[period.lord].name}
                        </Text>
                      </View>
                      <Text style={styles.monoSmall}>
                        {formatShortDateUtc(period.start_utc)} →{" "}
                        {formatShortDateUtc(period.end_utc)}
                      </Text>
                    </View>
                  ))
                )}
              </ArchivalCard>
            </View>
          ) : null}
        </>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  stack: {
    gap: ARCHIVAL_SPACING.md,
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
  seedSection: {
    gap: 5,
  },
  fieldLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10.5,
    letterSpacing: 0.7,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  seedRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.xs,
  },
  seedInput: {
    flex: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: 8,
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 14,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  inputInvalid: {
    borderColor: ARCHIVAL_COLORS.crimson,
  },
  fieldError: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.crimson,
  },
  toggleRow: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  toggleBtn: {
    flex: 1,
    alignItems: "center",
    paddingVertical: 8,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  toggleBtnActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  toggleLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  toggleLabelActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  twoColGrid: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  halfField: {
    flex: 1,
  },
  locationBox: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: ARCHIVAL_SPACING.xs,
  },
  locationTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.ink,
  },
  locationMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  locationActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
  },
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  momentText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  subTabsContent: {
    gap: ARCHIVAL_SPACING.xs,
  },
  subTabPill: {
    paddingHorizontal: 11,
    paddingVertical: 7,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
  },
  subTabPillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  subTabLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  subTabLabelActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  rpGrid: {
    gap: ARCHIVAL_SPACING.xs,
  },
  rpRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: ARCHIVAL_SPACING.sm,
  },
  rpLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  rpValue: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.ink,
  },
  rpMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  crimsonText: {
    color: ARCHIVAL_COLORS.crimson,
  },
  cuspRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: ARCHIVAL_SPACING.sm,
  },
  cuspLeft: {
    flex: 1,
    gap: 1,
  },
  cuspRoman: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 13.5,
    color: ARCHIVAL_COLORS.ink,
  },
  monoSmall: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  sigRow: {
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 2,
  },
  sigTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
});
