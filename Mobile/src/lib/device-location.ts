import * as Location from "expo-location";

export type DeviceLocationResolution =
  | {
      ok: true;
      latitude: number;
      longitude: number;
      ianaTimezone: string;
      label: string;
    }
  | {
      ok: false;
      reason: "denied" | "unavailable";
      message: string;
    };

function resolveDeviceIanaTimezone(): string {
  try {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    return tz && tz.trim().length > 0 ? tz.trim() : "UTC";
  } catch {
    return "UTC";
  }
}

function formatReverseGeocodedLabel(
  places: Location.LocationGeocodedAddress[],
  lat: number,
  lon: number,
): string {
  const first = places[0];
  if (first) {
    const locality = first.city ?? first.subregion ?? first.district ?? first.name;
    const region = first.region;
    const country = first.country;
    const parts = [locality, region, country].filter(
      (part): part is string => Boolean(part && part.trim().length > 0),
    );
    const deduped = Array.from(new Set(parts));
    if (deduped.length > 0) {
      return deduped.slice(0, 3).join(", ");
    }
  }
  return `GPS (${lat.toFixed(2)}°, ${lon.toFixed(2)}°)`;
}

/**
 * Request foreground location permission once, resolve balanced device coordinates,
 * detect the local IANA timezone, and perform best-effort reverse geocoding.
 * Falls back gracefully with user-friendly messages if permission is denied or unavailable.
 */
export async function resolveCurrentDeviceLocation(): Promise<DeviceLocationResolution> {
  try {
    const perm = await Location.requestForegroundPermissionsAsync();
    if (perm.status !== "granted") {
      return {
        ok: false,
        reason: "denied",
        message: "Location permission not granted. Please search for your city manually.",
      };
    }

    const pos = await Location.getCurrentPositionAsync({
      accuracy: Location.Accuracy.Balanced,
    });
    const latitude = pos.coords.latitude;
    const longitude = pos.coords.longitude;
    const ianaTimezone = resolveDeviceIanaTimezone();

    let label = `GPS (${latitude.toFixed(2)}°, ${longitude.toFixed(2)}°)`;
    try {
      const places = await Location.reverseGeocodeAsync({ latitude, longitude });
      label = formatReverseGeocodedLabel(places, latitude, longitude);
    } catch {
      // Offline reverse geocode fallback cleanly keeps numeric coordinates.
    }

    return {
      ok: true,
      latitude,
      longitude,
      ianaTimezone,
      label,
    };
  } catch {
    return {
      ok: false,
      reason: "unavailable",
      message: "Unable to read GPS location right now. Please search for your city manually.",
    };
  }
}
