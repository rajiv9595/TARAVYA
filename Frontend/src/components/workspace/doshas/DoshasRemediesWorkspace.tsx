"use client";

import { useState } from "react";
import {
  NoActiveProfileCard,
  SystemErrorBanner,
  SystemLedgerHeader,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import { useSystemChartCache } from "@/hooks/useSystemChartCache";
import { fetchDoshasAndRemedies } from "@/lib/api-client";
import {
  buildDefaultDoshasRemediesRequest,
  classifyDoshaStatus,
  extractDoshaList,
  extractVulnerabilityList,
  formatFunctionalNatureLabel,
} from "@/lib/m6-helpers";
import {
  PLANET_DISPLAY,
  SIDEREAL_AYANAMSA_OPTIONS,
  VEDIC_PLANET_ORDER,
  formatDms,
  getRashiMeta,
} from "@/lib/vedic-helpers";
import type {
  DoshasAndRemediesEnvelope,
  DoshasAndRemediesRequestPayload,
} from "@/types/m6-engines";
import type { ProfileResponse } from "@/types/taravya";
import type { AyanamsaOption, NodeDignityRuleOption, NodeTypeOption } from "@/types/vedic";

interface DoshasRemediesWorkspaceProps {
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
  onNavigateToMatchmaking?: () => void;
}

type DoshaSubTabId = "doshas_points" | "functional_gemstones" | "mantra_daan";

const NODE_DIGNITY_OPTIONS: readonly { value: NodeDignityRuleOption; label: string }[] = [
  { value: "taurus_scorpio_exaltation", label: "Taurus / Scorpio Exaltation" },
  { value: "gemini_sagittarius_exaltation", label: "Gemini / Sagittarius Exaltation" },
  { value: "none", label: "No Node Exaltation" },
];

export function DoshasRemediesWorkspace({
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
  onNavigateToMatchmaking,
}: DoshasRemediesWorkspaceProps) {
  const profileId = activeProfile?.id ?? "";
  const {
    requestConfig,
    chartState,
    isFetching,
    cacheBadgeLabel,
    errorBanner,
    applyConfig,
    refresh,
  } = useSystemChartCache<DoshasAndRemediesRequestPayload, DoshasAndRemediesEnvelope>(
    profileId,
    buildDefaultDoshasRemediesRequest(profileId),
    fetchDoshasAndRemedies,
  );

  const [activeSubTab, setActiveSubTab] = useState<DoshaSubTabId>("doshas_points");

  if (!activeProfile) {
    return (
      <NoActiveProfileCard
        systemTitle="Doshas & Safe Remedies"
        description="Deterministic evaluation of Kaal Sarp, Pitru, Shrapit, Guru Chandal, Kemadruma, 64th Navamsha / 22nd Drekkana points, Functional Nature, and safe Mantra & Daan requires an immutable Birth Profile."
        onOpenNewProfileDrawer={onOpenNewProfileDrawer}
        onSelectProfilesTab={onSelectProfilesTab}
      />
    );
  }

  const payload = chartState?.chart.payload ?? null;
  const doshas = payload ? extractDoshaList(payload.doshas_and_vulnerabilities) : [];
  const vulnerabilities = payload ? extractVulnerabilityList(payload.doshas_and_vulnerabilities) : [];

  return (
    <div className="space-y-5">
      <SystemLedgerHeader
        eyebrow="Doshas, Vulnerability Points & Conservative Remedy Matrix"
        profile={activeProfile}
        engineVersion={payload?.engine_version}
        cacheBadgeLabel={cacheBadgeLabel}
        accentReadout={
          payload
            ? `Lagna: ${getRashiMeta(payload.lagna_rashi).english} · Badhaka: H${payload.functional_and_remedies.badhaka_house} (${PLANET_DISPLAY[payload.functional_and_remedies.badhaka_lord].name})`
            : null
        }
        isFetching={isFetching}
        onRefresh={refresh}
      >
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Ayanamsa
            </span>
            <select
              aria-label="Doshas Ayanamsa"
              value={requestConfig.ayanamsa}
              onChange={(e) => applyConfig({ ayanamsa: e.target.value as AyanamsaOption })}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {SIDEREAL_AYANAMSA_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Lunar Nodes
            </span>
            <select
              aria-label="Doshas Node Type"
              value={requestConfig.node_type}
              onChange={(e) => applyConfig({ node_type: e.target.value as NodeTypeOption })}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              <option value="mean">Mean Nodes</option>
              <option value="true">True Nodes</option>
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Node Dignity Rule
            </span>
            <select
              aria-label="Node Dignity Rule"
              value={requestConfig.node_dignity_rule}
              onChange={(e) =>
                applyConfig({ node_dignity_rule: e.target.value as NodeDignityRuleOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {NODE_DIGNITY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </SystemLedgerHeader>

      {errorBanner && <SystemErrorBanner error={errorBanner} onRetry={refresh} />}

      {!payload && !errorBanner ? (
        <SystemLoadingPanel
          label="Auditing Doshas & Functional Remedies"
          detail={`Evaluating classical Bhanga cancellations, 64th Navamsha / 22nd Drekkana, and Lagna-specific Ratna safety for ${activeProfile.name}...`}
        />
      ) : null}

      {payload && (
        <>
          {/* Sub-Tabs */}
          <div
            role="tablist"
            aria-label="Doshas and Remedies Tabs"
            className="flex flex-wrap gap-1 border-b border-[#D8CFC0]"
          >
            {[
              { id: "doshas_points" as const, label: "Doshas & 64th / 22nd Points" },
              { id: "functional_gemstones" as const, label: "Functional Role & Gemstone Safety" },
              { id: "mantra_daan" as const, label: "Safe Mantra & Daan Cards (9 Grahas)" },
            ].map((tab) => {
              const selected = activeSubTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => setActiveSubTab(tab.id)}
                  className={`px-4 py-2 text-[13px] font-medium border border-b-0 rounded-t-[2px] cursor-pointer transition-colors ${
                    selected
                      ? "border-[#D8CFC0] bg-[#FAF7F0] text-[#7C241D] -mb-[1px] pb-[9px]"
                      : "border-transparent text-[#5C5449] hover:text-[#1E1B18] hover:bg-[#FAF7F0]/60"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          {activeSubTab === "doshas_points" && (
            <div className="space-y-5">
              {/* 5 Deterministic Doshas */}
              <section className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                      Deterministic Cancellation-Aware Detector
                    </span>
                    <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
                      Classical Dosha Ledger
                    </h2>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                  {doshas.map((dosha) => {
                    const badge = classifyDoshaStatus(dosha);
                    return (
                      <div
                        key={dosha.code}
                        className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-2.5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                            {dosha.name}
                          </h3>
                          <span
                            className={`border px-2 py-0.5 font-mono text-[10px] rounded-[2px] ${badge.className}`}
                          >
                            {badge.label}
                          </span>
                        </div>

                        {dosha.involved_planets.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-[10px] uppercase text-[#5C5449]">
                              Involved:
                            </span>
                            {dosha.involved_planets.map((pKey, idx) => (
                              <span
                                key={`${pKey}-${idx}`}
                                className="border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 font-mono text-[10px] text-[#1E1B18] rounded-[2px]"
                              >
                                {PLANET_DISPLAY[pKey].name}
                              </span>
                            ))}
                          </div>
                        )}

                        {dosha.triggers.length > 0 && (
                          <div className="space-y-1">
                            <div className="font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                              Structural Triggers
                            </div>
                            <ul className="list-disc pl-4 space-y-0.5 text-[12px] text-[#1E1B18]">
                              {dosha.triggers.map((trig, idx) => (
                                <li key={idx}>{trig}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {dosha.cancellation_reasons.length > 0 && (
                          <div className="border border-[#2D6A4F]/40 bg-[#EDF5F0] p-2.5 rounded-[2px] space-y-1">
                            <div className="font-mono text-[10px] uppercase tracking-[0.06em] text-[#2D6A4F]">
                              Mitigations &amp; Classical Bhanga
                            </div>
                            <ul className="list-disc pl-4 space-y-0.5 text-[12px] text-[#1E1B18]">
                              {dosha.cancellation_reasons.map((reason, idx) => (
                                <li key={idx}>{reason}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {!dosha.is_present && (
                          <p className="text-[12px] text-[#5C5449]">
                            No classical trigger criteria are formed in the natal chart.
                          </p>
                        )}
                      </div>
                    );
                  })}

                  {/* Cross-Link Card for Manglik / Kuja Dosha */}
                  <div className="border border-[#D8CFC0] bg-[#F5F0E6] rounded-[3px] p-4 flex flex-col justify-between gap-3">
                    <div className="space-y-1">
                      <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
                        Marriage &amp; Kuja Evaluation
                      </span>
                      <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                        Manglik (Kuja) Dosha &amp; Ashtakoota
                      </h3>
                      <p className="text-[12px] text-[#5C5449] leading-relaxed">
                        Mars Kuja Dosha (from Lagna, Moon, and Venus with Parashari cancellations) is computed alongside 36-point Ashtakoota Guna Milan in the Matchmaking ledger.
                      </p>
                    </div>
                    {onNavigateToMatchmaking && (
                      <div>
                        <button
                          type="button"
                          onClick={onNavigateToMatchmaking}
                          className="border border-[#7C241D] bg-[#FAF7F0] px-3 py-1.5 text-[12px] font-medium text-[#7C241D] rounded-[2px] hover:bg-[#7C241D] hover:text-[#FAF7F0] cursor-pointer"
                        >
                          Open Matchmaking &amp; Manglik Check &rarr;
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </section>

              {/* Sensitive Points Strip (64th Navamsha & 22nd Drekkana) */}
              <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
                <div>
                  <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                    64th Navamsha &amp; 22nd Khara Drekkana
                  </span>
                  <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                    Sensitive Vulnerability Points
                  </h2>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {vulnerabilities.map((pt) => (
                    <div
                      key={pt.code}
                      className="border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] p-3 space-y-1"
                    >
                      <div className="font-mono text-[10px] uppercase tracking-[0.06em] text-[#5C5449]">
                        {pt.label}
                      </div>
                      <div className="font-serif text-[15px] font-semibold text-[#1E1B18]">
                        {getRashiMeta(pt.rashi).english}
                      </div>
                      <div className="font-mono text-[11px] text-[#7C241D]">
                        Lord: {PLANET_DISPLAY[pt.lord].name}
                      </div>
                      <div className="font-mono text-[10px] text-[#5C5449]">
                        D1 Occupants:{" "}
                        {pt.occupants_in_d1.length > 0
                          ? pt.occupants_in_d1.map((p) => PLANET_DISPLAY[p].abbr).join(", ")
                          : "Unoccupied"}
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              {/* Special Points Strip */}
              <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
                <div>
                  <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                    Jyotish Special Anchors
                  </span>
                  <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                    Yogi, Avayogi, Bhrigu Bindu &amp; Indu Lagna
                  </h2>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-[12px]">
                  <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px] space-y-1">
                    <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                      Yogi &amp; Avayogi
                    </div>
                    <div className="font-medium text-[#1E1B18]">
                      Yogi: {PLANET_DISPLAY[payload.functional_and_remedies.special_points.yogi_avayogi.yogi_planet].name} · Avayogi:{" "}
                      {PLANET_DISPLAY[payload.functional_and_remedies.special_points.yogi_avayogi.avayogi_planet].name}
                    </div>
                    <div className="font-mono text-[11px] tabular-nums text-[#5C5449]">
                      Point: {getRashiMeta(payload.functional_and_remedies.special_points.yogi_avayogi.yogi_point_rashi).english} (
                      {payload.functional_and_remedies.special_points.yogi_avayogi.yogi_point_nakshatra_name})
                    </div>
                  </div>
                  <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px] space-y-1">
                    <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                      Bhrigu Bindu (Moon-Rahu Midpoint)
                    </div>
                    <div className="font-medium text-[#1E1B18]">
                      {getRashiMeta(payload.functional_and_remedies.special_points.bhrigu_bindu.rashi).english}{" "}
                      {formatDms(payload.functional_and_remedies.special_points.bhrigu_bindu.degree_in_sign)}
                    </div>
                    <div className="font-mono text-[11px] text-[#5C5449]">
                      Nakshatra: {payload.functional_and_remedies.special_points.bhrigu_bindu.nakshatra_name}
                    </div>
                  </div>
                  <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px] space-y-1">
                    <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                      Indu Lagna (Wealth Point)
                    </div>
                    <div className="font-medium text-[#1E1B18]">
                      {getRashiMeta(payload.functional_and_remedies.special_points.indu_lagna.rashi).english} · Lord:{" "}
                      {PLANET_DISPLAY[payload.functional_and_remedies.special_points.indu_lagna.lord].name}
                    </div>
                    <div className="font-mono text-[11px] tabular-nums text-[#5C5449]">
                      Kalas Total: {payload.functional_and_remedies.special_points.indu_lagna.total_kalas} · Step{" "}
                      {payload.functional_and_remedies.special_points.indu_lagna.steps_from_moon} from Moon
                    </div>
                  </div>
                </div>
              </section>
            </div>
          )}

          {activeSubTab === "functional_gemstones" && (
            <div className="space-y-5">
              {/* Trikona Ratna Summary */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {payload.functional_and_remedies.trikona_gemstones.map((slot) => (
                  <div
                    key={slot.slot}
                    className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
                        {slot.slot.replace(/_/g, " ")} (H{slot.house_ruled})
                      </span>
                      <span
                        className={`border px-1.5 py-0.5 font-mono text-[9px] rounded-[2px] ${
                          slot.is_safe_to_recommend
                            ? "border-[#2D6A4F] bg-[#EDF5F0] text-[#2D6A4F]"
                            : "border-[#7C241D] bg-[#FAF0EE] text-[#7C241D]"
                        }`}
                      >
                        {slot.is_safe_to_recommend ? "SAFE RATNA" : "CONTRAINDICATED"}
                      </span>
                    </div>
                    <div className="font-serif text-[15px] font-semibold text-[#1E1B18]">
                      {PLANET_DISPLAY[slot.planet].name} &rarr; {slot.gemstone_name}
                    </div>
                    {slot.exclusion_reasons.length > 0 && (
                      <ul className="list-disc pl-4 text-[11px] text-[#7C241D] space-y-0.5">
                        {slot.exclusion_reasons.map((r, idx) => (
                          <li key={idx}>{r}</li>
                        ))}
                      </ul>
                    )}
                    <p className="text-[11px] text-[#5C5449] leading-snug">
                      {slot.recommended_alternative}
                    </p>
                  </div>
                ))}
              </div>

              {/* 9-Graha Functional Nature & Gemstone Safety Table */}
              <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3 overflow-x-auto">
                <div>
                  <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                    Lagna-Specific Lordship Audit
                  </span>
                  <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
                    9-Graha Functional Role &amp; Gemstone Eligibility Matrix
                  </h2>
                </div>
                <table className="w-full text-left border-collapse text-[12px]">
                  <thead>
                    <tr className="border-b border-[#D8CFC0] font-mono text-[10px] uppercase text-[#5C5449]">
                      <th className="py-2 pr-2">Graha</th>
                      <th className="py-2 px-2">Functional Role</th>
                      <th className="py-2 px-2">Houses / Occ.</th>
                      <th className="py-2 px-2">Ratna</th>
                      <th className="py-2 px-2">Eligibility</th>
                      <th className="py-2 pl-2">Exclusion Basis</th>
                    </tr>
                  </thead>
                  <tbody>
                    {VEDIC_PLANET_ORDER.map((planet) => {
                      const fn = payload.functional_and_remedies.functional_table[planet];
                      const rem = payload.functional_and_remedies.planet_remedies[planet];
                      return (
                        <tr key={planet} className="border-b border-[#D8CFC0]/60 align-top">
                          <td className="py-2 pr-2 font-semibold text-[#1E1B18]">
                            {PLANET_DISPLAY[planet].name}
                          </td>
                          <td className="py-2 px-2">
                            <div className="text-[#1E1B18]">
                              {formatFunctionalNatureLabel(fn.functional_nature)}
                            </div>
                            <div className="flex flex-wrap gap-1 mt-1">
                              {fn.is_yogakaraka && (
                                <span className="border border-[#2D6A4F] bg-[#EDF5F0] px-1 py-0.5 font-mono text-[9px] text-[#2D6A4F] rounded-[2px]">
                                  YOGAKARAKA
                                </span>
                              )}
                              {fn.is_maraka && (
                                <span className="border border-[#9A6B26] bg-[#FAF3E3] px-1 py-0.5 font-mono text-[9px] text-[#9A6B26] rounded-[2px]">
                                  MARAKA
                                </span>
                              )}
                              {fn.is_badhaka && (
                                <span className="border border-[#7C241D] bg-[#FAF0EE] px-1 py-0.5 font-mono text-[9px] text-[#7C241D] rounded-[2px]">
                                  BADHAKA
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="py-2 px-2 font-mono text-[11px] text-[#5C5449] tabular-nums whitespace-nowrap">
                            {fn.houses_owned.length > 0
                              ? `H${fn.houses_owned.join(", H")}`
                              : "Node"}{" "}
                            / H{fn.occupied_house}
                          </td>
                          <td className="py-2 px-2 text-[#1E1B18]">{rem.gemstone_name}</td>
                          <td className="py-2 px-2 whitespace-nowrap">
                            <span
                              className={`border px-2 py-0.5 font-mono text-[10px] rounded-[2px] ${
                                rem.is_gemstone_safe
                                  ? "border-[#2D6A4F] bg-[#EDF5F0] text-[#2D6A4F]"
                                  : "border-[#7C241D] bg-[#FAF0EE] text-[#7C241D]"
                              }`}
                            >
                              {rem.is_gemstone_safe ? "SAFE" : "CONTRAINDICATED"}
                            </span>
                          </td>
                          <td className="py-2 pl-2 text-[11px] text-[#5C5449]">
                            {rem.exclusion_reasons.length > 0
                              ? rem.exclusion_reasons.join("; ")
                              : "Clean Trikona / Kendra functional eligibility."}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {activeSubTab === "mantra_daan" && (
            <div className="space-y-3">
              <div>
                <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
                  Non-Risky Sattvic Propitiation
                </span>
                <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
                  Safe Classical Mantra, Daan &amp; Conduct Guidance
                </h2>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
                {VEDIC_PLANET_ORDER.map((planet) => {
                  const rem = payload.functional_and_remedies.planet_remedies[planet];
                  return (
                    <div
                      key={planet}
                      className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-2.5 flex flex-col justify-between"
                    >
                      <div className="space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                            {PLANET_DISPLAY[planet].name} ({PLANET_DISPLAY[planet].sanskrit})
                          </h3>
                          <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 font-mono text-[10px] text-[#5C5449] rounded-[2px]">
                            {rem.prescribed_day}
                          </span>
                        </div>

                        <blockquote className="border-l-2 border-[#7C241D] bg-[#F5F0E6] pl-2.5 pr-2 py-1.5 font-mono text-[11px] text-[#1E1B18]">
                          {rem.mantra}
                        </blockquote>

                        <div className="text-[12px] text-[#1E1B18]">
                          <span className="font-mono text-[10px] uppercase text-[#9A6B26] block">
                            Recommended Daan
                          </span>
                          {rem.daan_item}
                        </div>

                        <div className="text-[12px] text-[#5C5449] leading-snug">
                          <span className="font-mono text-[10px] uppercase text-[#5C5449] block">
                            Behavioral Alignments
                          </span>
                          {rem.behavioral_guidance}
                        </div>
                      </div>

                      <div className="border-t border-[#D8CFC0] pt-2 font-mono text-[10px] text-[#5C5449] flex items-center justify-between">
                        <span>{formatFunctionalNatureLabel(rem.functional_role)}</span>
                        <span className="text-[#2D6A4F]">Mantra &amp; Daan Safe</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
