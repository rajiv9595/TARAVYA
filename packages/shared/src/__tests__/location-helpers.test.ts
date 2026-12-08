import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { TaravyaApiError } from "../helpers/api-errors.ts";
import {
  LOCATION_DEBOUNCE_MS,
  MIN_LOCATION_QUERY_CHARS,
  cycleActiveSuggestionIndex,
  formatLocationErrorMessage,
  formatResolvedCoord,
  isAbortError,
  isLocationQueryEligible,
  mapSuggestionToFormFields,
  normalizeLocationQuery,
} from "../helpers/location-helpers.ts";

describe("location-helpers", () => {
  it("normalizes whitespace/case and checks minimum character eligibility", () => {
    assert.equal(MIN_LOCATION_QUERY_CHARS, 3);
    assert.equal(LOCATION_DEBOUNCE_MS, 160);
    assert.equal(normalizeLocationQuery("  Anaparthy   AP  "), "anaparthy ap");
    assert.equal(isLocationQueryEligible(""), false);
    assert.equal(isLocationQueryEligible("  ab  "), false);
    assert.equal(isLocationQueryEligible("ana"), true);
    assert.equal(isLocationQueryEligible("  hyd "), true);
  });

  it("formats resolved coordinates cleanly and maps selection immediately", () => {
    assert.equal(formatResolvedCoord(16.934100000000002), "16.9341");
    assert.equal(formatResolvedCoord(81.9552126), "81.955213");
    assert.equal(formatResolvedCoord(-0.0000001), "0");
    assert.equal(formatResolvedCoord(Number.NaN), "");

    const mapped = mapSuggestionToFormFields({
      place_id: "geo_1",
      main_text: "Anaparthy",
      secondary_text: "Andhra Pradesh, India",
      place_name: "Anaparthy, Andhra Pradesh, India",
      formatted_address: "Anaparthy, Andhra Pradesh, India",
      latitude: 16.9341004,
      longitude: 81.9552006,
      iana_timezone: "Asia/Kolkata",
      timezone_fallback_warning: false,
      result_type: "city",
    });

    assert.deepEqual(mapped, {
      place_name: "Anaparthy, Andhra Pradesh, India",
      latitude: "16.9341",
      longitude: "81.955201",
      iana_timezone: "Asia/Kolkata",
      timezone_fallback_warning: false,
    });
  });

  it("cycles active keyboard suggestion indices smoothly across bounds", () => {
    assert.equal(cycleActiveSuggestionIndex(-1, 0, "next"), -1);
    assert.equal(cycleActiveSuggestionIndex(-1, 3, "next"), 0);
    assert.equal(cycleActiveSuggestionIndex(0, 3, "next"), 1);
    assert.equal(cycleActiveSuggestionIndex(2, 3, "next"), 0);
    assert.equal(cycleActiveSuggestionIndex(0, 3, "prev"), 2);
    assert.equal(cycleActiveSuggestionIndex(-1, 3, "prev"), 2);
    assert.equal(cycleActiveSuggestionIndex(2, 3, "prev"), 1);
  });

  it("classifies 503 unconfigured, 429 rate-limit, and abort errors cleanly", () => {
    const unconfigured = new TaravyaApiError({
      status: 503,
      code: "LOCATION_SEARCH_NOT_CONFIGURED",
      message: "missing key",
    });
    const unconfiguredNotice = formatLocationErrorMessage(unconfigured);
    assert.equal(unconfiguredNotice.isUnconfigured, true);
    assert.match(unconfiguredNotice.message, /manually below/i);

    const rateLimited = new TaravyaApiError({
      status: 429,
      code: "LOCATION_UPSTREAM_RATE_LIMIT",
      message: "too many requests",
    });
    const rateNotice = formatLocationErrorMessage(rateLimited);
    assert.equal(rateNotice.isUnconfigured, false);
    assert.match(rateNotice.message, /rate limit/i);

    const abortErr = new DOMException("Aborted", "AbortError");
    assert.equal(isAbortError(abortErr), true);
    assert.equal(isAbortError(new Error("Other")), false);
  });
});
