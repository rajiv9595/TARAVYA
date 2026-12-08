import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  buildOfflineStorageKey,
  clearProfileOfflineCache,
  clearUserOfflineCache,
  OFFLINE_CACHE_SCHEMA_VERSION,
  type OfflineStorageAdapter,
  readCachedEntry,
  writeCachedEntry,
} from "../lib/offline-cache.ts";

function createMemoryStorage(): OfflineStorageAdapter & { store: Map<string, string> } {
  const store = new Map<string, string>();
  return {
    store,
    getItem: async (key) => store.get(key) ?? null,
    setItem: async (key, value) => {
      store.set(key, value);
    },
    removeItem: async (key) => {
      store.delete(key);
    },
    getAllKeys: async () => Array.from(store.keys()),
    multiRemove: async (keys) => {
      for (const k of keys) {
        store.delete(k);
      }
    },
  };
}

describe("offline-cache SWR persistence, TTL guard, and user/profile isolation", () => {
  it("writes and reads valid envelopes within TTL and evicts expired entries", async () => {
    const storage = createMemoryStorage();
    const key = buildOfflineStorageKey({
      userId: "user-1",
      profileId: "prof-1",
      cacheKey: "panchang::lahiri::2026-12-08",
    });

    await writeCachedEntry(
      storage,
      key,
      { userId: "user-1", profileId: "prof-1" },
      { tithi: "Dashami" },
      1_000_000,
    );

    const fresh = await readCachedEntry<{ tithi: string }>(storage, key, {
      nowMs: 1_050_000,
      ttlMs: 100_000,
    });
    assert.deepEqual(fresh, { payload: { tithi: "Dashami" }, cachedAtMs: 1_000_000 });

    const expired = await readCachedEntry<{ tithi: string }>(storage, key, {
      nowMs: 1_200_000,
      ttlMs: 100_000,
    });
    assert.equal(expired, null);
    assert.equal(storage.store.has(key), false);
  });

  it("rejects mismatched schema versions or malformed JSON safely", async () => {
    const storage = createMemoryStorage();
    const key = buildOfflineStorageKey({
      userId: "u1",
      profileId: "p1",
      cacheKey: "vedic",
    });

    await storage.setItem(key, "{invalid-json");
    assert.equal(await readCachedEntry(storage, key), null);

    await storage.setItem(
      key,
      JSON.stringify({
        schemaVersion: OFFLINE_CACHE_SCHEMA_VERSION + 99,
        cachedAtMs: Date.now(),
        payload: { ok: true },
      }),
    );
    assert.equal(await readCachedEntry(storage, key), null);
  });

  it("clears profile-scoped and user-scoped entries without affecting other users", async () => {
    const storage = createMemoryStorage();
    const kUser1ProfA = buildOfflineStorageKey({
      userId: "user-1",
      profileId: "prof-a",
      cacheKey: "charts",
    });
    const kUser1ProfB = buildOfflineStorageKey({
      userId: "user-1",
      profileId: "prof-b",
      cacheKey: "charts",
    });
    const kUser2ProfA = buildOfflineStorageKey({
      userId: "user-2",
      profileId: "prof-a",
      cacheKey: "charts",
    });

    await writeCachedEntry(storage, kUser1ProfA, { userId: "user-1", profileId: "prof-a" }, { v: 1 });
    await writeCachedEntry(storage, kUser1ProfB, { userId: "user-1", profileId: "prof-b" }, { v: 2 });
    await writeCachedEntry(storage, kUser2ProfA, { userId: "user-2", profileId: "prof-a" }, { v: 3 });

    const profRemoved = await clearProfileOfflineCache(storage, "user-1", "prof-a");
    assert.equal(profRemoved, 1);
    assert.equal(storage.store.has(kUser1ProfA), false);
    assert.equal(storage.store.has(kUser1ProfB), true);
    assert.equal(storage.store.has(kUser2ProfA), true);

    const userRemoved = await clearUserOfflineCache(storage, "user-1");
    assert.equal(userRemoved, 1);
    assert.equal(storage.store.has(kUser1ProfB), false);
    assert.equal(storage.store.has(kUser2ProfA), true);
  });
});
