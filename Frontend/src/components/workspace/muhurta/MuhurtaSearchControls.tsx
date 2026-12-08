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
  MuhurtaEventType,
  MuhurtaStrictnessMode,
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
  eventType: MuhurtaEventType;
  fromDate: string;
  toDate: string;
  secondaryProfileId: string | null;
  primaryPartnerRole: PrimaryPartnerRole;
  ayanamsa: AyanamsaOption;
  strictnessMode: MuhurtaStrictnessMode;
  houseEntryType: HouseEntryType;
  doorFacing: DoorFacingDirection | null;
  daytimeOnly: boolean;
  includeCautionWindows: boolean;
  showRejectedWindows: boolean;
  locationOverride: LocationOverrideState | null;
  isSearching: boolean;
  onChangeEventType: (next: MuhurtaEventType) => void;
  onChangeDateRange: (nextFrom: string, nextTo: string) => void;
  onChangeSecondaryProfileId: (nextId: string | null) => void;
  onChangePrimaryPartnerRole: (next: PrimaryPartnerRole) => void;
  onChangeAyanamsa: (next: AyanamsaOption) => void;
  onChangeStrictnessMode: (next: MuhurtaStrictnessMode) => void;
  onChangeHouseEntryType: (next: HouseEntryType) => void;
  onChangeDoorFacing: (next: DoorFacingDirection | null) => void;
  onChangeDaytimeOnly: (next: boolean) => void;
  onChangeIncludeCautionWindows: (next: boolean) => void;
  onChangeShowRejectedWindows: (next: boolean) => void;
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
  eventType,
  fromDate,
  toDate,
  secondaryProfileId,
  primaryPartnerRole,
  ayanamsa,
  strictnessMode,
  houseEntryType,
  doorFacing,
  daytimeOnly,
  includeCautionWindows,
  showRejectedWindows,
  locationOverride,
  isSearching,
  onChangeEventType,
  onChangeDateRange,
  onChangeSecondaryProfileId,
  onChangePrimaryPartnerRole,
  onChangeAyanamsa,
  onChangeStrictnessMode,
  onChangeHouseEntryType,
  onChangeDoorFacing,
  onChangeDaytimeOnly,
  onChangeIncludeCautionWindows,
  onChangeShowRejectedWindows,
  onChangeLocationOverride,
  onSubmitSearch,
}: MuhurtaSearchControlsProps) {
  const [cityQuery, setCityQuery] = useState<string>(locationOverride?.placeName ?? "");
  const [showCityOverrideInput, setShowCityOverrideInput] = useState<boolean>(
    Boolean(locationOverride),
  );

  const selectedEventMeta = getMuhurtaEventMeta(eventType);
  const dateValidation = validateMuhurtaDateRange(fromDate, toDate);
  const partnerCandidates = profiles.filter((p) => p.id !== activeProfile?.id);
  const hasCoordinates = Boolean(activeProfile || locationOverride);
  const canSubmit = !isSearching && dateValidation.ok && hasCoordinates;

  const showPartnerField =
    eventType === "marriage" ||
    (selectedEventMeta.supports_secondary_partner && partnerCandidates.length > 0);

  return (
    <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-5">
      {/* Header strip */}
      <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-[#D8CFC0] pb-3">
        <div>
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
            Muhurta Shastra · 6-Layer Electional Parameters
          </p>
          <h2 className="font-serif text-[19px] font-semibold text-[#1E1B18]">
            Select Occasion, Dates &amp; Native Anchors
          </h2>
        </div>
        {dateValidation.ok ? (
          <span className="font-mono text-[11px] text-[#5C5449] tabular-nums">
            Scan Window: {dateValidation.totalDays}{" "}
            {dateValidation.totalDays === 1 ? "day" : "days"}
          </span>
        ) : (
          <span className="font-mono text-[11px] text-[#7C241D]">
            {dateValidation.message}
          </span>
        )}
      </div>

      {/* 7-Event Archival Selector Grid */}
      <div className="space-y-2">
        <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
          1 · Auspicious Event Category (Karma / Samskara)
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          {MUHURTA_EVENTS_META.map((meta) => {
            const active = meta.event_type === eventType;
            return (
              <button
                key={meta.event_type}
                type="button"
                onClick={() => onChangeEventType(meta.event_type)}
                aria-pressed={active}
                className={`text-left p-3 rounded-[3px] border transition-colors cursor-pointer flex flex-col justify-between gap-1.5 ${
                  active
                    ? "bg-[#F5F0E6] border-[#9A6B26] border-l-4 border-l-[#7C241D]"
                    : "bg-[#FAF7F0] border-[#D8CFC0] hover:bg-[#F5F0E6]/60 hover:border-[#9A6B26]/60"
                }`}
              >
                <div className="space-y-0.5">
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="font-serif text-[14px] font-semibold text-[#1E1B18]">
                      {meta.short_label}
                    </span>
                    <span className="font-mono text-[10px] text-[#9A6B26]">
                      H{meta.focus_houses.join(" · H")}
                    </span>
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

      {/* Date Range + Presets + Profile/Partner + City Override */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 pt-1 border-t border-[#D8CFC0]">
        {/* Dates */}
        <div className="lg:col-span-5 space-y-2.5">
          <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
            2 · Search Date Span (1–60 Days)
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-[#5C5449]">From Date</span>
              <input
                type="date"
                value={fromDate}
                onChange={(e) => {
                  const nextFrom = e.target.value;
                  onChangeDateRange(nextFrom, toDate);
                }}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px] tabular-nums focus:border-[#7C241D] focus:outline-none"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-[#5C5449]">To Date</span>
              <input
                type="date"
                value={toDate}
                onChange={(e) => onChangeDateRange(fromDate, e.target.value)}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px] tabular-nums focus:border-[#7C241D] focus:outline-none"
              />
            </label>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {DATE_PRESETS.map((preset) => (
              <button
                key={preset.days}
                type="button"
                onClick={() =>
                  onChangeDateRange(fromDate, computePresetToDate(fromDate, preset.days))
                }
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 font-mono text-[11px] text-[#1E1B18] rounded-[2px] hover:border-[#9A6B26] cursor-pointer"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        {/* Native Anchor & Optional Partner 2 */}
        <div className="lg:col-span-4 space-y-2.5">
          <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
            3 · Native Compatibility (Tarabala &amp; Chandrabala)
          </div>
          <div className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 rounded-[2px] text-[12px] space-y-0.5">
            {activeProfile ? (
              <>
                <div className="font-serif font-semibold text-[#1E1B18] truncate">
                  Primary: {activeProfile.name}
                </div>
                <div className="font-mono text-[11px] text-[#5C5449] tabular-nums truncate">
                  {activeProfile.place_name ?? `${activeProfile.latitude.toFixed(2)}, ${activeProfile.longitude.toFixed(2)}`} · {activeProfile.iana_timezone}
                </div>
              </>
            ) : (
              <div className="text-[#5C5449]">
                No active Birth Profile selected — choose a city below to compute Panchanga &amp; Lagna Muhurta.
              </div>
            )}
          </div>

          {showPartnerField && (
            <div className="space-y-2">
              {eventType === "marriage" && (
                <div className="space-y-1">
                  <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449] block">
                    Active Profile Role (Bala Traya)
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

        {/* Ceremony Location Override */}
        <div className="lg:col-span-3 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
              4 · Event Place (Desha)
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

          {locationOverride && (
            <div className="border border-[#9A6B26]/50 bg-[#F5F0E6] px-2.5 py-1.5 rounded-[2px] text-[11px] font-mono text-[#1E1B18] tabular-nums">
              <div className="font-sans font-medium truncate">
                {locationOverride.placeName}
              </div>
              <div className="text-[#5C5449]">
                {locationOverride.latitude.toFixed(4)}, {locationOverride.longitude.toFixed(4)} ·{" "}
                {locationOverride.ianaTimezone}
              </div>
            </div>
          )}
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

      {/* Calculation Toggles & Primary Action */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[#D8CFC0] pt-3">
        <div className="flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 text-[12px] text-[#1E1B18]">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Shastra Audit
            </span>
            <select
              value={strictnessMode}
              onChange={(e) => onChangeStrictnessMode(e.target.value as MuhurtaStrictnessMode)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1 font-mono text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              <option value="standard">Standard (Dharma Shastra)</option>
              <option value="strict_purohita">Strict Purohita</option>
            </select>
          </label>

          <label className="flex items-center gap-2 text-[12px] text-[#1E1B18]">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Ayanamsa
            </span>
            <select
              value={ayanamsa}
              onChange={(e) => onChangeAyanamsa(e.target.value as AyanamsaOption)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1 font-mono text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {SIDEREAL_AYANAMSA_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="inline-flex items-center gap-2 text-[12px] text-[#1E1B18] cursor-pointer">
            <input
              type="checkbox"
              checked={daytimeOnly}
              onChange={(e) => onChangeDaytimeOnly(e.target.checked)}
              className="accent-[#7C241D]"
            />
            <span>Daytime Only (Sunrise–Sunset)</span>
          </label>

          <label className="inline-flex items-center gap-2 text-[12px] text-[#1E1B18] cursor-pointer">
            <input
              type="checkbox"
              checked={includeCautionWindows}
              onChange={(e) => onChangeIncludeCautionWindows(e.target.checked)}
              className="accent-[#7C241D]"
            />
            <span>Include Caution Windows</span>
          </label>

          <label className="inline-flex items-center gap-2 text-[12px] text-[#7C241D] cursor-pointer">
            <input
              type="checkbox"
              checked={showRejectedWindows}
              onChange={(e) => onChangeShowRejectedWindows(e.target.checked)}
              className="accent-[#7C241D]"
            />
            <span>Show Rejected (Red) Windows</span>
          </label>
        </div>

        <button
          type="button"
          onClick={onSubmitSearch}
          disabled={!canSubmit}
          className="border border-[#7C241D] bg-[#7C241D] px-5 py-2 text-[13px] font-semibold text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
        >
          {isSearching ? "Computing 6-Layer Sumuhurtam..." : "Calculate Sumuhurtam"}
        </button>
      </div>
    </section>
  );
}
