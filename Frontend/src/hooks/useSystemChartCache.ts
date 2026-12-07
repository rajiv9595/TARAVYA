"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import type { ApiFetchAuthContext } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import { buildSystemCacheKey } from "@/lib/multi-system-helpers";

export interface CachedSystemResult<TEnvelope> {
  key: string;
  chart: TEnvelope;
  headerCacheStatus: string | null;
  clientCached: boolean;
}

export interface SystemErrorBannerState {
  message: string;
  code: string;
  correlationId: string | null;
}

export type SystemChartFetcher<TRequest, TEnvelope> = (
  auth: ApiFetchAuthContext,
  payload: TRequest,
) => Promise<{ chart: TEnvelope; headerCacheStatus: string | null }>;

/**
 * React 19 ESLint-clean async chart loader with sequence guard, per-request
 * in-memory caching, explicit Refresh bypass, and structured ErrorEnvelope state.
 */
export function useSystemChartCache<TRequest, TEnvelope>(
  profileId: string,
  initialRequest: TRequest,
  fetcher: SystemChartFetcher<TRequest, TEnvelope>,
) {
  const { apiAuth } = useAuth();
  const [bootConfig] = useState<TRequest>(() => initialRequest);
  const [requestConfig, setRequestConfig] = useState<TRequest>(bootConfig);
  const [chartState, setChartState] = useState<CachedSystemResult<TEnvelope> | null>(null);
  const [isFetching, setIsFetching] = useState<boolean>(false);
  const [errorBanner, setErrorBanner] = useState<SystemErrorBannerState | null>(null);

  const memoryCacheRef = useRef<
    Map<string, Omit<CachedSystemResult<TEnvelope>, "clientCached">>
  >(new Map());
  const latestSeqRef = useRef<number>(0);

  const runFetch = useCallback(
    async (nextConfig: TRequest, options: { bypassCache?: boolean } = {}) => {
      if (!profileId) {
        return;
      }
      const cacheKey = buildSystemCacheKey(nextConfig);

      if (!options.bypassCache) {
        const cached = memoryCacheRef.current.get(cacheKey);
        if (cached) {
          setErrorBanner(null);
          setIsFetching(false);
          setChartState({ ...cached, clientCached: true });
          return;
        }
      }

      const seq = latestSeqRef.current + 1;
      latestSeqRef.current = seq;
      setErrorBanner(null);
      setIsFetching(true);

      try {
        const { chart, headerCacheStatus } = await fetcher(apiAuth, nextConfig);
        if (latestSeqRef.current !== seq) {
          return;
        }
        const entry = {
          key: cacheKey,
          chart,
          headerCacheStatus,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setChartState({ ...entry, clientCached: false });
      } catch (err) {
        if (latestSeqRef.current !== seq) {
          return;
        }
        if (err instanceof TaravyaApiError) {
          setErrorBanner({
            message: err.message,
            code: err.code,
            correlationId: err.correlationId,
          });
        } else {
          setErrorBanner({
            message: "Unable to reach TARAVYA calculation endpoint.",
            code: "CHART_FETCH_ERROR",
            correlationId: null,
          });
        }
      } finally {
        if (latestSeqRef.current === seq) {
          setIsFetching(false);
        }
      }
    },
    [apiAuth, fetcher, profileId],
  );

  // Initial mount fetch (no synchronous setState before await to satisfy React 19 lint rules).
  useEffect(() => {
    if (!profileId) {
      return;
    }
    let active = true;
    const cacheKey = buildSystemCacheKey(bootConfig);
    const seq = latestSeqRef.current + 1;
    latestSeqRef.current = seq;

    void (async () => {
      try {
        const { chart, headerCacheStatus } = await fetcher(apiAuth, bootConfig);
        if (!active || latestSeqRef.current !== seq) {
          return;
        }
        const entry = {
          key: cacheKey,
          chart,
          headerCacheStatus,
        };
        memoryCacheRef.current.set(cacheKey, entry);
        setErrorBanner(null);
        setChartState({ ...entry, clientCached: false });
      } catch (err) {
        if (!active || latestSeqRef.current !== seq) {
          return;
        }
        if (err instanceof TaravyaApiError) {
          setErrorBanner({
            message: err.message,
            code: err.code,
            correlationId: err.correlationId,
          });
        } else {
          setErrorBanner({
            message: "Unable to load initial chart data.",
            code: "CHART_INIT_ERROR",
            correlationId: null,
          });
        }
      }
    })();

    return () => {
      active = false;
    };
  }, [apiAuth, bootConfig, fetcher, profileId]);

  const applyConfig = useCallback(
    (patch: Partial<TRequest>) => {
      setRequestConfig((prev) => {
        const nextConfig = { ...prev, ...patch };
        void runFetch(nextConfig);
        return nextConfig;
      });
    },
    [runFetch],
  );

  const replaceConfig = useCallback(
    (nextConfig: TRequest, options: { bypassCache?: boolean } = {}) => {
      setRequestConfig(nextConfig);
      void runFetch(nextConfig, options);
    },
    [runFetch],
  );

  const refresh = useCallback(() => {
    void runFetch(requestConfig, { bypassCache: true });
  }, [requestConfig, runFetch]);

  const currentKey = buildSystemCacheKey(requestConfig);
  const cacheBadgeLabel = chartState
    ? chartState.clientCached
      ? "client_cache"
      : (chartState.headerCacheStatus ?? "computed")
    : "pending";
  const isWaitingFirstPayload = chartState === null && !errorBanner;
  const isUpdatingExisting =
    isFetching || (chartState !== null && chartState.key !== currentKey && !errorBanner);

  return {
    requestConfig,
    chartState,
    isFetching,
    isWaitingFirstPayload,
    isUpdatingExisting,
    cacheBadgeLabel,
    errorBanner,
    applyConfig,
    replaceConfig,
    refresh,
  };
}
