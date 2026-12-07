"use client";

import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { autocompleteLocations } from "@/lib/api-client";
import {
  LOCATION_DEBOUNCE_MS,
  MIN_LOCATION_QUERY_CHARS,
  cycleActiveSuggestionIndex,
  formatLocationErrorMessage,
  formatResolvedCoord,
  isAbortError,
  isLocationQueryEligible,
} from "@/lib/location-helpers";
import type { LocationSuggestion } from "@/types/locations";

export interface LocationAutocompleteInputProps {
  id?: string;
  name?: string;
  label?: string;
  placeholder?: string;
  value: string;
  onValueChange: (value: string) => void;
  onResolved: (resolved: LocationSuggestion) => void;
  disabled?: boolean;
  compact?: boolean;
  maxLength?: number;
  helperText?: string;
  errorText?: string;
}

export function LocationAutocompleteInput({
  id = "location-autocomplete",
  name,
  label = "Place Search",
  placeholder = "Search city, town, or village",
  value,
  onValueChange,
  onResolved,
  disabled = false,
  compact = false,
  maxLength = 255,
  helperText,
  errorText,
}: LocationAutocompleteInputProps) {
  const { apiAuth } = useAuth();

  const [suggestions, setSuggestions] = useState<LocationSuggestion[]>([]);
  const [isOpen, setIsOpen] = useState(false);
  const [isSearching, setIsSearching] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [lookupNotice, setLookupNotice] = useState<{
    isUnconfigured: boolean;
    message: string;
  } | null>(null);
  const [timezoneWarning, setTimezoneWarning] = useState(false);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const debounceTimerRef = useRef<number | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const requestSeqRef = useRef(0);

  useEffect(() => {
    const handlePointerDown = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsOpen(false);
        setActiveIndex(-1);
      }
    };
    document.addEventListener("mousedown", handlePointerDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
    };
  }, []);

  useEffect(() => {
    return () => {
      if (debounceTimerRef.current !== null) {
        window.clearTimeout(debounceTimerRef.current);
      }
      abortControllerRef.current?.abort();
    };
  }, []);

  const runAutocomplete = async (rawQuery: string) => {
    const trimmed = rawQuery.trim();
    if (trimmed.length < 2) {
      return;
    }

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    const seq = ++requestSeqRef.current;

    setIsSearching(true);
    setLookupNotice(null);

    try {
      const response = await autocompleteLocations(
        apiAuth,
        {
          query: trimmed,
          limit: 8,
        },
        controller.signal,
      );
      if (controller.signal.aborted || seq !== requestSeqRef.current) {
        return;
      }
      setSuggestions(response.suggestions);
      setIsOpen(true);
      setActiveIndex(response.suggestions.length > 0 ? 0 : -1);
    } catch (err) {
      if (isAbortError(err) || controller.signal.aborted || seq !== requestSeqRef.current) {
        return;
      }
      setSuggestions([]);
      setIsOpen(false);
      setActiveIndex(-1);
      setLookupNotice(formatLocationErrorMessage(err));
    } finally {
      if (seq === requestSeqRef.current) {
        setIsSearching(false);
      }
    }
  };

  const handleSelectSuggestion = (suggestion: LocationSuggestion) => {
    if (debounceTimerRef.current !== null) {
      window.clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    abortControllerRef.current?.abort();
    requestSeqRef.current += 1;

    setIsOpen(false);
    setActiveIndex(-1);
    setSuggestions([]);
    setIsSearching(false);
    setLookupNotice(null);
    setTimezoneWarning(suggestion.timezone_fallback_warning);
    onResolved(suggestion);
  };

  const handleInputChange = (nextValue: string) => {
    onValueChange(nextValue);
    setLookupNotice(null);
    setTimezoneWarning(false);
    setActiveIndex(-1);

    if (debounceTimerRef.current !== null) {
      window.clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    abortControllerRef.current?.abort();

    if (!isLocationQueryEligible(nextValue, MIN_LOCATION_QUERY_CHARS)) {
      requestSeqRef.current += 1;
      setSuggestions([]);
      setIsOpen(false);
      setIsSearching(false);
      return;
    }

    setIsSearching(true);
    debounceTimerRef.current = window.setTimeout(() => {
      debounceTimerRef.current = null;
      void runAutocomplete(nextValue);
    }, LOCATION_DEBOUNCE_MS);
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      if (!isOpen && suggestions.length > 0) {
        event.preventDefault();
        setIsOpen(true);
        setActiveIndex(0);
        return;
      }
      if (isOpen && suggestions.length > 0) {
        event.preventDefault();
        setActiveIndex((prev) => cycleActiveSuggestionIndex(prev, suggestions.length, "next"));
      }
      return;
    }

    if (event.key === "ArrowUp") {
      if (isOpen && suggestions.length > 0) {
        event.preventDefault();
        setActiveIndex((prev) => cycleActiveSuggestionIndex(prev, suggestions.length, "prev"));
      }
      return;
    }

    if (event.key === "Escape") {
      if (isOpen) {
        event.preventDefault();
        setIsOpen(false);
        setActiveIndex(-1);
      }
      return;
    }

    if (event.key === "Enter") {
      if (isOpen && suggestions.length > 0) {
        event.preventDefault();
        const chosen = suggestions[activeIndex >= 0 ? activeIndex : 0];
        if (chosen) {
          handleSelectSuggestion(chosen);
        }
        return;
      }
      if (!isOpen && value.trim().length >= 2) {
        event.preventDefault();
        if (debounceTimerRef.current !== null) {
          window.clearTimeout(debounceTimerRef.current);
          debounceTimerRef.current = null;
        }
        void runAutocomplete(value);
      }
    }
  };

  const listboxId = `${id}-listbox`;

  return (
    <div ref={containerRef} className="relative space-y-1">
      <div className="flex items-center justify-between gap-2">
        <label
          htmlFor={id}
          className={
            compact
              ? "font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]"
              : "block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
          }
        >
          {label}
        </label>
        {isSearching && (
          <span className="font-mono text-[10px] uppercase tracking-[0.06em] text-[#9A6B26]">
            Searching...
          </span>
        )}
      </div>

      <div className="relative">
        <input
          id={id}
          name={name}
          type="text"
          role="combobox"
          aria-expanded={isOpen}
          aria-controls={listboxId}
          aria-autocomplete="list"
          aria-activedescendant={
            isOpen && activeIndex >= 0 ? `${id}-option-${activeIndex}` : undefined
          }
          autoComplete="off"
          maxLength={maxLength}
          disabled={disabled}
          value={value}
          onChange={(e) => handleInputChange(e.target.value)}
          onFocus={() => {
            if (suggestions.length > 0) {
              setIsOpen(true);
            }
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          className={
            compact
              ? "w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none disabled:opacity-60"
              : "w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[14px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none disabled:opacity-60"
          }
        />

        {isOpen && (
          <div
            id={listboxId}
            role="listbox"
            className="absolute left-0 right-0 top-full z-40 mt-1 border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] shadow-[0_6px_18px_rgba(30,27,24,0.08)]"
          >
            {suggestions.length === 0 ? (
              <div className="px-3 py-2.5 text-[12px] text-[#5C5449]">
                No matching geographic regions found. Enter latitude &amp; longitude manually below.
              </div>
            ) : (
              <ul className="max-h-60 overflow-y-auto divide-y divide-[#D8CFC0]/60">
                {suggestions.map((suggestion, index) => {
                  const isActive = index === activeIndex;
                  return (
                    <li
                      key={suggestion.place_id}
                      id={`${id}-option-${index}`}
                      role="option"
                      aria-selected={isActive}
                      onMouseDown={(event) => {
                        event.preventDefault();
                        handleSelectSuggestion(suggestion);
                      }}
                      onMouseEnter={() => setActiveIndex(index)}
                      className={`flex items-center justify-between gap-3 cursor-pointer border-l-2 px-3 py-2 transition-colors ${
                        isActive
                          ? "border-l-[#7C241D] bg-[#EFE8D8]"
                          : "border-l-transparent hover:bg-[#F5F0E6]"
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="text-[13px] font-medium text-[#1E1B18] truncate">
                          {suggestion.main_text}
                        </div>
                        {suggestion.secondary_text && (
                          <div className="text-[11px] text-[#5C5449] truncate">
                            {suggestion.secondary_text}
                          </div>
                        )}
                      </div>

                      <div className="hidden sm:flex shrink-0 flex-col items-end gap-0.5 font-mono tabular-nums">
                        <span className="text-[11px] text-[#5C5449]">
                          {formatResolvedCoord(suggestion.latitude)},{" "}
                          {formatResolvedCoord(suggestion.longitude)}
                        </span>
                        <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 text-[10px] text-[#1E1B18] rounded-[2px]">
                          {suggestion.iana_timezone}
                        </span>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}

            <div className="flex items-center justify-end border-t border-[#D8CFC0] bg-[#F5F0E6]/80 px-3 py-1.5 text-[10px] font-mono tracking-[0.03em] text-[#5C5449]">
              <span>Powered by Geoapify · © OpenStreetMap contributors</span>
            </div>
          </div>
        )}
      </div>

      {helperText && !lookupNotice && !errorText && !timezoneWarning && (
        <p className="text-[11px] text-[#5C5449]">{helperText}</p>
      )}

      {timezoneWarning && (
        <p className="border border-[#9A6B26]/40 bg-[#FAF7F0] px-2.5 py-1.5 text-[11px] text-[#9A6B26] rounded-[2px]">
          Coordinate fell outside landmass boundaries; defaulted IANA timezone to{" "}
          <span className="font-mono font-semibold">UTC</span>. Verify manually below if needed.
        </p>
      )}

      {lookupNotice && (
        <p className="border border-[#7C241D]/30 bg-[#FAF7F0] px-2.5 py-1.5 text-[11px] text-[#7C241D] rounded-[2px]">
          {lookupNotice.message}
        </p>
      )}

      {errorText && <p className="text-[11px] text-[#7C241D]">{errorText}</p>}
    </div>
  );
}
