"use client";

import {
  formatDms,
  formatLabelToken,
  getRashiMeta,
  PLANET_DISPLAY,
  VEDIC_PLANET_ORDER,
} from "@/lib/vedic-helpers";
import type {
  BhavaBoundariesPayload,
  PlanetDignityPayload,
  VargaChartPayload,
  VargaDivisionKey,
  VedicPlanetKey,
  VedicPlanetStatePayload,
} from "@/types/vedic";

interface PlanetsAndHousesTabProps {
  division: VargaDivisionKey;
  varga: VargaChartPayload;
  basePlanets: Record<VedicPlanetKey, VedicPlanetStatePayload>;
  dignities: Record<VedicPlanetKey, PlanetDignityPayload>;
  bhavaBoundaries: BhavaBoundariesPayload;
}

export function PlanetsAndHousesTab({
  division,
  varga,
  basePlanets,
  dignities,
  bhavaBoundaries,
}: PlanetsAndHousesTabProps) {
  const isD1 = division === "D1";
  const isD60 = division === "D60";
  const lagnaMeta = getRashiMeta(varga.lagna.rashi);

  return (
    <div className="space-y-6">
      {/* Planetary Positions Table */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden">
        <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2.5 flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-serif text-[15px] font-semibold text-[#1E1B18]">
            {division} Planetary Placements &amp; Dignities
          </h3>
          <span className="font-mono text-[11px] text-[#5C5449]">
            {isD1
              ? "Sidereal Longitudes · Nakshatra · Dignity"
              : "Divisional Mapping · Vargottama (*) checked against D1"}
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6] text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]">
                <th className="px-3.5 py-2.5">Body</th>
                <th className="px-3.5 py-2.5">Sign (Rashi)</th>
                <th className="px-3.5 py-2.5">Degree in Sign</th>
                <th className="px-3.5 py-2.5">House (WS / Bhava)</th>
                {isD1 && <th className="px-3.5 py-2.5">Nakshatra (Pada)</th>}
                <th className="px-3.5 py-2.5">Status / Dignity</th>
                {isD60 && <th className="px-3.5 py-2.5">D60 Shashtiamsa Deity</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#D8CFC0] text-[13px]">
              {/* Lagna Row */}
              <tr className="bg-[#F5F0E6]/45">
                <td className="px-3.5 py-2.5 font-medium text-[#7C241D]">
                  Ascendant <span className="font-mono text-[11px]">(Asc)</span>
                </td>
                <td className="px-3.5 py-2.5">
                  <span className="font-medium text-[#1E1B18]">{lagnaMeta.english}</span>{" "}
                  <span className="text-[12px] text-[#5C5449]">({lagnaMeta.sanskrit})</span>
                </td>
                <td className="px-3.5 py-2.5 font-mono tabular-nums text-[#1E1B18]">
                  {formatDms(varga.lagna.degree_in_sign)}
                </td>
                <td className="px-3.5 py-2.5 font-mono tabular-nums text-[#1E1B18]">H1</td>
                {isD1 && <td className="px-3.5 py-2.5 text-[#5C5449]">—</td>}
                <td className="px-3.5 py-2.5 font-mono text-[11px] text-[#9A6B26]">
                  Lagna · {lagnaMeta.num}
                </td>
                {isD60 && (
                  <td className="px-3.5 py-2.5 text-[12px] text-[#5C5449]">
                    {varga.lagna.shashtiamsa_deity
                      ? `${varga.lagna.shashtiamsa_deity.name} (${varga.lagna.shashtiamsa_deity.is_benefic ? "Benefic" : "Malefic"})`
                      : "—"}
                  </td>
                )}
              </tr>

              {VEDIC_PLANET_ORDER.map((key) => {
                const vPos = varga.planets[key];
                const d1State = basePlanets[key];
                const dignity = dignities[key];
                const signMeta = getRashiMeta(vPos.rashi);
                const statusTokens: string[] = [];

                if (key !== "rahu" && key !== "ketu" && d1State.is_retrograde) {
                  statusTokens.push("Retrograde (R)");
                } else if (d1State.motion_state === "stationary") {
                  statusTokens.push("Stationary");
                }
                if (d1State.is_combust) {
                  statusTokens.push("Combust ^");
                }
                if (d1State.war_state?.in_war) {
                  statusTokens.push(
                    d1State.war_state.is_winner ? "Graha Yuddha (Win)" : "Graha Yuddha",
                  );
                }
                if (vPos.is_vargottama) {
                  statusTokens.push("Vargottama *");
                }

                return (
                  <tr key={key} className="hover:bg-[#F5F0E6]/60">
                    <td className="px-3.5 py-2.5">
                      <span className="font-medium text-[#1E1B18]">
                        {PLANET_DISPLAY[key].name}
                      </span>{" "}
                      <span className="font-mono text-[11px] text-[#5C5449]">
                        ({PLANET_DISPLAY[key].abbr})
                      </span>
                    </td>
                    <td className="px-3.5 py-2.5">
                      <span className="text-[#1E1B18]">{signMeta.english}</span>{" "}
                      <span className="text-[12px] text-[#5C5449]">({signMeta.sanskrit})</span>
                    </td>
                    <td className="px-3.5 py-2.5 font-mono tabular-nums text-[#1E1B18]">
                      {formatDms(vPos.degree_in_sign)}
                    </td>
                    <td className="px-3.5 py-2.5 font-mono tabular-nums text-[#1E1B18]">
                      {isD1
                        ? `H${d1State.whole_sign_house} / B${d1State.bhava_chalit_house}`
                        : `H${vPos.whole_sign_house}`}
                    </td>
                    {isD1 && (
                      <td className="px-3.5 py-2.5 text-[12px] text-[#1E1B18]">
                        {d1State.nakshatra.name}{" "}
                        <span className="font-mono text-[#5C5449] tabular-nums">
                          (P{d1State.pada})
                        </span>
                      </td>
                    )}
                    <td className="px-3.5 py-2.5 text-[12px]">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {isD1 && dignity && (
                          <span
                            className={`border px-1.5 py-0.5 font-mono text-[11px] rounded-[2px] ${
                              dignity.is_exalted || dignity.is_moolatrikona || dignity.is_own_sign
                                ? "border-[#7C241D]/50 bg-[#F5F0E6] text-[#7C241D]"
                                : dignity.is_debilitated
                                  ? "border-[#9A6B26] bg-[#F5F0E6] text-[#9A6B26]"
                                  : "border-[#D8CFC0] bg-[#FAF7F0] text-[#5C5449]"
                            }`}
                          >
                            {formatLabelToken(dignity.dignity)}
                          </span>
                        )}
                        {statusTokens.map((tok) => (
                          <span
                            key={tok}
                            className={`border px-1.5 py-0.5 font-mono text-[11px] rounded-[2px] ${
                              tok.includes("Retrograde") || tok.includes("Combust")
                                ? "border-[#7C241D]/50 bg-[#FAF7F0] text-[#7C241D]"
                                : "border-[#9A6B26]/50 bg-[#FAF7F0] text-[#9A6B26]"
                            }`}
                          >
                            {tok}
                          </span>
                        ))}
                        {(!isD1 || !dignity) && statusTokens.length === 0 && (
                          <span className="text-[#5C5449]">Direct</span>
                        )}
                      </div>
                    </td>
                    {isD60 && (
                      <td className="px-3.5 py-2.5 text-[12px] font-mono">
                        {vPos.shashtiamsa_deity ? (
                          <span
                            className={
                              vPos.shashtiamsa_deity.is_benefic
                                ? "text-[#1E1B18]"
                                : "text-[#7C241D]"
                            }
                          >
                            #{vPos.shashtiamsa_deity.number} {vPos.shashtiamsa_deity.name} (
                            {vPos.shashtiamsa_deity.is_benefic ? "Benefic" : "Malefic"})
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Bhava Chalit / House Cusps Summary Table */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden">
        <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2.5 flex items-center justify-between gap-2">
          <h3 className="font-serif text-[15px] font-semibold text-[#1E1B18]">
            Bhava Chalit Cusps ({formatLabelToken(bhavaBoundaries.system)})
          </h3>
          <span className="font-mono text-[11px] text-[#5C5449]">
            Ecliptic 0°–360° Sidereal Span
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6] text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]">
                <th className="px-3.5 py-2">House</th>
                <th className="px-3.5 py-2">Sandhi Start</th>
                <th className="px-3.5 py-2">Bhava Madhya (Cusp)</th>
                <th className="px-3.5 py-2">Sandhi End</th>
                <th className="px-3.5 py-2">Madhya Rashi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#D8CFC0] text-[12px] font-mono tabular-nums">
              {bhavaBoundaries.madhyas.map((madhyaDeg, idx) => {
                const startDeg = bhavaBoundaries.sandhi_starts[idx] ?? 0;
                const endDeg = bhavaBoundaries.sandhi_ends[idx] ?? 0;
                const signIdx = Math.floor(((madhyaDeg % 360) + 360) % 360 / 30) + 1;
                const signMeta = getRashiMeta(signIdx);
                const signDeg = ((madhyaDeg % 30) + 30) % 30;
                return (
                  <tr key={idx} className="hover:bg-[#F5F0E6]/60">
                    <td className="px-3.5 py-2 font-semibold text-[#7C241D]">
                      Bhava {idx + 1}
                    </td>
                    <td className="px-3.5 py-2 text-[#5C5449]">{formatDms(startDeg)}</td>
                    <td className="px-3.5 py-2 text-[#1E1B18] font-medium">
                      {formatDms(madhyaDeg)}
                    </td>
                    <td className="px-3.5 py-2 text-[#5C5449]">{formatDms(endDeg)}</td>
                    <td className="px-3.5 py-2 font-sans text-[#1E1B18]">
                      {signMeta.english}{" "}
                      <span className="font-mono text-[#5C5449]">{formatDms(signDeg)}</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
