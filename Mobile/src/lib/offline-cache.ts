export const OFFLINE_CACHE_SCHEMA_VERSION = 1;
export const OFFLINE_CACHE_KEY_ROOT = "taravya:offline:v1";

export const TODAY_OFFLINE_TTL_MS = 24 * 60 * 60 * 1000; // 24 hours
export const CHARTS_OFFLINE_TTL_MS = 7 * 24 * 60 * 60 * 1000; // 7 days

export interface OfflineStorageAdapter {
  getItem: (key: string) => Promise<string | null>;
  setItem: (key: string, value: string) => Promise<void>;
  removeItem: (key: string) => Promise<void>;
  getAllKeys?: () => Promise<readonly string[]>;
  multiRemove?: (keys: string[]) => Promise<void>;
}

export interface OfflineCacheEnvelope<T> {
  schemaVersion: number;
  cachedAtMs: number;
  userId: string;
  profileId: string;
  payload: T;
}

export interface ReadCachedResult<T> {
  payload: T;
  cachedAtMs: number;
}

function sanitizeSegment(raw: string): string {
  return encodeURIComponent(raw.trim() || "default");
}

export function buildUserOfflinePrefix(userId: string): string {
  return `${OFFLINE_CACHE_KEY_ROOT}:${sanitizeSegment(userId)}:`;
}

export function buildProfileOfflinePrefix(userId: string, profileId: string): string {
  return `${buildUserOfflinePrefix(userId)}${sanitizeSegment(profileId)}:`;
}

export function buildOfflineStorageKey(params: {
  userId: string;
  profileId: string;
  cacheKey: string;
}): string {
  return `${buildProfileOfflinePrefix(params.userId, params.profileId)}${sanitizeSegment(params.cacheKey)}`;
}

/**
 * Read a versioned offline cache envelope from storage, rejecting corrupted JSON,
 * mismatched schema versions, or expired TTL entries.
 */
export async function readCachedEntry<T>(
  storage: OfflineStorageAdapter,
  fullKey: string,
  options: { nowMs?: number; ttlMs?: number } = {},
): Promise<ReadCachedResult<T> | null> {
  const nowMs = options.nowMs ?? Date.now();
  const ttlMs = options.ttlMs ?? TODAY_OFFLINE_TTL_MS;

  try {
    const raw = await storage.getItem(fullKey);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as Partial<OfflineCacheEnvelope<T>> | null;
    if (
      !parsed ||
      typeof parsed !== "object" ||
      parsed.schemaVersion !== OFFLINE_CACHE_SCHEMA_VERSION ||
      typeof parsed.cachedAtMs !== "number" ||
      !Number.isFinite(parsed.cachedAtMs) ||
      parsed.payload === undefined
    ) {
      return null;
    }

    const ageMs = nowMs - parsed.cachedAtMs;
    if (ageMs < 0 || ageMs > ttlMs) {
      try {
        await storage.removeItem(fullKey);
      } catch {
        // Ignore cleanup failure
      }
      return null;
    }

    return {
      payload: parsed.payload,
      cachedAtMs: parsed.cachedAtMs,
    };
  } catch {
    return null;
  }
}

export async function writeCachedEntry<T>(
  storage: OfflineStorageAdapter,
  fullKey: string,
  meta: { userId: string; profileId: string },
  payload: T,
  nowMs: number = Date.now(),
): Promise<void> {
  const envelope: OfflineCacheEnvelope<T> = {
    schemaVersion: OFFLINE_CACHE_SCHEMA_VERSION,
    cachedAtMs: nowMs,
    userId: meta.userId,
    profileId: meta.profileId,
    payload,
  };
  try {
    await storage.setItem(fullKey, JSON.stringify(envelope));
  } catch {
    // Ignore storage quota or transient disk failures
  }
}

async function removeKeysWithPrefix(
  storage: OfflineStorageAdapter,
  prefix: string,
): Promise<number> {
  if (typeof storage.getAllKeys !== "function") {
    return 0;
  }
  try {
    const allKeys = await storage.getAllKeys();
    const matching = allKeys.filter((k) => k.startsWith(prefix));
    if (matching.length === 0) {
      return 0;
    }
    if (typeof storage.multiRemove === "function") {
      await storage.multiRemove(matching);
    } else {
      await Promise.all(matching.map((k) => storage.removeItem(k)));
    }
    return matching.length;
  } catch {
    return 0;
  }
}

export function clearProfileOfflineCache(
  storage: OfflineStorageAdapter,
  userId: string,
  profileId: string,
): Promise<number> {
  return removeKeysWithPrefix(storage, buildProfileOfflinePrefix(userId, profileId));
}

export function clearUserOfflineCache(
  storage: OfflineStorageAdapter,
  userId: string,
): Promise<number> {
  if (!userId.trim()) {
    return Promise.resolve(0);
  }
  return removeKeysWithPrefix(storage, buildUserOfflinePrefix(userId));
}

export async function clearAllOfflineCache(
  storage: OfflineStorageAdapter,
): Promise<number> {
  return removeKeysWithPrefix(storage, `${OFFLINE_CACHE_KEY_ROOT}:`);
}
