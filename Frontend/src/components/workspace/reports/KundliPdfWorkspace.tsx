"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import {
  NoActiveProfileCard,
  SystemErrorBanner,
} from "@/components/workspace/shared/SystemSharedChrome";
import type { SystemErrorBannerState } from "@/hooks/useSystemChartCache";
import {
  downloadKundliPdf,
  enqueueKundliReport,
  fetchJobStatus,
} from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import {
  JOB_POLL_INTERVAL_MS,
  MAX_JOB_POLL_ATTEMPTS,
  buildDefaultKundliReportRequest,
  formatByteSize,
  isTerminalJobStatus,
  loadSessionTrackedJobs,
  saveSessionTrackedJobs,
  shouldContinueJobPolling,
} from "@/lib/milestone4-helpers";
import {
  BHAVA_SYSTEM_OPTIONS,
  DASHA_YEAR_LENGTH_OPTIONS,
  HOUSE_SYSTEM_OPTIONS,
  SIDEREAL_AYANAMSA_OPTIONS,
  SUNRISE_CONVENTION_OPTIONS,
} from "@/lib/vedic-helpers";
import type {
  KundliReportRequestPayload,
  TrackedPdfJobRecord,
} from "@/types/milestone4";
import type { ProfileResponse } from "@/types/taravya";
import type {
  AyanamsaOption,
  BhavaChalitSystemOption,
  DashaYearLengthOption,
  HouseSystemOption,
  NodeTypeOption,
  SunriseConventionOption,
} from "@/types/vedic";

interface KundliPdfWorkspaceProps {
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
}

function formatUtcShort(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().replace("T", " ").slice(0, 19) + "Z";
}

function StatusBadge({ status }: { status: string }) {
  const styles =
    status === "completed"
      ? "border-[#9A6B26] bg-[#F5F0E6] text-[#1E1B18] font-semibold"
      : status === "failed" || status === "dead_lettered"
        ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0] font-semibold"
        : status === "running"
          ? "border-[#9A6B26] bg-[#FAF7F0] text-[#9A6B26] font-semibold"
          : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449]";
  return (
    <span
      className={`inline-block border px-2 py-0.5 rounded-[2px] font-mono text-[10px] uppercase tracking-[0.08em] ${styles}`}
    >
      {status}
    </span>
  );
}

export function KundliPdfWorkspace({
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
}: KundliPdfWorkspaceProps) {
  const { user, apiAuth } = useAuth();
  const userId = user?.id ?? "";
  const profileId = activeProfile?.id ?? "";

  const [reportConfig, setReportConfig] = useState<KundliReportRequestPayload>(() =>
    buildDefaultKundliReportRequest(profileId),
  );
  const [rulesExpanded, setRulesExpanded] = useState<boolean>(false);
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() =>
    crypto.randomUUID(),
  );
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [checkingJobId, setCheckingJobId] = useState<string | null>(null);
  const [downloadingJobId, setDownloadingJobId] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<SystemErrorBannerState | null>(null);
  const [downloadNotice, setDownloadNotice] = useState<string | null>(null);

  const [jobs, setJobs] = useState<TrackedPdfJobRecord[]>(() =>
    loadSessionTrackedJobs(userId),
  );
  const jobsRef = useRef<TrackedPdfJobRecord[]>(jobs);

  // Sync ref and sessionStorage safely outside render
  useEffect(() => {
    jobsRef.current = jobs;
    if (userId) {
      saveSessionTrackedJobs(userId, jobs);
    }
  }, [jobs, userId]);

  const applyConfigPatch = (patch: Partial<KundliReportRequestPayload>) => {
    setReportConfig((prev) => ({ ...prev, ...patch, profile_id: profileId }));
    setIdempotencyKey(crypto.randomUUID());
  };

  const handleResetConfig = () => {
    setReportConfig(buildDefaultKundliReportRequest(profileId));
    setIdempotencyKey(crypto.randomUUID());
  };

  const applyJobStatusUpdate = useCallback(
    (
      jobId: string,
      statusRes: Awaited<ReturnType<typeof fetchJobStatus>>,
      incrementPollCount: boolean,
    ) => {
      setJobs((prev) =>
        prev.map((item) => {
          if (item.jobId !== jobId) return item;
          return {
            ...item,
            status: statusRes.status,
            attempts: statusRes.attempts,
            maxAttempts: statusRes.max_attempts,
            correlationId: statusRes.correlation_id ?? item.correlationId,
            updatedAt: statusRes.updated_at,
            completedAt: statusRes.completed_at ?? item.completedAt,
            resultMetadata: statusRes.result_metadata ?? item.resultMetadata,
            errorMessage: statusRes.error_message ?? null,
            pollCount: incrementPollCount ? item.pollCount + 1 : item.pollCount,
          };
        }),
      );
    },
    [],
  );

  // Determine whether any session job requires background polling
  const hasPollableJobs = jobs.some((job) =>
    shouldContinueJobPolling(job.status, job.pollCount),
  );

  useEffect(() => {
    if (!hasPollableJobs) {
      return;
    }
    let cancelled = false;

    const timerId = window.setInterval(() => {
      const targets = jobsRef.current.filter((job) =>
        shouldContinueJobPolling(job.status, job.pollCount),
      );
      if (targets.length === 0) {
        return;
      }

      void Promise.allSettled(
        targets.map(async (target) => {
          const statusRes = await fetchJobStatus(apiAuth, target.jobId);
          if (!cancelled) {
            applyJobStatusUpdate(target.jobId, statusRes, true);
          }
        }),
      );
    }, JOB_POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      window.clearInterval(timerId);
    };
  }, [apiAuth, applyJobStatusUpdate, hasPollableJobs]);

  const submitKundliGeneration = async (
    payload: KundliReportRequestPayload,
    idemKey: string,
    targetProfileName: string,
  ) => {
    setSubmitting(true);
    setErrorBanner(null);
    setDownloadNotice(null);

    try {
      const { accepted, replayed } = await enqueueKundliReport(
        apiAuth,
        payload,
        idemKey,
      );
      const summary = `${payload.ayanamsa} · ${payload.house_system} · L${payload.vimshottari_max_level}`;
      const newRecord: TrackedPdfJobRecord = {
        jobId: accepted.id,
        profileId: accepted.profile_id ?? payload.profile_id,
        profileName: targetProfileName,
        configSummary: summary,
        status: accepted.status,
        attempts: 0,
        maxAttempts: 3,
        correlationId: accepted.correlation_id ?? null,
        idempotencyKey: idemKey,
        replayed,
        createdAt: accepted.created_at,
        updatedAt: accepted.created_at,
        completedAt: null,
        resultMetadata: null,
        errorMessage: null,
        pollCount: 0,
      };

      setJobs((prev) => {
        const existingIdx = prev.findIndex((j) => j.jobId === accepted.id);
        if (existingIdx >= 0) {
          const copy = [...prev];
          copy[existingIdx] = {
            ...copy[existingIdx],
            replayed: true,
            status: accepted.status,
            pollCount: 0,
          };
          return copy;
        }
        return [newRecord, ...prev];
      });

      // Rotate key so a subsequent manual submission creates a distinct job
      setIdempotencyKey(crypto.randomUUID());
    } catch (err) {
      if (err instanceof TaravyaApiError) {
        setErrorBanner({
          message: err.message,
          code: err.code,
          correlationId: err.correlationId,
        });
      } else {
        setErrorBanner({
          message: "Unable to enqueue Kundli PDF generation job.",
          code: "PDF_ENQUEUE_ERROR",
          correlationId: null,
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleManualCheckStatus = async (job: TrackedPdfJobRecord) => {
    setCheckingJobId(job.jobId);
    setErrorBanner(null);
    try {
      const statusRes = await fetchJobStatus(apiAuth, job.jobId);
      setJobs((prev) =>
        prev.map((item) =>
          item.jobId === job.jobId
            ? {
                ...item,
                status: statusRes.status,
                attempts: statusRes.attempts,
                maxAttempts: statusRes.max_attempts,
                correlationId: statusRes.correlation_id ?? item.correlationId,
                updatedAt: statusRes.updated_at,
                completedAt: statusRes.completed_at ?? item.completedAt,
                resultMetadata: statusRes.result_metadata ?? item.resultMetadata,
                errorMessage: statusRes.error_message ?? null,
                pollCount: 0,
              }
            : item,
        ),
      );
    } catch (err) {
      if (err instanceof TaravyaApiError) {
        setErrorBanner({
          message: err.message,
          code: err.code,
          correlationId: err.correlationId,
        });
      } else {
        setErrorBanner({
          message: `Failed checking status for job ${job.jobId}.`,
          code: "JOB_POLL_ERROR",
          correlationId: null,
        });
      }
    } finally {
      setCheckingJobId(null);
    }
  };

  const handleDownloadPdf = async (job: TrackedPdfJobRecord) => {
    setDownloadingJobId(job.jobId);
    setErrorBanner(null);
    setDownloadNotice(null);

    const fallbackName = `kundli-${job.profileId ?? job.jobId}.pdf`;
    try {
      const { blob, filename, sha256Hex } = await downloadKundliPdf(
        apiAuth,
        job.jobId,
        fallbackName,
      );
      const objectUrl = URL.createObjectURL(blob);
      try {
        const anchor = document.createElement("a");
        anchor.href = objectUrl;
        anchor.download = filename;
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
      } finally {
        URL.revokeObjectURL(objectUrl);
      }

      setDownloadNotice(
        `Downloaded "${filename}" (${formatByteSize(blob.size)})${
          sha256Hex ? ` · SHA-256 ${sha256Hex.slice(0, 12)}…` : ""
        }.`,
      );
    } catch (err) {
      if (err instanceof TaravyaApiError) {
        setErrorBanner({
          message: err.message,
          code: err.code,
          correlationId: err.correlationId,
        });
      } else {
        setErrorBanner({
          message: `Failed downloading PDF artifact for job ${job.jobId}.`,
          code: "PDF_DOWNLOAD_ERROR",
          correlationId: null,
        });
      }
    } finally {
      setDownloadingJobId(null);
    }
  };

  if (!activeProfile) {
    return (
      <NoActiveProfileCard
        systemTitle="Asynchronous Kundli PDF Dossier"
        description="PDF Kundli rendering dispatches a Parashari Swiss Ephemeris calculation job to the ARQ background worker tied to an immutable Birth Profile."
        onOpenNewProfileDrawer={onOpenNewProfileDrawer}
        onSelectProfilesTab={onSelectProfilesTab}
      />
    );
  }

  return (
    <div className="space-y-5">
      {/* Configuration & Enqueue Panel */}
      <header className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#D8CFC0] pb-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
                ARQ Background Worker · PDF Export
              </span>
              <span className="font-mono text-[10px] text-[#5C5449] border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px]">
                POST /api/v1/reports/kundli (202)
              </span>
            </div>
            <h1 className="mt-1 font-serif text-[21px] font-semibold text-[#1E1B18]">
              Kundli PDF Dossier · {activeProfile.name}
            </h1>
            <p className="font-mono text-[11px] text-[#5C5449] tabular-nums">
              {activeProfile.birth_date} · {activeProfile.birth_time} ·{" "}
              {activeProfile.iana_timezone}
              {activeProfile.place_name ? ` · ${activeProfile.place_name}` : ""}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setRulesExpanded((prev) => !prev)}
              aria-expanded={rulesExpanded}
              className={`border px-3 py-1.5 text-[12px] font-medium rounded-[2px] cursor-pointer ${
                rulesExpanded
                  ? "border-[#9A6B26] bg-[#F5F0E6] text-[#1E1B18]"
                  : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449] hover:border-[#7C241D]"
              }`}
            >
              {rulesExpanded ? "Hide Advanced Rules" : "Advanced Rules"}
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={() =>
                void submitKundliGeneration(
                  reportConfig,
                  idempotencyKey,
                  activeProfile.name,
                )
              }
              className="border border-[#7C241D] bg-[#7C241D] px-4 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 cursor-pointer"
            >
              {submitting ? "Dispatching Job..." : "Generate Kundli PDF"}
            </button>
          </div>
        </div>

        {/* Primary Configuration */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Ayanamsa
            </span>
            <select
              value={reportConfig.ayanamsa}
              onChange={(e) =>
                applyConfigPatch({ ayanamsa: e.target.value as AyanamsaOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono rounded-[2px]"
            >
              {SIDEREAL_AYANAMSA_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              House System
            </span>
            <select
              value={reportConfig.house_system}
              onChange={(e) =>
                applyConfigPatch({ house_system: e.target.value as HouseSystemOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono rounded-[2px]"
            >
              {HOUSE_SYSTEM_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Lunar Node Type
            </span>
            <select
              value={reportConfig.node_type}
              onChange={(e) =>
                applyConfigPatch({ node_type: e.target.value as NodeTypeOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono rounded-[2px]"
            >
              <option value="mean">Mean Node</option>
              <option value="true">True Node</option>
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Vimshottari Depth
            </span>
            <select
              value={reportConfig.vimshottari_max_level}
              onChange={(e) =>
                applyConfigPatch({
                  vimshottari_max_level: Number.parseInt(e.target.value, 10) as 2 | 3 | 4,
                })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono rounded-[2px]"
            >
              <option value={2}>Level 2 (Antardasha)</option>
              <option value={3}>Level 3 (Pratyantardasha)</option>
              <option value={4}>Level 4 (Sookshma)</option>
            </select>
          </label>
        </div>

        {/* Collapsible Advanced Parashari Rules */}
        {rulesExpanded && (
          <div className="border-t border-[#D8CFC0] pt-3 space-y-3 bg-[#F5F0E6]/60 p-3 rounded-[2px]">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                Extended PDF Calculation Rules
              </span>
              <button
                type="button"
                onClick={handleResetConfig}
                className="font-mono text-[11px] text-[#7C241D] hover:underline cursor-pointer"
              >
                Reset to Defaults
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[#5C5449]">Sunrise Convention</span>
                <select
                  value={reportConfig.sunrise_convention}
                  onChange={(e) =>
                    applyConfigPatch({
                      sunrise_convention: e.target.value as SunriseConventionOption,
                    })
                  }
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono rounded-[2px]"
                >
                  {SUNRISE_CONVENTION_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[#5C5449]">Bhava Chalit System</span>
                <select
                  value={reportConfig.bhava_system}
                  onChange={(e) =>
                    applyConfigPatch({
                      bhava_system: e.target.value as BhavaChalitSystemOption,
                    })
                  }
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono rounded-[2px]"
                >
                  {BHAVA_SYSTEM_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[#5C5449]">Dasha Year Length</span>
                <select
                  value={reportConfig.dasha_year_length}
                  onChange={(e) =>
                    applyConfigPatch({
                      dasha_year_length: e.target.value as DashaYearLengthOption,
                    })
                  }
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1.5 text-[11px] font-mono rounded-[2px]"
                >
                  {DASHA_YEAR_LENGTH_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </div>
        )}

        <div className="font-mono text-[10px] text-[#5C5449] flex flex-wrap items-center justify-between gap-2 pt-1">
          <span>Active Request Idempotency-Key: {idempotencyKey}</span>
          <span>Bearer-authenticated stream download (zero token query params)</span>
        </div>
      </header>

      {errorBanner && (
        <SystemErrorBanner
          error={errorBanner}
          onRetry={() =>
            void submitKundliGeneration(reportConfig, idempotencyKey, activeProfile.name)
          }
        />
      )}

      {downloadNotice && (
        <div className="border border-[#9A6B26] bg-[#FAF7F0] px-4 py-2.5 rounded-[2px] flex items-center justify-between gap-4 text-[12px] font-mono text-[#1E1B18]">
          <span>{downloadNotice}</span>
          <button
            type="button"
            onClick={() => setDownloadNotice(null)}
            className="text-[11px] text-[#5C5449] hover:text-[#1E1B18] cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Session Report Jobs Ledger */}
      <section
        aria-label="Kundli Report Jobs Ledger"
        className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2.5">
          <div>
            <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
              Report Jobs Ledger
            </h2>
            <p className="text-[12px] text-[#5C5449]">
              Automatically polls queued/running jobs every 2.0s (bounded to{" "}
              {MAX_JOB_POLL_ATTEMPTS} polls) and restores active session jobs across reloads.
            </p>
          </div>
          {jobs.length > 0 && (
            <button
              type="button"
              onClick={() => setJobs([])}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 text-[11px] font-mono text-[#5C5449] rounded-[2px] hover:border-[#7C241D] hover:text-[#7C241D] cursor-pointer"
            >
              Clear Session Ledger
            </button>
          )}
        </div>

        {jobs.length === 0 ? (
          <div className="py-8 text-center text-[13px] text-[#5C5449]">
            No PDF export jobs dispatched in this session yet. Click{" "}
            <strong className="text-[#1E1B18]">Generate Kundli PDF</strong> above to enqueue
            an ARQ render task.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[12px]">
              <thead>
                <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                  <th className="py-2 pr-3">Job ID &amp; Corr.</th>
                  <th className="py-2 px-3">Native &amp; Rules</th>
                  <th className="py-2 px-3">Status</th>
                  <th className="py-2 px-3">Attempts</th>
                  <th className="py-2 px-3">Artifact</th>
                  <th className="py-2 px-3">Timestamps</th>
                  <th className="py-2 pl-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#D8CFC0]/70 tabular-nums">
                {jobs.map((job) => {
                  const pollPausedByCap =
                    !isTerminalJobStatus(job.status) &&
                    job.pollCount >= MAX_JOB_POLL_ATTEMPTS;
                  const canRetry =
                    job.status === "failed" || job.status === "dead_lettered";
                  const sizeLabel = formatByteSize(job.resultMetadata?.size_bytes);
                  const shaSnippet =
                    typeof job.resultMetadata?.sha256_hex === "string"
                      ? job.resultMetadata.sha256_hex.slice(0, 12)
                      : null;

                  return (
                    <tr key={job.jobId} className="hover:bg-[#F5F0E6]/60 align-top">
                      <td className="py-2.5 pr-3 font-mono text-[11px]">
                        <div title={job.jobId} className="font-semibold text-[#1E1B18]">
                          {job.jobId.slice(0, 8)}…{job.jobId.slice(-4)}
                        </div>
                        {job.correlationId && (
                          <div
                            title={`correlation_id: ${job.correlationId}`}
                            className="text-[10px] text-[#5C5449]"
                          >
                            cid: {job.correlationId.slice(0, 10)}
                          </div>
                        )}
                        {job.replayed && (
                          <span className="inline-block mt-0.5 text-[9px] uppercase text-[#9A6B26] border border-[#9A6B26]/50 px-1 rounded-[2px]">
                            Idemp. Replay
                          </span>
                        )}
                      </td>

                      <td className="py-2.5 px-3">
                        <div className="font-serif font-medium text-[#1E1B18]">
                          {job.profileName}
                        </div>
                        <div className="font-mono text-[10px] text-[#5C5449]">
                          {job.configSummary}
                        </div>
                        {job.errorMessage && (
                          <div className="mt-1 text-[11px] text-[#7C241D]">
                            {job.errorMessage}
                          </div>
                        )}
                        {pollPausedByCap && (
                          <div className="mt-1 font-mono text-[10px] text-[#9A6B26]">
                            Auto-poll cap reached ({MAX_JOB_POLL_ATTEMPTS}); check manually.
                          </div>
                        )}
                      </td>

                      <td className="py-2.5 px-3">
                        <StatusBadge status={job.status} />
                      </td>

                      <td className="py-2.5 px-3 font-mono text-[#1E1B18]">
                        {job.attempts} / {job.maxAttempts}
                      </td>

                      <td className="py-2.5 px-3 font-mono text-[11px] text-[#5C5449]">
                        {job.status === "completed" ? (
                          <div>
                            <div className="text-[#1E1B18]">{sizeLabel}</div>
                            {shaSnippet && (
                              <div className="text-[10px]">sha: {shaSnippet}…</div>
                            )}
                          </div>
                        ) : (
                          <span>—</span>
                        )}
                      </td>

                      <td className="py-2.5 px-3 font-mono text-[10px] text-[#5C5449] space-y-0.5">
                        <div>Enq: {formatUtcShort(job.createdAt)}</div>
                        {job.completedAt && (
                          <div className="text-[#1E1B18]">
                            Done: {formatUtcShort(job.completedAt)}
                          </div>
                        )}
                      </td>

                      <td className="py-2.5 pl-3 text-right space-x-2 whitespace-nowrap">
                        {job.status === "completed" && (
                          <button
                            type="button"
                            disabled={downloadingJobId === job.jobId}
                            onClick={() => void handleDownloadPdf(job)}
                            className="border border-[#7C241D] bg-[#7C241D] px-2.5 py-1 text-[11px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 cursor-pointer"
                          >
                            {downloadingJobId === job.jobId
                              ? "Downloading..."
                              : "Download PDF"}
                          </button>
                        )}

                        {job.status !== "completed" && (
                          <button
                            type="button"
                            disabled={checkingJobId === job.jobId}
                            onClick={() => void handleManualCheckStatus(job)}
                            className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 text-[11px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] disabled:opacity-50 cursor-pointer"
                          >
                            {checkingJobId === job.jobId ? "Checking..." : "Check Status"}
                          </button>
                        )}

                        {canRetry && (
                          <button
                            type="button"
                            disabled={submitting}
                            onClick={() =>
                              void submitKundliGeneration(
                                {
                                  ...reportConfig,
                                  profile_id: job.profileId ?? profileId,
                                },
                                crypto.randomUUID(),
                                job.profileName,
                              )
                            }
                            className="border border-[#7C241D] bg-[#FAF7F0] px-2.5 py-1 text-[11px] font-medium text-[#7C241D] rounded-[2px] hover:bg-[#7C241D] hover:text-[#FAF7F0] disabled:opacity-50 cursor-pointer"
                          >
                            Retry Generation
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
