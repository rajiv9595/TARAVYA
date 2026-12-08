import {
  formatLocationErrorMessage,
  isAbortError,
  isLocationQueryEligible,
  LOCATION_DEBOUNCE_MS,
  MIN_LOCATION_QUERY_CHARS,
  normalizeLocationQuery,
} from "@taravya/shared/helpers/location-helpers";
import type { LocationSuggestion } from "@taravya/shared/types/locations";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { ArchivalInput } from "@/components/ui/ArchivalInput";
import { mobileApi } from "@/lib/api";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export interface LocationAutocompleteFieldProps {
  value: string;
  onChangeText: (text: string) => void;
  onSelectSuggestion: (suggestion: LocationSuggestion) => void;
  error?: string | null;
  label?: string;
  placeholder?: string;
  helperText?: string;
}

export function LocationAutocompleteField({
  value,
  onChangeText,
  onSelectSuggestion,
  error,
  label = "Birthplace Search (City / Town)",
  placeholder = "e.g. Varanasi, India or Austin, TX",
  helperText = "Type 3+ characters to search Geoapify coordinates & timezone.",
}: LocationAutocompleteFieldProps) {
  const [suggestions, setSuggestions] = useState<LocationSuggestion[]>([]);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [lastWarning, setLastWarning] = useState(false);

  const cacheRef = useRef<Map<string, LocationSuggestion[]>>(new Map());
  const skipNextFetchRef = useRef(false);

  useEffect(() => {
    if (skipNextFetchRef.current) {
      skipNextFetchRef.current = false;
      return;
    }

    if (!isLocationQueryEligible(value, MIN_LOCATION_QUERY_CHARS)) {
      return;
    }

    const key = normalizeLocationQuery(value);
    if (cacheRef.current.has(key)) {
      return;
    }

    const controller = new AbortController();
    const timer = setTimeout(() => {
      setLoading(true);
      setNotice(null);
      void (async () => {
        try {
          const res = await mobileApi.autocompleteLocations(
            { query: value.trim(), limit: 6 },
            controller.signal,
          );
          if (controller.signal.aborted) {
            return;
          }
          cacheRef.current.set(key, res.suggestions);
          setSuggestions(res.suggestions);
          setDropdownOpen(true);
        } catch (err) {
          if (isAbortError(err)) {
            return;
          }
          const formatted = formatLocationErrorMessage(err);
          setNotice(formatted.message);
          setSuggestions([]);
          setDropdownOpen(false);
        } finally {
          if (!controller.signal.aborted) {
            setLoading(false);
          }
        }
      })();
    }, LOCATION_DEBOUNCE_MS);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [value]);

  const handleTextChange = (text: string) => {
    setLastWarning(false);
    if (!isLocationQueryEligible(text, MIN_LOCATION_QUERY_CHARS)) {
      setSuggestions([]);
      setNotice(null);
      setLoading(false);
      setDropdownOpen(false);
    } else {
      const cached = cacheRef.current.get(normalizeLocationQuery(text));
      if (cached) {
        setSuggestions(cached);
        setNotice(null);
        setLoading(false);
        setDropdownOpen(true);
      }
    }
    onChangeText(text);
  };

  return (
    <View style={styles.wrapper}>
      <ArchivalInput
        label={label}
        placeholder={placeholder}
        value={value}
        onChangeText={handleTextChange}
        error={error}
        helperText={!error && !notice ? helperText : undefined}
      />

      {loading ? (
        <View style={styles.statusRow}>
          <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
          <Text style={styles.statusText}>Resolving coordinates and timezone…</Text>
        </View>
      ) : null}

      {notice ? <Text style={styles.noticeText}>{notice}</Text> : null}

      {lastWarning ? (
        <Text style={styles.warningText}>
          Approximate timezone resolved for this place; verify IANA timezone below.
        </Text>
      ) : null}

      {dropdownOpen && suggestions.length > 0 ? (
        <View style={styles.dropdown}>
          {suggestions.map((item) => (
            <Pressable
              key={item.place_id}
              onPress={() => {
                skipNextFetchRef.current = true;
                setDropdownOpen(false);
                setSuggestions([]);
                setNotice(null);
                setLastWarning(item.timezone_fallback_warning);
                onSelectSuggestion(item);
              }}
              style={({ pressed }) => [
                styles.suggestionRow,
                pressed && styles.suggestionPressed,
              ]}
            >
              <Text style={styles.mainText}>{item.main_text}</Text>
              <Text style={styles.secondaryText} numberOfLines={2}>
                {item.secondary_text || item.formatted_address}
              </Text>
              <Text style={styles.coordMeta}>
                {item.latitude.toFixed(4)}, {item.longitude.toFixed(4)} · {item.iana_timezone}
              </Text>
            </Pressable>
          ))}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    gap: ARCHIVAL_SPACING.xs,
  },
  statusRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
    paddingTop: 2,
  },
  statusText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  noticeText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    lineHeight: 16,
    color: ARCHIVAL_COLORS.gold,
  },
  warningText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    lineHeight: 16,
    color: ARCHIVAL_COLORS.gold,
  },
  dropdown: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.md,
    backgroundColor: ARCHIVAL_COLORS.surface,
    overflow: "hidden",
  },
  suggestionRow: {
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: ARCHIVAL_SPACING.sm,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
    gap: 2,
  },
  suggestionPressed: {
    backgroundColor: ARCHIVAL_COLORS.parchmentDeep,
  },
  mainText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
  },
  secondaryText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  coordMeta: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.gold,
  },
});
