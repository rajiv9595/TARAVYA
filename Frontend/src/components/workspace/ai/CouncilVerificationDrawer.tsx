"use client";

import { useState } from "react";
import {
  formatConvergenceBadge,
  formatSystemDisplayName,
  getStanceBadgeStyle,
  shouldHideCouncilDrawer,
} from "@/lib/ai-helpers";
import type { AiMessagePayload } from "@/types/ai";

interface CouncilVerificationDrawerProps {
  message: AiMessagePayload;
}

export function CouncilVerificationDrawer({ message }: CouncilVerificationDrawerProps) {
  const [expanded, setExpanded] = useState(false);
  const conv = formatConvergenceBadge(message.convergence_score, message.convergence_label);
  const verif = message.verification_report;
  const citedCases = message.cited_case_studies ?? [];

  if (shouldHideCouncilDrawer(message)) {
    return null;
  }

  return (
    <div className="border-t border-[#D8CFC0] pt-2.5 mt-3 space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`border px-2 py-0.5 font-mono text-[10px] tabular-nums rounded-[2px] ${conv.className}`}
          >
            {conv.labelText}
          </span>
          {citedCases.length > 0 && (
            <div className="space-y-1.5">
              <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                Analog Precedents
              </p>
              <ul className="space-y-1.5">
                {citedCases.map((precedent, idx) => {
                  const clampedSim = Math.max(0, Math.min(1, precedent.similarity_score));
                  return (
                    <li
                      key={precedent.case_study_id || `analog-${idx}`}
                      className="border border-[#D8CFC0] bg-[#FAF7F0] px-2.5 py-2 rounded-[2px] space-y-1 text-[11px]"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                          Domain: {precedent.domain}
                        </span>
                        <span className="font-mono text-[10px] tabular-nums text-[#9A6B26]">
                          Similarity {(clampedSim * 100).toFixed(1)}%
                        </span>
                      </div>
                      <p className="text-[#1E1B18] leading-snug">{precedent.chart_summary}</p>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}

          {verif && (
            <span
              className={`border px-2 py-0.5 font-mono text-[10px] rounded-[2px] ${
                verif.passed
                  ? "border-[#2D6A4F] bg-[#EDF5F0] text-[#2D6A4F]"
                  : "border-[#7C241D] bg-[#FAF0EE] text-[#7C241D]"
              }`}
            >
              {verif.repaired
                ? "Verified & Guarded · Engine v1.4.0"
                : verif.passed
                  ? "Verified Against Engine v1.4.0"
                  : "Audit Review Flagged"}
            </span>
          )}
          {message.deep_rethink_mode && (
            <span className="border border-[#9A6B26] bg-[#FAF3E3] px-2 py-0.5 font-mono text-[10px] text-[#9A6B26] rounded-[2px]">
              Deep Cross-Check
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          className="font-mono text-[11px] text-[#9A6B26] hover:text-[#7C241D] cursor-pointer"
        >
          {expanded
            ? "Hide Council & Verification"
            : `Inspect Council (${message.specialist_summaries.length}) & Rules (${message.cited_rules.length})${citedCases.length > 0 ? ` · Analog (${citedCases.length})` : ""}`}
        </button>
      </div>

      {expanded && (
        <div className="border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] p-3.5 space-y-3.5">
          {message.specialist_summaries.length > 0 && (
            <div className="space-y-2">
              <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                Multi-System Council Stances
              </p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                {message.specialist_summaries.map((spec) => {
                  const stanceBadge = getStanceBadgeStyle(spec.stance);
                  return (
                    <div
                      key={spec.system}
                      className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-serif text-[13px] font-semibold text-[#1E1B18]">
                          {formatSystemDisplayName(spec.system)}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`border px-1.5 py-0.5 font-mono text-[9px] rounded-[2px] ${stanceBadge.className}`}
                          >
                            {stanceBadge.label}
                          </span>
                          <span className="font-mono text-[10px] tabular-nums text-[#5C5449]">
                            {Math.round(spec.confidence * 100)}%
                          </span>
                        </div>
                      </div>
                      <p className="text-[12px] text-[#1E1B18] leading-snug">
                        {spec.key_findings}
                      </p>
                      <p className="font-mono text-[10px] text-[#5C5449]">
                        Timing: {spec.timing_window}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {message.cited_rules.length > 0 && (
            <div className="space-y-1.5">
              <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                Cited Classical Knowledge Rules
              </p>
              <ul className="space-y-1">
                {message.cited_rules.map((rule, idx) => (
                  <li
                    key={rule.rule_id ?? `${rule.rule_code}-${idx}`}
                    className="border border-[#D8CFC0] bg-[#FAF7F0] px-2.5 py-1.5 rounded-[2px] flex flex-wrap items-center justify-between gap-2 text-[11px]"
                  >
                    <span className="text-[#1E1B18] font-medium">
                      {rule.title}{" "}
                      <span className="text-[#5C5449] font-normal">
                        — {rule.source_book}
                        {rule.source_reference ? ` (${rule.source_reference})` : ""}
                      </span>
                    </span>
                    <span className="font-mono text-[10px] tabular-nums text-[#9A6B26]">
                      RRF {rule.rrf_score.toFixed(4)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {citedCases.length > 0 && (
            <div className="space-y-1.5">
              <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449]">
                Analog Precedents
              </p>
              <ul className="space-y-1.5">
                {citedCases.map((precedent, idx) => {
                  const clampedSim = Math.max(0, Math.min(1, precedent.similarity_score));
                  return (
                    <li
                      key={precedent.case_study_id || `analog-${idx}`}
                      className="border border-[#D8CFC0] bg-[#FAF7F0] px-2.5 py-2 rounded-[2px] space-y-1 text-[11px]"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                          Domain: {precedent.domain}
                        </span>
                        <span className="font-mono text-[10px] tabular-nums text-[#9A6B26]">
                          Similarity {(clampedSim * 100).toFixed(1)}%
                        </span>
                      </div>
                      <p className="text-[#1E1B18] leading-snug">{precedent.chart_summary}</p>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}

          {verif && (
            <div className="border-t border-[#D8CFC0] pt-2 flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-[#5C5449]">
              <span>
                Symbolic Guard Checks: {verif.checks_run} run ·{" "}
                {verif.repaired ? "Auto-repaired against Fact-Pack" : "Clean baseline match"}
              </span>
              {verif.violations.length > 0 && (
                <span className="text-[#7C241D]">
                  Audited: {verif.violations.join(", ")}
                </span>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
