import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { extractApiErrorMessage, TaravyaApiError } from "@taravya/shared/helpers/api-errors";
import { generateIdempotencyKey } from "../lib/idempotency.ts";
import {
  createPreferencesRepository,
  DEFAULT_MOBILE_PREFERENCES,
  MOBILE_PREFERENCES_STORAGE_KEY,
  parseMobilePreferences,
  toggleHiddenProfileId,
  type KeyValueStorageLike,
} from "../lib/preferences.ts";

describe("vault preferences, idempotency keys, and shared error extraction", () => {
  it("parses valid preferences and safely sanitizes malformed or unknown fields", () => {
    assert.deepEqual(parseMobilePreferences(null), DEFAULT_MOBILE_PREFERENCES);
    assert.deepEqual(parseMobilePreferences("{bad-json"), DEFAULT_MOBILE_PREFERENCES);

    const parsed = parseMobilePreferences(
      JSON.stringify({
        activeProfileId: " prof-1 ",
        chartStyle: "south",
        ayanamsa: "krishnamurti",
        hiddenProfileIds: ["a", "a", "", 42, "b"],
      }),
    );
    assert.deepEqual(parsed, {
      activeProfileId: "prof-1",
      chartStyle: "south",
      ayanamsa: "krishnamurti",
      hiddenProfileIds: ["a", "b"],
    });

    const sanitized = parseMobilePreferences(
      JSON.stringify({
        activeProfileId: "",
        chartStyle: "western",
        ayanamsa: "not_a_real_ayanamsa",
        hiddenProfileIds: "wrong-type",
      }),
    );
    assert.deepEqual(sanitized, DEFAULT_MOBILE_PREFERENCES);
  });

  it("toggles hidden profile IDs without duplicates and round-trips through repository", async () => {
    assert.deepEqual(toggleHiddenProfileId(["p1"], "p2", true), ["p1", "p2"]);
    assert.deepEqual(toggleHiddenProfileId(["p1", "p2"], "p1", false), ["p2"]);

    const backing = new Map<string, string>();
    const kv: KeyValueStorageLike = {
      async getItem(key) {
        return backing.get(key) ?? null;
      },
      async setItem(key, value) {
        backing.set(key, value);
      },
      async removeItem(key) {
        backing.delete(key);
      },
    };

    const repo = createPreferencesRepository(kv);
    await repo.save({
      activeProfileId: "prof-9",
      chartStyle: "south",
      ayanamsa: "raman",
      hiddenProfileIds: ["prof-2", "prof-2"],
    });
    assert.ok(backing.has(MOBILE_PREFERENCES_STORAGE_KEY));

    const loaded = await repo.load();
    assert.deepEqual(loaded, {
      activeProfileId: "prof-9",
      chartStyle: "south",
      ayanamsa: "raman",
      hiddenProfileIds: ["prof-2"],
    });

    await repo.clear();
    assert.deepEqual(await repo.load(), DEFAULT_MOBILE_PREFERENCES);
  });

  it("generates distinct RFC4122 v4 idempotency UUIDs and extracts API errors", () => {
    const uuidV4Regex =
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
    const k1 = generateIdempotencyKey();
    const k2 = generateIdempotencyKey();
    assert.match(k1, uuidV4Regex);
    assert.match(k2, uuidV4Regex);
    assert.notEqual(k1, k2);

    const apiErr = new TaravyaApiError({
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Invalid birth time format.",
    });
    assert.equal(extractApiErrorMessage(apiErr), "Invalid birth time format.");
    assert.equal(extractApiErrorMessage(new Error("Network dropped")), "Network dropped");
    assert.equal(extractApiErrorMessage(null, "Fallback copy"), "Fallback copy");
  });
});
