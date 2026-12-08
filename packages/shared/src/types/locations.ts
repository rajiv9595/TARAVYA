export interface LocationAutocompleteRequestPayload {
  query: string;
  limit?: number;
  language_code?: string;
  country_code?: string | null;
}

export interface LocationSuggestion {
  place_id: string;
  main_text: string;
  secondary_text: string;
  place_name: string;
  formatted_address: string;
  latitude: number;
  longitude: number;
  iana_timezone: string;
  timezone_fallback_warning: boolean;
  result_type?: string | null;
}

export interface LocationAutocompleteResponsePayload {
  suggestions: LocationSuggestion[];
  cache_status: "redis_hit" | "computed";
}
