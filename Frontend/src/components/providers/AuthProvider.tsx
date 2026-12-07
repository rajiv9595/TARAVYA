"use client";

import { useRouter } from "next/navigation";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import type { ApiFetchAuthContext } from "@/lib/api-client";
import { parseTaravyaError, safeParseJson, TaravyaApiError } from "@/lib/api-errors";
import type { ClientSessionResponse, UserResponse } from "@/types/taravya";

type AuthStatus = "loading" | "authenticated" | "unauthenticated";

interface AuthContextValue {
  status: AuthStatus;
  user: UserResponse | null;
  accessToken: string | null;
  apiAuth: ApiFetchAuthContext;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<string | null>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

// Module-level session memory (never persisted to localStorage) + single-flight deduplication.
let memoryAccessToken: string | null = null;
let memoryUser: UserResponse | null = null;
let sessionBootstrapPromise: Promise<ClientSessionResponse | null> | null = null;
let refreshInFlightPromise: Promise<string | null> | null = null;

async function fetchInitialSessionOnce(): Promise<ClientSessionResponse | null> {
  if (memoryAccessToken && memoryUser) {
    return {
      authenticated: true,
      access_token: memoryAccessToken,
      expires_in: null,
      user: memoryUser,
    };
  }
  if (!sessionBootstrapPromise) {
    sessionBootstrapPromise = (async () => {
      try {
        const res = await fetch("/api/auth/session", {
          method: "GET",
          credentials: "same-origin",
          cache: "no-store",
        });
        const body = await safeParseJson(res);
        if (!res.ok || typeof body !== "object" || body === null) {
          return null;
        }
        return body as ClientSessionResponse;
      } catch {
        return null;
      }
    })();
  }
  return sessionBootstrapPromise;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<UserResponse | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const tokenRef = useRef<string | null>(null);

  const applyAuthenticated = useCallback((session: ClientSessionResponse) => {
    const token = session.access_token;
    const nextUser = session.user;
    if (!token || !nextUser) {
      return;
    }
    memoryAccessToken = token;
    memoryUser = nextUser;
    tokenRef.current = token;
    setAccessToken(token);
    setUser(nextUser);
    setStatus("authenticated");
  }, []);

  const clearSessionState = useCallback(() => {
    memoryAccessToken = null;
    memoryUser = null;
    sessionBootstrapPromise = null;
    tokenRef.current = null;
    setAccessToken(null);
    setUser(null);
    setStatus("unauthenticated");
  }, []);

  useEffect(() => {
    let active = true;
    void (async () => {
      const session = await fetchInitialSessionOnce();
      if (!active) {
        return;
      }
      if (session?.authenticated && session.access_token && session.user) {
        applyAuthenticated(session);
      } else {
        clearSessionState();
      }
    })();
    return () => {
      active = false;
    };
  }, [applyAuthenticated, clearSessionState]);

  const refreshSession = useCallback(async (): Promise<string | null> => {
    if (!refreshInFlightPromise) {
      refreshInFlightPromise = (async () => {
        try {
          const res = await fetch("/api/auth/refresh", {
            method: "POST",
            credentials: "same-origin",
            cache: "no-store",
          });
          const body = await safeParseJson(res);
          if (!res.ok || typeof body !== "object" || body === null) {
            clearSessionState();
            return null;
          }
          const session = body as ClientSessionResponse;
          if (!session.authenticated || !session.access_token || !session.user) {
            clearSessionState();
            return null;
          }
          applyAuthenticated(session);
          sessionBootstrapPromise = Promise.resolve(session);
          return session.access_token;
        } catch {
          return null;
        } finally {
          refreshInFlightPromise = null;
        }
      })();
    }
    return refreshInFlightPromise;
  }, [applyAuthenticated, clearSessionState]);

  const submitAuthBff = useCallback(
    async (endpoint: string, email: string, password: string): Promise<void> => {
      let response: Response;
      try {
        response = await fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ email: email.trim().toLowerCase(), password }),
        });
      } catch {
        throw new TaravyaApiError({
          status: 0,
          code: "NETWORK_ERROR",
          message: "Network request failed while contacting TARAVYA authentication BFF.",
        });
      }

      const body = await safeParseJson(response);
      if (!response.ok) {
        throw parseTaravyaError(response.status, body, response.headers);
      }

      const session = body as ClientSessionResponse;
      if (!session.authenticated || !session.access_token || !session.user) {
        throw new TaravyaApiError({
          status: 500,
          code: "INVALID_AUTH_RESPONSE",
          message: "Authentication succeeded but session payload was incomplete.",
        });
      }

      sessionBootstrapPromise = Promise.resolve(session);
      applyAuthenticated(session);
    },
    [applyAuthenticated],
  );

  const login = useCallback(
    async (email: string, password: string) => {
      await submitAuthBff("/api/auth/login", email, password);
    },
    [submitAuthBff],
  );

  const register = useCallback(
    async (email: string, password: string) => {
      await submitAuthBff("/api/auth/register", email, password);
    },
    [submitAuthBff],
  );

  const logout = useCallback(async () => {
    const currentToken = tokenRef.current;
    try {
      await fetch("/api/auth/logout", {
        method: "POST",
        credentials: "same-origin",
        headers: currentToken ? { Authorization: `Bearer ${currentToken}` } : undefined,
      });
    } catch {
      // Clear client state even if network request fails.
    } finally {
      clearSessionState();
      router.replace("/login");
    }
  }, [clearSessionState, router]);

  const apiAuth = useMemo<ApiFetchAuthContext>(
    () => ({
      getAccessToken: () => tokenRef.current,
      refreshAccessToken: refreshSession,
    }),
    [refreshSession],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      accessToken,
      apiAuth,
      login,
      register,
      logout,
      refreshSession,
    }),
    [accessToken, apiAuth, login, logout, refreshSession, register, status, user],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
