import AsyncStorage from "@react-native-async-storage/async-storage";
import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import type { HealthLiveResponse, UserResponse } from "@taravya/shared/types/taravya";
import Constants from "expo-constants";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  mobileApi,
  mobileApiConfig,
  mobileTokenStorage,
  registerAuthFailureListener,
} from "@/lib/api";
import { clearUserOfflineCache } from "@/lib/offline-cache";
import { isClientOutdated } from "@/lib/semver";

export type AuthStatus = "hydrating" | "authenticated" | "unauthenticated";

export interface AuthContextValue {
  status: AuthStatus;
  user: UserResponse | null;
  appVersion: string;
  healthLive: HealthLiveResponse | null;
  updateRequired: boolean;
  lastHealthError: string | null;
  apiBaseUrl: string;
  apiSource: string;
  apiConfigError: string | null;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  refreshHealth: () => Promise<void>;
  revalidateSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const appVersion = Constants.expoConfig?.version ?? "1.0.0";

  const [status, setStatus] = useState<AuthStatus>("hydrating");
  const [user, setUser] = useState<UserResponse | null>(null);
  const userIdRef = useRef<string | null>(null);
  useEffect(() => {
    userIdRef.current = user?.id ?? null;
  }, [user]);
  const [healthLive, setHealthLive] = useState<HealthLiveResponse | null>(null);
  const [lastHealthError, setLastHealthError] = useState<string | null>(null);

  const performHealthCheck = useCallback(async (isActive?: () => boolean) => {
    if (mobileApiConfig.configError) {
      if (!isActive || isActive()) {
        setLastHealthError(mobileApiConfig.configError);
      }
      return;
    }
    try {
      const live = await mobileApi.fetchHealthLive();
      if (!isActive || isActive()) {
        setHealthLive(live);
        setLastHealthError(null);
      }
    } catch (err) {
      if (!isActive || isActive()) {
        setLastHealthError(
          extractApiErrorMessage(err, "Unable to reach TARAVYA backend health check."),
        );
      }
    }
  }, []);

  const performSessionCheck = useCallback(async (isActive?: () => boolean) => {
    if (mobileApiConfig.configError) {
      if (!isActive || isActive()) {
        setUser(null);
        setStatus("unauthenticated");
      }
      return;
    }
    try {
      const [access, refresh] = await Promise.all([
        mobileTokenStorage.getAccessToken(),
        mobileTokenStorage.getRefreshToken(),
      ]);
      if (!access && !refresh) {
        if (!isActive || isActive()) {
          setUser(null);
          setStatus("unauthenticated");
        }
        return;
      }
      const me = await mobileApi.fetchMe();
      if (!isActive || isActive()) {
        setUser(me);
        setStatus("authenticated");
      }
    } catch {
      await mobileTokenStorage.clearTokens();
      if (!isActive || isActive()) {
        setUser(null);
        setStatus("unauthenticated");
      }
    }
  }, []);

  const refreshHealth = useCallback(async () => {
    await performHealthCheck();
  }, [performHealthCheck]);

  const revalidateSession = useCallback(async () => {
    setStatus("hydrating");
    await performSessionCheck();
  }, [performSessionCheck]);

  useEffect(() => {
    registerAuthFailureListener(() => {
      const currentUid = userIdRef.current;
      if (currentUid) {
        void clearUserOfflineCache(AsyncStorage, currentUid);
      }
      userIdRef.current = null;
      setUser(null);
      setStatus("unauthenticated");
    });
    return () => {
      registerAuthFailureListener(null);
    };
  }, []);

  useEffect(() => {
    let active = true;
    const isActive = () => active;
    void (async () => {
      await Promise.all([
        performSessionCheck(isActive),
        performHealthCheck(isActive),
      ]);
    })();
    return () => {
      active = false;
    };
  }, [performSessionCheck, performHealthCheck]);

  const signIn = useCallback(
    async (email: string, password: string) => {
      if (mobileApiConfig.configError) {
        throw new Error(mobileApiConfig.configError);
      }
      const bundle = await mobileApi.login({ email, password });
      setUser(bundle.user);
      setStatus("authenticated");
      void performHealthCheck();
    },
    [performHealthCheck],
  );

  const signUp = useCallback(
    async (email: string, password: string) => {
      if (mobileApiConfig.configError) {
        throw new Error(mobileApiConfig.configError);
      }
      const bundle = await mobileApi.register({ email, password });
      setUser(bundle.user);
      setStatus("authenticated");
      void performHealthCheck();
    },
    [performHealthCheck],
  );

  const signOut = useCallback(async () => {
    const currentUid = userIdRef.current;
    try {
      await mobileApi.logout();
    } finally {
      if (currentUid) {
        await clearUserOfflineCache(AsyncStorage, currentUid);
      }
      userIdRef.current = null;
      setUser(null);
      setStatus("unauthenticated");
    }
  }, []);

  const updateRequired = useMemo(
    () => isClientOutdated(appVersion, healthLive?.min_mobile_version),
    [appVersion, healthLive?.min_mobile_version],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      appVersion,
      healthLive,
      updateRequired,
      lastHealthError,
      apiBaseUrl: mobileApiConfig.baseUrl ?? "Unconfigured",
      apiSource: mobileApiConfig.source,
      apiConfigError: mobileApiConfig.configError,
      signIn,
      signUp,
      signOut,
      refreshHealth,
      revalidateSession,
    }),
    [
      status,
      user,
      appVersion,
      healthLive,
      updateRequired,
      lastHealthError,
      signIn,
      signUp,
      signOut,
      refreshHealth,
      revalidateSession,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside <AuthProvider />");
  }
  return ctx;
}
