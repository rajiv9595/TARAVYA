import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  TaravyaApiError,
  createMemoryTokenStorage,
  createTaravyaApiClient,
} from "../index.ts";

describe("createTaravyaApiClient", () => {
  it("handles mobile login, single-flight 401 refresh lock, retry, and logout token rotation", async () => {
    const tokenStorage = createMemoryTokenStorage();
    const seenRequests: { url: string; platform: string | null; auth: string | null; body?: string }[] = [];
    let refreshCalls = 0;
    let accessTokenSeq = 1;

    const fakeFetch: typeof fetch = async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      const headers = new Headers(init?.headers);
      const bodyStr = typeof init?.body === "string" ? init.body : undefined;
      seenRequests.push({
        url,
        platform: headers.get("X-Client-Platform"),
        auth: headers.get("Authorization"),
        body: bodyStr,
      });

      if (url.endsWith("/health/live")) {
        return new Response(
          JSON.stringify({
            status: "ok",
            service: "taravya-backend",
            engine_version: "1.4.0",
            min_mobile_version: "1.0.0",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.endsWith("/api/v1/auth/login")) {
        return new Response(
          JSON.stringify({
            access_token: "access-1",
            refresh_token: "refresh-token-1-long-enough",
            token_type: "bearer",
            expires_in: 900,
            user: {
              id: "u-1",
              email: "mobile@taravya.local",
              role: "user",
              is_active: true,
              created_at: "2026-12-08T00:00:00Z",
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.endsWith("/api/v1/auth/refresh")) {
        refreshCalls += 1;
        accessTokenSeq += 1;
        return new Response(
          JSON.stringify({
            access_token: `access-${accessTokenSeq}`,
            refresh_token: `refresh-token-${accessTokenSeq}-long-enough`,
            token_type: "bearer",
            expires_in: 900,
            user: {
              id: "u-1",
              email: "mobile@taravya.local",
              role: "user",
              is_active: true,
              created_at: "2026-12-08T00:00:00Z",
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.startsWith("https://api.taravya.test/api/v1/profiles")) {
        if (headers.get("Authorization") === "Bearer access-1") {
          return new Response(
            JSON.stringify({ error: { code: "EXPIRED_TOKEN", message: "Expired" } }),
            { status: 401, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(
          JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.endsWith("/api/v1/auth/logout")) {
        return new Response(null, { status: 204 });
      }

      return new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "Missing" } }), {
        status: 404,
      });
    };

    const client = createTaravyaApiClient({
      baseUrl: "https://api.taravya.test/",
      platform: "mobile",
      tokenStorage,
      fetchImpl: fakeFetch,
    });

    const live = await client.fetchHealthLive();
    assert.equal(live.min_mobile_version, "1.0.0");

    const auth = await client.login({ email: "Mobile@Taravya.local", password: "Password1" });
    assert.equal(auth.refresh_token, "refresh-token-1-long-enough");
    assert.equal(await tokenStorage.getAccessToken(), "access-1");
    assert.equal(await tokenStorage.getRefreshToken(), "refresh-token-1-long-enough");

    // Fire two concurrent calls while access-1 triggers 401 -> single refresh call unlocks both
    const [p1, p2] = await Promise.all([
      client.fetchProfilesPage({ limit: 20, offset: 0 }),
      client.fetchProfilesPage({ limit: 20, offset: 20 }),
    ]);
    assert.equal(p1.total, 0);
    assert.equal(p2.total, 0);
    assert.equal(refreshCalls, 1);
    assert.equal(await tokenStorage.getAccessToken(), "access-2");
    assert.equal(await tokenStorage.getRefreshToken(), "refresh-token-2-long-enough");

    const loginReq = seenRequests.find((r) => r.url.endsWith("/api/v1/auth/login"));
    assert.equal(loginReq?.platform, "mobile");

    const refreshReq = seenRequests.find((r) => r.url.endsWith("/api/v1/auth/refresh"));
    assert.equal(refreshReq?.platform, "mobile");
    assert.deepEqual(JSON.parse(refreshReq?.body ?? "{}"), {
      refresh_token: "refresh-token-1-long-enough",
    });

    await client.logout();
    const logoutReq = seenRequests.find((r) => r.url.endsWith("/api/v1/auth/logout"));
    assert.equal(logoutReq?.platform, "mobile");
    assert.deepEqual(JSON.parse(logoutReq?.body ?? "{}"), {
      refresh_token: "refresh-token-2-long-enough",
    });
    assert.equal(await tokenStorage.getAccessToken(), null);
    assert.equal(await tokenStorage.getRefreshToken(), null);
  });

  it("clears tokens and triggers onAuthFailure when mobile refresh returns 401", async () => {
    const tokenStorage = createMemoryTokenStorage({
      accessToken: "stale-access",
      refreshToken: "stale-refresh-token-123456",
    });
    let failureNotified = false;

    const fakeFetch: typeof fetch = async () =>
      new Response(
        JSON.stringify({
          error: {
            code: "REFRESH_TOKEN_REUSED",
            message: "Token family revoked",
            details: { errors: [{ loc: ["body", "email"], msg: "Invalid format" }] },
            correlation_id: "cid-1",
          },
        }),
        { status: 401, headers: { "Content-Type": "application/json", "Retry-After": "15" } },
      );

    const client = createTaravyaApiClient({
      baseUrl: "http://127.0.0.1:8080",
      platform: "mobile",
      tokenStorage,
      fetchImpl: fakeFetch,
      onAuthFailure: () => {
        failureNotified = true;
      },
    });

    await assert.rejects(
      async () => client.fetchProfilesPage(),
      (err: unknown) => {
        assert.ok(err instanceof TaravyaApiError);
        assert.equal(err.status, 401);
        assert.equal(err.code, "REFRESH_TOKEN_REUSED");
        assert.equal(err.fieldErrors.email, "Invalid format");
        assert.equal(err.retryAfterSeconds, 15);
        assert.equal(err.correlationId, "cid-1");
        return true;
      },
    );
    assert.equal(failureNotified, true);
    assert.equal(await tokenStorage.getAccessToken(), null);
    assert.equal(await tokenStorage.getRefreshToken(), null);
  });
});
