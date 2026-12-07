"use client";

import { useMemo, useState } from "react";
import { formatLabelToken, PLANET_DISPLAY } from "@/lib/vedic-helpers";
import type { DetectedYogaPayload } from "@/types/vedic";

interface YogasTabProps {
  yogas: readonly DetectedYogaPayload[];
}

export function YogasTab({ yogas }: YogasTabProps) {
  const [query, setQuery] = useState("");
  const [polarity, setPolarity] = useState<"all" | "benefic" | "challenging">("all");

  const filtered = useMemo(() => {
    const cleanQ = query.trim().toLowerCase();
    return yogas.filter((yoga) => {
      if (polarity === "benefic" && !yoga.is_benefic) {
        return false;
      }
      if (polarity === "challenging" && yoga.is_benefic) {
        return false;
      }
      if (!cleanQ) {
        return true;
      }
      const planetStr = yoga.planets.map((p) => PLANET_DISPLAY[p]?.name ?? p).join(" ");
      return (
        yoga.name.toLowerCase().includes(cleanQ) ||
        yoga.category.toLowerCase().includes(cleanQ) ||
        yoga.description.toLowerCase().includes(cleanQ) ||
        planetStr.toLowerCase().includes(cleanQ)
      );
    });
  }, [polarity, query, yogas]);

  return (
    <div className="space-y-4">
      {/* Filter Controls */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[220px]">
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter Yogas by name, category, or planet (e.g. Gajakesari, Jupiter)..."
            className="w-full max-w-md border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[13px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none"
          />
          <div className="flex items-center gap-1">
            {(
              [
                { id: "all", label: "All" },
                { id: "benefic", label: "Benefic" },
                { id: "challenging", label: "Challenging" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setPolarity(opt.id)}
                className={`border px-2.5 py-1 text-[12px] font-medium rounded-[2px] cursor-pointer ${
                  polarity === opt.id
                    ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
                    : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449] hover:text-[#1E1B18]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <span className="font-mono text-[11px] text-[#5C5449] tabular-nums">
          Showing {filtered.length} of {yogas.length} Yoga{yogas.length === 1 ? "" : "s"}
        </span>
      </div>

      {/* Yogas Ledger List */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] divide-y divide-[#D8CFC0]">
        {filtered.length === 0 ? (
          <div className="px-4 py-10 text-center text-[13px] text-[#5C5449]">
            No classical Yogas match your current filter.
          </div>
        ) : (
          filtered.map((yoga, idx) => (
            <article key={`${yoga.code}-${idx}`} className="p-4 space-y-2">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h4 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                    {yoga.name}
                  </h4>
                  <div className="mt-0.5 font-mono text-[11px] uppercase tracking-[0.06em] text-[#5C5449]">
                    {formatLabelToken(yoga.category)}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span
                    className={`border px-2 py-0.5 font-mono text-[11px] rounded-[2px] ${
                      yoga.is_benefic
                        ? "border-[#7C241D]/60 bg-[#F5F0E6] text-[#7C241D]"
                        : "border-[#9A6B26] bg-[#FAF7F0] text-[#9A6B26]"
                    }`}
                  >
                    {yoga.is_benefic ? "Benefic" : "Challenging"}
                  </span>
                </div>
              </div>

              <p className="text-[13px] leading-relaxed text-[#1E1B18]">{yoga.description}</p>

              <div className="flex flex-wrap items-center gap-1.5 pt-1">
                {yoga.planets.map((p) => (
                  <span
                    key={p}
                    className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 font-mono text-[11px] text-[#1E1B18] rounded-[2px]"
                  >
                    {PLANET_DISPLAY[p]?.name ?? p}
                  </span>
                ))}
                {yoga.notes.map((note, noteIdx) => (
                  <span
                    key={noteIdx}
                    className="border border-[#9A6B26]/60 bg-[#FAF7F0] px-2 py-0.5 font-mono text-[11px] text-[#9A6B26] rounded-[2px]"
                  >
                    Note: {note}
                  </span>
                ))}
              </div>
            </article>
          ))
        )}
      </div>
    </div>
  );
}
