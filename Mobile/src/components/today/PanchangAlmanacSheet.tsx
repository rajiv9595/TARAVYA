import {
  formatDurationSeconds,
  formatLimbTransitionRange,
  formatTimeOnlyInTimezone,
  formatTimeWindowInTimezone,
  isMomentInsideWindow,
} from "@taravya/shared/helpers/transits-helpers";
import {
  formatLabelToken,
  formatVaraDisplay,
  getRashiMeta,
  julianDayUtToIsoUtc,
  PLANET_DISPLAY,
} from "@taravya/shared/helpers/vedic-helpers";
import type { LocationSuggestion } from "@taravya/shared/types/locations";
import type { PanchangLimbSpanPayload, PanchangPayload, TimeWindowPayload } from "@taravya/shared/types/vedic";
import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ArchivalBadge, type ArchivalBadgeTone } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { LocationAutocompleteField } from "@/components/vault/LocationAutocompleteField";
import { resolveCurrentDeviceLocation } from "@/lib/device-location";
import type { TodayLocationState } from "@/lib/today-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

type AlmanacTabKey = "core" | "muhurtas" | "cycles";

const ALMANAC_TABS: readonly { key: AlmanacTabKey; label: string }[] = [
  { key: "core", label: "Core & Calendar" },
  { key: "muhurtas", label: "Muhurtas & Kalams" },
  { key: "cycles", label: "Choghadiya & Horas" },
] as const;

export interface PanchangAlmanacSheetProps {
  visible: boolean;
  onClose: () => void;
  panchang: PanchangPayload | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  selectedDate: string;
  todayDate: string;
  onStepDate: (deltaDays: number) => void;
  onResetToday: () => void;
  location: TodayLocationState;
  isLocationOverridden: boolean;
  onSelectLocation: (suggestion: LocationSuggestion) => void;
  onSelectDeviceLocation: (loc: {
    latitude: number;
    longitude: number;
    ianaTimezone: string;
    label: string;
  }) => void;
  onResetLocation: () => void;
}

function qualityTone(quality: "auspicious" | "neutral" | "inauspicious"): ArchivalBadgeTone {
  if (quality === "auspicious") {
    return "sage";
  }
  if (quality === "inauspicious") {
    return "crimson";
  }
  return "gold";
}

function WindowRow({
  label,
  window,
  tz,
  nowMs,
  tone = "neutral",
  note,
}: {
  label: string;
  window: TimeWindowPayload;
  tz: string;
  nowMs: number | null;
  tone?: ArchivalBadgeTone;
  note?: string | null;
}) {
  const active = nowMs !== null && isMomentInsideWindow(nowMs, window.start_utc, window.end_utc);
  return (
    <View style={[styles.windowRow, active && styles.windowRowActive]}>
      <View style={styles.flexOne}>
        <Text style={styles.windowLabel}>{label}</Text>
        {note ? <Text style={styles.windowNote}>{note}</Text> : null}
      </View>
      <View style={styles.windowRight}>
        <Text style={styles.windowTime}>
          {formatTimeWindowInTimezone(window.start_utc, window.end_utc, tz)}
        </Text>
        {active ? <ArchivalBadge label="Active" tone={tone} /> : null}
      </View>
    </View>
  );
}

function LimbCardRow({
  title,
  primary,
  detail,
  percent,
  span,
  nextLabel,
  nextSpan,
  tz,
  accentColor,
}: {
  title: string;
  primary: string;
  detail: string;
  percent: number;
  span: PanchangLimbSpanPayload | null | undefined;
  nextLabel: string;
  nextSpan: PanchangLimbSpanPayload | null | undefined;
  tz: string;
  accentColor: string;
}) {
  const pct = Math.min(100, Math.max(0, percent));
  return (
    <View style={styles.limbBlock}>
      <View style={styles.rowBetween}>
        <View style={styles.flexOne}>
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>{title}</Text>
          <Text style={styles.limbName}>{primary}</Text>
          <Text style={styles.limbDetail}>{detail}</Text>
        </View>
        <Text style={styles.monoSmall}>{pct.toFixed(1)}% elapsed</Text>
      </View>
      <View style={styles.progressTrack}>
        <View
          style={[styles.progressFill, { width: `${pct}%`, backgroundColor: accentColor }]}
        />
      </View>
      {span ? (
        <Text style={styles.limbSpanText}>
          Span: {formatLimbTransitionRange(span.start_utc, span.end_utc, tz)}
        </Text>
      ) : null}
      {nextSpan ? (
        <Text style={styles.limbSpanMuted}>
          Next {nextLabel}: {nextSpan.name} (
          {formatLimbTransitionRange(nextSpan.start_utc, nextSpan.end_utc, tz)})
        </Text>
      ) : null}
    </View>
  );
}

export function PanchangAlmanacSheet({
  visible,
  onClose,
  panchang,
  loading,
  error,
  onRetry,
  selectedDate,
  todayDate,
  onStepDate,
  onResetToday,
  location,
  isLocationOverridden,
  onSelectLocation,
  onSelectDeviceLocation,
  onResetLocation,
}: PanchangAlmanacSheetProps) {
  const [activeTab, setActiveTab] = useState<AlmanacTabKey>("core");
  const [cityPickerOpen, setCityPickerOpen] = useState(false);
  const [cityQuery, setCityQuery] = useState("");
  const [gpsLoading, setGpsLoading] = useState(false);
  const [gpsNotice, setGpsNotice] = useState<string | null>(null);
  const [cyclePeriod, setCyclePeriod] = useState<"day" | "night">("day");

  const [clockMs, setClockMs] = useState<number>(() => Date.now());

  useEffect(() => {
    if (!visible) {
      return;
    }
    const immediate = setTimeout(() => setClockMs(Date.now()), 0);
    const interval = setInterval(() => setClockMs(Date.now()), 30000);
    return () => {
      clearTimeout(immediate);
      clearInterval(interval);
    };
  }, [visible]);

  const tz = location.ianaTimezone;
  const almanac = panchang?.almanac ?? null;
  const lunar = almanac?.lunar_calendar ?? null;
  const nowMs = selectedDate === todayDate ? clockMs : null;

  const filteredChoghadiyas =
    almanac?.choghadiyas.filter((item) => item.period === cyclePeriod) ?? [];
  const filteredHoras =
    almanac?.horas.filter((item) => item.period === cyclePeriod) ?? [];

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <SafeAreaView style={styles.sheetWrap} edges={["top", "bottom", "left", "right"]}>
          <View style={styles.sheetCard}>
            <View style={styles.header}>
              <View style={styles.flexOne}>
                <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Vedic Solar-Day Almanac</Text>
                <Text style={styles.sheetTitle}>Full Panchang & Muhurtas</Text>
              </View>
              <ArchivalButton label="Done" variant="secondary" compact onPress={onClose} />
            </View>

            <View style={styles.controlsBand}>
              <View style={styles.dateRow}>
                <ArchivalButton
                  label="Prev"
                  variant="secondary"
                  compact
                  onPress={() => onStepDate(-1)}
                />
                <View style={styles.dateCenter}>
                  <Text style={styles.dateValue}>{selectedDate}</Text>
                  {selectedDate !== todayDate ? (
                    <Pressable onPress={onResetToday}>
                      <Text style={styles.resetLink}>Return to Today</Text>
                    </Pressable>
                  ) : (
                    <Text style={styles.todayHint}>Current Solar Day</Text>
                  )}
                </View>
                <ArchivalButton
                  label="Next"
                  variant="secondary"
                  compact
                  onPress={() => onStepDate(1)}
                />
              </View>

              <View style={styles.locationRow}>
                <View style={styles.flexOne}>
                  <Text style={styles.locationText} numberOfLines={1}>
                    {location.label} · {location.ianaTimezone}
                  </Text>
                  <Text style={styles.locationCoords}>
                    {location.latitude.toFixed(4)}°, {location.longitude.toFixed(4)}°
                  </Text>
                </View>
                <View style={styles.locationActions}>
                  {isLocationOverridden ? (
                    <ArchivalButton
                      label="Reset"
                      variant="ghost"
                      compact
                      onPress={() => {
                        setCityPickerOpen(false);
                        setCityQuery("");
                        setGpsNotice(null);
                        onResetLocation();
                      }}
                    />
                  ) : null}
                  <ArchivalButton
                    label={gpsLoading ? "Locating…" : "GPS"}
                    variant="ghost"
                    compact
                    disabled={gpsLoading}
                    onPress={() => {
                      setGpsLoading(true);
                      setGpsNotice(null);
                      void resolveCurrentDeviceLocation()
                        .then((res) => {
                          if (res.ok) {
                            setCityPickerOpen(false);
                            onSelectDeviceLocation({
                              latitude: res.latitude,
                              longitude: res.longitude,
                              ianaTimezone: res.ianaTimezone,
                              label: res.label,
                            });
                          } else {
                            setGpsNotice(res.message);
                          }
                        })
                        .finally(() => setGpsLoading(false));
                    }}
                  />
                  <ArchivalButton
                    label={cityPickerOpen ? "Close" : "City"}
                    variant="secondary"
                    compact
                    onPress={() => setCityPickerOpen((prev) => !prev)}
                  />
                </View>
              </View>

              {gpsNotice ? <Text style={styles.gpsNoticeText}>{gpsNotice}</Text> : null}

              {cityPickerOpen ? (
                <View style={styles.cityPickerBox}>
                  <LocationAutocompleteField
                    label="Override Panchang City"
                    placeholder="e.g. Varanasi, London, Tokyo"
                    helperText="Computes local Sunrise, Rahu Kaal & Tithi for chosen city."
                    value={cityQuery}
                    onChangeText={setCityQuery}
                    onSelectSuggestion={(suggestion) => {
                      setCityQuery(suggestion.place_name);
                      setCityPickerOpen(false);
                      onSelectLocation(suggestion);
                    }}
                  />
                </View>
              ) : null}

              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.tabsContent}
              >
                {ALMANAC_TABS.map((tab) => {
                  const active = activeTab === tab.key;
                  return (
                    <Pressable
                      key={tab.key}
                      onPress={() => setActiveTab(tab.key)}
                      style={[styles.tabPill, active && styles.tabPillActive]}
                    >
                      <Text style={[styles.tabLabel, active && styles.tabLabelActive]}>
                        {tab.label}
                      </Text>
                    </Pressable>
                  );
                })}
              </ScrollView>
            </View>

            <ScrollView
              style={styles.bodyScroll}
              contentContainerStyle={styles.bodyContent}
              keyboardShouldPersistTaps="handled"
            >
              {error ? (
                <ArchivalCard variant="crimson" style={styles.cardGap}>
                  <Text style={styles.errorText}>{error}</Text>
                  <ArchivalButton label="Retry" variant="secondary" compact onPress={onRetry} />
                </ArchivalCard>
              ) : null}

              {loading && !panchang ? (
                <ArchivalCard style={styles.loadingRow}>
                  <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
                  <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                    Computing astronomical Sunrise, Tithi, and Muhurta windows…
                  </Text>
                </ArchivalCard>
              ) : null}

              {panchang && activeTab === "core" ? (
                <View style={styles.sectionStack}>
                  <ArchivalCard style={styles.cardGap}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Solar & Lunar Anchors</Text>
                        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                          Rise, Set & Diurnal Cycle
                        </Text>
                      </View>
                      <ArchivalBadge
                        label={panchang.is_daytime ? "Daytime" : "Nighttime"}
                        tone={panchang.is_daytime ? "gold" : "neutral"}
                      />
                    </View>

                    <View style={styles.tileGrid}>
                      <View style={styles.tile}>
                        <Text style={styles.tileLabel}>Sunrise</Text>
                        <Text style={styles.tileValue}>
                          {formatTimeOnlyInTimezone(panchang.sunrise_utc, tz)}
                        </Text>
                      </View>
                      <View style={styles.tile}>
                        <Text style={styles.tileLabel}>Sunset</Text>
                        <Text style={styles.tileValue}>
                          {formatTimeOnlyInTimezone(panchang.sunset_utc, tz)}
                        </Text>
                      </View>
                      <View style={styles.tile}>
                        <Text style={styles.tileLabel}>Moonrise</Text>
                        <Text style={styles.tileValue}>
                          {almanac?.moonrise_utc
                            ? formatTimeOnlyInTimezone(almanac.moonrise_utc, tz)
                            : "None"}
                        </Text>
                      </View>
                      <View style={styles.tile}>
                        <Text style={styles.tileLabel}>Moonset</Text>
                        <Text style={styles.tileValue}>
                          {almanac?.moonset_utc
                            ? formatTimeOnlyInTimezone(almanac.moonset_utc, tz)
                            : "None"}
                        </Text>
                      </View>
                      {almanac ? (
                        <>
                          <View style={styles.tile}>
                            <Text style={styles.tileLabel}>Dinamana</Text>
                            <Text style={styles.tileValue}>
                              {formatDurationSeconds(almanac.dinamana_seconds)}
                            </Text>
                          </View>
                          <View style={styles.tile}>
                            <Text style={styles.tileLabel}>Ratrimana</Text>
                            <Text style={styles.tileValue}>
                              {formatDurationSeconds(almanac.ratrimana_seconds)}
                            </Text>
                          </View>
                        </>
                      ) : null}
                      <View style={styles.tile}>
                        <Text style={styles.tileLabel}>Active Hora #{panchang.hora_index}</Text>
                        <Text style={styles.tileValue}>
                          {PLANET_DISPLAY[panchang.hora_lord].name}
                        </Text>
                      </View>
                      <View style={styles.tile}>
                        <Text style={styles.tileLabel}>Next Sunrise</Text>
                        <Text style={styles.tileValue}>
                          {formatTimeOnlyInTimezone(
                            almanac?.next_sunrise_utc ??
                              julianDayUtToIsoUtc(panchang.next_sunrise_jd_ut),
                            tz,
                          )}
                        </Text>
                      </View>
                    </View>
                  </ArchivalCard>

                  <ArchivalCard style={styles.cardGap}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Panchanga Five Limbs</Text>
                        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                          Vara, Tithi, Nakshatra, Yoga & Karana
                        </Text>
                      </View>
                    </View>

                    <View style={styles.limbBlock}>
                      <View style={styles.rowBetween}>
                        <View style={styles.flexOne}>
                          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>1 · Vara (Weekday)</Text>
                          <Text style={styles.limbName}>{formatVaraDisplay(panchang.vara)}</Text>
                        </View>
                        <ArchivalBadge
                          label={`Lord: ${PLANET_DISPLAY[panchang.vara_lord].name}`}
                          tone="gold"
                        />
                      </View>
                    </View>

                    <LimbCardRow
                      title="2 · Tithi (Lunar Day)"
                      primary={`${formatLabelToken(panchang.tithi.paksha)} · ${panchang.tithi.name}`}
                      detail={`Tithi #${panchang.tithi.number} · Rem. ${panchang.tithi.remaining_percent.toFixed(1)}%`}
                      percent={panchang.tithi.elapsed_percent}
                      span={almanac?.tithi_window}
                      nextLabel="Tithi"
                      nextSpan={almanac?.next_tithi_window}
                      tz={tz}
                      accentColor={ARCHIVAL_COLORS.gold}
                    />

                    <LimbCardRow
                      title="3 · Nakshatra (Lunar Mansion)"
                      primary={`${panchang.nakshatra.name} · Pada ${panchang.nakshatra_pada}`}
                      detail={`Lord: ${PLANET_DISPLAY[panchang.nakshatra.lord].name} · ${formatLabelToken(panchang.nakshatra.gana)} Gana`}
                      percent={panchang.nakshatra_elapsed_percent}
                      span={almanac?.nakshatra_window}
                      nextLabel="Nakshatra"
                      nextSpan={almanac?.next_nakshatra_window}
                      tz={tz}
                      accentColor={ARCHIVAL_COLORS.crimson}
                    />

                    <LimbCardRow
                      title="4 · Nitya Yoga"
                      primary={`${panchang.yoga.name} (#${panchang.yoga.number})`}
                      detail={`Rem. ${panchang.yoga.remaining_percent.toFixed(1)}%`}
                      percent={panchang.yoga.elapsed_percent}
                      span={almanac?.yoga_window}
                      nextLabel="Yoga"
                      nextSpan={almanac?.next_yoga_window}
                      tz={tz}
                      accentColor={ARCHIVAL_COLORS.gold}
                    />

                    <LimbCardRow
                      title="5 · Karana (Half-Tithi)"
                      primary={`${panchang.karana.name}`}
                      detail={`${panchang.karana.is_fixed ? "Fixed" : "Movable"} · #${panchang.karana.half_tithi_number}`}
                      percent={panchang.karana.elapsed_percent}
                      span={almanac?.karana_window}
                      nextLabel="Karana"
                      nextSpan={almanac?.next_karana_window}
                      tz={tz}
                      accentColor={ARCHIVAL_COLORS.sage}
                    />
                  </ArchivalCard>

                  {lunar ? (
                    <ArchivalCard style={styles.cardGap}>
                      <View style={styles.rowBetween}>
                        <View style={styles.flexOne}>
                          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Samvat & Masa Ledger</Text>
                          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                            Lunar Calendar Metadata
                          </Text>
                        </View>
                        <ArchivalBadge label={lunar.samvatsara} tone="gold" />
                      </View>
                      <View style={styles.tileGrid}>
                        <View style={styles.tile}>
                          <Text style={styles.tileLabel}>Amanta Masa</Text>
                          <Text style={styles.tileValue}>{lunar.amanta_masa}</Text>
                        </View>
                        <View style={styles.tile}>
                          <Text style={styles.tileLabel}>Purnimanta Masa</Text>
                          <Text style={styles.tileValue}>{lunar.purnimanta_masa}</Text>
                        </View>
                        <View style={styles.tile}>
                          <Text style={styles.tileLabel}>Ayana · Ritu</Text>
                          <Text style={styles.tileValue}>
                            {lunar.ayana} · {lunar.ritu}
                          </Text>
                        </View>
                        <View style={styles.tile}>
                          <Text style={styles.tileLabel}>Samvat (Shaka / Vikram)</Text>
                          <Text style={styles.tileValue}>
                            {lunar.shaka_samvat} / {lunar.vikram_samvat}
                          </Text>
                        </View>
                        <View style={styles.tile}>
                          <Text style={styles.tileLabel}>Surya / Chandra Rashi</Text>
                          <Text style={styles.tileValue}>
                            {getRashiMeta(lunar.sun_rashi).short} /{" "}
                            {getRashiMeta(lunar.moon_rashi).short}
                          </Text>
                        </View>
                      </View>
                    </ArchivalCard>
                  ) : null}
                </View>
              ) : null}

              {panchang && activeTab === "muhurtas" ? (
                <View style={styles.sectionStack}>
                  {almanac ? (
                    <>
                      <ArchivalCard style={styles.cardGap}>
                        <View style={styles.rowBetween}>
                          <View style={styles.flexOne}>
                            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Caution Periods</Text>
                            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                              Rahu Kaal, Yamaganda & Gulika
                            </Text>
                          </View>
                          <ArchivalBadge label="Inauspicious" tone="crimson" />
                        </View>
                        <WindowRow
                          label="Rahu Kalam"
                          window={almanac.rahu_kalam}
                          tz={tz}
                          nowMs={nowMs}
                          tone="crimson"
                        />
                        <WindowRow
                          label="Yamagandam"
                          window={almanac.yamagandam}
                          tz={tz}
                          nowMs={nowMs}
                          tone="crimson"
                        />
                        <WindowRow
                          label="Gulika Kalam"
                          window={almanac.gulika_kalam}
                          tz={tz}
                          nowMs={nowMs}
                          tone="gold"
                        />
                        {almanac.durmuhurtam.map((item) => (
                          <WindowRow
                            key={`${item.period}-${item.muhurta_index}`}
                            label={`Durmuhurtam (${formatLabelToken(item.period)} #${item.muhurta_index})`}
                            window={item}
                            tz={tz}
                            nowMs={nowMs}
                            tone="crimson"
                          />
                        ))}
                        {almanac.varjyam.map((item, idx) => (
                          <WindowRow
                            key={`varjyam-${item.nakshatra_number}-${idx}`}
                            label={`Varjyam (${item.nakshatra_name})`}
                            window={item}
                            tz={tz}
                            nowMs={nowMs}
                            tone="crimson"
                          />
                        ))}
                      </ArchivalCard>

                      <ArchivalCard style={styles.cardGap}>
                        <View style={styles.rowBetween}>
                          <View style={styles.flexOne}>
                            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Auspicious Windows</Text>
                            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                              Abhijit, Brahma & Amrit Kalam
                            </Text>
                          </View>
                          <ArchivalBadge label="Muhurtas" tone="sage" />
                        </View>
                        <WindowRow
                          label="Abhijit Muhurta"
                          window={almanac.abhijit_muhurta}
                          tz={tz}
                          nowMs={nowMs}
                          tone="sage"
                          note={
                            almanac.abhijit_muhurta.is_avoided_on_wednesday
                              ? "Avoided on Wednesday by classical Muhurta rule"
                              : "Midday solar zenith muhurta"
                          }
                        />
                        <WindowRow
                          label="Brahma Muhurta"
                          window={almanac.brahma_muhurta}
                          tz={tz}
                          nowMs={nowMs}
                          tone="sage"
                        />
                        <WindowRow
                          label="Godhuli Muhurta"
                          window={almanac.godhuli_muhurta}
                          tz={tz}
                          nowMs={nowMs}
                          tone="sage"
                        />
                        <WindowRow
                          label="Pradosh Kalam"
                          window={almanac.pradosh_kalam}
                          tz={tz}
                          nowMs={nowMs}
                          tone="sage"
                        />
                        <WindowRow
                          label="Nishita Muhurta"
                          window={almanac.nishita_muhurta}
                          tz={tz}
                          nowMs={nowMs}
                          tone="gold"
                        />
                        {almanac.amrit_kalam.map((item, idx) => (
                          <WindowRow
                            key={`amrit-${item.nakshatra_number}-${idx}`}
                            label={`Amrit Kalam (${item.nakshatra_name})`}
                            window={item}
                            tz={tz}
                            nowMs={nowMs}
                            tone="sage"
                          />
                        ))}
                      </ArchivalCard>
                    </>
                  ) : (
                    <ArchivalCard variant="inset">
                      <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                        Extended Almanac windows were not included in this payload.
                      </Text>
                    </ArchivalCard>
                  )}
                </View>
              ) : null}

              {panchang && activeTab === "cycles" ? (
                <View style={styles.sectionStack}>
                  <View style={styles.periodToggleRow}>
                    {(["day", "night"] as const).map((period) => {
                      const active = cyclePeriod === period;
                      return (
                        <Pressable
                          key={period}
                          onPress={() => setCyclePeriod(period)}
                          style={[styles.periodBtn, active && styles.periodBtnActive]}
                        >
                          <Text
                            style={[styles.periodLabel, active && styles.periodLabelActive]}
                          >
                            {period === "day" ? "Daytime (Dinamana)" : "Nighttime (Ratrimana)"}
                          </Text>
                        </Pressable>
                      );
                    })}
                  </View>

                  <ArchivalCard style={styles.cardGap}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Choghadiya Windows</Text>
                        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                          {cyclePeriod === "day" ? "8 Day Segments" : "8 Night Segments"}
                        </Text>
                      </View>
                    </View>
                    {filteredChoghadiyas.map((slot) => {
                      const active =
                        nowMs !== null && isMomentInsideWindow(nowMs, slot.start_utc, slot.end_utc);
                      return (
                        <View
                          key={`${slot.period}-${slot.index}`}
                          style={[styles.windowRow, active && styles.windowRowActive]}
                        >
                          <View style={styles.flexOne}>
                            <Text style={styles.windowLabel}>
                              #{slot.index} · {slot.name}
                            </Text>
                            <Text style={styles.windowTime}>
                              {formatTimeWindowInTimezone(slot.start_utc, slot.end_utc, tz)}
                            </Text>
                          </View>
                          <ArchivalBadge
                            label={
                              active
                                ? `Active · ${formatLabelToken(slot.quality)}`
                                : formatLabelToken(slot.quality)
                            }
                            tone={qualityTone(slot.quality)}
                          />
                        </View>
                      );
                    })}
                  </ArchivalCard>

                  <ArchivalCard style={styles.cardGap}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Planetary Horas</Text>
                        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                          {cyclePeriod === "day" ? "12 Day Horas" : "12 Night Horas"}
                        </Text>
                      </View>
                    </View>
                    {filteredHoras.map((hora) => {
                      const active =
                        nowMs !== null && isMomentInsideWindow(nowMs, hora.start_utc, hora.end_utc);
                      return (
                        <View
                          key={`${hora.period}-${hora.hora_index}`}
                          style={[styles.windowRow, active && styles.windowRowActive]}
                        >
                          <View style={styles.flexOne}>
                            <Text style={styles.windowLabel}>
                              Hora #{hora.hora_index} · {PLANET_DISPLAY[hora.lord].name}
                            </Text>
                          </View>
                          <View style={styles.windowRight}>
                            <Text style={styles.windowTime}>
                              {formatTimeWindowInTimezone(hora.start_utc, hora.end_utc, tz)}
                            </Text>
                            {active ? <ArchivalBadge label="Now" tone="gold" /> : null}
                          </View>
                        </View>
                      );
                    })}
                  </ArchivalCard>
                </View>
              ) : null}
            </ScrollView>
          </View>
        </SafeAreaView>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(30, 27, 24, 0.45)",
    justifyContent: "flex-end",
  },
  sheetWrap: {
    flex: 1,
    marginTop: 18,
  },
  sheetCard: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderTopLeftRadius: ARCHIVAL_RADII.lg,
    borderTopRightRadius: ARCHIVAL_RADII.lg,
    borderTopWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    overflow: "hidden",
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.md,
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
  },
  flexOne: {
    flex: 1,
  },
  sheetTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 18,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  controlsBand: {
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.sm,
    gap: ARCHIVAL_SPACING.sm,
  },
  dateRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  dateCenter: {
    alignItems: "center",
    gap: 1,
  },
  dateValue: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 14,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  todayHint: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  resetLink: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10.5,
    color: ARCHIVAL_COLORS.crimson,
    textDecorationLine: "underline",
  },
  locationRow: {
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
  locationText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.ink,
  },
  locationCoords: {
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
  cityPickerBox: {
    paddingTop: 2,
  },
  tabsContent: {
    gap: ARCHIVAL_SPACING.xs,
  },
  tabPill: {
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  tabPillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  tabLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  tabLabelActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  bodyScroll: {
    flex: 1,
  },
  bodyContent: {
    padding: ARCHIVAL_SPACING.lg,
    gap: ARCHIVAL_SPACING.md,
  },
  sectionStack: {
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
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  errorText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 13,
    color: ARCHIVAL_COLORS.crimson,
  },
  gpsNoticeText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.crimson,
  },
  tileGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.sm,
  },
  tile: {
    flexBasis: "47.5%",
    flexGrow: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: ARCHIVAL_SPACING.sm,
    gap: 2,
  },
  tileLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  tileValue: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  limbBlock: {
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 4,
  },
  limbName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 15,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  limbDetail: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  monoSmall: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  progressTrack: {
    height: 6,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    overflow: "hidden",
  },
  progressFill: {
    height: "100%",
  },
  limbSpanText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  limbSpanMuted: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  windowRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
  },
  windowRowActive: {
    backgroundColor: ARCHIVAL_COLORS.goldSoft,
    paddingHorizontal: ARCHIVAL_SPACING.xs,
    paddingVertical: ARCHIVAL_SPACING.xs,
    borderRadius: ARCHIVAL_RADII.sm,
  },
  windowLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
  },
  windowNote: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.inkMuted,
    marginTop: 1,
  },
  windowRight: {
    alignItems: "flex-end",
    gap: 3,
  },
  windowTime: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  periodToggleRow: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  periodBtn: {
    flex: 1,
    alignItems: "center",
    paddingVertical: 8,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
  },
  periodBtnActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  periodLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  periodLabelActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
});
