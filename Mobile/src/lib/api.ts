import {
  createMemoryTokenStorage,
  createTaravyaApiClient,
  type TaravyaApiClient,
  type TokenStorageAdapter,
} from "@taravya/shared/api/client";
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";
import { resolveMobileApiBaseUrlDetails } from "./env";
import { createSecureTokenStorage } from "./secure-token-storage";

let authFailureListener: (() => void) | null = null;

export function registerAuthFailureListener(listener: (() => void) | null): void {
  authFailureListener = listener;
}

export const mobileApiConfig = resolveMobileApiBaseUrlDetails({
  platformOs: Platform.OS,
});

export const mobileTokenStorage: TokenStorageAdapter =
  Platform.OS === "web"
    ? createMemoryTokenStorage()
    : createSecureTokenStorage(SecureStore);

export const mobileApi: TaravyaApiClient = createTaravyaApiClient({
  baseUrl: mobileApiConfig.baseUrl ?? "https://unconfigured.taravya.invalid",
  platform: "mobile",
  tokenStorage: mobileTokenStorage,
  onAuthFailure: () => {
    authFailureListener?.();
  },
});
