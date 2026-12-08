import {
  formatConvergenceBadge,
  formatSystemDisplayName,
  getStanceBadgeStyle,
  shouldHideCouncilDrawer,
} from "@taravya/shared/helpers/ai-helpers";
import type { AiMessagePayload } from "@taravya/shared/types/ai";
import { useState } from "react";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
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

export interface CouncilVerificationSheetProps {
  message: AiMessagePayload;
}

function convergenceTone(
  score: number | null,
  label: string | null,
): ArchivalBadgeTone {
  if (label === "high_convergence" || (score !== null && score >= 0.75)) {
    return "sage";
  }
  if (label === "divergent" || (score !== null && score < 0.45)) {
    return "crimson";
  }
  return "gold";
}

function stanceTone(stance: string): ArchivalBadgeTone {
  switch (stance.toLowerCase()) {
    case "favorable":
      return "sage";
    case "challenging":
      return "crimson";
    case "neutral":
      return "neutral";
    default:
      return "gold";
  }
}

export function CouncilVerificationSheet({ message }: CouncilVerificationSheetProps) {
  const [sheetOpen, setSheetOpen] = useState(false);

  if (shouldHideCouncilDrawer(message)) {
    return null;
  }

  const conv = formatConvergenceBadge(message.convergence_score, message.convergence_label);
  const verif = message.verification_report;
  const citedCases = message.cited_case_studies ?? [];

  const inspectLabel = `Inspect Council (${message.specialist_summaries.length}) & Rules (${message.cited_rules.length})${
    citedCases.length > 0 ? ` · Analog (${citedCases.length})` : ""
  }`;

  return (
    <View style={styles.footerWrap}>
      <View style={styles.badgeRow}>
        <ArchivalBadge
          label={conv.labelText}
          tone={convergenceTone(message.convergence_score, message.convergence_label)}
        />
        {verif ? (
          <ArchivalBadge
            label={
              verif.repaired
                ? "Verified & Guarded · Engine v1.4.0"
                : verif.passed
                  ? "Verified Against Engine v1.4.0"
                  : "Audit Review Flagged"
            }
            tone={verif.passed ? "sage" : "crimson"}
          />
        ) : null}
        {message.deep_rethink_mode ? (
          <ArchivalBadge label="Deep Cross-Check" tone="gold" />
        ) : null}
      </View>

      <Pressable
        onPress={() => setSheetOpen(true)}
        style={({ pressed }) => [styles.inspectBtn, pressed && styles.inspectPressed]}
      >
        <Text style={styles.inspectText}>{inspectLabel}</Text>
      </Pressable>

      <Modal
        visible={sheetOpen}
        animationType="slide"
        transparent
        onRequestClose={() => setSheetOpen(false)}
      >
        <View style={styles.backdrop}>
          <SafeAreaView style={styles.sheetWrap} edges={["top", "bottom", "left", "right"]}>
            <View style={styles.sheetCard}>
              <View style={styles.sheetHeader}>
                <View style={styles.flexOne}>
                  <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                    Neuro-Symbolic Verification Audit
                  </Text>
                  <Text style={styles.sheetTitle}>Council, Rules & Precedents</Text>
                </View>
                <ArchivalButton
                  label="Done"
                  variant="secondary"
                  compact
                  onPress={() => setSheetOpen(false)}
                />
              </View>

              <ScrollView
                style={styles.bodyScroll}
                contentContainerStyle={styles.bodyContent}
              >
                {/* 1. Specialist Council Stances */}
                {message.specialist_summaries.length > 0 ? (
                  <ArchivalCard style={styles.sectionCard}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                          Multi-System Council
                        </Text>
                        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                          Specialist Stances ({message.specialist_summaries.length})
                        </Text>
                      </View>
                      <ArchivalBadge
                        label={conv.pctText}
                        tone={convergenceTone(
                          message.convergence_score,
                          message.convergence_label,
                        )}
                      />
                    </View>

                    {message.specialist_summaries.map((spec) => {
                      const stance = getStanceBadgeStyle(spec.stance);
                      return (
                        <View key={spec.system} style={styles.itemRow}>
                          <View style={styles.rowBetween}>
                            <Text style={styles.itemTitle}>
                              {formatSystemDisplayName(spec.system)}
                            </Text>
                            <View style={styles.stanceRight}>
                              <ArchivalBadge
                                label={stance.label}
                                tone={stanceTone(spec.stance)}
                              />
                              <Text style={styles.monoPct}>
                                {Math.round(spec.confidence * 100)}%
                              </Text>
                            </View>
                          </View>
                          <Text style={styles.itemBody}>{spec.key_findings}</Text>
                          {spec.timing_window ? (
                            <Text style={styles.monoMuted}>
                              Timing: {spec.timing_window}
                            </Text>
                          ) : null}
                          {spec.cited_facts.length > 0 ? (
                            <Text style={styles.citedFacts}>
                              Cited Facts: {spec.cited_facts.join(" · ")}
                            </Text>
                          ) : null}
                        </View>
                      );
                    })}
                  </ArchivalCard>
                ) : null}

                {/* 2. Cited Classical Rules */}
                {message.cited_rules.length > 0 ? (
                  <ArchivalCard style={styles.sectionCard}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Rule Vault</Text>
                        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                          Cited Classical Rules ({message.cited_rules.length})
                        </Text>
                      </View>
                    </View>

                    {message.cited_rules.map((rule, idx) => (
                      <View
                        key={rule.rule_id ?? `${rule.rule_code}-${idx}`}
                        style={styles.itemRow}
                      >
                        <View style={styles.rowBetween}>
                          <Text style={styles.ruleCode}>{rule.rule_code}</Text>
                          <Text style={styles.monoMuted}>
                            RRF {rule.rrf_score.toFixed(4)}
                          </Text>
                        </View>
                        <Text style={styles.itemTitle}>{rule.title}</Text>
                        <Text style={styles.ruleMeta}>
                          {rule.system} · {rule.domain} — {rule.source_book}
                          {rule.source_reference ? ` (${rule.source_reference})` : ""}
                        </Text>
                      </View>
                    ))}
                  </ArchivalCard>
                ) : null}

                {/* 3. Analog Precedents (Anonymized, zero PII) */}
                {citedCases.length > 0 ? (
                  <ArchivalCard style={styles.sectionCard}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Practice Precedents</Text>
                        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                          Analog Precedents ({citedCases.length})
                        </Text>
                      </View>
                    </View>

                    {citedCases.map((precedent, idx) => {
                      const clampedSim = Math.max(0, Math.min(1, precedent.similarity_score));
                      return (
                        <View
                          key={precedent.case_study_id || `analog-${idx}`}
                          style={styles.itemRow}
                        >
                          <View style={styles.rowBetween}>
                            <ArchivalBadge label={precedent.domain} tone="gold" />
                            <Text style={styles.similarityText}>
                              Similarity {(clampedSim * 100).toFixed(1)}%
                            </Text>
                          </View>
                          <Text style={styles.itemBody}>{precedent.chart_summary}</Text>
                        </View>
                      );
                    })}
                  </ArchivalCard>
                ) : null}

                {/* 4. Symbolic Verifier Audit */}
                {verif ? (
                  <ArchivalCard variant="inset" style={styles.sectionCard}>
                    <View style={styles.rowBetween}>
                      <View style={styles.flexOne}>
                        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>
                          Fact-Pack Verification
                        </Text>
                        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                          Symbolic Verifier Audit
                        </Text>
                      </View>
                      <ArchivalBadge
                        label={verif.passed ? "Passed" : "Flagged"}
                        tone={verif.passed ? "sage" : "crimson"}
                      />
                    </View>
                    <Text style={styles.monoBody}>
                      Checks Run: {verif.checks_run} ·{" "}
                      {verif.repaired
                        ? "Auto-repaired against deterministic Fact-Pack"
                        : "Clean baseline match · Vimshottari verified"}
                    </Text>
                    {verif.violations.length > 0 ? (
                      <Text style={styles.violationsText}>
                        Audited Violations: {verif.violations.join(", ")}
                      </Text>
                    ) : null}
                  </ArchivalCard>
                ) : null}
              </ScrollView>
            </View>
          </SafeAreaView>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  footerWrap: {
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    paddingTop: ARCHIVAL_SPACING.sm,
    marginTop: ARCHIVAL_SPACING.xs,
    gap: ARCHIVAL_SPACING.xs,
  },
  badgeRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  inspectBtn: {
    alignSelf: "flex-start",
    paddingVertical: 5,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  inspectPressed: {
    backgroundColor: ARCHIVAL_COLORS.goldSoft,
  },
  inspectText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.gold,
  },
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(30, 27, 24, 0.45)",
    justifyContent: "flex-end",
  },
  sheetWrap: {
    flex: 1,
    marginTop: 22,
  },
  sheetCard: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderTopLeftRadius: ARCHIVAL_RADII.lg,
    borderTopRightRadius: ARCHIVAL_RADII.lg,
    borderTopWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    overflow: "hidden",
  },
  sheetHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.md,
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
  },
  flexOne: {
    flex: 1,
  },
  sheetTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 18,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  bodyScroll: {
    flex: 1,
  },
  bodyContent: {
    padding: ARCHIVAL_SPACING.lg,
    gap: ARCHIVAL_SPACING.md,
  },
  sectionCard: {
    gap: ARCHIVAL_SPACING.sm,
  },
  rowBetween: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  itemRow: {
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 3,
  },
  itemTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  stanceRight: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  monoPct: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  itemBody: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12.5,
    lineHeight: 18,
    color: ARCHIVAL_COLORS.ink,
  },
  monoMuted: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  citedFacts: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  ruleCode: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    color: ARCHIVAL_COLORS.crimson,
  },
  ruleMeta: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  similarityText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.gold,
  },
  monoBody: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  violationsText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.crimson,
  },
});
