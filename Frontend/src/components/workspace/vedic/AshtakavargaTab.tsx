"use client";

import { useState } from "react";
import {
  CLASSICAL_SEVEN_ORDER,
  PLANET_DISPLAY,
  RASHI_LIST,
  verifySavTotal,
} from "@/lib/vedic-helpers";
import type { AshtakavargaPayload } from "@/types/vedic";

interface AshtakavargaTabProps {
  ashtakavarga: AshtakavargaPayload;
  lagnaRashi: number;
}

export function AshtakavargaTab({ ashtakavarga, lagnaRashi }: AshtakavargaTabProps) {
  const [showShodhana, setShowShodhana] = useState(false);
  const savSum = verifySavTotal(ashtakavarga.sav_by_sign);

  return (
    <div className="space-y-6">
      {/* 1. Sarvashtakavarga (SAV) 12-Sign Ledger */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden">
        <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <h3 className="font-serif text-[15px] font-semibold text-[#1E1B18]">
              Sarvashtakavarga (SAV) Bindu Distribution
            </h3>
            <span className="border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-0.5 font-mono text-[11px] tabular-nums text-[#7C241D]">
              Total: {ashtakavarga.sav_total} (Verified: {savSum})
            </span>
          </div>

          <button
            type="button"
            onClick={() => setShowShodhana((prev) => !prev)}
            className={`border px-2.5 py-1 text-[12px] font-medium rounded-[2px] cursor-pointer ${
              showShodhana
                ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
                : "border-[#D8CFC0] bg-[#FAF7F0] text-[#1E1B18] hover:border-[#7C241D]"
            }`}
          >
            {showShodhana ? "Hide Shodhana & Pinda" : "Show Trikona / Ekadhipatya & Pinda"}
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-center">
            <thead>
              <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6] text-[11px] font-semibold uppercase tracking-[0.05em] text-[#5C5449]">
                <th className="px-3 py-2 text-left">Metric</th>
                {RASHI_LIST.map((r) => (
                  <th key={r.num} className="px-2 py-2 font-mono">
                    <div className={r.num === lagnaRashi ? "text-[#7C241D]" : ""}>
                      {r.short}
                      {r.num === lagnaRashi ? "*" : ""}
                    </div>
                    <div className="text-[10px] font-normal text-[#5C5449]">{r.num}</div>
                  </th>
                ))}
                <th className="px-3 py-2 font-mono text-right">Sum</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#D8CFC0] font-mono tabular-nums text-[13px]">
              <tr>
                <td className="px-3 py-2.5 text-left font-sans font-medium text-[#1E1B18]">
                  SAV Bindus
                </td>
                {ashtakavarga.sav_by_sign.map((val, idx) => {
                  const isStrong = val >= 28;
                  const isWeak = val <= 24;
                  return (
                    <td key={idx} className="px-2 py-2.5">
                      <span
                        className={`inline-block min-w-[28px] px-1.5 py-0.5 rounded-[2px] border ${
                          isStrong
                            ? "border-[#7C241D] bg-[#F5F0E6] text-[#7C241D] font-semibold"
                            : isWeak
                              ? "border-[#D8CFC0] bg-[#FAF7F0] text-[#5C5449]"
                              : "border-[#9A6B26]/40 bg-[#FAF7F0] text-[#1E1B18]"
                        }`}
                      >
                        {val}
                      </span>
                    </td>
                  );
                })}
                <td className="px-3 py-2.5 text-right font-semibold text-[#7C241D]">
                  {ashtakavarga.sav_total}
                </td>
              </tr>

              {showShodhana && (
                <>
                  <tr className="bg-[#F5F0E6]/40">
                    <td className="px-3 py-2 text-left font-sans text-[12px] text-[#5C5449]">
                      Trikona Shodhana
                    </td>
                    {ashtakavarga.sav_trikona_reduced.map((val, idx) => (
                      <td key={idx} className="px-2 py-2 text-[#5C5449]">
                        {val}
                      </td>
                    ))}
                    <td className="px-3 py-2 text-right text-[#5C5449]">
                      {verifySavTotal(ashtakavarga.sav_trikona_reduced)}
                    </td>
                  </tr>
                  <tr className="bg-[#F5F0E6]/40">
                    <td className="px-3 py-2 text-left font-sans text-[12px] text-[#5C5449]">
                      Ekadhipatya Shodhana
                    </td>
                    {ashtakavarga.sav_ekadhipatya_reduced.map((val, idx) => (
                      <td key={idx} className="px-2 py-2 text-[#5C5449]">
                        {val}
                      </td>
                    ))}
                    <td className="px-3 py-2 text-right text-[#5C5449]">
                      {verifySavTotal(ashtakavarga.sav_ekadhipatya_reduced)}
                    </td>
                  </tr>
                </>
              )}
            </tbody>
          </table>
        </div>

        <div className="border-t border-[#D8CFC0] px-4 py-2 text-[11px] font-mono text-[#5C5449] flex flex-wrap items-center justify-between gap-2">
          <span>* Ascendant Sign (Rashi {lagnaRashi}) · Strong (&gt;= 28) highlighted in Maroon</span>
          <span>Muted (&lt;= 24)</span>
        </div>
      </div>

      {/* 2. Bhinnashtakavarga (BAV) 7 x 12 Matrix */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden">
        <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2.5 flex items-center justify-between gap-2">
          <h3 className="font-serif text-[15px] font-semibold text-[#1E1B18]">
            Bhinnashtakavarga (BAV) — 7 Classical Grahas
          </h3>
          <span className="font-mono text-[11px] text-[#5C5449]">8 Contributors · 0–8 Scale</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-center">
            <thead>
              <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6] text-[11px] font-semibold uppercase tracking-[0.05em] text-[#5C5449]">
                <th className="px-3 py-2 text-left">Planet</th>
                {RASHI_LIST.map((r) => (
                  <th key={r.num} className="px-2 py-2 font-mono">
                    {r.short}
                  </th>
                ))}
                <th className="px-3 py-2 font-mono text-right">Total</th>
                {showShodhana && (
                  <>
                    <th className="px-3 py-2 font-mono text-right">Rashi Pinda</th>
                    <th className="px-3 py-2 font-mono text-right">Graha Pinda</th>
                    <th className="px-3 py-2 font-mono text-right text-[#7C241D]">Shodhya</th>
                  </>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#D8CFC0] font-mono tabular-nums text-[13px]">
              {CLASSICAL_SEVEN_ORDER.map((planetKey) => {
                const bav = ashtakavarga.planet_bavs[planetKey];
                return (
                  <tr key={planetKey} className="hover:bg-[#F5F0E6]/60">
                    <td className="px-3 py-2 text-left font-sans font-medium text-[#1E1B18]">
                      {PLANET_DISPLAY[planetKey].name}
                    </td>
                    {bav.bindus_by_sign.map((val, idx) => (
                      <td
                        key={idx}
                        className={`px-2 py-2 ${
                          val >= 5
                            ? "font-semibold text-[#7C241D]"
                            : val <= 2
                              ? "text-[#5C5449]"
                              : "text-[#1E1B18]"
                        }`}
                      >
                        {val}
                      </td>
                    ))}
                    <td className="px-3 py-2 text-right font-semibold text-[#1E1B18]">
                      {bav.total_bindus}
                    </td>
                    {showShodhana && (
                      <>
                        <td className="px-3 py-2 text-right text-[#5C5449]">{bav.rashi_pinda}</td>
                        <td className="px-3 py-2 text-right text-[#5C5449]">{bav.graha_pinda}</td>
                        <td className="px-3 py-2 text-right font-semibold text-[#7C241D]">
                          {bav.shodhya_pinda}
                        </td>
                      </>
                    )}
                  </tr>
                );
              })}

              {/* Lagna BAV Reference Row */}
              <tr className="bg-[#F5F0E6]/45">
                <td className="px-3 py-2 text-left font-sans text-[12px] font-medium text-[#5C5449]">
                  Lagna BAV (Ref)
                </td>
                {ashtakavarga.lagna_bav.bindus_by_sign.map((val, idx) => (
                  <td key={idx} className="px-2 py-2 text-[#5C5449]">
                    {val}
                  </td>
                ))}
                <td className="px-3 py-2 text-right font-medium text-[#5C5449]">
                  {ashtakavarga.lagna_bav.total_bindus}
                </td>
                {showShodhana && (
                  <>
                    <td className="px-3 py-2 text-right text-[#5C5449]">
                      {ashtakavarga.lagna_bav.rashi_pinda}
                    </td>
                    <td className="px-3 py-2 text-right text-[#5C5449]">
                      {ashtakavarga.lagna_bav.graha_pinda}
                    </td>
                    <td className="px-3 py-2 text-right font-medium text-[#5C5449]">
                      {ashtakavarga.lagna_bav.shodhya_pinda}
                    </td>
                  </>
                )}
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
