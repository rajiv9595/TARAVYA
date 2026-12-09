import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import { mapSuggestionToFormFields } from "@taravya/shared/helpers/location-helpers";
import {
  buildDefaultMuhurtaRequest,
  formatMuhurtaDuration,
  formatMuhurtaLocalTimeRange,
  getMuhurtaEventMeta,
  getWindowHighlights,
  MUHURTA_EVENTS_META,
  PRIEST_TIER_STYLES,
  resolveWindowPriestTier,
} from "@taravya/shared/helpers/muhurta-helpers";
import { getRashiMeta } from "@taravya/shared/helpers/vedic-helpers";
import type { LocationSuggestion } from "@taravya/shared/types/locations";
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
  formatMobileTraditionLabel,
  pickBestDefaultMobilePatrikaWindow,
  pickCuratedMobileWindows,
  sortMuhurtaMobileWindows,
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
    mode: "find_best",
    methodology_id: "telugu_amanta_purohita_v1",
  });

  const [searchMode, setSearchMode] = useState<MuhurtaSearchMode>(defaults.mode ?? "find_best");
  const [eventType, setEventType] = useState<MuhurtaEventType>(defaults.event_type);
  const [fromDate, setFromDate] = useState<string>(defaults.from_date);
  const [toDate, setToDate] = useState<string>(defaults.to_date);
  const [secondaryProfileId, setSecondaryProfileId] = useState<string | null>(null);
  const [primaryPartnerRole, setPrimaryPartnerRole] = useState<PrimaryPartnerRole>("bride");
  const [partnerModalOpen, setPartnerModalOpen] = useState(false);

  const [showMoreOptions, setShowMoreOptions] = useState(false);
  const [showLocationPicker, setShowLocationPicker] = useState(false);
  const [cityQuery, setCityQuery] = useState("");
  const [locationOverride, setLocationOverride] = useState<LocationOverride | null>(null);
  const [locatingGps, setLocatingGps] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);

  const [methodologyId, setMethodologyId] = useState<MethodologyId>(
    defaults.methodology_id ?? "telugu_amanta_purohita_v1",
  );
  const [houseEntryType, setHouseEntryType] = useState<HouseEntryType>(
    defaults.house_entry_type ?? "nutan",
  );
  const [doorFacing, setDoorFacing] = useState<DoorFacingDirection | null>(
    defaults.door_facing ?? null,
  );
  const [daytimeOnly, setDaytimeOnly] = useState(false);

  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [resultBundle, setResultBundle] = useState<SearchBundle | null>(null);

  const [showAllTimings, setShowAllTimings] = useState(false);
  const [activePatrikaSlot, setActivePatrikaSlot] = useState<MuhurtaWindowPayload | null>(null);
  const [auditSlot, setAuditSlot] = useState<MuhurtaWindowPayload | null>(null);
  const [patrikaOffsetY, setPatrikaOffsetY] = useState<number>(0);

  const eventMeta = getMuhurtaEventMeta(eventType);
  const effectiveToDate = searchMode === "check_date" ? fromDate.trim() : toDate.trim();
  const dateCheck = validateMuhurtaMobileDateRange(fromDate, effectiveToDate);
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

  const handleSelectEvent = (nextEvent: MuhurtaEventType) => {
    setEventType(nextEvent);
    if (nextEvent === "marriage") {
      setShowMoreOptions(true);
    }
  };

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
    const req = buildDefaultMuhurtaRequest({
      event_type: eventType,
      mode: searchMode,
      from_date: fromDate.trim(),
      to_date: searchMode === "check_date" ? fromDate.trim() : toDate.trim(),
      profile_id: activeProfile?.id ?? null,
      secondary_profile_id: activeProfile ? effectiveSecondaryId : null,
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
      const response = await mobileApi.fetchMuhurtaSearch(req);
      setResultBundle({ request: req, response });
      setActivePatrikaSlot(pickBestDefaultMobilePatrikaWindow(response));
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

  const validWindows = resultBundle
    ? sortMuhurtaMobileWindows(
        resultBundle.response.windows.filter((w) => w.verdict !== "not_considerable"),
        "best_first",
      )
    : [];
  const curatedWindows = resultBundle ? pickCuratedMobileWindows(resultBundle.response) : [];
  const displayedWindows =
    showAllTimings || curatedWindows.length === 0 ? validWindows : curatedWindows;

  const isCheckDateAvoid =
    resultBundle?.response.mode === "check_date" &&
    resultBundle.response.date_verdict === "avoid_date";
  const nearestGoodWindow = resultBundle?.response.nearest_good_window ?? null;
  const avoidReasons = resultBundle?.response.avoid_reasons_plain ?? [];

  return (
    <View style={styles.stack}>
      {/* Controls Card */}
      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Telugu Amanta Sumuhurtam</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Occasion &amp; Date</Text>
          </View>
          {resultBundle ? (
            <ArchivalBadge
              label={
                methodologyId === "telugu_amanta_conservative_v1" ? "Conservative" : "Purohita"
              }
              tone="gold"
            />
          ) : null}
        </View>

        {/* Two-Mode Workflow Switcher */}
        <View style={styles.modeSwitchRow}>
          {(
            [
              { id: "find_best", label: "Find Best" },
              { id: "check_date", label: "Check Date" },
            ] as const
          ).map((tab) => {
            const active = searchMode === tab.id;
            return (
              <Pressable
                key={tab.id}
                onPress={() => setSearchMode(tab.id)}
                accessibilityRole="tab"
                accessibilityState={{ selected: active }}
                style={[styles.modeTab, active && styles.modeTabActive]}
              >
                <Text style={[styles.modeTabText, active && styles.modeTabTextActive]}>
                  {tab.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {/* Control 1 · 7-Event Grid */}
        <View style={styles.eventGrid}>
          {MUHURTA_EVENTS_META.map((item) => {
            const active = item.event_type === eventType;
            return (
              <Pressable
                key={item.event_type}
                onPress={() => handleSelectEvent(item.event_type)}
                style={[styles.eventTile, active && styles.eventTileActive]}
              >
                <Text style={styles.eventTitle} numberOfLines={1}>
                  {item.short_label}
                </Text>
                <Text style={styles.eventSanskrit} numberOfLines={1}>
                  {item.sanskrit_name}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {/* Control 2 · Date Inputs (YYYY-MM-DD) */}
        {searchMode === "find_best" ? (
          <>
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
          </>
        ) : (
          <View style={styles.dateCheckWrap}>
            <ArchivalInput
              label="Target Date to Verify"
              value={fromDate}
              onChangeText={(next) => {
                setFromDate(next);
                setToDate(next);
              }}
              placeholder="YYYY-MM-DD"
              mono
            />
            <Text style={styles.monoSmall}>
              Checks Panchangam, Tarabala &amp; Lagna for this day and automatically finds the
              nearest good timing if unsuitable.
            </Text>
          </View>
        )}

        {!dateCheck.ok ? <Text style={styles.crimsonNote}>{dateCheck.message}</Text> : null}

        {/* More Options Toggle */}
        <Pressable
          onPress={() => setShowMoreOptions((prev) => !prev)}
          style={styles.moreOptionsBtn}
        >
          <Text style={styles.moreOptionsText}>
            {showMoreOptions ? "▾ Hide More Options" : "▸ More Options (Partner, City, Tradition)"}
          </Text>
        </Pressable>

        {showMoreOptions ? (
          <View style={styles.moreOptionsDrawer}>
            {/* Partner 2 Selector */}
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

            {/* Ceremony Location */}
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
              <View style={styles.subBox}>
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

            {/* Tradition Profile & Daytime Only */}
            <View style={styles.subBox}>
              <Text style={styles.subLabel}>Tradition Profile</Text>
              <View style={styles.toggleWrap}>
                {(
                  [
                    {
                      id: "telugu_amanta_purohita_v1",
                      label: "Telugu Amanta Purohita (Default)",
                    },
                    {
                      id: "telugu_amanta_conservative_v1",
                      label: "Conservative Telugu Family Custom",
                    },
                  ] as const
                ).map((profOpt) => {
                  const active = methodologyId === profOpt.id;
                  return (
                    <Pressable
                      key={profOpt.id}
                      onPress={() => setMethodologyId(profOpt.id)}
                      style={[styles.togglePill, active && styles.togglePillActive]}
                    >
                      <Text style={[styles.toggleText, active && styles.toggleTextActive]}>
                        {active ? `✓ ${profOpt.label}` : profOpt.label}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>

              <View style={styles.toggleWrap}>
                <Pressable
                  onPress={() => setDaytimeOnly((prev) => !prev)}
                  style={[styles.togglePill, daytimeOnly && styles.togglePillActive]}
                >
                  <Text style={[styles.toggleText, daytimeOnly && styles.toggleTextActive]}>
                    {daytimeOnly ? "✓ Daytime Only (Sunrise–Sunset)" : "Daytime Only (Sunrise–Sunset)"}
                  </Text>
                </Pressable>
              </View>
            </View>
          </View>
        ) : null}

        {/* Control 3 · Primary CTA */}
        <ArchivalButton
          label={
            isSearching
              ? searchMode === "check_date"
                ? "Checking Date…"
                : "Finding Muhurtam…"
              : searchMode === "check_date"
                ? "Check This Date"
                : "Find Muhurtam"
          }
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
            {searchMode === "check_date"
              ? "Verifying date & scanning nearest auspicious dates…"
              : "Evaluating Panchangam, Tarabala, Chandrabala & Lagna…"}
          </Text>
        </ArchivalCard>
      ) : null}

      {!isSearching && !resultBundle && !searchError ? (
        <ArchivalCard variant="inset" style={styles.cardGap}>
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Ready</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
            {searchMode === "check_date" ? "Check Your Selected Date" : "Select Occasion & Dates"}
          </Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Tap {searchMode === "check_date" ? "Check This Date" : "Find Muhurtam"} to reveal calm
            Uttama &amp; Shubha timings and your multi-script Turmeric-Cornered Sumuhurtam Patrika.
          </Text>
        </ArchivalCard>
      ) : null}

      {/* Search Results */}
      {resultBundle ? (
        <>
          {/* Check-Date Calm Result Banner */}
          {resultBundle.response.mode === "check_date" ? (
            <View
              style={isCheckDateAvoid ? styles.checkAvoidCard : styles.checkGoodCard}
            >
              <Text style={isCheckDateAvoid ? styles.checkAvoidEyebrow : styles.checkGoodEyebrow}>
                {isCheckDateAvoid ? "Date Check · Not Recommended" : "Date Check · Auspicious Date"}
              </Text>
              <Text style={styles.checkHeadline}>
                {isCheckDateAvoid
                  ? `${resultBundle.response.date_range.from_date} is not suitable`
                  : `${resultBundle.response.date_range.from_date} holds ${validWindows.length} approved ${validWindows.length === 1 ? "timing" : "timings"}`}
              </Text>

              {isCheckDateAvoid && avoidReasons.length > 0
                ? avoidReasons.map((reason) => (
                    <Text key={reason} style={styles.crimsonNote}>
                      • {reason}
                    </Text>
                  ))
                : null}

              {isCheckDateAvoid && nearestGoodWindow ? (
                <View style={styles.nearestCard}>
                  <View style={styles.rowBetween}>
                    <View style={styles.flexOne}>
                      <Text style={styles.nearestEyebrow}>Nearest Good Date Found</Text>
                      <Text style={styles.nearestClock}>
                        {nearestGoodWindow.local_date} ·{" "}
                        {formatMuhurtaLocalTimeRange(nearestGoodWindow)}
                      </Text>
                    </View>
                    <View
                      style={[
                        styles.tierBadge,
                        {
                          backgroundColor:
                            PRIEST_TIER_STYLES[resolveWindowPriestTier(nearestGoodWindow)].badgeBg,
                          borderColor:
                            PRIEST_TIER_STYLES[resolveWindowPriestTier(nearestGoodWindow)].badgeBorder,
                        },
                      ]}
                    >
                      <Text
                        style={[
                          styles.tierBadgeText,
                          {
                            color:
                              PRIEST_TIER_STYLES[resolveWindowPriestTier(nearestGoodWindow)]
                                .badgeText,
                          },
                        ]}
                      >
                        {PRIEST_TIER_STYLES[resolveWindowPriestTier(nearestGoodWindow)].shortLabel}
                      </Text>
                    </View>
                  </View>

                  <Text style={styles.monoSmall}>
                    Rising Lagna: {getRashiMeta(nearestGoodWindow.lagna_rashi).sanskrit} (
                    {getRashiMeta(nearestGoodWindow.lagna_rashi).english}) ·{" "}
                    {formatMuhurtaDuration(nearestGoodWindow.duration_minutes)}
                  </Text>

                  <ArchivalButton
                    label="View Nearest Good Date"
                    compact
                    onPress={() => handleViewPatrika(nearestGoodWindow)}
                  />
                </View>
              ) : null}
            </View>
          ) : null}

          {/* Auto-Focused Turmeric-Cornered Patrika OR Calm Empty Range Notice */}
          <View onLayout={(e) => setPatrikaOffsetY(e.nativeEvent.layout.y)}>
            {activePatrikaSlot ? (
              <NativeSumuhurtamPatrikaCard
                searchRequest={resultBundle.request}
                searchResponse={resultBundle.response}
                slot={activePatrikaSlot}
              />
            ) : !isCheckDateAvoid ? (
              <View style={styles.checkAvoidCard}>
                <Text style={styles.checkAvoidEyebrow}>No Auspicious Windows Found</Text>
                <Text style={styles.checkHeadline}>
                  No Valid Sumuhurtam Between {resultBundle.response.date_range.from_date} and{" "}
                  {resultBundle.response.date_range.to_date}
                </Text>
                {avoidReasons.length > 0 ? (
                  avoidReasons.map((reason) => (
                    <Text key={reason} style={styles.crimsonNote}>
                      • {reason}
                    </Text>
                  ))
                ) : (
                  <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                    Try expanding to Next 30 Days to discover Uttama and Shubha windows.
                  </Text>
                )}
              </View>
            ) : null}
          </View>

          {/* Curated Recommended Timings & Expandable Valid List */}
          {validWindows.length > 0 ? (
            <>
              <View style={styles.ledgerHeader}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                      {formatMobileTraditionLabel(resultBundle.response.methodology_id)}
                    </Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      {showAllTimings
                        ? `All ${validWindows.length} Valid Timings`
                        : `Top ${displayedWindows.length} Recommended`}
                    </Text>
                  </View>
                  {validWindows.length > curatedWindows.length && curatedWindows.length > 0 ? (
                    <Pressable onPress={() => setShowAllTimings((prev) => !prev)}>
                      <Text style={styles.linkText}>
                        {showAllTimings
                          ? `Top ${curatedWindows.length}`
                          : `Show all (${validWindows.length})`}
                      </Text>
                    </Pressable>
                  ) : null}
                </View>
              </View>

              {displayedWindows.map((win, idx) => {
                const priestTier = resolveWindowPriestTier(win);
                const tierStyle = PRIEST_TIER_STYLES[priestTier];
                const lagnaMeta = getRashiMeta(win.lagna_rashi);
                const highlights = getWindowHighlights(win);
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
                        #{idx + 1} · {win.local_date} · {win.period === "day" ? "Daytime" : "Night"} (
                        {formatMuhurtaDuration(win.duration_minutes)})
                      </Text>
                      <View
                        style={[
                          styles.tierBadge,
                          {
                            backgroundColor: tierStyle.badgeBg,
                            borderColor: tierStyle.badgeBorder,
                          },
                        ]}
                      >
                        <Text style={[styles.tierBadgeText, { color: tierStyle.badgeText }]}>
                          {tierStyle.shortLabel}
                        </Text>
                      </View>
                    </View>

                    <Text style={styles.windowClock}>{formatMuhurtaLocalTimeRange(win)}</Text>

                    <Text style={styles.lagnaLine}>
                      Lagna: {lagnaMeta.sanskrit} ({lagnaMeta.english})
                    </Text>

                    {highlights.length > 0 ? (
                      <View style={styles.highlightList}>
                        {highlights.slice(0, 4).map((hl) => (
                          <Text key={hl} style={styles.highlightText}>
                            · {hl}
                          </Text>
                        ))}
                      </View>
                    ) : null}

                    <View style={styles.cardActions}>
                      <ArchivalButton
                        label={isPatrikaActive ? "Active in Patrika" : "View Patrika"}
                        compact
                        variant={isPatrikaActive ? "secondary" : "primary"}
                        onPress={() => handleViewPatrika(win)}
                      />
                      <ArchivalButton
                        label="Astrologer Details"
                        compact
                        variant="secondary"
                        onPress={() => setAuditSlot(win)}
                      />
                    </View>
                  </ArchivalCard>
                );
              })}
            </>
          ) : null}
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
        methodologyStamp={resultBundle?.response.methodology_stamp}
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
    minWidth: 0,
  },
  modeSwitchRow: {
    flexDirection: "row",
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: 3,
    gap: 4,
  },
  modeTab: {
    flex: 1,
    paddingVertical: 8,
    borderRadius: ARCHIVAL_RADII.sm,
    alignItems: "center",
  },
  modeTabActive: {
    backgroundColor: ARCHIVAL_COLORS.crimson,
  },
  modeTabText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  modeTabTextActive: {
    color: ARCHIVAL_COLORS.surface,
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
  eventTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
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
  dateCheckWrap: {
    gap: 6,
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
  moreOptionsBtn: {
    paddingVertical: 4,
  },
  moreOptionsText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  moreOptionsDrawer: {
    gap: ARCHIVAL_SPACING.sm,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    paddingTop: ARCHIVAL_SPACING.sm,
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
  toggleText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  toggleTextActive: {
    color: ARCHIVAL_COLORS.ink,
  },
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  checkAvoidCard: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.gold,
    backgroundColor: "#FAF0EE",
    borderRadius: ARCHIVAL_RADII.md,
    padding: ARCHIVAL_SPACING.md,
    gap: 6,
  },
  checkGoodCard: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.gold,
    backgroundColor: "#EDF6F0",
    borderRadius: ARCHIVAL_RADII.md,
    padding: ARCHIVAL_SPACING.md,
    gap: 6,
  },
  checkAvoidEyebrow: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10.5,
    textTransform: "uppercase",
    letterSpacing: 0.8,
    color: ARCHIVAL_COLORS.crimson,
  },
  checkGoodEyebrow: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10.5,
    textTransform: "uppercase",
    letterSpacing: 0.8,
    color: "#1F6E4A",
  },
  checkHeadline: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 16,
    color: ARCHIVAL_COLORS.ink,
  },
  nearestCard: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.gold,
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderRadius: ARCHIVAL_RADII.sm,
    padding: ARCHIVAL_SPACING.sm,
    gap: 6,
    marginTop: 4,
  },
  nearestEyebrow: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.gold,
  },
  nearestClock: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 14,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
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
  tierBadge: {
    borderWidth: 1,
    borderRadius: ARCHIVAL_RADII.sm,
    paddingHorizontal: 8,
    paddingVertical: 3,
  },
  tierBadgeText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 10.5,
    textTransform: "uppercase",
  },
  windowClock: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 19,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  lagnaLine: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifMedium,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
  },
  highlightList: {
    gap: 3,
    paddingTop: 2,
  },
  highlightText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12.5,
    lineHeight: 17,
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
