"use client";

import { useState } from "react";
import { LocationAutocompleteInput } from "@/components/workspace/shared/LocationAutocompleteInput";
import { mapSuggestionToFormFields } from "@/lib/location-helpers";
import {
  getMuhurtaEventMeta,
  MUHURTA_EVENTS_META,
} from "@/lib/muhurta-helpers";
import {
  computePresetToDate,
  validateMuhurtaDateRange,
} from "@/lib/muhurta-ui-helpers";
import { SIDEREAL_AYANAMSA_OPTIONS } from "@/lib/vedic-helpers";
import type {
  DoorFacingDirection,
  HouseEntryType,
  MethodologyId,
  MuhurtaEventType,
  MuhurtaSearchMode,
  PrimaryPartnerRole,
} from "@/types/muhurta";
import type { ProfileResponse } from "@/types/taravya";
import type { AyanamsaOption } from "@/types/vedic";

export interface LocationOverrideState {
  placeName: string;
  latitude: number;
  longitude: number;
  ianaTimezone: string;
}

interface MuhurtaSearchControlsProps {
  profiles: readonly ProfileResponse[];
  activeProfile: ProfileResponse | null;
  searchMode: MuhurtaSearchMode;
  eventType: MuhurtaEventType;
  fromDate: string;
  toDate: string;
  secondaryProfileId: string | null;
  primaryPartnerRole: PrimaryPartnerRole;
  methodologyId: MethodologyId;
  ayanamsa: AyanamsaOption;
  houseEntryType: HouseEntryType;
  doorFacing: DoorFacingDirection | null;
  daytimeOnly: boolean;
  locationOverride: LocationOverrideState | null;
  isSearching: boolean;
  onChangeSearchMode: (next: MuhurtaSearchMode) => void;
  onChangeEventType: (next: MuhurtaEventType) => void;
  onChangeDateRange: (nextFrom: string, nextTo: string) => void;
  onChangeSecondaryProfileId: (nextId: string | null) => void;
  onChangePrimaryPartnerRole: (next: PrimaryPartnerRole) => void;
  onChangeMethodologyId: (next: MethodologyId) => void;
  onChangeAyanamsa: (next: AyanamsaOption) => void;
  onChangeHouseEntryType: (next: HouseEntryType) => void;
  onChangeDoorFacing: (next: DoorFacingDirection | null) => void;
  onChangeDaytimeOnly: (next: boolean) => void;
  onChangeLocationOverride: (next: LocationOverrideState | null) => void;
  onSubmitSearch: () => void;
}

const DATE_PRESETS: readonly { label: string; days: number }[] = [
  { label: "Next 7 Days", days: 7 },
  { label: "Next 15 Days", days: 15 },
  { label: "Next 30 Days", days: 30 },
];

export function MuhurtaSearchControls({
  profiles,
  activeProfile,
  searchMode,
  eventType,
  fromDate,
  toDate,
  secondaryProfileId,
  primaryPartnerRole,
  methodologyId,
  ayanamsa,
  houseEntryType,
  doorFacing,
  daytimeOnly,
  locationOverride,
  isSearching,
  onChangeSearchMode,
  onChangeEventType,
  onChangeDateRange,
  onChangeSecondaryProfileId,
  onChangePrimaryPartnerRole,
  onChangeMethodologyId,
  onChangeAyanamsa,
  onChangeHouseEntryType,
  onChangeDoorFacing,
  onChangeDaytimeOnly,
  onChangeLocationOverride,
  onSubmitSearch,
}: MuhurtaSearchControlsProps) {
  const [cityQuery, setCityQuery] = useState<string>(locationOverride?.placeName ?? "");
  const [showCityOverrideInput, setShowCityOverrideInput] = useState<boolean>(
    Boolean(locationOverride),
  );
  const [showMoreOptions, setShowMoreOptions] = useState<boolean>(eventType === "marriage");

  const selectedEventMeta = getMuhurtaEventMeta(eventType);
  const effectiveToDate = searchMode === "check_date" ? fromDate : toDate;
  const dateValidation = validateMuhurtaDateRange(fromDate, effectiveToDate);
  const partnerCandidates = profiles.filter((p) => p.id !== activeProfile?.id);
  const hasCoordinates = Boolean(activeProfile || locationOverride);
  const canSubmit = !isSearching && dateValidation.ok && hasCoordinates;

  const showPartnerField =
    eventType === "marriage" ||
    (selectedEventMeta.supports_secondary_partner && partnerCandidates.length > 0);

  const handleSelectEvent = (nextEvent: MuhurtaEventType) => {
    onChangeEventType(nextEvent);
    if (nextEvent === "marriage") {
      setShowMoreOptions(true);
    }
  };

  return (
    <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-5">
      {/* Two-Tab Workspace Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#D8CFC0] pb-3">
        <div>
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
            Sumuhurtam · Telugu Amanta Panchangam
          </p>
          <h2 className="font-serif text-[19px] font-semibold text-[#1E1B18]">
            Choose Occasion &amp; {searchMode === "check_date" ? "Date to Verify" : "Date Window"}
          </h2>
        </div>

        <div
          role="tablist"
          aria-label="Sumuhurtam workflow mode"
          className="inline-flex border border-[#D8CFC0] bg-[#F5F0E6] p-0.5 rounded-[3px]"
        >
          {(
            [
              { id: "find_best", label: "Find Best Muhurtam" },
              { id: "check_date", label: "Check My Date" },
            ] as const
          ).map((tab) => {
            const active = searchMode === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => onChangeSearchMode(tab.id)}
                className={`px-3.5 py-1.5 text-[12px] font-medium rounded-[2px] cursor-pointer transition-colors ${
                  active
                    ? "bg-[#7C241D] text-[#FAF7F0] font-semibold"
                    : "text-[#5C5449] hover:text-[#1E1B18]"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Control 1 · 7-Event Archival Selector Grid */}
      <div className="space-y-2">
        <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
          1 · Occasion (Samskara / Karma)
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          {MUHURTA_EVENTS_META.map((meta) => {
            const active = meta.event_type === eventType;
            return (
              <button
                key={meta.event_type}
                type="button"
                onClick={() => handleSelectEvent(meta.event_type)}
                aria-pressed={active}
                className={`text-left p-3 rounded-[3px] border transition-colors cursor-pointer flex flex-col justify-between gap-1 ${
                  active
                    ? "bg-[#F5F0E6] border-[#9A6B26] border-l-4 border-l-[#7C241D]"
                    : "bg-[#FAF7F0] border-[#D8CFC0] hover:bg-[#F5F0E6]/60 hover:border-[#9A6B26]/60"
                }`}
              >
                <div className="space-y-0.5">
                  <div className="font-serif text-[14px] font-semibold text-[#1E1B18]">
                    {meta.short_label}
                  </div>
                  <div className="font-serif text-[12px] italic text-[#7C241D]">
                    {meta.sanskrit_name}
                  </div>
                </div>
                <p className="text-[11px] leading-snug text-[#5C5449] line-clamp-2">
                  {meta.description}
                </p>
              </button>
            );
          })}
        </div>
      </div>

      {/* Control 2 + 3 · Date Picker & Primary CTA */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4 border-t border-[#D8CFC0] pt-4">
        {searchMode === "find_best" ? (
          <div className="flex-1 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                2 · Search Window (1–60 Days)
              </span>
              {dateValidation.ok ? (
                <span className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                  {dateValidation.totalDays}{" "}
                  {dateValidation.totalDays === 1 ? "day" : "days"}
                </span>
              ) : (
                <span className="font-mono text-[11px] text-[#7C241D]">
                  {dateValidation.message}
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-end gap-3">
              <label className="block space-y-1 min-w-[155px]">
                <span className="text-[11px] font-medium text-[#5C5449]">From Date</span>
                <input
                  type="date"
                  value={fromDate}
                  onChange={(e) => onChangeDateRange(e.target.value, toDate)}
                  className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px] tabular-nums focus:border-[#7C241D] focus:outline-none"
                />
              </label>
              <label className="block space-y-1 min-w-[155px]">
                <span className="text-[11px] font-medium text-[#5C5449]">To Date</span>
                <input
                  type="date"
                  value={toDate}
                  onChange={(e) => onChangeDateRange(fromDate, e.target.value)}
                  className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px] tabular-nums focus:border-[#7C241D] focus:outline-none"
                />
              </label>
              <div className="flex flex-wrap gap-1.5">
                {DATE_PRESETS.map((preset) => (
                  <button
                    key={preset.days}
                    type="button"
                    onClick={() =>
                      onChangeDateRange(fromDate, computePresetToDate(fromDate, preset.days))
                    }
                    className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[11px] text-[#1E1B18] rounded-[2px] hover:border-[#9A6B26] cursor-pointer"
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="flex-1 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                2 · Specific Date to Verify
              </span>
              {!dateValidation.ok && (
                <span className="font-mono text-[11px] text-[#7C241D]">
                  {dateValidation.message}
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="block space-y-1 min-w-[190px]">
                <span className="text-[11px] font-medium text-[#5C5449]">Target Date</span>
                <input
                  type="date"
                  value={fromDate}
                  onChange={(e) => onChangeDateRange(e.target.value, e.target.value)}
                  className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px] tabular-nums focus:border-[#7C241D] focus:outline-none"
                />
              </label>
              <p className="text-[12px] text-[#5C5449] max-w-md pt-4">
                Checks classical auspiciousness for this date and automatically finds the nearest good timing if unsuitable.
              </p>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => setShowMoreOptions((prev) => !prev)}
            aria-expanded={showMoreOptions}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-3.5 py-2 text-[12px] font-medium text-[#5C5449] rounded-[2px] hover:border-[#9A6B26] hover:text-[#1E1B18] cursor-pointer"
          >
            {showMoreOptions ? "Hide Options" : "More Options"}
          </button>

          <button
            type="button"
            onClick={onSubmitSearch}
            disabled={!canSubmit}
            className="border border-[#7C241D] bg-[#7C241D] px-6 py-2 text-[13px] font-semibold text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          >
            {isSearching
              ? searchMode === "check_date"
                ? "Checking Date..."
                : "Finding Muhurtam..."
              : searchMode === "check_date"
                ? "Check This Date"
                : "Find Muhurtam"}
          </button>
        </div>
      </div>

      {/* Collapsible More Options Drawer */}
      {showMoreOptions && (
        <div className="border-t border-[#D8CFC0] pt-4 space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Native & Optional Partner 2 */}
            <div className="lg:col-span-5 space-y-2.5">
              <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                Native &amp; Partner (Janma Rashi / Nakshatra)
              </div>
              <div className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 rounded-[2px] text-[12px] space-y-0.5">
                {activeProfile ? (
                  <>
                    <div className="font-serif font-semibold text-[#1E1B18] truncate">
                      Primary: {activeProfile.name}
                    </div>
                    <div className="font-mono text-[11px] text-[#5C5449] tabular-nums truncate">
                      {activeProfile.place_name ??
                        `${activeProfile.latitude.toFixed(2)}, ${activeProfile.longitude.toFixed(2)}`}{" "}
                      · {activeProfile.iana_timezone}
                    </div>
                  </>
                ) : (
                  <div className="text-[#5C5449]">
                    No active Birth Profile selected — choose a city on the right.
                  </div>
                )}
              </div>

              {showPartnerField && (
                <div className="space-y-2">
                  {eventType === "marriage" && (
                    <div className="space-y-1">
                      <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449] block">
                        Primary Profile Role (Bala Traya)
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {(
                          [
                            { id: "bride", label: "Bride (Guru Bala)" },
                            { id: "groom", label: "Groom (Surya Bala)" },
                          ] as const
                        ).map((roleOpt) => {
                          const selected = primaryPartnerRole === roleOpt.id;
                          return (
                            <button
                              key={roleOpt.id}
                              type="button"
                              onClick={() => onChangePrimaryPartnerRole(roleOpt.id)}
                              aria-pressed={selected}
                              className={`border px-2.5 py-1 font-mono text-[11px] rounded-[2px] cursor-pointer ${
                                selected
                                  ? "border-[#7C241D] bg-[#F5F0E6] text-[#7C241D] font-semibold"
                                  : "border-[#D8CFC0] bg-[#FAF7F0] text-[#5C5449] hover:border-[#9A6B26]"
                              }`}
                            >
                              {roleOpt.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  <label className="block space-y-1">
                    <span className="text-[11px] font-medium text-[#7C241D]">
                      {eventType === "marriage"
                        ? `Partner 2 · ${primaryPartnerRole === "bride" ? "Groom" : "Bride"} (Optional)`
                        : "Secondary Co-Participant (Optional)"}
                    </span>
                    <select
                      value={secondaryProfileId ?? ""}
                      onChange={(e) =>
                        onChangeSecondaryProfileId(e.target.value ? e.target.value : null)
                      }
                      className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
                    >
                      <option value="">Single Native Only</option>
                      {partnerCandidates.map((candidate) => (
                        <option key={candidate.id} value={candidate.id}>
                          {candidate.name} ({candidate.birth_date})
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              )}
            </div>

            {/* Location Override */}
            <div className="lg:col-span-4 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                  Ceremony Place (Desha)
                </span>
                {locationOverride ? (
                  <button
                    type="button"
                    onClick={() => {
                      onChangeLocationOverride(null);
                      setCityQuery("");
                      setShowCityOverrideInput(false);
                    }}
                    className="font-mono text-[10px] text-[#7C241D] underline cursor-pointer"
                  >
                    Revert to Profile City
                  </button>
                ) : (
                  activeProfile && (
                    <button
                      type="button"
                      onClick={() => setShowCityOverrideInput((prev) => !prev)}
                      className="font-mono text-[10px] text-[#9A6B26] underline cursor-pointer"
                    >
                      {showCityOverrideInput ? "Hide City Search" : "Override City"}
                    </button>
                  )
                )}
              </div>

              {(showCityOverrideInput || !activeProfile) && (
                <LocationAutocompleteInput
                  id="muhurta-city-override"
                  label={activeProfile ? "Ceremony City Override" : "Ceremony City"}
                  placeholder="e.g., Hyderabad, Vijayawada, Mumbai..."
                  value={cityQuery}
                  onValueChange={setCityQuery}
                  compact
                  onResolved={(suggestion) => {
                    const mapped = mapSuggestionToFormFields(suggestion);
                    setCityQuery(mapped.place_name);
                    onChangeLocationOverride({
                      placeName: mapped.place_name,
                      latitude: suggestion.latitude,
                      longitude: suggestion.longitude,
                      ianaTimezone: mapped.iana_timezone,
                    });
                  }}
                />
              )}

              {locationOverride ? (
                <div className="border border-[#9A6B26]/50 bg-[#F5F0E6] px-2.5 py-1.5 rounded-[2px] text-[11px] font-mono text-[#1E1B18] tabular-nums">
                  <div className="font-sans font-medium truncate">
                    {locationOverride.placeName}
                  </div>
                  <div className="text-[#5C5449]">
                    {locationOverride.latitude.toFixed(4)}, {locationOverride.longitude.toFixed(4)}{" "}
                    · {locationOverride.ianaTimezone}
                  </div>
                </div>
              ) : (
                activeProfile &&
                !showCityOverrideInput && (
                  <div className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-2 rounded-[2px] text-[12px] text-[#5C5449]">
                    Using birth profile city ({activeProfile.place_name ?? "Saved Coordinates"}).
                  </div>
                )
              )}
            </div>

            {/* Tradition, Ayanamsa & Daytime Only */}
            <div className="lg:col-span-3 space-y-2.5">
              <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                Tradition &amp; Panchangam
              </div>
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-[#5C5449]">Tradition Profile</span>
                <select
                  value={methodologyId}
                  onChange={(e) => onChangeMethodologyId(e.target.value as MethodologyId)}
                  className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 font-mono text-[11px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
                >
                  <option value="telugu_amanta_purohita_v1">
                    Telugu Amanta Purohita (Default)
                  </option>
                  <option value="telugu_amanta_conservative_v1">
                    Conservative Telugu Family Custom
                  </option>
                </select>
              </label>

              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-[#5C5449]">Ayanamsa</span>
                <select
                  value={ayanamsa}
                  onChange={(e) => onChangeAyanamsa(e.target.value as AyanamsaOption)}
                  className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 font-mono text-[11px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
                >
                  {SIDEREAL_AYANAMSA_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="inline-flex items-center gap-2 text-[12px] text-[#1E1B18] cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={daytimeOnly}
                  onChange={(e) => onChangeDaytimeOnly(e.target.checked)}
                  className="accent-[#7C241D]"
                />
                <span>Daytime Only (Sunrise–Sunset)</span>
              </label>
            </div>
          </div>

          {/* Griha Pravesh Classical Entry & Vastu Door Facing Options */}
          {eventType === "griha_pravesh" && (
            <div className="border-t border-[#D8CFC0] pt-3 grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                  Griha Pravesh Entry Type (Kalasha Chakra)
                </div>
                <div className="flex flex-wrap gap-2">
                  {(
                    [
                      { id: "nutan", label: "Nutan (New Home)" },
                      { id: "jeerna", label: "Jeerna (Renovation)" },
                    ] as const
                  ).map((entryOpt) => (
                    <button
                      key={entryOpt.id}
                      type="button"
                      onClick={() => onChangeHouseEntryType(entryOpt.id)}
                      aria-pressed={houseEntryType === entryOpt.id}
                      className={`border px-2.5 py-1 font-mono text-[11px] rounded-[2px] cursor-pointer ${
                        houseEntryType === entryOpt.id
                          ? "border-[#7C241D] bg-[#F5F0E6] text-[#1E1B18] font-semibold"
                          : "border-[#D8CFC0] bg-[#FAF7F0] text-[#5C5449] hover:border-[#9A6B26]"
                      }`}
                    >
                      {entryOpt.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="block space-y-1">
                  <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449] block">
                    Main Door Facing (Vastu Lagna Alignment)
                  </span>
                  <select
                    value={doorFacing ?? ""}
                    onChange={(e) =>
                      onChangeDoorFacing(
                        e.target.value ? (e.target.value as DoorFacingDirection) : null,
                      )
                    }
                    className="w-full sm:w-auto min-w-[210px] border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 font-mono text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
                  >
                    <option value="">Any / Unspecified</option>
                    <option value="east">East (Purva — Aries/Leo/Sag)</option>
                    <option value="south">South (Dakshina — Taurus/Virgo/Cap)</option>
                    <option value="west">West (Paschima — Gemini/Libra/Aq)</option>
                    <option value="north">North (Uttara — Dual Signs)</option>
                  </select>
                </label>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
