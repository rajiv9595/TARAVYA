"use client";

import {
  formatBhadraVasaLabel,
  summarizeBalaTraya,
  summarizeM6AuditProofs,
} from "@/lib/muhurta-helpers";
import {
  formatTraditionLabel,
  getMuhurtaM6ProofChipClass,
} from "@/lib/muhurta-ui-helpers";
import { formatLabelToken, getRashiMeta, PLANET_DISPLAY } from "@/lib/vedic-helpers";
import type {
  MethodologyStampPayload,
  MuhurtaStrictnessMode,
  MuhurtaWindowPayload,
} from "@/types/muhurta";

interface MuhurtaAuditDrawerProps {
  slot: MuhurtaWindowPayload;
  strictnessMode?: MuhurtaStrictnessMode;
  methodologyStamp?: MethodologyStampPayload | null;
}

export function MuhurtaAuditDrawer({
  slot,
  strictnessMode,
  methodologyStamp,
}: MuhurtaAuditDrawerProps) {
  const { scorecard } = slot;
  const l1 = scorecard.layer_1_macro;
  const l2 = scorecard.layer_2_panchanga;
  const l3 = scorecard.layer_3_compatibility;
  const l4 = scorecard.layer_4_lagna;
  const l5 = scorecard.layer_5_mahadosha;
  const l6 = scorecard.layer_6_boosters;
  const pr = l4.panchaka_rahita;
  const balaTraya = slot.bala_traya ?? scorecard.bala_traya ?? null;
  const balaLines = summarizeBalaTraya(balaTraya);
  const bhadraLabel = formatBhadraVasaLabel(l2.bhadra_vasa ?? slot.bhadra_vasa);
  const doshaBhangas = slot.dosha_bhangas ?? scorecard.dosha_bhangas ?? [];
  const mahadoshaFlags = l5.mahadosha_flags ?? slot.mahadosha_flags ?? [];
  const provenanceIds = slot.applied_rule_provenance_ids ?? [];
  const conflictResolutions = slot.conflict_resolutions ?? [];
  const m6Proofs = summarizeM6AuditProofs(slot, { strictness_mode: strictnessMode });

  const formatPlanetList = (bodies: readonly (keyof typeof PLANET_DISPLAY)[]): string =>
    bodies.length === 0 ? "Clean (Empty)" : bodies.map((b) => PLANET_DISPLAY[b].name).join(", ");

  return (
    <div className="border-t border-[#D8CFC0] bg-[#F5F0E6]/65 p-3.5 space-y-3 text-[12px]">
      <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
        Panchangam &amp; Shastra Verification (For Astrologers)
      </div>

      {methodologyStamp && (
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1 text-[11px]">
          <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
            Declared Tradition &amp; Provenance Stamp
          </div>
          <div className="font-medium text-[#1E1B18]">
            {formatTraditionLabel(methodologyStamp.methodology_id)} (v
            {methodologyStamp.methodology_version})
          </div>
          <div className="font-mono text-[10px] text-[#5C5449] tabular-nums">
            Calendar: {methodologyStamp.calendar_system.toUpperCase()} · Ayanamsa:{" "}
            {formatLabelToken(methodologyStamp.ayanamsa)} · Observer:{" "}
            {methodologyStamp.observer_latitude.toFixed(2)},{" "}
            {methodologyStamp.observer_longitude.toFixed(2)} ({methodologyStamp.observer_timezone}) ·
            Engine v{methodologyStamp.engine_version}
          </div>
        </div>
      )}

      {/* Layers 1 & 2 */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1">
          <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-[0.08em]">
            <span className="text-[#5C5449]">Layer 1 · Macro Calendar</span>
            <span className={l1.fatal_reasons.length > 0 ? "text-[#9E1B1B] font-semibold" : "text-[#1F6E4A] font-semibold"}>
              {l1.fatal_reasons.length > 0 ? "FAIL" : "PASS"}
            </span>
          </div>
          <div className="text-[#1E1B18]">
            {l1.amanta_masa} (Amanta) / {l1.purnimanta_masa} (Purnimanta) · Sun in{" "}
            {getRashiMeta(l1.sun_rashi).english}
          </div>
          <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
            Guru–Sun: {l1.guru_sun_distance_deg.toFixed(1)}° · Shukra–Sun:{" "}
            {l1.shukra_sun_distance_deg.toFixed(1)}°
          </div>
          {l1.active_flags.length > 0 && (
            <div className="text-[11px] text-[#7C241D]">
              Flags: {l1.active_flags.map((f) => formatLabelToken(f)).join(", ")}
            </div>
          )}
          {l1.karaka_health_notes && l1.karaka_health_notes.length > 0 && (
            <div
              className={`text-[11px] ${
                l1.karaka_health_ok === false ? "text-[#8C5A12]" : "text-[#1F6E4A]"
              }`}
            >
              Karaka Health: {l1.karaka_health_notes.join(" · ")}
            </div>
          )}
        </div>

        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1">
          <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-[0.08em]">
            <span className="text-[#5C5449]">Layer 2 · Panchanga Shuddhi</span>
            <span className={l2.fatal_reasons.length > 0 ? "text-[#9E1B1B] font-semibold" : "text-[#1F6E4A] font-semibold"}>
              {l2.fatal_reasons.length > 0 ? "FAIL" : "PASS"}
            </span>
          </div>
          <div className="text-[#1E1B18]">
            {l2.vara_name} · {formatLabelToken(l2.paksha)} {l2.tithi_name} ({formatLabelToken(l2.tithi_class)}) ·{" "}
            {l2.nakshatra_name} ({formatLabelToken(l2.nakshatra_nature)})
          </div>
          <div className="font-mono text-[11px] text-[#5C5449]">
            Yoga: {l2.yoga_name} · Karana: {l2.karana_name}
            {bhadraLabel ? ` · ${bhadraLabel}` : ""}
          </div>
          {(l2.is_dagdha_yoga ||
            l2.is_visha_yoga ||
            l2.is_avama_tithi ||
            l2.is_yugadi_manvadi ||
            l2.is_dhanishta_panchaka) && (
            <div className="font-mono text-[10px] text-[#8C5A12]">
              Blemishes:{" "}
              {[
                l2.is_dagdha_yoga ? "Dagdha Yoga" : null,
                l2.is_visha_yoga ? "Visha Yoga" : null,
                l2.is_avama_tithi ? "Avama Tithi" : null,
                l2.is_yugadi_manvadi ? "Yugadi/Manvadi" : null,
                l2.is_dhanishta_panchaka ? "Dhanishta Panchaka" : null,
              ]
                .filter(Boolean)
                .join(" · ")}
            </div>
          )}
          {l2.special_yogas.length > 0 && (
            <div className="text-[11px] text-[#1F6E4A] font-medium">
              Siddhi Yogas: {l2.special_yogas.join(", ")}
            </div>
          )}
        </div>
      </div>

      {/* Layer 3 Compatibility */}
      {l3.length > 0 && (
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1.5">
          <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
            Layer 3 · Natal Tarabala, Chandrabala &amp; Ashtama Lagna
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {l3.map((partner) => (
              <div
                key={partner.label}
                className="border border-[#D8CFC0] bg-[#F5F0E6]/60 px-2.5 py-1.5 rounded-[2px] text-[11px] space-y-0.5"
              >
                <div className="font-semibold text-[#1E1B18]">{partner.label}</div>
                <div className="font-mono tabular-nums text-[#5C5449]">
                  Tara #{partner.tara_number} P{partner.tarabala_paryaya ?? 1} ({partner.tara_name}) [
                  {partner.tara_status}] · Chandra House {partner.moon_house_from_natal_moon} [
                  {partner.chandrabala_status}]
                </div>
                {(partner.guru_bala_house || partner.surya_bala_house) && (
                  <div className="font-mono text-[10px] text-[#5C5449] tabular-nums">
                    {partner.guru_bala_house
                      ? `Guru Bala H${partner.guru_bala_house} (${partner.guru_bala_status ?? ""})`
                      : ""}
                    {partner.guru_bala_house && partner.surya_bala_house ? " · " : ""}
                    {partner.surya_bala_house
                      ? `Surya Bala H${partner.surya_bala_house} (${partner.surya_bala_status ?? ""})`
                      : ""}
                  </div>
                )}
                {(partner.is_ashtama_lagna_from_natal_lagna ||
                  partner.is_ashtama_lagna_from_natal_moon) && (
                  <div className="text-[#9E1B1B] font-medium">
                    Ashtama Lagna warning active
                  </div>
                )}
              </div>
            ))}
          </div>
          {balaLines.length > 0 && (
            <div className="border-t border-[#D8CFC0] pt-1.5 font-mono text-[11px] text-[#1E1B18] tabular-nums">
              <strong className="text-[#9A6B26]">Bala Traya:</strong> {balaLines.join(" · ")}
            </div>
          )}
        </div>
      )}

      {/* Layer 4 & Layer 5 & Layer 6 */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1">
          <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-[0.08em]">
            <span className="text-[#5C5449]">Layer 4 · Lagna &amp; Panchaka</span>
            <span className={l4.fatal_reasons.length > 0 ? "text-[#9E1B1B] font-semibold" : "text-[#1F6E4A] font-semibold"}>
              {l4.fatal_reasons.length > 0 ? "FAIL" : "PASS"}
            </span>
          </div>
          <div className="text-[#1E1B18]">
            D1: {getRashiMeta(l4.lagna_rashi).english} ({formatLabelToken(l4.lagna_modality)}) ·
            D9: {getRashiMeta(l4.d9_lagna_rashi).english}
          </div>
          <div className="text-[11px] text-[#5C5449]">
            8th House: {formatPlanetList(l4.eighth_house_planets)} · 7th House:{" "}
            {formatPlanetList(l4.seventh_house_planets)}
          </div>
          <div className="font-mono text-[11px] text-[#1E1B18] tabular-nums">
            Panchaka: ({pr.tithi_number}+{pr.weekday_number}+{pr.nakshatra_number}+
            {pr.lagna_rashi_number})={pr.total} mod 9 = {pr.remainder} ({pr.label})
          </div>
          {l4.udayasta_note && (
            <div
              className={`text-[11px] ${
                l4.udayasta_shuddhi_ok === false ? "text-[#9E1B1B]" : "text-[#5C5449]"
              }`}
            >
              Udayasta: {l4.udayasta_note}
            </div>
          )}
          {l4.lagna_tyajya_band && (
            <div className="text-[11px] text-[#9E1B1B]">
              Rasi Visha Ghatika: {l4.lagna_tyajya_band}
            </div>
          )}
          {l4.lagna_lord && (
            <div className="font-mono text-[11px] text-[#1E1B18]">
              Lagna Lord: {PLANET_DISPLAY[l4.lagna_lord].name} in H{l4.lagna_lord_house ?? "?"}{" "}
              {l4.lagna_lord_weak
                ? l4.lagna_lord_neecha_bhanga
                  ? "(Neecha Bhanga)"
                  : "(Weak / Dusthana)"
                : "(Strong)"}
            </div>
          )}
          {l4.door_facing_alignment && l4.door_facing_alignment !== "not_applicable" && (
            <div
              className={`text-[11px] ${
                l4.door_facing_alignment === "aligned" ? "text-[#1F6E4A]" : "text-[#8C5A12]"
              }`}
            >
              Door Facing: {l4.door_facing_note ?? formatLabelToken(l4.door_facing_alignment)}
            </div>
          )}
        </div>

        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1">
          <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-[0.08em]">
            <span className="text-[#5C5449]">Layer 5 · Ekavimshati Mahadosha</span>
            <span className={l5.detected_doshas.length > 0 ? "text-[#9E1B1B] font-semibold" : "text-[#1F6E4A] font-semibold"}>
              {l5.detected_doshas.length > 0 ? `${l5.detected_doshas.length} DETECTED` : "CLEAN"}
            </span>
          </div>
          {mahadoshaFlags.length > 0 && (
            <div className="font-mono text-[10px] text-[#7C241D]">
              Flags: {mahadoshaFlags.join(" · ")}
            </div>
          )}
          {l5.detected_doshas.length > 0 ? (
            <ul className="list-disc pl-4 text-[11px] text-[#7C241D]">
              {l5.detected_doshas.map((dosha) => (
                <li key={dosha}>{dosha}</li>
              ))}
            </ul>
          ) : (
            <p className="text-[11px] text-[#1F6E4A]">
              Zero of 20 mathematical Mahadoshas triggered (Akalagarjita #19 unmodeled weather note).
            </p>
          )}
        </div>

        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1">
          <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
            Layer 6 · Micro Boosters
          </div>
          <div className="text-[11px] text-[#1E1B18]">
            Choghadiya: {l6.choghadiya_name} ({formatLabelToken(l6.choghadiya_quality)}) · Hora:{" "}
            {PLANET_DISPLAY[l6.hora_lord].name} {l6.hora_aligned ? "(Aligned)" : ""}
          </div>
          <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
            Pushkara Navamsha: {l6.pushkara_navamsha.is_active ? "Yes" : "No"} · Pushkara Bhaga:{" "}
            {l6.pushkara_bhaga.is_active ? "Yes" : "No"} · Abhijit:{" "}
            {l6.abhijit_overlap ? "Yes" : "No"}
          </div>
        </div>
      </div>

      {/* M6 Classical Shastra Parity Proofs (Kalasha, Latta, Bhumi Shayana, Agnivasa, Karaka) */}
      {m6Proofs.length > 0 && (
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1.5">
          <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
            Classical Shastra Gates (Kalasha · Latta · Bhumi · Agnivasa · Karaka)
          </div>
          <div className="flex flex-wrap gap-1.5 font-mono text-[10px]">
            {m6Proofs.map((proof) => (
              <span
                key={proof.key}
                className={`border px-2 py-0.5 rounded-[2px] ${getMuhurtaM6ProofChipClass(proof.status)}`}
              >
                {proof.label}: {proof.value}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Auditable Dosha Bhanga Neutralizations */}
      {doshaBhangas.length > 0 && (
        <div className="border border-[#1F6E4A]/45 bg-[#EDF6F0] rounded-[2px] p-2.5 space-y-1 text-[11px]">
          <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#1F6E4A] font-semibold">
            Dosha Bhanga Neutralizations Applied
          </div>
          {doshaBhangas.map((db) => (
            <div key={`${db.code}-${db.mitigated_issue}`} className="text-[#1E1B18]">
              <strong className="text-[#1F6E4A]">{db.rule_name}:</strong> Mitigated &ldquo;
              {db.mitigated_issue}&rdquo; — {db.reason}
            </div>
          ))}
        </div>
      )}

      {/* Classical Provenance Rules & Conflict Policy */}
      {(provenanceIds.length > 0 || conflictResolutions.length > 0) && (
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1.5 text-[11px]">
          <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
            Applied Shastra Provenance &amp; Ranking Policy
          </div>
          {conflictResolutions.length > 0 && (
            <div className="space-y-0.5 text-[#5C5449]">
              {conflictResolutions.slice(0, 4).map((note) => (
                <div key={note}>• {note}</div>
              ))}
            </div>
          )}
          {provenanceIds.length > 0 && (
            <div className="font-mono text-[10px] text-[#5C5449] break-all">
              Provenance IDs ({provenanceIds.length}): {provenanceIds.slice(0, 8).join(", ")}
              {provenanceIds.length > 8 ? ` +${provenanceIds.length - 8} more` : ""}
            </div>
          )}
        </div>
      )}

      {/* Auditable Notes & Disqualifiers */}
      {(slot.disqualifiers.length > 0 || slot.cautions.length > 0) && (
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[2px] p-2.5 space-y-1 text-[11px]">
          {slot.disqualifiers.map((d) => (
            <div key={d} className="text-[#9E1B1B] font-medium">
              • Exclusion: {d}
            </div>
          ))}
          {slot.cautions.map((c) => (
            <div key={c} className="text-[#5C5449]">
              • Astrologer Note: {c}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
