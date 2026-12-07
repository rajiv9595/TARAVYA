"use client";

import { useMemo, useState } from "react";
import {
  findActiveDashaPath,
  formatLabelToken,
  formatShortDateUtc,
  getDashaNodeKey,
  PLANET_DISPLAY,
} from "@/lib/vedic-helpers";
import type { VimshottariPeriodPayload, VimshottariTimelinePayload } from "@/types/vedic";

interface VimshottariDashaTabProps {
  timeline: VimshottariTimelinePayload;
  currentDepth: number;
  loadingDepth: number | null;
  onChangeDepth: (depth: 2 | 3 | 4) => void;
}

const LEVEL_NAMES: Record<number, string> = {
  1: "Mahadasha",
  2: "Antardasha",
  3: "Pratyantardasha",
  4: "Sookshma",
};

interface DashaTreeRowProps {
  period: VimshottariPeriodPayload;
  lordChain: string[];
  activeKeysSet: ReadonlySet<string>;
  expandedKeys: ReadonlySet<string>;
  onToggleKey: (key: string) => void;
}

function DashaTreeRow({
  period,
  lordChain,
  activeKeysSet,
  expandedKeys,
  onToggleKey,
}: DashaTreeRowProps) {
  const key = getDashaNodeKey(period);
  const hasChildren = period.sub_periods && period.sub_periods.length > 0;
  const isExpanded = expandedKeys.has(key);
  const isActive = activeKeysSet.has(key);
  const lordDisplay = PLANET_DISPLAY[period.lord]?.name ?? period.lord;
  const nextChain = [...lordChain, PLANET_DISPLAY[period.lord]?.abbr ?? period.lord];

  const indentPx = (period.level - 1) * 18;

  return (
    <>
      <tr
        className={`border-b border-[#D8CFC0] transition-colors ${
          isActive
            ? "bg-[#F5F0E6] border-l-4 border-l-[#7C241D]"
            : "hover:bg-[#F5F0E6]/60"
        }`}
      >
        <td className="px-3.5 py-2" style={{ paddingLeft: `${14 + indentPx}px` }}>
          <div className="flex items-center gap-2">
            {hasChildren ? (
              <button
                type="button"
                onClick={() => onToggleKey(key)}
                aria-expanded={isExpanded}
                className="w-5 h-5 border border-[#D8CFC0] bg-[#FAF7F0] text-[11px] font-mono text-[#1E1B18] rounded-[2px] flex items-center justify-center hover:border-[#7C241D] cursor-pointer"
              >
                {isExpanded ? "−" : "+"}
              </button>
            ) : (
              <span className="inline-block w-5 text-center font-mono text-[11px] text-[#D8CFC0]">
                ·
              </span>
            )}
            <span className={`font-medium ${isActive ? "text-[#7C241D]" : "text-[#1E1B18]"}`}>
              {lordDisplay}
            </span>
            <span className="font-mono text-[11px] text-[#5C5449]">
              ({nextChain.join("-")})
            </span>
            {isActive && (
              <span className="border border-[#7C241D] bg-[#7C241D] px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.06em] text-[#FAF7F0] rounded-[2px]">
                Active
              </span>
            )}
          </div>
        </td>
        <td className="px-3.5 py-2 font-mono text-[11px] text-[#5C5449]">
          L{period.level} · {LEVEL_NAMES[period.level] ?? `Level ${period.level}`}
        </td>
        <td className="px-3.5 py-2 font-mono text-[12px] tabular-nums text-[#1E1B18]">
          {formatShortDateUtc(period.start_utc)}
        </td>
        <td className="px-3.5 py-2 font-mono text-[12px] tabular-nums text-[#1E1B18]">
          {formatShortDateUtc(period.end_utc)}
        </td>
        <td className="px-3.5 py-2 font-mono text-[12px] tabular-nums text-right text-[#5C5449]">
          {(period.duration_days / 365.2425).toFixed(2)}y ({Math.round(period.duration_days)}d)
        </td>
      </tr>

      {hasChildren &&
        isExpanded &&
        period.sub_periods.map((child) => (
          <DashaTreeRow
            key={getDashaNodeKey(child)}
            period={child}
            lordChain={nextChain}
            activeKeysSet={activeKeysSet}
            expandedKeys={expandedKeys}
            onToggleKey={onToggleKey}
          />
        ))}
    </>
  );
}

export function VimshottariDashaTab({
  timeline,
  currentDepth,
  loadingDepth,
  onChangeDepth,
}: VimshottariDashaTabProps) {
  const activePath = useMemo(() => findActiveDashaPath(timeline.mahadashas), [timeline]);
  const activeKeysSet = useMemo(() => new Set(activePath), [activePath]);

  const [manualToggles, setManualToggles] = useState<Record<string, boolean>>({});

  const expandedKeys = useMemo(() => {
    const next = new Set<string>(activePath);
    for (const [k, open] of Object.entries(manualToggles)) {
      if (open) {
        next.add(k);
      } else {
        next.delete(k);
      }
    }
    return next;
  }, [activePath, manualToggles]);

  const toggleKey = (key: string) => {
    setManualToggles((prev) => ({
      ...prev,
      [key]: !expandedKeys.has(key),
    }));
  };

  return (
    <div className="space-y-4">
      {/* Header Metadata & On-Demand Depth Bar */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="font-mono text-[11px] uppercase tracking-[0.08em] text-[#9A6B26]">
            Vimshottari 120-Year Cycle · {formatLabelToken(timeline.year_length)}
          </div>
          <div className="text-[13px] text-[#1E1B18]">
            Moon Birth Nakshatra:{" "}
            <strong className="font-semibold">{timeline.moon_nakshatra_name}</strong>{" "}
            <span className="font-mono text-[#5C5449] tabular-nums">
              (#{timeline.moon_nakshatra_number})
            </span>{" "}
            · Birth Balance:{" "}
            <span className="font-mono text-[#7C241D] font-medium tabular-nums">
              {PLANET_DISPLAY[timeline.birth_dasha_lord]?.name ?? timeline.birth_dasha_lord}{" "}
              {timeline.balance_at_birth_years.toFixed(2)} yrs
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-[11px] text-[#5C5449]">Depth:</span>
          {([2, 3, 4] as const).map((lvl) => {
            const label =
              lvl === 2
                ? "Level 2 (Maha/Antar)"
                : lvl === 3
                  ? "Load Pratyantardasha (Level 3)"
                  : "Load Sookshma (Level 4)";
            const isSelected = currentDepth === lvl;
            const isBusy = loadingDepth === lvl;
            return (
              <button
                key={lvl}
                type="button"
                disabled={loadingDepth !== null}
                onClick={() => onChangeDepth(lvl)}
                className={`border px-2.5 py-1 text-[12px] font-medium rounded-[2px] cursor-pointer disabled:opacity-60 ${
                  isSelected
                    ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
                    : "border-[#D8CFC0] bg-[#F5F0E6] text-[#1E1B18] hover:border-[#7C241D]"
                }`}
              >
                {isBusy ? "Loading..." : label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Collapsible Active-Path Dasha Tree Ledger */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden">
        <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5C5449] font-mono">
          <span>
            Active path expanded automatically; expand any branch to inspect sub-periods without DOM
            lag.
          </span>
          <button
            type="button"
            onClick={() => setManualToggles({})}
            className="text-[#7C241D] underline underline-offset-2 cursor-pointer"
          >
            Focus Active Period
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6] text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]">
                <th className="px-3.5 py-2.5">Period / Lineage</th>
                <th className="px-3.5 py-2.5">Tier</th>
                <th className="px-3.5 py-2.5">Start (UTC)</th>
                <th className="px-3.5 py-2.5">End (UTC)</th>
                <th className="px-3.5 py-2.5 text-right">Span</th>
              </tr>
            </thead>
            <tbody className="text-[13px]">
              {timeline.mahadashas.map((maha) => (
                <DashaTreeRow
                  key={getDashaNodeKey(maha)}
                  period={maha}
                  lordChain={[]}
                  activeKeysSet={activeKeysSet}
                  expandedKeys={expandedKeys}
                  onToggleKey={toggleKey}
                />
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
