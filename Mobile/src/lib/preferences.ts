import type { AyanamsaOption } from "@taravya/shared/types/vedic";
import { SIDEREAL_AYANAMSA_OPTIONS } from "@taravya/shared/helpers/vedic-helpers";

export type ChartStylePreference = "north" | "south";

export interface MobileVaultPreferences {
  activeProfileId: string | null;
  chartStyle: ChartStylePreference;
  ayanamsa: AyanamsaOption;
  hiddenProfileIds: string[];
}

export interface KeyValueStorageLike {
  getItem: (key: string) => Promise<string | null>;
  setItem: (key: string, value: string) => Promise<void>;
  removeItem?: (key: string) => Promise<void>;
}

export const MOBILE_PREFERENCES_STORAGE_KEY = "taravya_mobile_vault_prefs_v1";

export const DEFAULT_MOBILE_PREFERENCES: MobileVaultPreferences = {
  activeProfileId: null,
  chartStyle: "north",
  ayanamsa: "lahiri",
  hiddenProfileIds: [],
};

const VALID_AYANAMSAS = new Set<string>(
  SIDEREAL_AYANAMSA_OPTIONS.map((opt) => opt.value),
);

export function parseMobilePreferences(raw: string | null): MobileVaultPreferences {
  if (!raw) {
    return { ...DEFAULT_MOBILE_PREFERENCES, hiddenProfileIds: [] };
  }
  try {
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    if (typeof parsed !== "object" || parsed === null) {
      return { ...DEFAULT_MOBILE_PREFERENCES, hiddenProfileIds: [] };
    }

    const activeProfileId =
      typeof parsed.activeProfileId === "string" && parsed.activeProfileId.trim().length > 0
        ? parsed.activeProfileId.trim()
        : null;
    const chartStyle: ChartStylePreference =
      parsed.chartStyle === "south" ? "south" : "north";
    const ayanamsa: AyanamsaOption =
      typeof parsed.ayanamsa === "string" && VALID_AYANAMSAS.has(parsed.ayanamsa)
        ? (parsed.ayanamsa as AyanamsaOption)
        : "lahiri";
    const hiddenProfileIds = Array.isArray(parsed.hiddenProfileIds)
      ? Array.from(
          new Set(
            parsed.hiddenProfileIds.filter(
              (item): item is string => typeof item === "string" && item.trim().length > 0,
            ),
          ),
        )
      : [];

    return {
      activeProfileId,
      chartStyle,
      ayanamsa,
      hiddenProfileIds,
    };
  } catch {
    return { ...DEFAULT_MOBILE_PREFERENCES, hiddenProfileIds: [] };
  }
}

export function toggleHiddenProfileId(
  currentIds: readonly string[],
  profileId: string,
  hide: boolean,
): string[] {
  const next = new Set(currentIds);
  if (hide) {
    next.add(profileId);
  } else {
    next.delete(profileId);
  }
  return Array.from(next);
}

export function createPreferencesRepository(storage: KeyValueStorageLike) {
  return {
    async load(): Promise<MobileVaultPreferences> {
      try {
        const raw = await storage.getItem(MOBILE_PREFERENCES_STORAGE_KEY);
        return parseMobilePreferences(raw);
      } catch {
        return { ...DEFAULT_MOBILE_PREFERENCES, hiddenProfileIds: [] };
      }
    },

    async save(prefs: MobileVaultPreferences): Promise<void> {
      const normalized: MobileVaultPreferences = {
        activeProfileId: prefs.activeProfileId,
        chartStyle: prefs.chartStyle === "south" ? "south" : "north",
        ayanamsa: VALID_AYANAMSAS.has(prefs.ayanamsa) ? prefs.ayanamsa : "lahiri",
        hiddenProfileIds: Array.from(new Set(prefs.hiddenProfileIds)),
      };
      await storage.setItem(MOBILE_PREFERENCES_STORAGE_KEY, JSON.stringify(normalized));
    },

    async clear(): Promise<void> {
      if (storage.removeItem) {
        await storage.removeItem(MOBILE_PREFERENCES_STORAGE_KEY);
      } else {
        await storage.setItem(
          MOBILE_PREFERENCES_STORAGE_KEY,
          JSON.stringify(DEFAULT_MOBILE_PREFERENCES),
        );
      }
    },
  };
}
