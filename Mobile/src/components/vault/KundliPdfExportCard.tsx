import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import {
  formatByteSize,
  JOB_POLL_INTERVAL_MS,
  shouldContinueJobPolling,
} from "@taravya/shared/helpers/milestone4-helpers";
import { buildDefaultVedicRequest } from "@taravya/shared/helpers/vedic-helpers";
import type { JobResultMetadataPayload } from "@taravya/shared/types/milestone4";
import type { ProfileResponse } from "@taravya/shared/types/taravya";
import type { AyanamsaOption } from "@taravya/shared/types/vedic";
import { File, Paths } from "expo-file-system";
import * as Sharing from "expo-sharing";
import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Platform, StyleSheet, Text, View } from "react-native";
import { ArchivalBadge, type ArchivalBadgeTone } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { mobileApi, mobileApiConfig, mobileTokenStorage } from "@/lib/api";
import { generateIdempotencyKey } from "@/lib/idempotency";
import {
  derivePdfJobUiPhase,
  formatPdfPhaseLabel,
  type PdfExportPhase,
  sanitizePdfFilename,
} from "@/lib/pdf-export-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export interface KundliPdfExportCardProps {
  activeProfile: ProfileResponse | null;
  ayanamsa: AyanamsaOption;
}

interface TrackedProfileJob {
  jobId: string;
  status: string;
  pollCount: number;
  replayed: boolean;
  resultMetadata: JobResultMetadataPayload | null;
  errorMessage: string | null;
}

function phaseBadgeTone(phase: PdfExportPhase): ArchivalBadgeTone {
  if (phase === "ready") {
    return "sage";
  }
  if (phase === "failed" || phase === "timed_out") {
    return "crimson";
  }
  if (phase === "idle") {
    return "neutral";
  }
  return "gold";
}

export function KundliPdfExportCard({
  activeProfile,
  ayanamsa,
}: KundliPdfExportCardProps) {
  const [jobsByProfile, setJobsByProfile] = useState<
    Record<string, TrackedProfileJob>
  >({});
  const [enqueuing, setEnqueuing] = useState(false);
  const [sharingPdf, setSharingPdf] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string | null>(null);

  const profileId = activeProfile?.id ?? null;
  const activeJob = profileId ? jobsByProfile[profileId] ?? null : null;

  const derivedPhase: PdfExportPhase = enqueuing
    ? "enqueuing"
    : sharingPdf
      ? "downloading"
      : activeJob
        ? derivePdfJobUiPhase(activeJob.status, activeJob.pollCount)
        : "idle";

  const isPolling =
    Boolean(activeJob) &&
    shouldContinueJobPolling(activeJob!.status, activeJob!.pollCount);

  useEffect(() => {
    if (!profileId || !activeJob || !isPolling) {
      return;
    }
    let cancelled = false;
    const jobId = activeJob.jobId;

    const timerId = setInterval(() => {
      void mobileApi
        .fetchJobStatus(jobId)
        .then((statusRes) => {
          if (cancelled) {
            return;
          }
          setJobsByProfile((prev) => {
            const current = prev[profileId];
            if (!current || current.jobId !== jobId) {
              return prev;
            }
            return {
              ...prev,
              [profileId]: {
                ...current,
                status: statusRes.status,
                pollCount: current.pollCount + 1,
                resultMetadata: statusRes.result_metadata ?? current.resultMetadata,
                errorMessage: statusRes.error_message ?? null,
              },
            };
          });
        })
        .catch(() => {
          // Allow next scheduled poll to recover transient glitches gracefully.
        });
    }, JOB_POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      clearInterval(timerId);
    };
  }, [profileId, activeJob, isPolling]);

  const handleGeneratePdf = useCallback(async () => {
    if (!activeProfile || enqueuing || sharingPdf) {
      return;
    }
    setEnqueuing(true);
    setErrorMsg(null);
    setStatusNote(null);

    const idemKey = generateIdempotencyKey();
    try {
      const { accepted, replayed } = await mobileApi.enqueueKundliReport(
        {
          ...buildDefaultVedicRequest(activeProfile.id),
          ayanamsa,
          vimshottari_max_level: 3,
        },
        idemKey,
      );
      setJobsByProfile((prev) => ({
        ...prev,
        [activeProfile.id]: {
          jobId: accepted.id,
          status: accepted.status,
          pollCount: 0,
          replayed,
          resultMetadata: null,
          errorMessage: null,
        },
      }));
      setStatusNote(
        replayed
          ? "Resumed idempotent report job from server queue."
          : "Queued 100% deterministic Kundli PDF generation.",
      );
    } catch (err) {
      setErrorMsg(
        extractApiErrorMessage(err, "Unable to enqueue Kundli PDF export."),
      );
    } finally {
      setEnqueuing(false);
    }
  }, [activeProfile, ayanamsa, enqueuing, sharingPdf]);

  const handleResetJob = useCallback(() => {
    if (!profileId) {
      return;
    }
    setJobsByProfile((prev) => {
      const next = { ...prev };
      delete next[profileId];
      return next;
    });
    setErrorMsg(null);
    setStatusNote(null);
  }, [profileId]);

  const handleDownloadAndShare = useCallback(async () => {
    if (!activeProfile || !activeJob || sharingPdf) {
      return;
    }
    setSharingPdf(true);
    setErrorMsg(null);
    setStatusNote(null);

    try {
      const fallbackFilename = sanitizePdfFilename(
        null,
        activeProfile.name,
        activeJob.jobId,
      );

      if (Platform.OS === "web") {
        const { blob, filename } = await mobileApi.downloadKundliPdf(
          activeJob.jobId,
          fallbackFilename,
        );
        if (
          typeof document !== "undefined" &&
          typeof URL !== "undefined" &&
          typeof URL.createObjectURL === "function"
        ) {
          const objectUrl = URL.createObjectURL(blob);
          const anchor = document.createElement("a");
          anchor.href = objectUrl;
          anchor.download = filename || fallbackFilename;
          document.body.appendChild(anchor);
          anchor.click();
          document.body.removeChild(anchor);
          URL.revokeObjectURL(objectUrl);
          setStatusNote(`Downloaded ${filename || fallbackFilename}.`);
        } else {
          setErrorMsg("PDF download helper is unavailable in this web context.");
        }
        return;
      }

      const canShare = await Sharing.isAvailableAsync();
      if (!canShare) {
        setErrorMsg(
          "System share & print sheet is unavailable on this device.",
        );
        return;
      }

      if (!mobileApiConfig.baseUrl) {
        setErrorMsg("API host is unconfigured for authenticated PDF download.");
        return;
      }

      // Trigger authenticated lightweight check first so near-expired tokens refresh cleanly.
      await mobileApi.fetchJobStatus(activeJob.jobId);
      const token = await mobileTokenStorage.getAccessToken();
      if (!token) {
        setErrorMsg("Authentication token missing. Sign in again to download PDF.");
        return;
      }

      const downloadUrl = `${mobileApiConfig.baseUrl}/api/v1/reports/${encodeURIComponent(
        activeJob.jobId,
      )}/download`;
      const destFile = new File(Paths.cache, fallbackFilename);

      let downloaded: File;
      try {
        downloaded = await File.downloadFileAsync(downloadUrl, destFile, {
          headers: {
            Authorization: `Bearer ${token}`,
            "X-Client-Platform": "mobile",
          },
          idempotent: true,
        });
      } catch (firstErr) {
        // Attempt one token refresh recovery via fetchMe in case token expired mid-flight.
        await mobileApi.fetchMe();
        const refreshedToken = await mobileTokenStorage.getAccessToken();
        if (!refreshedToken) {
          throw firstErr;
        }
        downloaded = await File.downloadFileAsync(downloadUrl, destFile, {
          headers: {
            Authorization: `Bearer ${refreshedToken}`,
            "X-Client-Platform": "mobile",
          },
          idempotent: true,
        });
      }

      await Sharing.shareAsync(downloaded.uri, {
        mimeType: "application/pdf",
        UTI: "com.adobe.pdf",
        dialogTitle: `${activeProfile.name} · Archival Kundli Report`,
      });
      setStatusNote(`Prepared ${fallbackFilename} for OS Share & Print.`);
    } catch (err) {
      setErrorMsg(
        extractApiErrorMessage(err, "Unable to download and share Kundli PDF."),
      );
    } finally {
      setSharingPdf(false);
    }
  }, [activeProfile, activeJob, sharingPdf]);

  if (!activeProfile) {
    return (
      <ArchivalCard variant="inset" style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Archival PDF Export</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Kundli Dossier & Share</Text>
          </View>
          <ArchivalBadge label="Profile Needed" tone="neutral" />
        </View>
        <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
          Select or create an active Birth Profile above to generate and share a printable Kundli PDF dossier.
        </Text>
      </ArchivalCard>
    );
  }

  return (
    <ArchivalCard style={styles.cardGap}>
      <View style={styles.rowBetween}>
        <View style={styles.flexOne}>
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Archival Kundli Dossier</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
            PDF Report & OS Share Sheet
          </Text>
        </View>
        <ArchivalBadge
          label={formatPdfPhaseLabel(derivedPhase)}
          tone={phaseBadgeTone(derivedPhase)}
        />
      </View>

      <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
        Generates a multi-section Vedic Kundli PDF for {activeProfile.name} ({ayanamsa}, D1–D60 & Vimshottari Level 3) for printing or sharing.
      </Text>

      {isPolling ? (
        <View style={styles.pollingRow}>
          <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
          <Text style={styles.monoSmall}>
            Polling job #{activeJob?.jobId.slice(0, 8)} (attempt {activeJob?.pollCount})…
          </Text>
        </View>
      ) : null}

      {activeJob?.resultMetadata?.size_bytes ? (
        <Text style={styles.monoSmall}>
          Artifact ready · {formatByteSize(activeJob.resultMetadata.size_bytes)}
        </Text>
      ) : null}

      {statusNote ? <Text style={styles.statusText}>{statusNote}</Text> : null}

      {activeJob?.errorMessage ? (
        <Text style={styles.errorText}>{activeJob.errorMessage}</Text>
      ) : null}
      {errorMsg ? <Text style={styles.errorText}>{errorMsg}</Text> : null}

      <View style={styles.actionRow}>
        {derivedPhase === "ready" ? (
          <ArchivalButton
            label={sharingPdf ? "Preparing Share…" : "Download & Share PDF"}
            loading={sharingPdf}
            onPress={() => void handleDownloadAndShare()}
          />
        ) : (
          <ArchivalButton
            label={isPolling || enqueuing ? "Generating PDF…" : "Generate Kundli PDF"}
            loading={isPolling || enqueuing}
            disabled={isPolling || enqueuing}
            onPress={() => void handleGeneratePdf()}
          />
        )}

        {activeJob ? (
          <ArchivalButton
            label={isPolling ? "Cancel Polling" : "Reset"}
            variant="secondary"
            compact
            onPress={handleResetJob}
          />
        ) : null}
      </View>
    </ArchivalCard>
  );
}

const styles = StyleSheet.create({
  cardGap: {
    gap: ARCHIVAL_SPACING.sm,
  },
  rowBetween: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  flexOne: {
    flex: 1,
  },
  pollingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  monoSmall: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  statusText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.sage,
  },
  errorText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.crimson,
  },
  actionRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
});
