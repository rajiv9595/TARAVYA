"use client";

import { useState } from "react";
import {
  formatMuhurtaDuration,
  formatMuhurtaLocalTimeRange,
  getWindowHighlights,
  PRIEST_TIER_STYLES,
  resolveWindowPriestTier,
} from "@/lib/muhurta-helpers";
import { getRashiMeta } from "@/lib/vedic-helpers";
import type {
  MethodologyStampPayload,
  MuhurtaStrictnessMode,
  MuhurtaWindowPayload,
} from "@/types/muhurta";
import { MuhurtaAuditDrawer } from "./MuhurtaAuditDrawer";

interface MuhurtaWindowCardProps {
  slot: MuhurtaWindowPayload;
  rankIndex: number;
  strictnessMode?: MuhurtaStrictnessMode;
  methodologyStamp?: MethodologyStampPayload | null;
  isActivePatrika: boolean;
  onViewPatrika: (slot: MuhurtaWindowPayload) => void;
}

export function MuhurtaWindowCard({
  slot,
  rankIndex,
  strictnessMode,
  methodologyStamp,
  isActivePatrika,
  onViewPatrika,
}: MuhurtaWindowCardProps) {
  const [auditOpen, setAuditOpen] = useState(false);

  const priestTier = resolveWindowPriestTier(slot);
  const tierStyle = PRIEST_TIER_STYLES[priestTier];
  const lagnaMeta = getRashiMeta(slot.lagna_rashi);
  const timeRange = formatMuhurtaLocalTimeRange(slot);
  const highlights = getWindowHighlights(slot);
  const { nakshatra_name: nakshatraName, paksha, tithi_name: tithiName } =
    slot.scorecard.layer_2_panchanga;

  return (
    <article
      className={`rounded-[3px] border bg-[#FAF7F0] overflow-hidden transition-colors ${
        isActivePatrika
          ? "border-[#9A6B26] ring-2 ring-[#9A6B26]/35"
          : "border-[#D8CFC0]"
      }`}
    >
      <div className="p-3.5 space-y-2.5">
        {/* Top Row: Rank, Date, Exact Time Window & Priest Tier Seal */}
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="space-y-0.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
                #{rankIndex + 1} · {slot.local_date}
              </span>
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
                {slot.period === "day" ? "Daytime" : "Evening / Night"}
              </span>
            </div>
            <div className="flex flex-wrap items-baseline gap-2.5">
              <span className="font-mono text-[18px] font-semibold text-[#1E1B18] tabular-nums">
                {timeRange}
              </span>
              <span className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                ({formatMuhurtaDuration(slot.duration_minutes)})
              </span>
            </div>
          </div>

          <span
            className="border px-2.5 py-0.5 rounded-[2px] font-mono text-[11px] font-semibold uppercase tracking-[0.06em]"
            style={{
              backgroundColor: tierStyle.badgeBg,
              borderColor: tierStyle.badgeBorder,
              color: tierStyle.badgeText,
            }}
          >
            {tierStyle.shortLabel}
          </span>
        </div>

        {/* Rising Lagna & Core Panchanga Line */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] border-t border-[#D8CFC0]/70 pt-2">
          <div>
            <span className="text-[#5C5449]">Lagna:</span>{" "}
            <strong className="font-serif text-[#1E1B18]">
              {lagnaMeta.sanskrit} ({lagnaMeta.english})
            </strong>
          </div>
          <div className="font-mono text-[11px] text-[#5C5449] capitalize">
            {paksha} {tithiName} · {nakshatraName}
          </div>
        </div>

        {/* 2–4 Plain-English Auspicious Highlights */}
        {highlights.length > 0 && (
          <ul className="space-y-1 text-[12px] text-[#1E1B18] border-t border-[#D8CFC0]/50 pt-2">
            {highlights.slice(0, 4).map((highlight) => (
              <li key={highlight} className="flex items-start gap-2 leading-snug">
                <span className="text-[#9A6B26] font-semibold" aria-hidden="true">
                  ·
                </span>
                <span>{highlight}</span>
              </li>
            ))}
          </ul>
        )}

        {/* Action Row */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#D8CFC0] pt-2.5">
          <button
            type="button"
            onClick={() => onViewPatrika(slot)}
            className={`border px-3 py-1.5 text-[12px] font-semibold rounded-[2px] cursor-pointer transition-colors ${
              isActivePatrika
                ? "border-[#9A6B26] bg-[#FDF6E7] text-[#7C241D]"
                : "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0] hover:bg-[#661D17]"
            }`}
          >
            {isActivePatrika ? "Viewing Sumuhurtam Patrika" : "View Sumuhurtam Patrika"}
          </button>

          <button
            type="button"
            onClick={() => setAuditOpen((prev) => !prev)}
            aria-expanded={auditOpen}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[11px] text-[#5C5449] rounded-[2px] hover:border-[#9A6B26] hover:text-[#1E1B18] cursor-pointer"
          >
            {auditOpen ? "Hide Astrologer Details" : "Panchangam Details for Astrologers"}
          </button>
        </div>
      </div>

      {auditOpen && (
        <MuhurtaAuditDrawer
          slot={slot}
          strictnessMode={strictnessMode}
          methodologyStamp={methodologyStamp}
        />
      )}
    </article>
  );
}
