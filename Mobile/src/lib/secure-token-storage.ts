import type { TokenStorageAdapter } from "@taravya/shared/api/client";

export const ACCESS_TOKEN_STORAGE_KEY = "taravya_mobile_access_token_v1";
export const REFRESH_TOKEN_STORAGE_KEY = "taravya_mobile_refresh_token_v1";

export interface SecureStoreLike {
  getItemAsync: (key: string) => Promise<string | null>;
  setItemAsync: (key: string, value: string) => Promise<void>;
  deleteItemAsync: (key: string) => Promise<void>;
}

export function createSecureTokenStorage(store: SecureStoreLike): TokenStorageAdapter {
  async function writeOrDelete(key: string, token: string | null): Promise<void> {
    if (typeof token === "string" && token.length > 0) {
      await store.setItemAsync(key, token);
    } else {
      await store.deleteItemAsync(key);
    }
  }

  return {
    async getAccessToken(): Promise<string | null> {
      try {
        return await store.getItemAsync(ACCESS_TOKEN_STORAGE_KEY);
      } catch {
        return null;
      }
    },

    async setAccessToken(token: string | null): Promise<void> {
      await writeOrDelete(ACCESS_TOKEN_STORAGE_KEY, token);
    },

    async getRefreshToken(): Promise<string | null> {
      try {
        return await store.getItemAsync(REFRESH_TOKEN_STORAGE_KEY);
      } catch {
        return null;
      }
    },

    async setRefreshToken(token: string | null): Promise<void> {
      await writeOrDelete(REFRESH_TOKEN_STORAGE_KEY, token);
    },

    async clearTokens(): Promise<void> {
      await Promise.all([
        store.deleteItemAsync(ACCESS_TOKEN_STORAGE_KEY).catch(() => undefined),
        store.deleteItemAsync(REFRESH_TOKEN_STORAGE_KEY).catch(() => undefined),
      ]);
    },
  };
}
