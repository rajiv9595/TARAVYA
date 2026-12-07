"use client";

import { CLASSICAL_SEVEN_ORDER, formatLabelToken, PLANET_DISPLAY } from "@/lib/vedic-helpers";
import type { ShadbalaPayload } from "@/types/vedic";

interface ShadbalaTabProps {
  shadbala: ShadbalaPayload;
}

export function ShadbalaTab({ shadbala }: ShadbalaTabProps) {
  const rows = CLASSICAL_SEVEN_ORDER.map((key) => shadbala.planets[key]).filter(Boolean);
  const maxRupas = Math.max(
    10,
    ...rows.map((row) => Math.max(row.total_rupas, row.required_rupas * 1.15)),
  );

  return (
    <div className="space-y-6">
      {/* Summary Header */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-serif text-[15px] font-semibold text-[#1E1B18]">
            6-Fold Parashari Shadbala (Virupas &amp; Rupas)
          </h3>
          <p className="mt-0.5 font-mono text-[11px] text-[#5C5449]">
            Cheshta: {formatLabelToken(shadbala.cheshta_method)} · Abda Lord:{" "}
            {PLANET_DISPLAY[shadbala.abda_lord]?.name ?? shadbala.abda_lord} · Masa Lord:{" "}
            {PLANET_DISPLAY[shadbala.masa_lord]?.name ?? shadbala.masa_lord}
          </p>
        </div>
        <span className="font-mono text-[11px] text-[#9A6B26] border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px]">
          60 Virupas = 1.00 Rupa
        </span>
      </div>

      {/* Main Constituent Table */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-right">
            <thead>
              <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6] text-[11px] font-semibold uppercase tracking-[0.05em] text-[#5C5449]">
                <th className="px-3 py-2.5 text-left">Planet</th>
                <th className="px-2.5 py-2.5">Sthana</th>
                <th className="px-2.5 py-2.5">Dig</th>
                <th className="px-2.5 py-2.5">Kala</th>
                <th className="px-2.5 py-2.5">Cheshta</th>
                <th className="px-2.5 py-2.5">Naisargika</th>
                <th className="px-2.5 py-2.5">Drik</th>
                <th className="px-3 py-2.5">Total Virupas</th>
                <th className="px-3 py-2.5">Rupas / Req.</th>
                <th className="px-3 py-2.5 text-center">Ishta / Kashta</th>
                <th className="px-3 py-2.5 text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#D8CFC0] font-mono tabular-nums text-[12px]">
              {rows.map((p) => (
                <tr key={p.body} className="hover:bg-[#F5F0E6]/60">
                  <td className="px-3 py-2.5 text-left font-sans text-[13px] font-medium text-[#1E1B18]">
                    {PLANET_DISPLAY[p.body].name}
                  </td>
                  <td className="px-2.5 py-2.5 text-[#1E1B18]">{p.sthana.total.toFixed(1)}</td>
                  <td className="px-2.5 py-2.5 text-[#1E1B18]">{p.dig.toFixed(1)}</td>
                  <td className="px-2.5 py-2.5 text-[#1E1B18]">{p.kala.total.toFixed(1)}</td>
                  <td className="px-2.5 py-2.5 text-[#1E1B18]">{p.cheshta.toFixed(1)}</td>
                  <td className="px-2.5 py-2.5 text-[#5C5449]">{p.naisargika.toFixed(1)}</td>
                  <td
                    className={`px-2.5 py-2.5 ${
                      p.drik < 0 ? "text-[#7C241D]" : "text-[#1E1B18]"
                    }`}
                  >
                    {p.drik.toFixed(1)}
                  </td>
                  <td className="px-3 py-2.5 font-semibold text-[#1E1B18]">
                    {p.total_virupas.toFixed(2)}
                  </td>
                  <td className="px-3 py-2.5">
                    <span className="font-semibold text-[#1E1B18]">
                      {p.total_rupas.toFixed(2)}
                    </span>{" "}
                    <span className="text-[#5C5449]">/ {p.required_rupas.toFixed(1)}</span>
                  </td>
                  <td className="px-3 py-2.5 text-center text-[#5C5449]">
                    {p.ishta_phala.toFixed(1)} / {p.kashta_phala.toFixed(1)}
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    <span
                      className={`inline-block border px-1.5 py-0.5 text-[10px] uppercase rounded-[2px] ${
                        p.meets_minimum
                          ? "border-[#7C241D] bg-[#F5F0E6] text-[#7C241D] font-semibold"
                          : "border-[#9A6B26] bg-[#FAF7F0] text-[#9A6B26]"
                      }`}
                    >
                      {p.meets_minimum ? "Strong" : "Below Min"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Archival Horizontal Proportion Bars */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
        <div className="flex items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2">
          <h4 className="font-serif text-[14px] font-semibold text-[#1E1B18]">
            Rupa Strength vs. Classical Minimum Threshold
          </h4>
          <div className="flex items-center gap-4 font-mono text-[11px] text-[#5C5449]">
            <span className="flex items-center gap-1.5">
              <span className="inline-block w-3 h-3 border border-[#7C241D] bg-[#7C241D]" />
              Meets Minimum
            </span>
            <span className="flex items-center gap-1.5">
              <span className="inline-block w-3 h-3 border border-[#9A6B26] bg-[#9A6B26]" />
              Below Minimum
            </span>
          </div>
        </div>

        <div className="space-y-2.5">
          {rows.map((p) => {
            const widthPct = Math.min(100, Math.max(0, (p.total_rupas / maxRupas) * 100));
            const thresholdPct = Math.min(100, Math.max(0, (p.required_rupas / maxRupas) * 100));
            return (
              <div key={p.body} className="grid grid-cols-[90px_1fr_92px] items-center gap-3">
                <span className="text-[13px] font-medium text-[#1E1B18]">
                  {PLANET_DISPLAY[p.body].name}
                </span>
                <div className="relative h-5 border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px]">
                  <div
                    className={`h-full ${p.meets_minimum ? "bg-[#7C241D]" : "bg-[#9A6B26]"}`}
                    style={{ width: `${widthPct}%` }}
                  />
                  {/* Required minimum tick line */}
                  <div
                    title={`Minimum required: ${p.required_rupas.toFixed(1)} Rupas`}
                    className="absolute top-0 bottom-0 w-[2px] bg-[#1E1B18]"
                    style={{ left: `${thresholdPct}%` }}
                  />
                </div>
                <span className="font-mono text-[12px] tabular-nums text-right text-[#1E1B18]">
                  {p.total_rupas.toFixed(2)} R
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
