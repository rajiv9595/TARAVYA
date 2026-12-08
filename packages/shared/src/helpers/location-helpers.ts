import type { LocationSuggestion } from "../types/locations.ts";
import { TaravyaApiError } from "./api-errors.ts";

export const MIN_LOCATION_QUERY_CHARS = 3;
export const LOCATION_DEBOUNCE_MS = 160;

export function normalizeLocationQuery(query: string): string {
  return query.trim().toLowerCase().replace(/\s+/g, " ");
}

export function isLocationQueryEligible(
  query: string,
  minChars: number = MIN_LOCATION_QUERY_CHARS,
): boolean {
  return query.trim().length >= minChars;
}

export function formatResolvedCoord(value: number): string {
  if (!Number.isFinite(value)) {
    return "";
  }
  const rounded = Number(value.toFixed(6));
  return Object.is(rounded, -0) ? "0" : String(rounded);
}

export interface MappedLocationFormFields {
  place_name: string;
  latitude: string;
  longitude: string;
  iana_timezone: string;
  timezone_fallback_warning: boolean;
}

export function mapSuggestionToFormFields(
  suggestion: LocationSuggestion,
): MappedLocationFormFields {
  return {
    place_name: suggestion.place_name.slice(0, 255),
    latitude: formatResolvedCoord(suggestion.latitude),
    longitude: formatResolvedCoord(suggestion.longitude),
    iana_timezone: suggestion.iana_timezone,
    timezone_fallback_warning: suggestion.timezone_fallback_warning,
  };
}

export function cycleActiveSuggestionIndex(
  currentIndex: number,
  totalItems: number,
  direction: "next" | "prev",
): number {
  if (totalItems <= 0) {
    return -1;
  }
  if (direction === "next") {
    return currentIndex < 0 ? 0 : (currentIndex + 1) % totalItems;
  }
  return currentIndex <= 0 ? totalItems - 1 : (currentIndex - 1) % totalItems;
}

export function isAbortError(err: unknown): boolean {
  if (typeof DOMException !== "undefined" && err instanceof DOMException && err.name === "AbortError") {
    return true;
  }
  return (
    typeof err === "object" &&
    err !== null &&
    "name" in err &&
    (err as { name?: unknown }).name === "AbortError"
  );
}

export interface LocationLookupNotice {
  isUnconfigured: boolean;
  message: string;
}

export function formatLocationErrorMessage(err: unknown): LocationLookupNotice {
  if (err instanceof TaravyaApiError) {
    if (err.status === 503 || err.code === "LOCATION_SEARCH_NOT_CONFIGURED") {
      return {
        isUnconfigured: true,
        message:
          "Location search is unavailable right now; enter latitude, longitude, and timezone manually below.",
      };
    }
    if (err.status === 429 || err.code === "LOCATION_UPSTREAM_RATE_LIMIT") {
      return {
        isUnconfigured: false,
        message:
          "Location lookup rate limit reached. Wait briefly or enter coordinates manually below.",
      };
    }
    return {
      isUnconfigured: false,
      message:
        err.message ||
        "Location search is temporarily unavailable. Enter coordinates manually below.",
    };
  }

  if (err instanceof Error && err.message) {
    return {
      isUnconfigured: false,
      message: err.message,
    };
  }

  return {
    isUnconfigured: false,
    message: "Location search failed. Enter coordinates manually below.",
  };
}
