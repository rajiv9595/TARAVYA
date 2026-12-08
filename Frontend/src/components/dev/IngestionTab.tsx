"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchDevIngestionJobs,
  submitDevPdfIngestion,
  submitDevTextIngestion,
} from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import {
  ASTRO_DOMAIN_OPTIONS,
  ASTRO_SYSTEM_OPTIONS,
  MAX_PDF_UPLOAD_PAGES,
  getIngestionStatusBadgeStyle,
  validatePdfUploadCandidate,
} from "@/lib/dev-helpers";
import type { ApiFetchAuthContext } from "@/lib/api-client";
import type { AstroDomain, AstroSystem, IngestionJobPayload } from "@/types/dev";

interface IngestionTabProps {
  apiAuth: ApiFetchAuthContext;
  onRulesChanged: () => void;
}

export function IngestionTab({ apiAuth, onRulesChanged }: IngestionTabProps) {
  const [mode, setMode] = useState<"text" | "pdf">("text");
  const [sourceTitle, setSourceTitle] = useState("");
  const [sourceBook, setSourceBook] = useState("");
  const [system, setSystem] = useState<AstroSystem>("vedic");
  const [defaultDomain, setDefaultDomain] = useState<AstroDomain>("career");
  const [rawText, setRawText] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [jobs, setJobs] = useState<IngestionJobPayload[]>([]);
  const [loadingJobs, setLoadingJobs] = useState(false);

  const applyJobsSnapshot = useCallback(
    (items: IngestionJobPayload[]) => {
      setJobs((prev) => {
        const hadActive = prev.some((j) => j.status === "queued" || j.status === "running");
        const nowDone = items.some(
          (j) =>
            j.status === "completed" &&
            prev.some((p) => p.id === j.id && p.status !== "completed"),
        );
        if (hadActive && nowDone) {
          onRulesChanged();
        }
        return items;
      });
    },
    [onRulesChanged],
  );

  const loadJobs = useCallback(async () => {
    setLoadingJobs(true);
    try {
      const res = await fetchDevIngestionJobs(apiAuth, 20);
      applyJobsSnapshot(res.items);
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError ? err.message : "Unable to load ingestion ledger.",
      );
    } finally {
      setLoadingJobs(false);
    }
  }, [apiAuth, applyJobsSnapshot]);

  useEffect(() => {
    let active = true;
    fetchDevIngestionJobs(apiAuth, 20)
      .then((res) => {
        if (active) {
          applyJobsSnapshot(res.items);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setErrorMsg(
            err instanceof TaravyaApiError ? err.message : "Unable to load ingestion ledger.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [apiAuth, applyJobsSnapshot]);

  const hasActiveJob = jobs.some((job) => job.status === "queued" || job.status === "running");

  useEffect(() => {
    if (!hasActiveJob) {
      return;
    }
    const timer = window.setInterval(() => {
      void loadJobs();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [hasActiveJob, loadJobs]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);

    if (mode === "pdf") {
      if (!selectedFile) {
        setErrorMsg("Select a PDF file (up to 10 MB, 150 pages) to ingest.");
        return;
      }
      const fileError = validatePdfUploadCandidate({
        name: selectedFile.name,
        size: selectedFile.size,
        type: selectedFile.type,
      });
      if (fileError) {
        setErrorMsg(fileError);
        return;
      }
      setSubmitting(true);
      try {
        const formData = new FormData();
        formData.append("file", selectedFile);
        formData.append("source_title", sourceTitle.trim() || selectedFile.name.replace(/\.pdf$/i, ""));
        formData.append("source_book", sourceBook.trim());
        formData.append("system", system);
        formData.append("default_domain", defaultDomain);
        const created = await submitDevPdfIngestion(apiAuth, formData);
        setSuccessMsg(
          `Queued PDF ingestion job (${created.source_title}). Extracted candidates will appear in Pending Review.`,
        );
        setSelectedFile(null);
        setSourceTitle("");
        await loadJobs();
      } catch (err) {
        setErrorMsg(
          err instanceof TaravyaApiError ? err.message : "Failed to submit PDF ingestion.",
        );
      } finally {
        setSubmitting(false);
      }
      return;
    }

    if (rawText.trim().length < 10) {
      setErrorMsg("Enter at least 10 characters of classical text or commentary.");
      return;
    }
    setSubmitting(true);
    try {
      const created = await submitDevTextIngestion(apiAuth, {
        source_title: sourceTitle.trim(),
        source_book: sourceBook.trim(),
        system,
        default_domain: defaultDomain,
        raw_text: rawText.trim(),
      });
      setSuccessMsg(
        `Queued text ingestion job (${created.source_title}). Pending rules will be staged for review.`,
      );
      setRawText("");
      setSourceTitle("");
      await loadJobs();
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError ? err.message : "Failed to submit text ingestion.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
              Ingest Classical Treatises &amp; Commentary
            </h2>
            <p className="text-[12px] text-[#5C5449]">
              Extracted rules always enter <span className="font-mono">pending_review</span> without live vectors until curated by a developer.
            </p>
          </div>
          <div className="inline-flex border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] p-0.5">
            <button
              type="button"
              onClick={() => setMode("text")}
              className={`px-3 py-1 text-[12px] font-medium rounded-[2px] cursor-pointer ${
                mode === "text"
                  ? "bg-[#7C241D] text-[#FAF7F0]"
                  : "text-[#5C5449] hover:text-[#1E1B18]"
              }`}
            >
              Paste Text / Article
            </button>
            <button
              type="button"
              onClick={() => setMode("pdf")}
              className={`px-3 py-1 text-[12px] font-medium rounded-[2px] cursor-pointer ${
                mode === "pdf"
                  ? "bg-[#7C241D] text-[#FAF7F0]"
                  : "text-[#5C5449] hover:text-[#1E1B18]"
              }`}
            >
              Upload PDF (&le; 10 MB / {MAX_PDF_UPLOAD_PAGES} pp)
            </button>
          </div>
        </div>

        {errorMsg && (
          <div className="border border-[#7C241D] bg-[#FAF0EE] px-4 py-2.5 text-[13px] text-[#7C241D] rounded-[3px]">
            {errorMsg}
          </div>
        )}
        {successMsg && (
          <div className="border border-[#2D6A4F] bg-[#EDF5F0] px-4 py-2.5 text-[13px] text-[#2D6A4F] rounded-[3px]">
            {successMsg}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Section / Title *</span>
              <input
                required={mode === "text"}
                value={sourceTitle}
                onChange={(e) => setSourceTitle(e.target.value)}
                placeholder="e.g. Raja Yoga Excerpt"
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              />
            </label>
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Source Book / Attribution *</span>
              <input
                required
                value={sourceBook}
                onChange={(e) => setSourceBook(e.target.value)}
                placeholder="e.g. Phaladeepika"
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              />
            </label>
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Default System</span>
              <select
                value={system}
                onChange={(e) => setSystem(e.target.value as AstroSystem)}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                {ASTRO_SYSTEM_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Fallback Domain</span>
              <select
                value={defaultDomain}
                onChange={(e) => setDefaultDomain(e.target.value as AstroDomain)}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                {ASTRO_DOMAIN_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {mode === "text" ? (
            <label className="block space-y-1 text-[12px] text-[#5C5449]">
              <span>Classical Excerpt or Translation *</span>
              <textarea
                rows={7}
                value={rawText}
                onChange={(e) => setRawText(e.target.value)}
                placeholder="Paste translated slokas, paragraphs, or structured yogas..."
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] p-3 text-[13px] text-[#1E1B18] rounded-[2px] leading-relaxed"
              />
            </label>
          ) : (
            <div className="border border-dashed border-[#D8CFC0] bg-[#F5F0E6] p-5 rounded-[3px] space-y-2">
              <label className="block text-[12px] text-[#5C5449] space-y-2">
                <span className="font-medium text-[#1E1B18]">
                  Select Searchable PDF Document (Max 10 MB, Max {MAX_PDF_UPLOAD_PAGES} pages)
                </span>
                <input
                  type="file"
                  accept="application/pdf,.pdf"
                  onChange={(e) => {
                    const file = e.target.files?.[0] ?? null;
                    setSelectedFile(file);
                  }}
                  className="block w-full text-[12px] text-[#5C5449] file:mr-3 file:border file:border-[#D8CFC0] file:bg-[#FAF7F0] file:px-3 file:py-1.5 file:text-[12px] file:text-[#1E1B18] file:rounded-[2px] cursor-pointer"
                />
              </label>
              {selectedFile && (
                <p className="font-mono text-[11px] tabular-nums text-[#5C5449]">
                  Selected: {selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} KB)
                </p>
              )}
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={submitting}
              className="border border-[#7C241D] bg-[#7C241D] px-4 py-2 text-[13px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer disabled:opacity-50"
            >
              {submitting ? "Dispatching to ARQ Worker..." : "Extract Candidate Rules"}
            </button>
          </div>
        </form>
      </section>

      {/* Recent Ingestion Ledger */}
      <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
            Recent Ingestion Jobs
          </h3>
          <button
            type="button"
            disabled={loadingJobs}
            onClick={() => void loadJobs()}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 text-[12px] text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer disabled:opacity-50"
          >
            {loadingJobs ? "Updating..." : "Refresh Queue"}
          </button>
        </div>

        {jobs.length === 0 ? (
          <p className="text-[13px] text-[#5C5449] py-4 text-center">
            No knowledge ingestion runs recorded yet.
          </p>
        ) : (
          <div className="space-y-2.5">
            {jobs.map((job) => {
              const badge = getIngestionStatusBadgeStyle(job.status);
              return (
                <div
                  key={job.id}
                  className="border border-[#D8CFC0] bg-[#F5F0E6] p-3.5 rounded-[2px] flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`border px-2 py-0.5 font-mono text-[10px] rounded-[2px] ${badge.className}`}
                      >
                        {badge.label}
                      </span>
                      <span className="font-mono text-[11px] uppercase text-[#9A6B26]">
                        {job.source_type} · {job.system}
                      </span>
                      <span className="font-medium text-[13px] text-[#1E1B18]">
                        {job.source_title}
                      </span>
                    </div>
                    <p className="font-mono text-[11px] text-[#5C5449]">
                      {job.source_book} · {job.chunk_count} chunk(s) · {job.extracted_rules_count} rule(s) staged
                      {typeof job.metadata_json.extractor === "string"
                        ? ` · ${job.metadata_json.extractor}`
                        : ""}
                    </p>
                    {job.error_message && (
                      <p className="text-[12px] text-[#7C241D]">{job.error_message}</p>
                    )}
                  </div>
                  <span className="font-mono text-[11px] tabular-nums text-[#5C5449]">
                    {new Date(job.created_at).toLocaleString()}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
