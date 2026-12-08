"use client";

import { MUHURTA_VERDICT_STYLES } from "@/lib/muhurta-helpers";
import { extractDayDisqualificationDetails } from "@/lib/muhurta-ui-helpers";
import type {
  MuhurtaDailyOverviewPayload,
  MuhurtaSearchSummaryPayload,
  MuhurtaVerdict,
  MuhurtaWindowPayload,
} from "@/types/muhurta";

interface MuhurtaVerdictHeatmapProps {
  summary: MuhurtaSearchSummaryPayload;
  dailyOverview: readonly MuhurtaDailyOverviewPayload[];
  windows: readonly MuhurtaWindowPayload[];
  selectedDate: string | null;
  verdictFilter: MuhurtaVerdict | "all";
  onSelectDate: (nextDate: string | null) => void;
  onSelectVerdictFilter: (nextVerdict: MuhurtaVerdict | "all") => void;
}

function formatDayTileDate(isoDate: string): { dayNum: string; monthShort: string } {
  const parts = isoDate.split("-");
  if (parts.length !== 3) {
    return { dayNum: isoDate, monthShort: "" };
  }
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const mIdx = Number(parts[1]) - 1;
  return {
    dayNum: parts[2],
    monthShort: months[mIdx] ?? parts[1],
  };
}

export function MuhurtaVerdictHeatmap({
  summary,
  dailyOverview,
  windows,
  selectedDate,
  verdictFilter,
  onSelectDate,
  onSelectVerdictFilter,
}: MuhurtaVerdictHeatmapProps) {
  const selectedDay =
    selectedDate !== null
      ? (dailyOverview.find((d) => d.local_date === selectedDate) ?? null)
      : null;

  const selectedDayRedDetails =
    selectedDay && selectedDay.best_verdict === "not_considerable"
      ? extractDayDisqualificationDetails(
          selectedDay,
          windows.filter((w) => w.local_date === selectedDay.local_date),
        )
      : null;

  const kpiCards: readonly {
    verdict: MuhurtaVerdict;
    title: string;
    subtitle: string;
    count: number;
    dayCount: number;
    isRed?: boolean;
  }[] = [
    {
      verdict: "most_favourable",
      title: "Most Favourable",
      subtitle: "Ati-Shubha",
      count: summary.most_favourable_windows,
      dayCount: summary.most_favourable_days,
    },
    {
      verdict: "favourable",
      title: "Favourable",
      subtitle: "Shubha",
      count: summary.favourable_windows,
      dayCount: summary.favourable_days,
    },
    {
      verdict: "caution",
      title: "Caution",
      subtitle: "Samanya",
      count: summary.caution_windows,
      dayCount: summary.caution_days,
    },
    {
      verdict: "not_considerable",
      title: "Not Considerable",
      subtitle: "Varjya (Full Red)",
      count: summary.not_considerable_windows,
      dayCount: summary.not_considerable_days,
      isRed: true,
    },
  ];

  return (
    <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2.5">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
            4-Tier Verdict Heatmap &amp; Daily Almanac Strip
          </span>
          <h3 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
            Suitability Overview Across {summary.total_days} Calendar{" "}
            {summary.total_days === 1 ? "Day" : "Days"}
          </h3>
        </div>
        {(selectedDate || verdictFilter !== "all") && (
          <button
            type="button"
            onClick={() => {
              onSelectDate(null);
              onSelectVerdictFilter("all");
            }}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 font-mono text-[11px] text-[#7C241D] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
          >
            Reset Filters · Show All Dates
          </button>
        )}
      </div>

      {/* Verdict KPI Summary Bar */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
        {kpiCards.map((card) => {
          const style = MUHURTA_VERDICT_STYLES[card.verdict];
          const active = verdictFilter === card.verdict;
          return (
            <button
              key={card.verdict}
              type="button"
              onClick={() => onSelectVerdictFilter(active ? "all" : card.verdict)}
              className={`text-left rounded-[3px] p-3 border transition-all cursor-pointer ${
                active ? "ring-2 ring-[#7C241D]/40" : ""
              }`}
              style={{
                backgroundColor: card.isRed ? "#FAF0EE" : style.badgeBg,
                borderColor: card.isRed ? "#9E1B1B" : style.badgeBorder,
              }}
            >
              <div className="flex items-baseline justify-between gap-2">
                <span
                  className="font-serif text-[13px] font-semibold"
                  style={{ color: card.isRed ? "#9E1B1B" : style.badgeText }}
                >
                  {card.title}
                </span>
                <span
                  className="font-mono text-[10px] uppercase tracking-[0.06em]"
                  style={{ color: card.isRed ? "#9E1B1B" : style.badgeText }}
                >
                  {card.subtitle}
                </span>
              </div>
              <div className="mt-1.5 flex items-baseline justify-between font-mono tabular-nums">
                <span
                  className="text-[20px] font-semibold"
                  style={{ color: card.isRed ? "#9E1B1B" : "#1E1B18" }}
                >
                  {card.isRed ? card.dayCount : card.count}
                </span>
                <span className="text-[11px] text-[#5C5449]">
                  {card.isRed
                    ? `${card.dayCount} Varjya ${card.dayCount === 1 ? "day" : "days"}`
                    : `${card.dayCount} ${card.dayCount === 1 ? "day" : "days"} · ${card.count} win`}
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {/* Day-by-Day Interactive Calendar Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-7 gap-2">
        {dailyOverview.map((day) => {
          const isSelected = selectedDate === day.local_date;
          const isRed = day.best_verdict === "not_considerable";
          const style = MUHURTA_VERDICT_STYLES[day.best_verdict];
          const { dayNum, monthShort } = formatDayTileDate(day.local_date);

          return (
            <button
              key={day.local_date}
              type="button"
              onClick={() => onSelectDate(isSelected ? null : day.local_date)}
              aria-pressed={isSelected}
              className={`text-left rounded-[3px] p-2.5 border transition-all cursor-pointer flex flex-col justify-between gap-1.5 ${
                isSelected ? "ring-2 ring-[#1E1B18]" : "hover:opacity-95"
              }`}
              style={
                isRed
                  ? {
                      backgroundColor: "#9E1B1B",
                      borderColor: "#7C241D",
                      color: "#FAF7F0",
                    }
                  : {
                      backgroundColor: style.badgeBg,
                      borderColor: style.badgeBorder,
                      color: "#1E1B18",
                    }
              }
            >
              <div className="flex items-baseline justify-between gap-1">
                <span className="font-mono text-[13px] font-semibold tabular-nums">
                  {dayNum} {monthShort}
                </span>
                <span
                  className="font-mono text-[10px] uppercase"
                  style={{ color: isRed ? "#FAF0EE" : "#5C5449" }}
                >
                  {day.vara_name.slice(0, 3)}
                </span>
              </div>

              <div
                className="text-[11px] leading-tight truncate"
                style={{ color: isRed ? "#FAF0EE" : "#5C5449" }}
                title={`${day.tithi_name} · ${day.nakshatra_name}`}
              >
                {day.nakshatra_name}
              </div>

              <div className="flex items-center justify-between pt-0.5 border-t border-current/15">
                <span
                  className="font-mono text-[10px] font-semibold uppercase"
                  style={{ color: isRed ? "#FAF7F0" : style.badgeText }}
                >
                  {isRed ? "VARJYA" : style.shortLabel}
                </span>
                <span
                  className="font-mono text-[10px] tabular-nums"
                  style={{ color: isRed ? "#FAF0EE" : "#5C5449" }}
                >
                  {isRed ? "0 win" : `${day.window_count} win`}
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {/* Full Red (Varjya) Day Disqualification Audit Panel */}
      {selectedDay && selectedDayRedDetails && (
        <div
          role="region"
          aria-label="Varjya Disqualification Audit"
          className="border-2 border-[#9E1B1B] bg-[#FAF0EE] rounded-[3px] p-4 space-y-2.5"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#9E1B1B]/25 pb-2">
            <div>
              <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.12em] text-[#9E1B1B]">
                Varjya (Not Considerable) · Day Disqualification Audit
              </span>
              <h4 className="font-serif text-[16px] font-semibold text-[#7C241D]">
                {selectedDay.local_date} ({selectedDay.vara_name}) — Excluded Across All 6 Layers
              </h4>
            </div>
            <span className="font-mono text-[11px] text-[#7C241D] border border-[#9E1B1B] bg-[#FAF7F0] px-2 py-0.5 rounded-[2px]">
              AVOID THIS DATE
            </span>
          </div>

          <p className="font-mono text-[11px] text-[#5C5449]">
            {selectedDayRedDetails.panchangaSummary}
          </p>

          {selectedDayRedDetails.macroFlags.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {selectedDayRedDetails.macroFlags.map((flag) => (
                <span
                  key={flag}
                  className="border border-[#9E1B1B] bg-[#9E1B1B] text-[#FAF7F0] px-2 py-0.5 font-mono text-[10px] rounded-[2px]"
                >
                  {flag}
                </span>
              ))}
            </div>
          )}

          {selectedDayRedDetails.headlineReasons.length > 0 ? (
            <ul className="list-disc pl-5 space-y-1 text-[12px] text-[#7C241D]">
              {selectedDayRedDetails.headlineReasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          ) : (
            <p className="text-[12px] text-[#7C241D]">
              No Lagna window passed Panchanga, personal Tarabala/Chandrabala, Panchaka Rahita, and Mahadosha checks on this date.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
