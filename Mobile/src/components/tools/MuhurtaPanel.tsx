import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import { mapSuggestionToFormFields } from "@taravya/shared/helpers/location-helpers";
import {
  buildDefaultMuhurtaRequest,
  formatBhadraVasaLabel,
  formatMuhurtaDuration,
  formatMuhurtaLocalTimeRange,
  formatTarabalaParyayaBadge,
  getMuhurtaEventMeta,
  MUHURTA_EVENTS_META,
  MUHURTA_VERDICT_STYLES,
  summarizeM6AuditProofs,
} from "@taravya/shared/helpers/muhurta-helpers";
import { getRashiMeta } from "@taravya/shared/helpers/vedic-helpers";
import type { LocationSuggestion } from "@taravya/shared/types/locations";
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
} from "@taravya/shared/types/muhurta";
import type { ProfileResponse } from "@taravya/shared/types/taravya";
import type { AyanamsaOption } from "@taravya/shared/types/vedic";
import { useState } from "react";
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
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalInput } from "@/components/ui/ArchivalInput";
import type { ArchivalScrollRef } from "@/components/ui/ArchivalScreen";
import { LocationAutocompleteField } from "@/components/vault/LocationAutocompleteField";
import { mobileApi } from "@/lib/api";
import { resolveCurrentDeviceLocation } from "@/lib/device-location";
import {
  computeMuhurtaPresetToDate,
  extractMobileRedDayDetails,
  filterMuhurtaMobileWindows,
  getMobileAllRedBlockers,
  getMobileLayer6Chips,
  getMobileM6ProofTone,
  pickTopMuhurtaMobileWindow,
  validateMuhurtaMobileDateRange,
} from "@/lib/muhurta-mobile-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";
import { MuhurtaAuditSheet } from "./MuhurtaAuditSheet";
import { NativeSumuhurtamPatrikaCard } from "./NativeSumuhurtamPatrikaCard";

export interface MuhurtaPanelProps {
  visibleProfiles: readonly ProfileResponse[];
  activeProfile: ProfileResponse | null;
  ayanamsa: AyanamsaOption;
  scrollRef?: ArchivalScrollRef;
}

interface LocationOverride {
  placeName: string;
  latitude: number;
  longitude: number;
  ianaTimezone: string;
}

interface SearchBundle {
  request: MuhurtaSearchRequestPayload;
  response: MuhurtaSearchResponsePayload;
}

const DATE_PRESETS: readonly { label: string; days: number }[] = [
  { label: "7 Days", days: 7 },
  { label: "15 Days", days: 15 },
  { label: "30 Days", days: 30 },
];

function formatCompactDay(isoDate: string): string {
  const parts = isoDate.split("-");
  if (parts.length !== 3) {
    return isoDate;
  }
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const mIdx = Number(parts[1]) - 1;
  return `${parts[2]} ${months[mIdx] ?? parts[1]}`;
}

export function MuhurtaPanel({
  visibleProfiles,
  activeProfile,
  ayanamsa,
  scrollRef,
}: MuhurtaPanelProps) {
  const defaults = buildDefaultMuhurtaRequest({
    event_type: "general_auspicious",
    profile_id: activeProfile?.id ?? null,
    ayanamsa,
  });

  const [eventType, setEventType] = useState<MuhurtaEventType>(defaults.event_type);
  const [fromDate, setFromDate] = useState<string>(defaults.from_date);
  const [toDate, setToDate] = useState<string>(defaults.to_date);
  const [secondaryProfileId, setSecondaryProfileId] = useState<string | null>(null);
  const [primaryPartnerRole, setPrimaryPartnerRole] = useState<PrimaryPartnerRole>("bride");
  const [partnerModalOpen, setPartnerModalOpen] = useState(false);

  const [showLocationPicker, setShowLocationPicker] = useState(false);
  const [cityQuery, setCityQuery] = useState("");
  const [locationOverride, setLocationOverride] = useState<LocationOverride | null>(null);
  const [locatingGps, setLocatingGps] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);

  const [strictnessMode, setStrictnessMode] = useState<MuhurtaStrictnessMode>(
    defaults.strictness_mode ?? "standard",
  );
  const [houseEntryType, setHouseEntryType] = useState<HouseEntryType>(
    defaults.house_entry_type ?? "nutan",
  );
  const [doorFacing, setDoorFacing] = useState<DoorFacingDirection | null>(
    defaults.door_facing ?? null,
  );
  const [daytimeOnly, setDaytimeOnly] = useState(false);
  const [includeCautionWindows, setIncludeCautionWindows] = useState(true);
  const [showRejectedWindows, setShowRejectedWindows] = useState(false);

  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [resultBundle, setResultBundle] = useState<SearchBundle | null>(null);

  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [verdictFilter, setVerdictFilter] = useState<MuhurtaVerdict | "all">("all");
  const [activePatrikaSlot, setActivePatrikaSlot] = useState<MuhurtaWindowPayload | null>(null);
  const [auditSlot, setAuditSlot] = useState<MuhurtaWindowPayload | null>(null);
  const [patrikaOffsetY, setPatrikaOffsetY] = useState<number>(0);

  const eventMeta = getMuhurtaEventMeta(eventType);
  const dateCheck = validateMuhurtaMobileDateRange(fromDate, toDate);
  const partnerCandidates = visibleProfiles.filter((p) => p.id !== activeProfile?.id);
  const effectiveSecondaryId =
    secondaryProfileId && partnerCandidates.some((p) => p.id === secondaryProfileId)
      ? secondaryProfileId
      : null;
  const secondaryProfile =
    effectiveSecondaryId !== null
      ? (partnerCandidates.find((p) => p.id === effectiveSecondaryId) ?? null)
      : null;

  const hasAnchor = Boolean(activeProfile || locationOverride);
  const canSearch = !isSearching && dateCheck.ok && hasAnchor;

  const showPartnerSection =
    eventType === "marriage" ||
    (eventMeta.supports_secondary_partner && partnerCandidates.length > 0);

  const handleUseGpsLocation = async () => {
    setLocatingGps(true);
    setLocationError(null);
    const res = await resolveCurrentDeviceLocation();
    setLocatingGps(false);
    if (!res.ok) {
      setLocationError(res.message);
      return;
    }
    setCityQuery(res.label);
    setLocationOverride({
      placeName: res.label,
      latitude: res.latitude,
      longitude: res.longitude,
      ianaTimezone: res.ianaTimezone,
    });
  };

  const handleSelectSuggestion = (suggestion: LocationSuggestion) => {
    const mapped = mapSuggestionToFormFields(suggestion);
    setCityQuery(mapped.place_name);
    setLocationError(null);
    setLocationOverride({
      placeName: mapped.place_name,
      latitude: suggestion.latitude,
      longitude: suggestion.longitude,
      ianaTimezone: mapped.iana_timezone,
    });
  };

  const handleRunSearch = async () => {
    if (!canSearch) {
      return;
    }
    const req: MuhurtaSearchRequestPayload = {
      event_type: eventType,
      from_date: fromDate.trim(),
      to_date: toDate.trim(),
      profile_id: activeProfile?.id ?? null,
      secondary_profile_id: activeProfile ? effectiveSecondaryId : null,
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
      const response = await mobileApi.fetchMuhurtaSearch(req);
      setResultBundle({ request: req, response });
      setActivePatrikaSlot(pickTopMuhurtaMobileWindow(response.windows));
    } catch (err) {
      setSearchError(extractApiErrorMessage(err, "Unable to compute Sumuhurtam windows."));
    } finally {
      setIsSearching(false);
    }
  };

  const handleViewPatrika = (slot: MuhurtaWindowPayload) => {
    setActivePatrikaSlot(slot);
    if (patrikaOffsetY > 0) {
      scrollRef?.current?.scrollTo({ y: Math.max(0, patrikaOffsetY - 12), animated: true });
    }
  };

  const visibleWindows = resultBundle
    ? filterMuhurtaMobileWindows(resultBundle.response.windows, {
        selectedDate,
        verdictFilter,
        showRejected: showRejectedWindows,
        sortMode: "best_first",
      })
    : [];

  const selectedDayObj =
    resultBundle && selectedDate
      ? (resultBundle.response.daily_overview.find((d) => d.local_date === selectedDate) ?? null)
      : null;

  const selectedDayRedDetails =
    selectedDayObj && selectedDayObj.best_verdict === "not_considerable" && resultBundle
      ? extractMobileRedDayDetails(
          selectedDayObj,
          resultBundle.response.windows.filter((w) => w.local_date === selectedDayObj.local_date),
        )
      : null;

  const allRedBlockers =
    resultBundle && activePatrikaSlot === null
      ? getMobileAllRedBlockers(resultBundle.response.daily_overview)
      : [];

  return (
    <View style={styles.stack}>
      {/* Controls Card */}
      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>6-Layer Muhurta Shastra</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Occasion, Dates & Anchor</Text>
          </View>
          {dateCheck.ok ? (
            <ArchivalBadge
              label={`${dateCheck.totalDays}d scan`}
              tone="neutral"
            />
          ) : null}
        </View>

        {/* 7-Event Grid */}
        <View style={styles.eventGrid}>
          {MUHURTA_EVENTS_META.map((item) => {
            const active = item.event_type === eventType;
            return (
              <Pressable
                key={item.event_type}
                onPress={() => setEventType(item.event_type)}
                style={[styles.eventTile, active && styles.eventTileActive]}
              >
                <View style={styles.eventHead}>
                  <Text style={styles.eventTitle} numberOfLines={1}>
                    {item.short_label}
                  </Text>
                  <Text style={styles.eventHouse}>H{item.focus_houses.join("·")}</Text>
                </View>
                <Text style={styles.eventSanskrit} numberOfLines={1}>
                  {item.sanskrit_name}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {/* Date Range Inputs (YYYY-MM-DD) + Presets */}
        <View style={styles.dateRow}>
          <ArchivalInput
            label="From Date"
            value={fromDate}
            onChangeText={setFromDate}
            placeholder="YYYY-MM-DD"
            mono
            containerStyle={styles.dateField}
          />
          <ArchivalInput
            label="To Date"
            value={toDate}
            onChangeText={setToDate}
            placeholder="YYYY-MM-DD"
            mono
            containerStyle={styles.dateField}
          />
        </View>

        {!dateCheck.ok ? <Text style={styles.crimsonNote}>{dateCheck.message}</Text> : null}

        <View style={styles.presetRow}>
          <Pressable
            onPress={() => {
              const todayStr = new Date().toISOString().slice(0, 10);
              setFromDate(todayStr);
              setToDate(computeMuhurtaPresetToDate(todayStr, 14));
            }}
            style={styles.presetPill}
          >
            <Text style={styles.presetText}>Start Today</Text>
          </Pressable>
          {DATE_PRESETS.map((preset) => (
            <Pressable
              key={preset.days}
              onPress={() => setToDate(computeMuhurtaPresetToDate(fromDate, preset.days))}
              style={styles.presetPill}
            >
              <Text style={styles.presetText}>{preset.label}</Text>
            </Pressable>
          ))}
        </View>

        {/* Partner 2 Selector (Marriage / Co-Participant) */}
        {showPartnerSection ? (
          <View style={styles.subBox}>
            {eventType === "marriage" ? (
              <View style={styles.toggleWrap}>
                {(
                  [
                    { id: "bride", label: "Active: Bride (Guru)" },
                    { id: "groom", label: "Active: Groom (Surya)" },
                  ] as const
                ).map((opt) => {
                  const selected = primaryPartnerRole === opt.id;
                  return (
                    <Pressable
                      key={opt.id}
                      onPress={() => setPrimaryPartnerRole(opt.id)}
                      style={[styles.togglePill, selected && styles.togglePillActive]}
                    >
                      <Text style={[styles.toggleText, selected && styles.toggleTextActive]}>
                        {opt.label}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            ) : null}
            <View style={styles.rowBetween}>
              <Text style={styles.subLabel}>
                {eventType === "marriage"
                  ? `Partner 2 · ${primaryPartnerRole === "bride" ? "Groom" : "Bride"} (Optional)`
                  : "Secondary Co-Participant (Optional)"}
              </Text>
              {partnerCandidates.length > 0 ? (
                <Pressable onPress={() => setPartnerModalOpen(true)}>
                  <Text style={styles.linkText}>
                    {secondaryProfile ? "Change" : "Choose from Vault"}
                  </Text>
                </Pressable>
              ) : null}
            </View>
            <Text style={styles.monoSmall}>
              {secondaryProfile
                ? `${secondaryProfile.name} (${secondaryProfile.birth_date})`
                : partnerCandidates.length === 0
                  ? "Single native active — add another Vault profile to check dual Tarabala."
                  : "Single native mode (tap Choose from Vault to include Partner 2)."}
            </Text>
          </View>
        ) : null}

        {/* Ceremony Location (Active Profile or Override / GPS) */}
        <View style={styles.subBox}>
          <View style={styles.rowBetween}>
            <Text style={styles.subLabel}>Ceremony Location (Desha)</Text>
            {locationOverride ? (
              <Pressable
                onPress={() => {
                  setLocationOverride(null);
                  setCityQuery("");
                  setShowLocationPicker(false);
                }}
              >
                <Text style={styles.linkText}>Revert</Text>
              </Pressable>
            ) : (
              <Pressable onPress={() => setShowLocationPicker((prev) => !prev)}>
                <Text style={styles.linkText}>
                  {showLocationPicker ? "Hide City Picker" : "Override / GPS"}
                </Text>
              </Pressable>
            )}
          </View>

          <Text style={styles.monoSmall}>
            {locationOverride
              ? `${locationOverride.placeName} (${locationOverride.ianaTimezone})`
              : activeProfile
                ? `Active Profile: ${activeProfile.place_name ?? `${activeProfile.latitude.toFixed(2)}, ${activeProfile.longitude.toFixed(2)}`} · ${activeProfile.iana_timezone}`
                : "No active profile selected — pick a city or tap Use My Location below."}
          </Text>

          {showLocationPicker || !activeProfile ? (
            <View style={styles.locControls}>
              <ArchivalButton
                label={locatingGps ? "Locating GPS…" : "Use My Location"}
                variant="secondary"
                compact
                loading={locatingGps}
                onPress={() => void handleUseGpsLocation()}
              />
              {locationError ? <Text style={styles.crimsonNote}>{locationError}</Text> : null}
              <LocationAutocompleteField
                label="Search Ceremony City"
                value={cityQuery}
                onChangeText={setCityQuery}
                onSelectSuggestion={handleSelectSuggestion}
              />
            </View>
          ) : null}
        </View>

        {/* Griha Pravesh Entry & Door Facing Options */}
        {eventType === "griha_pravesh" ? (
          <View style={styles.locControls}>
            <Text style={styles.subLabel}>Griha Pravesh Entry (Kalasha Chakra)</Text>
            <View style={styles.toggleWrap}>
              {(
                [
                  { id: "nutan", label: "Nutan (New Home)" },
                  { id: "jeerna", label: "Jeerna (Renovation)" },
                ] as const
              ).map((entryOpt) => {
                const active = houseEntryType === entryOpt.id;
                return (
                  <Pressable
                    key={entryOpt.id}
                    onPress={() => setHouseEntryType(entryOpt.id)}
                    style={[styles.togglePill, active && styles.togglePillActive]}
                  >
                    <Text style={[styles.toggleText, active && styles.toggleTextActive]}>
                      {active ? `✓ ${entryOpt.label}` : entryOpt.label}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
            <Text style={styles.subLabel}>Main Door Facing (Vastu Lagna)</Text>
            <View style={styles.toggleWrap}>
              {(
                [
                  { id: null, label: "Any" },
                  { id: "east", label: "East" },
                  { id: "south", label: "South" },
                  { id: "west", label: "West" },
                  { id: "north", label: "North" },
                ] as const
              ).map((dirOpt) => {
                const active = doorFacing === dirOpt.id;
                return (
                  <Pressable
                    key={dirOpt.label}
                    onPress={() => setDoorFacing(dirOpt.id)}
                    style={[styles.togglePill, active && styles.togglePillActive]}
                  >
                    <Text style={[styles.toggleText, active && styles.toggleTextActive]}>
                      {dirOpt.label}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          </View>
        ) : null}

        {/* Toggles */}
        <View style={styles.toggleWrap}>
          <Pressable
            onPress={() =>
              setStrictnessMode((prev) =>
                prev === "strict_purohita" ? "standard" : "strict_purohita",
              )
            }
            style={[styles.togglePill, strictnessMode === "strict_purohita" && styles.togglePillActive]}
          >
            <Text
              style={[
                styles.toggleText,
                strictnessMode === "strict_purohita" && styles.toggleTextActive,
              ]}
            >
              {strictnessMode === "strict_purohita"
                ? "✓ Strict Purohita Audit"
                : "Strict Purohita Audit"}
            </Text>
          </Pressable>
          <Pressable
            onPress={() => setDaytimeOnly((prev) => !prev)}
            style={[styles.togglePill, daytimeOnly && styles.togglePillActive]}
          >
            <Text style={[styles.toggleText, daytimeOnly && styles.toggleTextActive]}>
              {daytimeOnly ? "✓ Daytime Only" : "Daytime Only"}
            </Text>
          </Pressable>
          <Pressable
            onPress={() => setIncludeCautionWindows((prev) => !prev)}
            style={[styles.togglePill, includeCautionWindows && styles.togglePillActive]}
          >
            <Text style={[styles.toggleText, includeCautionWindows && styles.toggleTextActive]}>
              {includeCautionWindows ? "✓ Include Caution" : "Include Caution"}
            </Text>
          </Pressable>
          <Pressable
            onPress={() => setShowRejectedWindows((prev) => !prev)}
            style={[styles.togglePill, showRejectedWindows && styles.togglePillRed]}
          >
            <Text style={[styles.toggleText, showRejectedWindows && styles.toggleTextRed]}>
              {showRejectedWindows ? "✓ Show Rejected (Red)" : "Show Rejected (Red)"}
            </Text>
          </Pressable>
        </View>

        <ArchivalButton
          label={isSearching ? "Evaluating 6 Layers…" : "Calculate Sumuhurtam"}
          loading={isSearching}
          disabled={!canSearch}
          onPress={() => void handleRunSearch()}
        />
      </ArchivalCard>

      {searchError ? (
        <ArchivalCard variant="crimson" style={styles.cardGap}>
          <Text style={styles.crimsonNote}>{searchError}</Text>
          <ArchivalButton
            label="Retry Search"
            variant="secondary"
            compact
            onPress={() => void handleRunSearch()}
          />
        </ArchivalCard>
      ) : null}

      {isSearching && !resultBundle ? (
        <ArchivalCard style={styles.loadingRow}>
          <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Scanning Macro gates, Panchanga, Tarabala, Panchaka & Pushkara arcs…
          </Text>
        </ArchivalCard>
      ) : null}

      {!isSearching && !resultBundle && !searchError ? (
        <ArchivalCard variant="inset" style={styles.cardGap}>
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Ready to Compute</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Select Occasion & Calculate</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Choose your Samskara above and tap Calculate Sumuhurtam to reveal verified windows, Red Varjya alerts, and the ceremonial Patrika.
          </Text>
        </ArchivalCard>
      ) : null}

      {/* Search Results */}
      {resultBundle ? (
        <>
          {/* 4-Tier Verdict KPI Summary */}
          <ArchivalCard style={styles.cardGap}>
            <View style={styles.rowBetween}>
              <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>4-Tier Verdict Summary</Text>
              {selectedDate || verdictFilter !== "all" ? (
                <Pressable
                  onPress={() => {
                    setSelectedDate(null);
                    setVerdictFilter("all");
                  }}
                >
                  <Text style={styles.linkText}>Reset Filters</Text>
                </Pressable>
              ) : null}
            </View>

            <View style={styles.kpiGrid}>
              {(
                [
                  {
                    verdict: "most_favourable" as const,
                    label: "Ati-Shubha",
                    val: resultBundle.response.summary.most_favourable_windows,
                  },
                  {
                    verdict: "favourable" as const,
                    label: "Shubha",
                    val: resultBundle.response.summary.favourable_windows,
                  },
                  {
                    verdict: "caution" as const,
                    label: "Caution",
                    val: resultBundle.response.summary.caution_windows,
                  },
                  {
                    verdict: "not_considerable" as const,
                    label: "Varjya (Red)",
                    val: resultBundle.response.summary.not_considerable_days,
                    isRed: true,
                  },
                ] as const
              ).map((kpi) => {
                const style = MUHURTA_VERDICT_STYLES[kpi.verdict];
                const active = verdictFilter === kpi.verdict;
                const redCard = "isRed" in kpi && kpi.isRed;
                return (
                  <Pressable
                    key={kpi.verdict}
                    onPress={() => setVerdictFilter(active ? "all" : kpi.verdict)}
                    style={[
                      styles.kpiTile,
                      {
                        backgroundColor: redCard ? "#FAF0EE" : style.badgeBg,
                        borderColor: active
                          ? ARCHIVAL_COLORS.ink
                          : redCard
                            ? "#9E1B1B"
                            : style.badgeBorder,
                      },
                    ]}
                  >
                    <Text
                      style={[
                        styles.kpiLabel,
                        { color: redCard ? "#9E1B1B" : style.badgeText },
                      ]}
                      numberOfLines={1}
                    >
                      {kpi.label}
                    </Text>
                    <Text
                      style={[
                        styles.kpiValue,
                        { color: redCard ? "#9E1B1B" : ARCHIVAL_COLORS.ink },
                      ]}
                    >
                      {kpi.val}
                      {redCard ? "d" : ""}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            {/* Horizontal Day-by-Day Calendar Heatmap */}
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.dayStrip}
            >
              {resultBundle.response.daily_overview.map((day) => {
                const isSelected = selectedDate === day.local_date;
                const isRed = day.best_verdict === "not_considerable";
                const vStyle = MUHURTA_VERDICT_STYLES[day.best_verdict];
                return (
                  <Pressable
                    key={day.local_date}
                    onPress={() => setSelectedDate(isSelected ? null : day.local_date)}
                    style={[
                      styles.dayTile,
                      isRed
                        ? { backgroundColor: "#9E1B1B", borderColor: "#7C241D" }
                        : { backgroundColor: vStyle.badgeBg, borderColor: vStyle.badgeBorder },
                      isSelected && styles.dayTileSelected,
                    ]}
                  >
                    <Text style={[styles.dayDate, isRed && styles.dayTextLight]}>
                      {formatCompactDay(day.local_date)}
                    </Text>
                    <Text
                      style={[styles.daySub, isRed && styles.dayTextLight]}
                      numberOfLines={1}
                    >
                      {day.vara_name.slice(0, 3)} · {day.nakshatra_name}
                    </Text>
                    <Text
                      style={[
                        styles.dayCount,
                        { color: isRed ? "#FAF7F0" : vStyle.badgeText },
                      ]}
                    >
                      {isRed ? "VARJYA" : `${day.window_count} win`}
                    </Text>
                  </Pressable>
                );
              })}
            </ScrollView>

            {/* Inline Vermilion Varjya Disqualification Card on Red Day Tap */}
            {selectedDayObj && selectedDayRedDetails ? (
              <View style={styles.redDayPanel}>
                <Text style={styles.redDayTitle}>
                  Varjya · {selectedDayObj.local_date} ({selectedDayObj.vara_name})
                </Text>
                <Text style={styles.monoSmall}>{selectedDayRedDetails.panchangaSummary}</Text>
                {selectedDayRedDetails.macroFlags.length > 0 ? (
                  <View style={styles.badgeWrap}>
                    {selectedDayRedDetails.macroFlags.map((f) => (
                      <View key={f} style={styles.redFlagPill}>
                        <Text style={styles.redFlagText}>{f}</Text>
                      </View>
                    ))}
                  </View>
                ) : null}
                {selectedDayRedDetails.headlineReasons.map((reason) => (
                  <Text key={reason} style={styles.crimsonNote}>
                    • {reason}
                  </Text>
                ))}
              </View>
            ) : null}
          </ArchivalCard>

          {/* Auto-Focused Turmeric-Cornered Patrika OR All-Red Vermilion Fallback */}
          <View onLayout={(e) => setPatrikaOffsetY(e.nativeEvent.layout.y)}>
            {activePatrikaSlot ? (
              <NativeSumuhurtamPatrikaCard
                searchRequest={resultBundle.request}
                searchResponse={resultBundle.response}
                slot={activePatrikaSlot}
              />
            ) : (
              <View style={styles.allRedCard}>
                <Text style={styles.redDayTitle}>
                  All Dates Varjya · No Auspicious Sumuhurtam Found
                </Text>
                <Text style={styles.crimsonNote}>
                  Every date from {resultBundle.response.date_range.from_date} to{" "}
                  {resultBundle.response.date_range.to_date} was disqualified. Extend your date
                  range to avoid these blockers:
                </Text>
                {allRedBlockers.map((blocker) => (
                  <Text key={blocker} style={styles.crimsonNote}>
                    • {blocker}
                  </Text>
                ))}
              </View>
            )}
          </View>

          {/* Ranked Window Ledger Cards */}
          <View style={styles.ledgerHeader}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Sumuhurtam Window Ledger</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
              {visibleWindows.length}{" "}
              {visibleWindows.length === 1 ? "Verified Window" : "Verified Windows"}
            </Text>
          </View>

          {visibleWindows.length === 0 ? (
            <ArchivalCard variant="inset">
              <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                No windows match the current filters. Tap a valid date above or toggle Caution /
                Rejected options to inspect excluded slots.
              </Text>
            </ArchivalCard>
          ) : (
            visibleWindows.map((win, idx) => {
              const vStyle = MUHURTA_VERDICT_STYLES[win.verdict];
              const lagnaMeta = getRashiMeta(win.lagna_rashi);
              const d9Meta = getRashiMeta(win.d9_lagna_rashi);
              const boosters = getMobileLayer6Chips(win);
              const isPatrikaActive =
                activePatrikaSlot !== null &&
                activePatrikaSlot.start_utc === win.start_utc &&
                activePatrikaSlot.end_utc === win.end_utc;

              return (
                <ArchivalCard
                  key={`${win.start_utc}-${win.end_utc}`}
                  style={[styles.windowCard, isPatrikaActive && styles.windowCardActive]}
                >
                  <View style={styles.rowBetween}>
                    <Text style={styles.rankText}>
                      #{idx + 1} · {win.local_date} · {win.period === "day" ? "Day" : "Night"} (
                      {formatMuhurtaDuration(win.duration_minutes)})
                    </Text>
                    <View
                      style={[
                        styles.verdictBadge,
                        { backgroundColor: vStyle.badgeBg, borderColor: vStyle.badgeBorder },
                      ]}
                    >
                      <Text style={[styles.verdictText, { color: vStyle.badgeText }]}>
                        {vStyle.shortLabel} · {win.score}
                      </Text>
                    </View>
                  </View>

                  <Text style={styles.windowClock}>{formatMuhurtaLocalTimeRange(win)}</Text>

                  <Text style={styles.monoSmall}>
                    Lagna: {lagnaMeta.english} ({win.lagna_start_deg_in_sign.toFixed(1)}°–
                    {win.lagna_end_deg_in_sign.toFixed(1)}°) · D9: {d9Meta.english} · Panchaka:{" "}
                    {win.panchaka_rahita.label} ({win.panchaka_rahita.remainder})
                  </Text>

                  {(() => {
                    const m6Proofs = summarizeM6AuditProofs(win, {
                      strictness_mode: resultBundle.request.strictness_mode,
                    }).filter(
                      (item) =>
                        item.key !== "strictness_mode" &&
                        item.key !== "agnivasa" &&
                        (item.key !== "lagna_lord" || item.status !== "good"),
                    );
                    if (
                      boosters.length === 0 &&
                      !(win.dosha_bhangas && win.dosha_bhangas.length > 0) &&
                      !(win.bhadra_vasa && win.bhadra_vasa !== "none") &&
                      !win.tarabala_paryaya &&
                      m6Proofs.length === 0
                    ) {
                      return null;
                    }
                    return (
                      <View style={styles.badgeWrap}>
                        {boosters.map((chip) => (
                          <ArchivalBadge key={chip} label={chip} tone="gold" />
                        ))}
                        {formatTarabalaParyayaBadge(win.tarabala_paryaya) ? (
                          <ArchivalBadge
                            label={formatTarabalaParyayaBadge(win.tarabala_paryaya) ?? ""}
                            tone="neutral"
                          />
                        ) : null}
                        {formatBhadraVasaLabel(win.bhadra_vasa) ? (
                          <ArchivalBadge
                            label={formatBhadraVasaLabel(win.bhadra_vasa) ?? ""}
                            tone="gold"
                          />
                        ) : null}
                        {win.dosha_bhangas && win.dosha_bhangas.length > 0 ? (
                          <ArchivalBadge
                            label={`Dosha Bhanga (${win.dosha_bhangas.length})`}
                            tone="sage"
                          />
                        ) : null}
                        {m6Proofs.map((proof) => (
                          <ArchivalBadge
                            key={proof.key}
                            label={`${proof.label}: ${proof.value}`}
                            tone={getMobileM6ProofTone(proof.status)}
                          />
                        ))}
                      </View>
                    );
                  })()}

                  <View style={styles.cardActions}>
                    <ArchivalButton
                      label={isPatrikaActive ? "Active in Patrika" : "View Patrika"}
                      compact
                      variant={isPatrikaActive ? "secondary" : "primary"}
                      onPress={() => handleViewPatrika(win)}
                    />
                    <ArchivalButton
                      label="6-Layer Audit"
                      compact
                      variant="secondary"
                      onPress={() => setAuditSlot(win)}
                    />
                  </View>
                </ArchivalCard>
              );
            })
          )}
        </>
      ) : null}

      {/* Partner 2 Vault Picker Modal */}
      <Modal
        visible={partnerModalOpen}
        animationType="slide"
        presentationStyle="pageSheet"
        onRequestClose={() => setPartnerModalOpen(false)}
      >
        <SafeAreaView style={styles.modalRoot} edges={["top", "bottom", "left", "right"]}>
          <View style={styles.modalHeader}>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Select Partner 2 Profile</Text>
            <Pressable onPress={() => setPartnerModalOpen(false)}>
              <Text style={styles.linkText}>Done</Text>
            </Pressable>
          </View>
          <ScrollView contentContainerStyle={styles.modalBody}>
            <Pressable
              onPress={() => {
                setSecondaryProfileId(null);
                setPartnerModalOpen(false);
              }}
              style={[styles.partnerOption, effectiveSecondaryId === null && styles.partnerOptionActive]}
            >
              <Text style={styles.partnerOptionTitle}>Single Native Only</Text>
              <Text style={styles.monoSmall}>Evaluate primary native compatibility only.</Text>
            </Pressable>

            {partnerCandidates.map((candidate) => {
              const selected = candidate.id === effectiveSecondaryId;
              return (
                <Pressable
                  key={candidate.id}
                  onPress={() => {
                    setSecondaryProfileId(candidate.id);
                    setPartnerModalOpen(false);
                  }}
                  style={[styles.partnerOption, selected && styles.partnerOptionActive]}
                >
                  <Text style={styles.partnerOptionTitle}>{candidate.name}</Text>
                  <Text style={styles.monoSmall}>
                    {candidate.birth_date} · {candidate.birth_time} · {candidate.iana_timezone}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>
        </SafeAreaView>
      </Modal>

      <MuhurtaAuditSheet
        visible={auditSlot !== null}
        slot={auditSlot}
        strictnessMode={resultBundle?.request.strictness_mode}
        onClose={() => setAuditSlot(null)}
      />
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
    gap: ARCHIVAL_SPACING.xs,
  },
  flexOne: {
    flex: 1,
  },
  eventGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  eventTile: {
    flexBasis: "47.5%",
    flexGrow: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: 10,
    paddingVertical: 8,
    gap: 2,
  },
  eventTileActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    borderWidth: 1.5,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  eventHead: {
    flexDirection: "row",
    alignItems: "baseline",
    justifyContent: "space-between",
    gap: 4,
  },
  eventTitle: {
    flex: 1,
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
  },
  eventHouse: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10,
    color: ARCHIVAL_COLORS.gold,
  },
  eventSanskrit: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.crimson,
  },
  dateRow: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  dateField: {
    flex: 1,
  },
  presetRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  presetPill: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  presetText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.ink,
  },
  subBox: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: ARCHIVAL_SPACING.sm,
    gap: 4,
  },
  subLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 12,
    color: ARCHIVAL_COLORS.ink,
  },
  linkText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.crimson,
  },
  locControls: {
    gap: ARCHIVAL_SPACING.xs,
    paddingTop: 4,
  },
  toggleWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  togglePill: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  togglePillActive: {
    borderColor: ARCHIVAL_COLORS.gold,
    backgroundColor: "#FDF6E7",
  },
  togglePillRed: {
    borderColor: "#9E1B1B",
    backgroundColor: "#FAF0EE",
  },
  toggleText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  toggleTextActive: {
    color: ARCHIVAL_COLORS.ink,
  },
  toggleTextRed: {
    color: "#9E1B1B",
  },
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  kpiGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  kpiTile: {
    flexBasis: "47.5%",
    flexGrow: 1,
    borderWidth: 1,
    borderRadius: ARCHIVAL_RADII.sm,
    paddingHorizontal: 10,
    paddingVertical: 8,
    flexDirection: "row",
    alignItems: "baseline",
    justifyContent: "space-between",
  },
  kpiLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 12,
  },
  kpiValue: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 15,
    fontVariant: ["tabular-nums"],
  },
  dayStrip: {
    gap: 8,
    paddingVertical: 2,
  },
  dayTile: {
    width: 116,
    borderWidth: 1,
    borderRadius: ARCHIVAL_RADII.sm,
    padding: 8,
    gap: 3,
  },
  dayTileSelected: {
    borderWidth: 2,
    borderColor: ARCHIVAL_COLORS.ink,
  },
  dayDate: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 12.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  daySub: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  dayCount: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 10.5,
  },
  dayTextLight: {
    color: "#FAF7F0",
  },
  redDayPanel: {
    borderWidth: 1.5,
    borderColor: "#9E1B1B",
    backgroundColor: "#FAF0EE",
    borderRadius: ARCHIVAL_RADII.sm,
    padding: ARCHIVAL_SPACING.sm,
    gap: 5,
  },
  allRedCard: {
    borderWidth: 2,
    borderColor: "#9E1B1B",
    backgroundColor: "#FAF0EE",
    borderRadius: ARCHIVAL_RADII.md,
    padding: ARCHIVAL_SPACING.md,
    gap: 6,
  },
  redDayTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14.5,
    color: "#7C241D",
  },
  redFlagPill: {
    borderWidth: 1,
    borderColor: "#9E1B1B",
    backgroundColor: "#9E1B1B",
    borderRadius: ARCHIVAL_RADII.sm,
    paddingHorizontal: 7,
    paddingVertical: 2,
  },
  redFlagText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10,
    color: "#FAF7F0",
  },
  ledgerHeader: {
    gap: 2,
  },
  windowCard: {
    gap: 6,
  },
  windowCardActive: {
    borderColor: ARCHIVAL_COLORS.gold,
    borderWidth: 1.5,
  },
  rankText: {
    flex: 1,
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.gold,
  },
  verdictBadge: {
    borderWidth: 1,
    borderRadius: ARCHIVAL_RADII.sm,
    paddingHorizontal: 8,
    paddingVertical: 3,
  },
  verdictText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 10.5,
    fontVariant: ["tabular-nums"],
  },
  windowClock: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 19,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  monoSmall: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    lineHeight: 16,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  crimsonNote: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    lineHeight: 17,
    color: "#9E1B1B",
  },
  badgeWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 5,
  },
  cardActions: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    paddingTop: 8,
  },
  modalRoot: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  modalHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: ARCHIVAL_SPACING.sm,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
    backgroundColor: ARCHIVAL_COLORS.surface,
  },
  modalBody: {
    padding: ARCHIVAL_SPACING.md,
    gap: ARCHIVAL_SPACING.sm,
  },
  partnerOption: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
    padding: ARCHIVAL_SPACING.sm,
    gap: 2,
  },
  partnerOptionActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  partnerOptionTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
});
