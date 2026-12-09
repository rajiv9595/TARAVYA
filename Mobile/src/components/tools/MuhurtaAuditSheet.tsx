import {
  formatBhadraVasaLabel,
  summarizeBalaTraya,
  summarizeM6AuditProofs,
} from "@taravya/shared/helpers/muhurta-helpers";
import { formatLabelToken, getRashiMeta, PLANET_DISPLAY } from "@taravya/shared/helpers/vedic-helpers";
import type {
  MethodologyStampPayload,
  MuhurtaStrictnessMode,
  MuhurtaWindowPayload,
} from "@taravya/shared/types/muhurta";
import type { VedicPlanetKey } from "@taravya/shared/types/vedic";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import {
  formatMobileTraditionLabel,
  getMobileM6ProofTone,
} from "@/lib/muhurta-mobile-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export interface MuhurtaAuditSheetProps {
  visible: boolean;
  slot: MuhurtaWindowPayload | null;
  strictnessMode?: MuhurtaStrictnessMode;
  methodologyStamp?: MethodologyStampPayload | null;
  onClose: () => void;
}

function formatPlanetList(bodies: readonly VedicPlanetKey[]): string {
  if (bodies.length === 0) {
    return "Clean (Empty)";
  }
  return bodies.map((b) => PLANET_DISPLAY[b].name).join(", ");
}

export function MuhurtaAuditSheet({
  visible,
  slot,
  strictnessMode,
  methodologyStamp,
  onClose,
}: MuhurtaAuditSheetProps) {
  if (!slot) {
    return null;
  }

  const { scorecard } = slot;
  const l1 = scorecard.layer_1_macro;
  const l2 = scorecard.layer_2_panchanga;
  const l3 = scorecard.layer_3_compatibility;
  const l4 = scorecard.layer_4_lagna;
  const l5 = scorecard.layer_5_mahadosha;
  const l6 = scorecard.layer_6_boosters;
  const pr = l4.panchaka_rahita;
  const balaLines = summarizeBalaTraya(slot.bala_traya ?? scorecard.bala_traya ?? null);
  const bhadraLabel = formatBhadraVasaLabel(l2.bhadra_vasa ?? slot.bhadra_vasa);
  const doshaBhangas = slot.dosha_bhangas ?? scorecard.dosha_bhangas ?? [];
  const mahadoshaFlags = l5.mahadosha_flags ?? slot.mahadosha_flags ?? [];
  const provenanceIds = slot.applied_rule_provenance_ids ?? [];
  const conflictResolutions = slot.conflict_resolutions ?? [];
  const m6Proofs = summarizeM6AuditProofs(slot, { strictness_mode: strictnessMode });

  return (
    <Modal
      visible={visible}
      animationType="slide"
      presentationStyle="pageSheet"
      onRequestClose={onClose}
    >
      <SafeAreaView style={styles.container} edges={["top", "bottom", "left", "right"]}>
        <View style={styles.header}>
          <View style={styles.headerText}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Panchangam &amp; Shastra Details</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>For Astrologers · Audit Ledger</Text>
          </View>
          <Pressable onPress={onClose} style={styles.closeBtn} accessibilityRole="button">
            <Text style={styles.closeBtnText}>Close</Text>
          </Pressable>
        </View>

        <ScrollView contentContainerStyle={styles.scrollBody}>
          {methodologyStamp ? (
            <ArchivalCard style={styles.card}>
              <Text style={styles.layerTitle}>Declared Tradition &amp; Provenance Stamp</Text>
              <Text style={styles.body}>
                {formatMobileTraditionLabel(methodologyStamp.methodology_id)} (v
                {methodologyStamp.methodology_version})
              </Text>
              <Text style={styles.monoSmall}>
                Calendar: {methodologyStamp.calendar_system.toUpperCase()} · Ayanamsa:{" "}
                {formatLabelToken(methodologyStamp.ayanamsa)} · Observer:{" "}
                {methodologyStamp.observer_latitude.toFixed(2)},{" "}
                {methodologyStamp.observer_longitude.toFixed(2)} ({methodologyStamp.observer_timezone}) ·
                Engine v{methodologyStamp.engine_version}
              </Text>
            </ArchivalCard>
          ) : null}
          {/* Layer 1 */}
          <ArchivalCard style={styles.card}>
            <View style={styles.rowBetween}>
              <Text style={styles.layerTitle}>Layer 1 · Macro Calendar</Text>
              <ArchivalBadge
                label={l1.fatal_reasons.length > 0 ? "FAIL" : "PASS"}
                tone={l1.fatal_reasons.length > 0 ? "crimson" : "sage"}
              />
            </View>
            <Text style={styles.body}>
              {l1.amanta_masa} (Amanta) / {l1.purnimanta_masa} (Purnimanta) · Sun in{" "}
              {getRashiMeta(l1.sun_rashi).english}
            </Text>
            <Text style={styles.monoSmall}>
              Guru–Sun: {l1.guru_sun_distance_deg.toFixed(1)}° · Shukra–Sun:{" "}
              {l1.shukra_sun_distance_deg.toFixed(1)}°
            </Text>
            {l1.active_flags.length > 0 ? (
              <Text style={styles.crimsonNote}>
                Flags: {l1.active_flags.map((f) => formatLabelToken(f)).join(", ")}
              </Text>
            ) : null}
            {l1.karaka_health_notes && l1.karaka_health_notes.length > 0 ? (
              <Text style={l1.karaka_health_ok === false ? styles.goldNote : styles.sageNote}>
                Karaka Health: {l1.karaka_health_notes.join(" · ")}
              </Text>
            ) : null}
          </ArchivalCard>

          {/* Layer 2 */}
          <ArchivalCard style={styles.card}>
            <View style={styles.rowBetween}>
              <Text style={styles.layerTitle}>Layer 2 · Panchanga Shuddhi</Text>
              <ArchivalBadge
                label={l2.fatal_reasons.length > 0 ? "FAIL" : "PASS"}
                tone={l2.fatal_reasons.length > 0 ? "crimson" : "sage"}
              />
            </View>
            <Text style={styles.body}>
              {l2.vara_name} · {formatLabelToken(l2.paksha)} {l2.tithi_name} (
              {formatLabelToken(l2.tithi_class)}) · {l2.nakshatra_name} (
              {formatLabelToken(l2.nakshatra_nature)})
            </Text>
            <Text style={styles.monoSmall}>
              Yoga: {l2.yoga_name} · Karana: {l2.karana_name}
              {bhadraLabel ? ` · ${bhadraLabel}` : ""}
            </Text>
            {l2.is_dagdha_yoga ||
            l2.is_visha_yoga ||
            l2.is_avama_tithi ||
            l2.is_yugadi_manvadi ||
            l2.is_dhanishta_panchaka ? (
              <Text style={styles.goldNote}>
                Calendar checks:{" "}
                {[
                  l2.is_dagdha_yoga ? "Dagdha Yoga" : null,
                  l2.is_visha_yoga ? "Visha Yoga" : null,
                  l2.is_avama_tithi ? "Avama Tithi" : null,
                  l2.is_yugadi_manvadi ? "Yugadi/Manvadi" : null,
                  l2.is_dhanishta_panchaka ? "Dhanishta Panchaka" : null,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </Text>
            ) : null}
            {l2.special_yogas.length > 0 ? (
              <Text style={styles.sageNote}>Siddhi Yogas: {l2.special_yogas.join(", ")}</Text>
            ) : null}
          </ArchivalCard>

          {/* Layer 3 */}
          {l3.length > 0 ? (
            <ArchivalCard style={styles.card}>
              <Text style={styles.layerTitle}>Layer 3 · Tarabala & Chandrabala</Text>
              {l3.map((partner) => (
                <View key={partner.label} style={styles.partnerRow}>
                  <Text style={styles.partnerName}>{partner.label}</Text>
                  <Text style={styles.monoSmall}>
                    Tara #{partner.tara_number} P{partner.tarabala_paryaya ?? 1} ({partner.tara_name}) [
                    {partner.tara_status}] · Chandra H{partner.moon_house_from_natal_moon} [
                    {partner.chandrabala_status}]
                  </Text>
                  {partner.guru_bala_house || partner.surya_bala_house ? (
                    <Text style={styles.monoSmall}>
                      {partner.guru_bala_house
                        ? `Guru Bala H${partner.guru_bala_house} (${partner.guru_bala_status ?? ""})`
                        : ""}
                      {partner.guru_bala_house && partner.surya_bala_house ? " · " : ""}
                      {partner.surya_bala_house
                        ? `Surya Bala H${partner.surya_bala_house} (${partner.surya_bala_status ?? ""})`
                        : ""}
                    </Text>
                  ) : null}
                  {partner.is_ashtama_lagna_from_natal_lagna ||
                  partner.is_ashtama_lagna_from_natal_moon ? (
                    <Text style={styles.crimsonNote}>Ashtama Lagna warning active</Text>
                  ) : null}
                </View>
              ))}
              {balaLines.length > 0 ? (
                <Text style={styles.goldNote}>Bala Traya: {balaLines.join(" · ")}</Text>
              ) : null}
            </ArchivalCard>
          ) : null}

          {/* Layer 4 */}
          <ArchivalCard style={styles.card}>
            <View style={styles.rowBetween}>
              <Text style={styles.layerTitle}>Layer 4 · Lagna & Panchaka Rahita</Text>
              <ArchivalBadge
                label={l4.fatal_reasons.length > 0 ? "FAIL" : "PASS"}
                tone={l4.fatal_reasons.length > 0 ? "crimson" : "sage"}
              />
            </View>
            <Text style={styles.body}>
              D1: {getRashiMeta(l4.lagna_rashi).english} ({formatLabelToken(l4.lagna_modality)}) ·
              D9: {getRashiMeta(l4.d9_lagna_rashi).english}
            </Text>
            <Text style={styles.body}>
              8th House: {formatPlanetList(l4.eighth_house_planets)} · 7th House:{" "}
              {formatPlanetList(l4.seventh_house_planets)}
            </Text>
            <Text style={styles.monoSmall}>
              Panchaka Rahita: ({pr.tithi_number}+{pr.weekday_number}+{pr.nakshatra_number}+
              {pr.lagna_rashi_number}) = {pr.total} mod 9 = {pr.remainder} ({pr.label})
            </Text>
            {l4.udayasta_note ? (
              <Text style={l4.udayasta_shuddhi_ok === false ? styles.crimsonNote : styles.monoSmall}>
                Udayasta: {l4.udayasta_note}
              </Text>
            ) : null}
            {l4.lagna_tyajya_band ? (
              <Text style={styles.crimsonNote}>Rasi Visha Ghatika: {l4.lagna_tyajya_band}</Text>
            ) : null}
            {l4.lagna_lord ? (
              <Text style={styles.monoSmall}>
                Lagna Lord: {PLANET_DISPLAY[l4.lagna_lord].name} H{l4.lagna_lord_house ?? "?"}{" "}
                {l4.lagna_lord_weak
                  ? l4.lagna_lord_neecha_bhanga
                    ? "(Neecha Bhanga)"
                    : "(Weak / Dusthana)"
                  : "(Strong)"}
              </Text>
            ) : null}
            {l4.door_facing_alignment && l4.door_facing_alignment !== "not_applicable" ? (
              <Text style={l4.door_facing_alignment === "aligned" ? styles.sageNote : styles.goldNote}>
                Door Facing: {l4.door_facing_note ?? formatLabelToken(l4.door_facing_alignment)}
              </Text>
            ) : null}
          </ArchivalCard>

          {/* Layer 5 */}
          <ArchivalCard style={styles.card}>
            <View style={styles.rowBetween}>
              <Text style={styles.layerTitle}>Layer 5 · Ekavimshati Mahadosha</Text>
              <ArchivalBadge
                label={l5.detected_doshas.length > 0 ? `${l5.detected_doshas.length} FOUND` : "CLEAN"}
                tone={l5.detected_doshas.length > 0 ? "crimson" : "sage"}
              />
            </View>
            {mahadoshaFlags.length > 0 ? (
              <Text style={styles.monoSmall}>Flags: {mahadoshaFlags.join(" · ")}</Text>
            ) : null}
            {l5.detected_doshas.length > 0 ? (
              l5.detected_doshas.map((d) => (
                <Text key={d} style={styles.crimsonNote}>
                  • {d}
                </Text>
              ))
            ) : (
              <Text style={styles.sageNote}>
                Zero of 20 mathematical Mahadoshas active (#19 Akalagarjita unmodeled weather note).
              </Text>
            )}
          </ArchivalCard>

          {/* Layer 6 */}
          <ArchivalCard style={styles.card}>
            <Text style={styles.layerTitle}>Layer 6 · Micro-Timing Boosters</Text>
            <Text style={styles.body}>
              Choghadiya: {l6.choghadiya_name} ({formatLabelToken(l6.choghadiya_quality)}) · Hora:{" "}
              {PLANET_DISPLAY[l6.hora_lord].name} {l6.hora_aligned ? "(Aligned)" : ""}
            </Text>
            <Text style={styles.monoSmall}>
              Pushkara Navamsha: {l6.pushkara_navamsha.is_active ? "Yes" : "No"} · Pushkara Bhaga:{" "}
              {l6.pushkara_bhaga.is_active ? "Yes" : "No"} · Abhijit:{" "}
              {l6.abhijit_overlap ? "Yes" : "No"}
            </Text>
          </ArchivalCard>

          {/* M6 Classical Shastra Proofs */}
          {m6Proofs.length > 0 ? (
            <ArchivalCard style={styles.card}>
              <Text style={styles.layerTitle}>Classical Shastra Gates (Kalasha · Latta · Bhumi · Agnivasa)</Text>
              <View style={styles.proofWrap}>
                {m6Proofs.map((proof) => (
                  <ArchivalBadge
                    key={proof.key}
                    label={`${proof.label}: ${proof.value}`}
                    tone={getMobileM6ProofTone(proof.status)}
                  />
                ))}
              </View>
            </ArchivalCard>
          ) : null}

          {/* Dosha Bhanga Neutralizations */}
          {doshaBhangas.length > 0 ? (
            <ArchivalCard style={styles.card}>
              <View style={styles.rowBetween}>
                <Text style={styles.layerTitle}>Dosha Bhanga Neutralizations</Text>
                <ArchivalBadge label={`${doshaBhangas.length} APPLIED`} tone="sage" />
              </View>
              {doshaBhangas.map((db) => (
                <Text key={`${db.code}-${db.mitigated_issue}`} style={styles.sageNote}>
                  • {db.rule_name}: {db.mitigated_issue} — {db.reason}
                </Text>
              ))}
            </ArchivalCard>
          ) : null}

          {provenanceIds.length > 0 || conflictResolutions.length > 0 ? (
            <ArchivalCard style={styles.card}>
              <Text style={styles.layerTitle}>Applied Shastra Provenance &amp; Policy</Text>
              {conflictResolutions.slice(0, 4).map((note) => (
                <Text key={note} style={styles.body}>
                  • {note}
                </Text>
              ))}
              {provenanceIds.length > 0 ? (
                <Text style={styles.monoSmall}>
                  Provenance IDs ({provenanceIds.length}): {provenanceIds.slice(0, 6).join(", ")}
                  {provenanceIds.length > 6 ? ` +${provenanceIds.length - 6} more` : ""}
                </Text>
              ) : null}
            </ArchivalCard>
          ) : null}

          {/* Exclusions & Astrologer Notes */}
          {slot.disqualifiers.length > 0 || slot.cautions.length > 0 ? (
            <ArchivalCard variant="inset" style={styles.card}>
              <Text style={styles.layerTitle}>Astrologer Notes &amp; Exclusions</Text>
              {slot.disqualifiers.map((d) => (
                <Text key={d} style={styles.crimsonNote}>
                  • Exclusion: {d}
                </Text>
              ))}
              {slot.cautions.map((c) => (
                <Text key={c} style={styles.goldNote}>
                  • Astrologer Note: {c}
                </Text>
              ))}
            </ArchivalCard>
          ) : null}

          <ArchivalButton label="Done" variant="secondary" onPress={onClose} />
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: ARCHIVAL_SPACING.sm,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
    backgroundColor: ARCHIVAL_COLORS.surface,
  },
  headerText: {
    flex: 1,
    gap: 2,
  },
  closeBtn: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderRadius: ARCHIVAL_RADII.sm,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: 6,
  },
  closeBtnText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.crimson,
  },
  scrollBody: {
    padding: ARCHIVAL_SPACING.md,
    gap: ARCHIVAL_SPACING.sm,
    paddingBottom: ARCHIVAL_SPACING.xxl,
  },
  card: {
    gap: 6,
  },
  rowBetween: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  layerTitle: {
    flex: 1,
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14.5,
    color: ARCHIVAL_COLORS.ink,
  },
  body: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12.5,
    lineHeight: 18,
    color: ARCHIVAL_COLORS.ink,
  },
  monoSmall: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    lineHeight: 16,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  partnerRow: {
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    paddingTop: 6,
    gap: 2,
  },
  partnerName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.ink,
  },
  crimsonNote: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: "#9E1B1B",
  },
  sageNote: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: "#1F6E4A",
  },
  goldNote: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: "#8C5A12",
  },
  proofWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 5,
  },
});
