import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  ACCESS_TOKEN_STORAGE_KEY,
  createSecureTokenStorage,
  REFRESH_TOKEN_STORAGE_KEY,
  type SecureStoreLike,
} from "../lib/secure-token-storage.ts";

describe("createSecureTokenStorage", () => {
  it("delegates access and refresh token reads, writes, deletes, and clears accurately", async () => {
    const map = new Map<string, string>();
    const store: SecureStoreLike = {
      async getItemAsync(key) {
        return map.get(key) ?? null;
      },
      async setItemAsync(key, value) {
        map.set(key, value);
      },
      async deleteItemAsync(key) {
        map.delete(key);
      },
    };

    const adapter = createSecureTokenStorage(store);
    assert.equal(await adapter.getAccessToken(), null);
    assert.equal(await adapter.getRefreshToken(), null);

    await adapter.setAccessToken("jwt-access-1");
    await adapter.setRefreshToken("opaque-refresh-1");

    assert.equal(map.get(ACCESS_TOKEN_STORAGE_KEY), "jwt-access-1");
    assert.equal(map.get(REFRESH_TOKEN_STORAGE_KEY), "opaque-refresh-1");
    assert.equal(await adapter.getAccessToken(), "jwt-access-1");
    assert.equal(await adapter.getRefreshToken(), "opaque-refresh-1");

    await adapter.setAccessToken(null);
    assert.equal(map.has(ACCESS_TOKEN_STORAGE_KEY), false);

    await adapter.clearTokens();
    assert.equal(map.size, 0);
  });

  it("handles underlying SecureStore read/delete errors safely", async () => {
    const failingStore: SecureStoreLike = {
      async getItemAsync() {
        throw new Error("Keychain locked");
      },
      async setItemAsync() {
        throw new Error("Write error");
      },
      async deleteItemAsync() {
        throw new Error("Delete error");
      },
    };

    const adapter = createSecureTokenStorage(failingStore);
    assert.equal(await adapter.getAccessToken(), null);
    assert.equal(await adapter.getRefreshToken(), null);
    await adapter.clearTokens();
  });
});
