import {
  classifyDoshaStatus,
  extractDoshaList,
  extractVulnerabilityList,
  formatFunctionalNatureLabel,
} from "@taravya/shared/helpers/m6-helpers";
import {
  formatDms,
  getRashiMeta,
  PLANET_DISPLAY,
  VEDIC_PLANET_ORDER,
} from "@taravya/shared/helpers/vedic-helpers";
import type { DoshasAndRemediesPayload } from "@taravya/shared/types/m6-engines";
import type { NodeDignityRuleOption } from "@taravya/shared/types/vedic";
import { router } from "expo-router";
import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { ArchivalBadge, type ArchivalBadgeTone } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

type DoshaSubTabKey = "doshas_points" | "ratna_role" | "mantra_daan";

const DOSHA_SUB_TABS: readonly { key: DoshaSubTabKey; label: string }[] = [
  { key: "doshas_points", label: "Doshas & Points" },
  { key: "ratna_role", label: "Ratna & Role" },
  { key: "mantra_daan", label: "Mantra & Daan" },
] as const;

const NODE_DIGNITY_OPTIONS: readonly {
  value: NodeDignityRuleOption;
  label: string;
}[] = [
  { value: "taurus_scorpio_exaltation", label: "Ta/Sc Exalted" },
  { value: "gemini_sagittarius_exaltation", label: "Ge/Sg Exalted" },
  { value: "none", label: "No Exaltation" },
] as const;

export interface DoshasRemediesStudyPanelProps {
  payload: DoshasAndRemediesPayload | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  nodeDignityRule: NodeDignityRuleOption;
  onChangeNodeDignityRule: (rule: NodeDignityRuleOption) => void;
  ayanamsaLabel: string;
}

function statusTone(status: "active" | "cancelled" | "absent"): ArchivalBadgeTone {
  if (status === "active") {
    return "crimson";
  }
  if (status === "cancelled") {
    return "gold";
  }
  return "sage";
}

export function DoshasRemediesStudyPanel({
  payload,
  loading,
  error,
  onRetry,
  nodeDignityRule,
  onChangeNodeDignityRule,
  ayanamsaLabel,
}: DoshasRemediesStudyPanelProps) {
  const [subTab, setSubTab] = useState<DoshaSubTabKey>("doshas_points");

  const doshas = useMemo(
    () => (payload ? extractDoshaList(payload.doshas_and_vulnerabilities) : []),
    [payload],
  );
  const vulnerabilities = useMemo(
    () => (payload ? extractVulnerabilityList(payload.doshas_and_vulnerabilities) : []),
    [payload],
  );

  return (
    <View style={styles.stack}>
      {/* Configuration Header */}
      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
              Deterministic Doshas & Safe Remedies
            </Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
              {payload
                ? `${getRashiMeta(payload.lagna_rashi).english} Lagna · Badhaka H${payload.functional_and_remedies.badhaka_house} (${PLANET_DISPLAY[payload.functional_and_remedies.badhaka_lord].abbr})`
                : `Dosha & Lordship Audit (${ayanamsaLabel})`}
            </Text>
          </View>
          <ArchivalBadge label={ayanamsaLabel} tone="neutral" />
        </View>

        <Text style={styles.subLabel}>NODE DIGNITY RULE (RAHU / KETU)</Text>
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.pillsContent}
        >
          {NODE_DIGNITY_OPTIONS.map((opt) => {
            const active = nodeDignityRule === opt.value;
            return (
              <Pressable
                key={opt.value}
                onPress={() => onChangeNodeDignityRule(opt.value)}
                style={[styles.pill, active && styles.pillActive]}
              >
                <Text style={[styles.pillText, active && styles.pillTextActive]}>
                  {opt.label}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </ArchivalCard>

      {error ? (
        <ArchivalCard variant="crimson" style={styles.cardGap}>
          <Text style={styles.errorText}>{error}</Text>
          <ArchivalButton label="Retry Doshas" variant="secondary" compact onPress={onRetry} />
        </ArchivalCard>
      ) : null}

      {loading && !payload ? (
        <ArchivalCard style={styles.loadingRow}>
          <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Evaluating 5 Doshas, sensitivity points, functional nature & gemstone safety…
          </Text>
        </ArchivalCard>
      ) : null}

      {payload ? (
        <>
          {/* Section Tabs */}
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.pillsContent}
          >
            {DOSHA_SUB_TABS.map((tab) => {
              const active = subTab === tab.key;
              return (
                <Pressable
                  key={tab.key}
                  onPress={() => setSubTab(tab.key)}
                  style={[styles.pill, active && styles.pillActive]}
                >
                  <Text style={[styles.pillText, active && styles.pillTextActive]}>
                    {tab.label}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>

          {subTab === "doshas_points" ? (
            <View style={styles.stack}>
              {/* 5 Deterministic Doshas */}
              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                      Parashari Dosha Ledger
                    </Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      Five Classical Doshas
                    </Text>
                  </View>
                  <ArchivalButton
                    label="Check Manglik"
                    variant="secondary"
                    compact
                    onPress={() => router.push("/(tabs)/tools?tool=matchmaking")}
                  />
                </View>

                {doshas.map((dosha) => {
                  const badge = classifyDoshaStatus(dosha);
                  return (
                    <View key={dosha.code} style={styles.itemRow}>
                      <View style={styles.rowBetween}>
                        <View style={styles.flexOne}>
                          <Text style={styles.itemTitle}>{dosha.name}</Text>
                          {dosha.dosha_type ? (
                            <Text style={styles.monoSmall}>{dosha.dosha_type}</Text>
                          ) : null}
                        </View>
                        <ArchivalBadge
                          label={badge.label}
                          tone={statusTone(badge.status)}
                        />
                      </View>

                      {dosha.involved_planets.length > 0 ? (
                        <Text style={styles.monoSmall}>
                          Planets:{" "}
                          {dosha.involved_planets
                            .map((p) => PLANET_DISPLAY[p].name)
                            .join(", ")}
                        </Text>
                      ) : null}

                      {dosha.triggers.map((trigger, idx) => (
                        <Text key={`t-${idx}`} style={styles.triggerText}>
                          • {trigger}
                        </Text>
                      ))}

                      {dosha.cancellation_reasons.map((reason, idx) => (
                        <Text key={`c-${idx}`} style={styles.cancelText}>
                          Bhanga: {reason}
                        </Text>
                      ))}
                    </View>
                  );
                })}
              </ArchivalCard>

              {/* 4 Sensitivity Points */}
              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                      64th Navamsha & 22nd Drekkana
                    </Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      Khara & Chhidra Sensitivity Points
                    </Text>
                  </View>
                </View>

                <View style={styles.tileGrid}>
                  {vulnerabilities.map((pt) => (
                    <View key={pt.code} style={styles.tile}>
                      <Text style={styles.tileLabel}>
                        {pt.label} ({pt.anchor})
                      </Text>
                      <Text style={styles.tileTitle}>
                        {getRashiMeta(pt.rashi).english}
                      </Text>
                      <Text style={styles.monoSmall}>
                        Lord: {PLANET_DISPLAY[pt.lord].name}
                      </Text>
                      <Text style={styles.monoSmall}>
                        D1 Occ:{" "}
                        {pt.occupants_in_d1.length > 0
                          ? pt.occupants_in_d1
                              .map((p) => PLANET_DISPLAY[p].abbr)
                              .join(", ")
                          : "Empty"}
                      </Text>
                    </View>
                  ))}
                </View>
              </ArchivalCard>

              {/* Special Points */}
              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                      Jyotish Special Anchors
                    </Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      Yogi, Bhrigu Bindu & Indu Lagna
                    </Text>
                  </View>
                </View>

                <View style={styles.itemRow}>
                  <Text style={styles.tileLabel}>Yogi & Avayogi</Text>
                  <Text style={styles.itemTitle}>
                    Yogi:{" "}
                    {
                      PLANET_DISPLAY[
                        payload.functional_and_remedies.special_points.yogi_avayogi
                          .yogi_planet
                      ].name
                    }{" "}
                    · Avayogi:{" "}
                    {
                      PLANET_DISPLAY[
                        payload.functional_and_remedies.special_points.yogi_avayogi
                          .avayogi_planet
                      ].name
                    }
                  </Text>
                  <Text style={styles.monoSmall}>
                    Point:{" "}
                    {
                      getRashiMeta(
                        payload.functional_and_remedies.special_points.yogi_avayogi
                          .yogi_point_rashi,
                      ).english
                    }{" "}
                    (
                    {
                      payload.functional_and_remedies.special_points.yogi_avayogi
                        .yogi_point_nakshatra_name
                    }
                    )
                  </Text>
                </View>

                <View style={styles.itemRow}>
                  <Text style={styles.tileLabel}>Bhrigu Bindu (Moon–Rahu Midpoint)</Text>
                  <Text style={styles.itemTitle}>
                    {
                      getRashiMeta(
                        payload.functional_and_remedies.special_points.bhrigu_bindu
                          .rashi,
                      ).english
                    }{" "}
                    {formatDms(
                      payload.functional_and_remedies.special_points.bhrigu_bindu
                        .degree_in_sign,
                    )}
                  </Text>
                  <Text style={styles.monoSmall}>
                    Nakshatra:{" "}
                    {
                      payload.functional_and_remedies.special_points.bhrigu_bindu
                        .nakshatra_name
                    }
                  </Text>
                </View>

                <View style={styles.itemRow}>
                  <Text style={styles.tileLabel}>Indu Lagna (Wealth Anchor)</Text>
                  <Text style={styles.itemTitle}>
                    {
                      getRashiMeta(
                        payload.functional_and_remedies.special_points.indu_lagna
                          .rashi,
                      ).english
                    }{" "}
                    · Lord:{" "}
                    {
                      PLANET_DISPLAY[
                        payload.functional_and_remedies.special_points.indu_lagna.lord
                      ].name
                    }
                  </Text>
                  <Text style={styles.monoSmall}>
                    Kalas: {payload.functional_and_remedies.special_points.indu_lagna.total_kalas} · Step{" "}
                    {payload.functional_and_remedies.special_points.indu_lagna.steps_from_moon}{" "}
                    from Moon
                  </Text>
                </View>
              </ArchivalCard>
            </View>
          ) : null}

          {subTab === "ratna_role" ? (
            <View style={styles.stack}>
              {/* Trikona Ratna Slots */}
              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                      Life, Luck & Dharma Lords
                    </Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      Trikona Ratna Slots (H1 / H5 / H9)
                    </Text>
                  </View>
                </View>

                {payload.functional_and_remedies.trikona_gemstones.map((slot) => (
                  <View key={slot.slot} style={styles.itemRow}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={styles.tileLabel}>
                          {slot.slot.replace(/_/g, " ")} (House {slot.house_ruled})
                        </Text>
                        <Text style={styles.itemTitle}>
                          {PLANET_DISPLAY[slot.planet].name} → {slot.gemstone_name}
                        </Text>
                      </View>
                      <ArchivalBadge
                        label={slot.is_safe_to_recommend ? "Safe Ratna" : "Contraindicated"}
                        tone={slot.is_safe_to_recommend ? "sage" : "crimson"}
                      />
                    </View>
                    {slot.exclusion_reasons.map((r, idx) => (
                      <Text key={idx} style={styles.errorText}>
                        • {r}
                      </Text>
                    ))}
                    <Text style={styles.triggerText}>{slot.recommended_alternative}</Text>
                  </View>
                ))}
              </ArchivalCard>

              {/* 9-Graha Functional Nature & Safety Matrix */}
              <ArchivalCard style={styles.cardGap}>
                <View style={styles.rowBetween}>
                  <View style={styles.flexOne}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                      Lagna-Specific Lordship Audit
                    </Text>
                    <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                      9-Graha Functional & Gemstone Matrix
                    </Text>
                  </View>
                </View>

                {VEDIC_PLANET_ORDER.map((planet) => {
                  const fn = payload.functional_and_remedies.functional_table[planet];
                  const rem = payload.functional_and_remedies.planet_remedies[planet];
                  return (
                    <View key={planet} style={styles.itemRow}>
                      <View style={styles.rowBetween}>
                        <View style={styles.flexOne}>
                          <Text style={styles.itemTitle}>
                            {PLANET_DISPLAY[planet].name} · {rem.gemstone_name}
                          </Text>
                          <Text style={styles.monoSmall}>
                            {formatFunctionalNatureLabel(fn.functional_nature)} ·{" "}
                            {fn.houses_owned.length > 0
                              ? `H${fn.houses_owned.join(", H")}`
                              : "Node"}{" "}
                            / Occ. H{fn.occupied_house}
                          </Text>
                        </View>
                        <ArchivalBadge
                          label={rem.is_gemstone_safe ? "Safe" : "Contraindicated"}
                          tone={rem.is_gemstone_safe ? "sage" : "crimson"}
                        />
                      </View>

                      {fn.is_yogakaraka || fn.is_maraka || fn.is_badhaka ? (
                        <View style={styles.badgeWrap}>
                          {fn.is_yogakaraka ? (
                            <ArchivalBadge label="Yogakaraka" tone="sage" />
                          ) : null}
                          {fn.is_maraka ? (
                            <ArchivalBadge label="Maraka" tone="gold" />
                          ) : null}
                          {fn.is_badhaka ? (
                            <ArchivalBadge label="Badhaka" tone="crimson" />
                          ) : null}
                        </View>
                      ) : null}

                      <Text style={styles.triggerText}>
                        {rem.exclusion_reasons.length > 0
                          ? rem.exclusion_reasons.join("; ")
                          : "Clean Trikona / Kendra functional eligibility."}
                      </Text>
                    </View>
                  );
                })}
              </ArchivalCard>
            </View>
          ) : null}

          {subTab === "mantra_daan" ? (
            <ArchivalCard style={styles.cardGap}>
              <View style={styles.rowBetween}>
                <View style={styles.flexOne}>
                  <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                    Non-Risky Sattvic Propitiation
                  </Text>
                  <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                    9-Graha Mantra, Daan & Conduct
                  </Text>
                </View>
                <ArchivalBadge label="Safe Remedies" tone="sage" />
              </View>

              {VEDIC_PLANET_ORDER.map((planet) => {
                const rem = payload.functional_and_remedies.planet_remedies[planet];
                return (
                  <View key={planet} style={styles.itemRow}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={styles.itemTitle}>
                          {PLANET_DISPLAY[planet].name} ({PLANET_DISPLAY[planet].sanskrit})
                        </Text>
                        <Text style={styles.monoSmall}>
                          {formatFunctionalNatureLabel(rem.functional_role)}
                        </Text>
                      </View>
                      <ArchivalBadge label={rem.prescribed_day} tone="gold" />
                    </View>

                    <View style={styles.mantraBox}>
                      <Text style={styles.mantraText}>{rem.mantra}</Text>
                    </View>

                    <Text style={styles.triggerText}>
                      <Text style={styles.boldLabel}>Daan: </Text>
                      {rem.daan_item}
                    </Text>
                    <Text style={styles.cancelText}>
                      <Text style={styles.boldLabel}>Conduct: </Text>
                      {rem.behavioral_guidance}
                    </Text>
                  </View>
                );
              })}
            </ArchivalCard>
          ) : null}
        </>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  stack: {
    gap: ARCHIVAL_SPACING.md,
  },
  cardGap: {
    gap: ARCHIVAL_SPACING.sm,
  },
  rowBetween: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  flexOne: {
    flex: 1,
  },
  subLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    letterSpacing: 0.6,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  pillsContent: {
    gap: ARCHIVAL_SPACING.xs,
  },
  pill: {
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  pillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  pillText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  pillTextActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  errorText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.crimson,
  },
  itemRow: {
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 3,
  },
  itemTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14.5,
    color: ARCHIVAL_COLORS.ink,
  },
  monoSmall: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  triggerText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12.5,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.ink,
  },
  cancelText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  boldLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.ink,
  },
  tileGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.sm,
  },
  tile: {
    flexBasis: "47.5%",
    flexGrow: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: ARCHIVAL_SPACING.sm,
    gap: 2,
  },
  tileLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  tileTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  badgeWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 4,
    marginTop: 2,
  },
  mantraBox: {
    borderLeftWidth: 2,
    borderLeftColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderTopRightRadius: ARCHIVAL_RADII.sm,
    borderBottomRightRadius: ARCHIVAL_RADII.sm,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: ARCHIVAL_SPACING.xs,
    marginVertical: 2,
  },
  mantraText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.ink,
  },
});
