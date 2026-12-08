import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  resolveMobileApiBaseUrl,
  resolveMobileApiBaseUrlDetails,
} from "../lib/env.ts";

describe("resolveMobileApiBaseUrl", () => {
  it("strictly prefers explicit EXPO_PUBLIC_API_BASE_URL and trims trailing slashes", () => {
    const res = resolveMobileApiBaseUrlDetails({
      explicitUrl: " https://api.taravya.in/// ",
      platformOs: "android",
      appEnv: "production",
    });
    assert.deepEqual(res, {
      baseUrl: "https://api.taravya.in",
      source: "env",
      configError: null,
    });
    assert.equal(
      resolveMobileApiBaseUrl({
        explicitUrl: "http://192.168.1.42:8080/",
        platformOs: "ios",
        appEnv: "development",
      }),
      "http://192.168.1.42:8080",
    );
  });

  it("falls back to platform-appropriate local URLs when unset in development/test", () => {
    const androidDev = resolveMobileApiBaseUrlDetails({
      explicitUrl: "",
      platformOs: "android",
      appEnv: "development",
    });
    assert.deepEqual(androidDev, {
      baseUrl: "http://10.0.2.2:8080",
      source: "dev_fallback",
      configError: null,
    });

    const iosDev = resolveMobileApiBaseUrlDetails({
      explicitUrl: undefined,
      platformOs: "ios",
      appEnv: "development",
    });
    assert.deepEqual(iosDev, {
      baseUrl: "http://127.0.0.1:8080",
      source: "dev_fallback",
      configError: null,
    });
  });

  it("rejects missing URLs in production/staging and rejects invalid protocols", () => {
    const prodMissing = resolveMobileApiBaseUrlDetails({
      explicitUrl: "",
      platformOs: "ios",
      appEnv: "production",
    });
    assert.equal(prodMissing.baseUrl, null);
    assert.equal(prodMissing.source, "missing_production");
    assert.match(prodMissing.configError ?? "", /required in production/i);

    assert.throws(
      () =>
        resolveMobileApiBaseUrl({
          explicitUrl: "",
          platformOs: "android",
          appEnv: "production",
        }),
      /EXPO_PUBLIC_API_BASE_URL/,
    );

    const invalidScheme = resolveMobileApiBaseUrlDetails({
      explicitUrl: "ftp://api.taravya.in",
      platformOs: "ios",
      appEnv: "development",
    });
    assert.equal(invalidScheme.source, "invalid");
    assert.equal(invalidScheme.baseUrl, null);
  });
});
