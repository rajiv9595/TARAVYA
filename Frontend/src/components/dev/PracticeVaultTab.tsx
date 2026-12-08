"use client";

import { useCallback, useEffect, useState } from "react";
import { ArchivalMarkdown } from "@/components/workspace/ai/ArchivalMarkdown";
import {
  createDevCaseStudy,
  downloadDevDpoDataset,
  fetchDevCaseStudies,
  patchDevCaseStudy,
  type ApiFetchAuthContext,
} from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import {
  ASTRO_DOMAIN_OPTIONS,
  ASTRO_SYSTEM_OPTIONS,
  CASE_STUDY_STATUS_OPTIONS,
  buildCaseStudiesQueryString,
  getCaseStudyStatusBadgeStyle,
} from "@/lib/dev-helpers";
import type {
  AstroDomain,
  AstroSystem,
  CaseStudyPayload,
  CaseStudyStatus,
  CaseStudySummaryCountsPayload,
} from "@/types/dev";

interface PracticeVaultTabProps {
  apiAuth: ApiFetchAuthContext;
}

interface CaseEditDraft {
  correction: string;
  outcome: string;
  rating: string;
}

const PAGE_LIMIT = 20;

export function PracticeVaultTab({ apiAuth }: PracticeVaultTabProps) {
  const [cases, setCases] = useState<CaseStudyPayload[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [summary, setSummary] = useState<CaseStudySummaryCountsPayload>({
    total: 0,
    draft: 0,
    approved: 0,
    archived: 0,
    indexed_approved: 0,
    dpo_ready: 0,
  });

  const [statusFilter, setStatusFilter] = useState<CaseStudyStatus | "all">("all");
  const [domainFilter, setDomainFilter] = useState<AstroDomain | "all">("all");

  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [busyCaseId, setBusyCaseId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string | null>(null);

  const [editsById, setEditsById] = useState<Record<string, CaseEditDraft>>({});

  // Manual case creation state
  const [showCreate, setShowCreate] = useState(false);
  const [newCode, setNewCode] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newSystem, setNewSystem] = useState<AstroSystem>("vedic");
  const [newDomain, setNewDomain] = useState<AstroDomain>("career");
  const [newChartSummary, setNewChartSummary] = useState("");
  const [newQuestion, setNewQuestion] = useState("");
  const [newAiDraft, setNewAiDraft] = useState("");
  const [newCorrection, setNewCorrection] = useState("");
  const [newOutcome, setNewOutcome] = useState("");
  const [newRating, setNewRating] = useState("5");
  const [newStatus, setNewStatus] = useState<CaseStudyStatus>("approved");
  const [creating, setCreating] = useState(false);

  const queryString = buildCaseStudiesQueryString({
    status: statusFilter,
    domain: domainFilter,
    limit: PAGE_LIMIT,
    offset,
  });

  const refreshList = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await fetchDevCaseStudies(apiAuth, queryString);
      setCases(data.items);
      setTotal(data.total);
      setSummary(data.summary);
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError ? err.message : "Failed to load Practice Vault cases.",
      );
    } finally {
      setLoading(false);
    }
  }, [apiAuth, queryString]);

  useEffect(() => {
    let active = true;
    fetchDevCaseStudies(apiAuth, queryString)
      .then((data) => {
        if (active) {
          setCases(data.items);
          setTotal(data.total);
          setSummary(data.summary);
          setErrorMsg(null);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setErrorMsg(
            err instanceof TaravyaApiError ? err.message : "Failed to load Practice Vault cases.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [apiAuth, queryString]);

  const getDraftForItem = (item: CaseStudyPayload): CaseEditDraft => {
    const existing = editsById[item.id];
    if (existing) {
      return existing;
    }
    return {
      correction: item.expert_correction_text,
      outcome: item.outcome_notes,
      rating: item.rating !== null ? String(item.rating) : "",
    };
  };

  const updateDraftField = (
    item: CaseStudyPayload,
    field: keyof CaseEditDraft,
    value: string,
  ) => {
    const current = getDraftForItem(item);
    setEditsById((prev) => ({
      ...prev,
      [item.id]: { ...current, [field]: value },
    }));
  };

  const handleSaveCase = async (
    item: CaseStudyPayload,
    nextStatus: CaseStudyStatus,
  ) => {
    const draft = getDraftForItem(item);
    const trimmedRating = draft.rating.trim();
    let parsedRating: number | undefined;
    if (trimmedRating) {
      const num = Number.parseInt(trimmedRating, 10);
      if (!Number.isFinite(num) || num < 1 || num > 5) {
        setErrorMsg("Rating must be an integer between 1 and 5.");
        return;
      }
      parsedRating = num;
    }

    setBusyCaseId(item.id);
    setErrorMsg(null);
    setStatusNote(null);
    try {
      await patchDevCaseStudy(apiAuth, item.id, {
        expert_correction_text: draft.correction,
        outcome_notes: draft.outcome,
        rating: parsedRating,
        status: nextStatus,
      });
      await refreshList();
      setStatusNote(
        nextStatus === "approved"
          ? `Approved and vector-indexed "${item.title}".`
          : `Saved "${item.title}" as ${nextStatus}.`,
      );
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError ? err.message : "Failed to save case study update.",
      );
    } finally {
      setBusyCaseId(null);
    }
  };

  const handleExportDpo = async () => {
    setExporting(true);
    setErrorMsg(null);
    setStatusNote(null);
    try {
      const params = new URLSearchParams();
      params.set("status", statusFilter === "all" ? "approved" : statusFilter);
      if (domainFilter !== "all") {
        params.set("domain", domainFilter);
      }
      const { blob, filename, recordCount } = await downloadDevDpoDataset(
        apiAuth,
        `?${params.toString()}`,
      );
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(objectUrl);
      setStatusNote(`Downloaded ${recordCount} DPO preference pair(s) to ${filename}.`);
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError ? err.message : "Unable to export DPO JSONL dataset.",
      );
    } finally {
      setExporting(false);
    }
  };

  const handleCreateManual = async (e: React.FormEvent) => {
    e.preventDefault();
    if (creating) {
      return;
    }
    setCreating(true);
    setErrorMsg(null);
    setStatusNote(null);
    try {
      const parsedRating = newRating.trim() ? Number.parseInt(newRating.trim(), 10) : null;
      await createDevCaseStudy(apiAuth, {
        case_code: newCode.trim(),
        title: newTitle.trim(),
        system: newSystem,
        domain: newDomain,
        chart_summary_text: newChartSummary.trim(),
        question_text: newQuestion.trim(),
        ai_draft_text: newAiDraft.trim(),
        expert_correction_text: newCorrection.trim(),
        outcome_notes: newOutcome.trim(),
        rating: parsedRating,
        status: newStatus,
      });
      setNewCode("");
      setNewTitle("");
      setNewChartSummary("");
      setNewQuestion("");
      setNewAiDraft("");
      setNewCorrection("");
      setNewOutcome("");
      setShowCreate(false);
      await refreshList();
      setStatusNote("Added anonymized Practice Vault case study.");
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError ? err.message : "Unable to create Practice Vault record.",
      );
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Practice Vault Summary Strip */}
      <section className="grid grid-cols-2 sm:grid-cols-6 gap-2.5">
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-2.5">
          <p className="font-mono text-[10px] uppercase text-[#5C5449]">Total Cases</p>
          <p className="font-mono text-[18px] font-semibold tabular-nums text-[#1E1B18]">
            {summary.total}
          </p>
        </div>
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-2.5">
          <p className="font-mono text-[10px] uppercase text-[#9A6B26]">Drafts</p>
          <p className="font-mono text-[18px] font-semibold tabular-nums text-[#9A6B26]">
            {summary.draft}
          </p>
        </div>
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-2.5">
          <p className="font-mono text-[10px] uppercase text-[#2D6A4F]">Approved</p>
          <p className="font-mono text-[18px] font-semibold tabular-nums text-[#2D6A4F]">
            {summary.approved}
          </p>
        </div>
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-2.5">
          <p className="font-mono text-[10px] uppercase text-[#5C5449]">Archived</p>
          <p className="font-mono text-[18px] font-semibold tabular-nums text-[#5C5449]">
            {summary.archived}
          </p>
        </div>
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-2.5">
          <p className="font-mono text-[10px] uppercase text-[#2D6A4F]">Indexed Vectors</p>
          <p className="font-mono text-[18px] font-semibold tabular-nums text-[#2D6A4F]">
            {summary.indexed_approved}
          </p>
        </div>
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-2.5">
          <p className="font-mono text-[10px] uppercase text-[#7C241D]">DPO Pairs</p>
          <p className="font-mono text-[18px] font-semibold tabular-nums text-[#7C241D]">
            {summary.dpo_ready}
          </p>
        </div>
      </section>

      {/* Filter & Export Bar */}
      <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as CaseStudyStatus | "all");
              setOffset(0);
            }}
            aria-label="Filter Practice Vault by status"
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
          >
            <option value="all">All Statuses</option>
            {CASE_STUDY_STATUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <select
            value={domainFilter}
            onChange={(e) => {
              setDomainFilter(e.target.value as AstroDomain | "all");
              setOffset(0);
            }}
            aria-label="Filter Practice Vault by domain"
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
          >
            <option value="all">All Domains</option>
            {ASTRO_DOMAIN_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => void refreshList()}
            disabled={loading}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] text-[#5C5449] rounded-[2px] hover:border-[#7C241D] cursor-pointer disabled:opacity-50"
          >
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => setShowCreate((prev) => !prev)}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-3.5 py-1.5 text-[12px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
          >
            {showCreate ? "Close Form" : "+ New Case Study"}
          </button>
          <button
            type="button"
            onClick={() => void handleExportDpo()}
            disabled={exporting}
            className="border border-[#7C241D] bg-[#7C241D] px-4 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer disabled:opacity-50"
          >
            {exporting ? "Exporting..." : "Export DPO (.jsonl)"}
          </button>
        </div>
      </section>

      {errorMsg && (
        <div className="border border-[#7C241D] bg-[#FAF0EE] px-4 py-2.5 text-[12px] text-[#7C241D] rounded-[2px]">
          {errorMsg}
        </div>
      )}
      {statusNote && (
        <div className="border border-[#2D6A4F] bg-[#EDF5F0] px-4 py-2.5 text-[12px] text-[#2D6A4F] rounded-[2px]">
          {statusNote}
        </div>
      )}

      {/* Manual Case Study Creation Drawer */}
      {showCreate && (
        <form
          onSubmit={(e) => void handleCreateManual(e)}
          className="border border-[#9A6B26] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3"
        >
          <h2 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
            Create PII-Free Reference Case Study
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              type="text"
              required
              value={newCode}
              onChange={(e) => setNewCode(e.target.value)}
              placeholder="case_code (e.g. taurus_saturn_career_01)"
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px]"
            />
            <input
              type="text"
              required
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Title (e.g. Taurus Lagna Career Promotion)"
              className="md:col-span-2 border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
            />
            <div className="grid grid-cols-2 gap-2">
              <select
                value={newSystem}
                onChange={(e) => setNewSystem(e.target.value as AstroSystem)}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                {ASTRO_SYSTEM_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <select
                value={newDomain}
                onChange={(e) => setNewDomain(e.target.value as AstroDomain)}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                {ASTRO_DOMAIN_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <textarea
            rows={2}
            required
            value={newChartSummary}
            onChange={(e) => setNewChartSummary(e.target.value)}
            placeholder="Anonymized Chart Summary (Lagna, Moon sign, Dashas, Yogas, KP sub-lords — any accidental dates/emails are auto-scrubbed)"
            className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[12px] text-[#1E1B18] rounded-[2px]"
          />
          <textarea
            rows={2}
            required
            value={newQuestion}
            onChange={(e) => setNewQuestion(e.target.value)}
            placeholder="Consultation Question"
            className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[12px] text-[#1E1B18] rounded-[2px]"
          />
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            <textarea
              rows={4}
              value={newAiDraft}
              onChange={(e) => setNewAiDraft(e.target.value)}
              placeholder="AI Draft Response (Rejected baseline in DPO pair)"
              className="border border-[#D8CFC0] bg-[#FAF0EE]/50 px-3 py-2 text-[12px] text-[#1E1B18] rounded-[2px]"
            />
            <textarea
              rows={4}
              value={newCorrection}
              onChange={(e) => setNewCorrection(e.target.value)}
              placeholder="Expert Astrologer Correction (Chosen gold response in DPO pair)"
              className="border border-[#D8CFC0] bg-[#EDF5F0]/50 px-3 py-2 text-[12px] text-[#1E1B18] rounded-[2px]"
            />
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-center">
            <input
              type="text"
              value={newOutcome}
              onChange={(e) => setNewOutcome(e.target.value)}
              placeholder="Verified Outcome Notes"
              className="md:col-span-2 border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
            />
            <div className="flex items-center gap-2">
              <select
                value={newRating}
                onChange={(e) => setNewRating(e.target.value)}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                <option value="5">5 / 5</option>
                <option value="4">4 / 5</option>
                <option value="3">3 / 5</option>
                <option value="2">2 / 5</option>
                <option value="1">1 / 5</option>
              </select>
              <select
                value={newStatus}
                onChange={(e) => setNewStatus(e.target.value as CaseStudyStatus)}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                {CASE_STUDY_STATUS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="submit"
              disabled={creating}
              className="border border-[#7C241D] bg-[#7C241D] px-4 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer disabled:opacity-50"
            >
              {creating ? "Saving..." : "Save Case Study"}
            </button>
          </div>
        </form>
      )}

      {/* Case Studies Review Cards */}
      {cases.length === 0 ? (
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-8 text-center space-y-2">
          <p className="font-serif text-[16px] text-[#1E1B18]">
            No Practice Vault Case Studies Found
          </p>
          <p className="text-[12px] text-[#5C5449] max-w-lg mx-auto">
            Capture any live consultation turn using &ldquo;Save to Practice Vault&rdquo; inside the
            AI Astrologer workspace, or create an anonymized reference case study above.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {cases.map((item) => {
            const badge = getCaseStudyStatusBadgeStyle(item.status);
            const draft = getDraftForItem(item);
            const isBusy = busyCaseId === item.id;
            return (
              <article
                key={item.id}
                className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`border px-2 py-0.5 font-mono text-[10px] rounded-[2px] ${badge.className}`}
                    >
                      {badge.label}
                    </span>
                    <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                      {item.title}
                    </h3>
                    <span className="font-mono text-[10px] uppercase text-[#9A6B26]">
                      {item.system} · {item.domain}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 font-mono text-[10px]">
                    <span className="text-[#5C5449]">{item.case_code}</span>
                    {item.has_embedding && (
                      <span className="border border-[#2D6A4F] bg-[#EDF5F0] px-1.5 py-0.5 text-[#2D6A4F] rounded-[2px]">
                        768d Indexed
                      </span>
                    )}
                    {item.expert_correction_text.trim() && (
                      <span className="border border-[#7C241D] bg-[#FAF0EE] px-1.5 py-0.5 text-[#7C241D] rounded-[2px]">
                        DPO Pair Ready
                      </span>
                    )}
                  </div>
                </div>

                {/* Anonymized Signature Banner */}
                <div className="border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] p-2.5 space-y-1.5">
                  <p className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
                    PII-Stripped Astrological Signature
                  </p>
                  <p className="font-mono text-[11px] text-[#1E1B18] leading-relaxed">
                    {item.chart_summary_text}
                  </p>
                  <details className="pt-1">
                    <summary className="font-mono text-[10px] text-[#9A6B26] cursor-pointer">
                      Inspect Anonymized JSONB Signatures
                    </summary>
                    <pre className="mt-2 max-h-48 overflow-auto border border-[#D8CFC0] bg-[#FAF7F0] p-2 font-mono text-[10px] text-[#1E1B18]">
                      {JSON.stringify(item.signatures_json, null, 2)}
                    </pre>
                  </details>
                </div>

                {/* Side-by-Side Comparison & Expert Grading */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <div className="space-y-2.5">
                    <div className="border border-[#D8CFC0] bg-[#F5F0E6]/60 rounded-[2px] p-3">
                      <p className="font-mono text-[10px] uppercase text-[#5C5449] mb-1">
                        Anonymized Consultation Question
                      </p>
                      <p className="text-[12px] text-[#1E1B18] whitespace-pre-wrap">
                        {item.question_text || "—"}
                      </p>
                    </div>
                    <div className="border border-[#D8CFC0] bg-[#FAF0EE]/40 rounded-[2px] p-3 space-y-1.5">
                      <p className="font-mono text-[10px] uppercase text-[#7C241D]">
                        AI Draft (DPO Rejected Baseline)
                      </p>
                      <div className="max-h-72 overflow-y-auto pr-1">
                        <ArchivalMarkdown content={item.ai_draft_text || "_No AI draft recorded._"} />
                      </div>
                    </div>
                  </div>

                  <div className="space-y-2.5">
                    <div>
                      <label className="block font-mono text-[10px] uppercase text-[#2D6A4F] mb-1">
                        Expert Scholar Correction (DPO Chosen Output)
                      </label>
                      <textarea
                        rows={7}
                        value={draft.correction}
                        onChange={(e) => updateDraftField(item, "correction", e.target.value)}
                        placeholder="Write or refine the authoritative Jyotish response for DPO preference tuning..."
                        className="w-full border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-2 text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
                      />
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                      <div className="sm:col-span-2">
                        <label className="block font-mono text-[10px] uppercase text-[#5C5449] mb-1">
                          Outcome Notes / Real-World Verification
                        </label>
                        <input
                          type="text"
                          value={draft.outcome}
                          onChange={(e) => updateDraftField(item, "outcome", e.target.value)}
                          placeholder="Verified event outcome or timing note..."
                          className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
                        />
                      </div>
                      <div>
                        <label className="block font-mono text-[10px] uppercase text-[#5C5449] mb-1">
                          Grade (1–5)
                        </label>
                        <select
                          value={draft.rating}
                          onChange={(e) => updateDraftField(item, "rating", e.target.value)}
                          className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px]"
                        >
                          <option value="">Unrated</option>
                          <option value="5">5 · Scholarly</option>
                          <option value="4">4 · Strong</option>
                          <option value="3">3 · Fair</option>
                          <option value="2">2 · Weak</option>
                          <option value="1">1 · Rejected</option>
                        </select>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleSaveCase(item, "draft")}
                        className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer disabled:opacity-50"
                      >
                        Save Draft
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleSaveCase(item, "archived")}
                        className="border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-1.5 text-[12px] text-[#5C5449] rounded-[2px] hover:border-[#7C241D] cursor-pointer disabled:opacity-50"
                      >
                        Archive
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleSaveCase(item, "approved")}
                        className="border border-[#2D6A4F] bg-[#2D6A4F] px-4 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#23543D] cursor-pointer disabled:opacity-50"
                      >
                        {isBusy ? "Indexing..." : "Approve & Index"}
                      </button>
                    </div>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {total > PAGE_LIMIT && (
        <div className="flex items-center justify-between border-t border-[#D8CFC0] pt-3 font-mono text-[11px] text-[#5C5449]">
          <span className="tabular-nums">
            Showing {offset + 1}–{Math.min(offset + cases.length, total)} of {total}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={offset === 0 || loading}
              onClick={() => setOffset(Math.max(0, offset - PAGE_LIMIT))}
              className="border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-1 rounded-[2px] cursor-pointer disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={offset + PAGE_LIMIT >= total || loading}
              onClick={() => setOffset(offset + PAGE_LIMIT)}
              className="border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-1 rounded-[2px] cursor-pointer disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
