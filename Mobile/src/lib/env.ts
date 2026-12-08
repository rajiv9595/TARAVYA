export interface ResolveApiBaseUrlOptions {
  explicitUrl?: string | null;
  platformOs?: string;
  appEnv?: string | null;
}

export interface ApiBaseUrlResolution {
  baseUrl: string | null;
  source: "env" | "dev_fallback" | "invalid" | "missing_production";
  configError: string | null;
}

function normalizeHttpBaseUrl(raw: string): string | null {
  const trimmed = raw.trim().replace(/\/+$/, "");
  if (!trimmed) {
    return null;
  }
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null;
    }
    return trimmed;
  } catch {
    return null;
  }
}

export function resolveMobileApiBaseUrlDetails(
  options: ResolveApiBaseUrlOptions = {},
): ApiBaseUrlResolution {
  const rawExplicit =
    options.explicitUrl !== undefined
      ? options.explicitUrl
      : process.env.EXPO_PUBLIC_API_BASE_URL;
  const rawAppEnv =
    options.appEnv !== undefined
      ? options.appEnv
      : process.env.EXPO_PUBLIC_APP_ENV ?? process.env.NODE_ENV;
  const appEnv = (rawAppEnv ?? "development").trim().toLowerCase();
  const isProduction = appEnv === "production" || appEnv === "staging";

  if (typeof rawExplicit === "string" && rawExplicit.trim().length > 0) {
    const normalized = normalizeHttpBaseUrl(rawExplicit);
    if (!normalized) {
      return {
        baseUrl: null,
        source: "invalid",
        configError:
          "EXPO_PUBLIC_API_BASE_URL must be a valid http:// or https:// URL.",
      };
    }
    return {
      baseUrl: normalized,
      source: "env",
      configError: null,
    };
  }

  if (isProduction) {
    return {
      baseUrl: null,
      source: "missing_production",
      configError:
        "EXPO_PUBLIC_API_BASE_URL is required in production and staging builds.",
    };
  }

  const os = (options.platformOs ?? "ios").trim().toLowerCase();
  return {
    baseUrl: os === "android" ? "http://10.0.2.2:8080" : "http://127.0.0.1:8080",
    source: "dev_fallback",
    configError: null,
  };
}

export function resolveMobileApiBaseUrl(
  options: ResolveApiBaseUrlOptions = {},
): string {
  const resolved = resolveMobileApiBaseUrlDetails(options);
  if (!resolved.baseUrl) {
    throw new Error(
      resolved.configError ?? "Unable to resolve TARAVYA API base URL.",
    );
  }
  return resolved.baseUrl;
}
