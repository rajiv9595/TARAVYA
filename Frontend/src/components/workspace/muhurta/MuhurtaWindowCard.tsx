"use client";

import { useState } from "react";
import {
  formatBhadraVasaLabel,
  formatMuhurtaDuration,
  formatMuhurtaLocalTimeRange,
  formatTarabalaParyayaBadge,
  MUHURTA_VERDICT_STYLES,
  summarizeM6AuditProofs,
} from "@/lib/muhurta-helpers";
import {
  getLayer6BoosterChips,
  getMuhurtaM6ProofChipClass,
} from "@/lib/muhurta-ui-helpers";
import { getRashiMeta } from "@/lib/vedic-helpers";
import type { MuhurtaStrictnessMode, MuhurtaWindowPayload } from "@/types/muhurta";
import { MuhurtaAuditDrawer } from "./MuhurtaAuditDrawer";

interface MuhurtaWindowCardProps {
  slot: MuhurtaWindowPayload;
  rankIndex: number;
  strictnessMode?: MuhurtaStrictnessMode;
  isActivePatrika: boolean;
  onViewPatrika: (slot: MuhurtaWindowPayload) => void;
}

export function MuhurtaWindowCard({
  slot,
  rankIndex,
  strictnessMode,
  isActivePatrika,
  onViewPatrika,
}: MuhurtaWindowCardProps) {
  const [auditOpen, setAuditOpen] = useState(false);

  const verdictStyle = MUHURTA_VERDICT_STYLES[slot.verdict];
  const lagnaMeta = getRashiMeta(slot.lagna_rashi);
  const d9Meta = getRashiMeta(slot.d9_lagna_rashi);
  const timeRange = formatMuhurtaLocalTimeRange(slot);
  const boosterChips = getLayer6BoosterChips(slot);
  const paryayaLabel = formatTarabalaParyayaBadge(slot.tarabala_paryaya);
  const bhadraLabel = formatBhadraVasaLabel(slot.bhadra_vasa);
  const doshaBhangas = slot.dosha_bhangas ?? [];
  const m6Proofs = summarizeM6AuditProofs(slot, { strictness_mode: strictnessMode }).filter(
    (item) =>
      item.key !== "strictness_mode" &&
      item.key !== "agnivasa" &&
      (item.key !== "lagna_lord" || item.status !== "good"),
  );
  const isRed = slot.verdict === "not_considerable";

  return (
    <article
      className={`rounded-[3px] border bg-[#FAF7F0] overflow-hidden transition-colors ${
        isActivePatrika
          ? "border-[#9A6B26] ring-2 ring-[#9A6B26]/35"
          : isRed
            ? "border-[#9E1B1B]/70"
            : "border-[#D8CFC0]"
      }`}
    >
      <div className="p-3.5 space-y-2.5">
        {/* Top Row: Rank, Exact Time Window, Score & Verdict */}
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-0.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[11px] text-[#9A6B26] font-semibold tabular-nums">
                #{rankIndex + 1} · {slot.local_date}
              </span>
              <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 font-mono text-[10px] uppercase text-[#5C5449] rounded-[2px]">
                {slot.period === "day" ? "Daytime" : "Night"} ·{" "}
                {formatMuhurtaDuration(slot.duration_minutes)}
              </span>
              {isActivePatrika && (
                <span className="border border-[#9A6B26] bg-[#FDF6E7] px-1.5 py-0.5 font-mono text-[10px] text-[#9A6B26] rounded-[2px]">
                  ACTIVE IN PATRIKA
                </span>
              )}
            </div>
            <div className="font-mono text-[18px] font-semibold text-[#1E1B18] tabular-nums tracking-tight">
              {timeRange}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="text-right">
              <div className="font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                Score
              </div>
              <div className="font-mono text-[16px] font-semibold text-[#1E1B18] tabular-nums">
                {slot.score}/100
              </div>
            </div>
            <span
              className="border px-2.5 py-1 font-mono text-[11px] font-semibold rounded-[2px]"
              style={{
                backgroundColor: verdictStyle.badgeBg,
                borderColor: verdictStyle.badgeBorder,
                color: verdictStyle.badgeText,
              }}
            >
              {verdictStyle.shortLabel}
            </span>
          </div>
        </div>

        {/* Astronomical Line */}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-[#5C5449] font-mono tabular-nums">
          <span>
            <strong className="text-[#1E1B18] font-medium">Lagna:</strong> {lagnaMeta.english} (
            {slot.lagna_start_deg_in_sign.toFixed(1)}°–{slot.lagna_end_deg_in_sign.toFixed(1)}°)
          </span>
          <span>D9: {d9Meta.english}</span>
          <span>
            Panchaka: {slot.panchaka_rahita.label} (mod 9 = {slot.panchaka_rahita.remainder})
          </span>
        </div>

        {/* Layer-6 Boosters, Bhadra Vasa, Paryaya, Dosha Bhanga & M6 Shastra Proofs */}
        {(boosterChips.length > 0 ||
          paryayaLabel ||
          bhadraLabel ||
          doshaBhangas.length > 0 ||
          m6Proofs.length > 0) && (
          <div className="flex flex-wrap gap-1.5">
            {boosterChips.map((chip) => (
              <span
                key={chip}
                className="border border-[#9A6B26]/40 bg-[#F5F0E6] px-2 py-0.5 font-mono text-[10px] text-[#8C5A12] rounded-[2px]"
              >
                {chip}
              </span>
            ))}
            {paryayaLabel && (
              <span className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-0.5 font-mono text-[10px] text-[#5C5449] rounded-[2px]">
                {paryayaLabel}
              </span>
            )}
            {bhadraLabel && (
              <span className="border border-[#9A6B26]/50 bg-[#FDF6E7] px-2 py-0.5 font-mono text-[10px] text-[#8C5A12] rounded-[2px]">
                {bhadraLabel}
              </span>
            )}
            {doshaBhangas.length > 0 && (
              <span className="border border-[#1F6E4A]/45 bg-[#EDF6F0] px-2 py-0.5 font-mono text-[10px] text-[#1F6E4A] rounded-[2px]">
                Dosha Bhanga ({doshaBhangas.length})
              </span>
            )}
            {m6Proofs.map((proof) => (
              <span
                key={proof.key}
                className={`border px-2 py-0.5 font-mono text-[10px] rounded-[2px] ${getMuhurtaM6ProofChipClass(proof.status)}`}
              >
                {proof.label}: {proof.value}
              </span>
            ))}
          </div>
        )}

        {/* Actions */}
        <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-[#D8CFC0]">
          <button
            type="button"
            onClick={() => onViewPatrika(slot)}
            className="border border-[#7C241D] bg-[#7C241D] px-3 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
          >
            View Sumuhurtam Patrika
          </button>
          <button
            type="button"
            onClick={() => setAuditOpen((prev) => !prev)}
            aria-expanded={auditOpen}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#9A6B26] cursor-pointer"
          >
            {auditOpen ? "Hide 6-Layer Classical Audit" : "Inspect 6-Layer Classical Audit"}
          </button>
        </div>
      </div>

      {auditOpen && <MuhurtaAuditDrawer slot={slot} strictnessMode={strictnessMode} />}
    </article>
  );
}
