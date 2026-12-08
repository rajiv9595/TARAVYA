import { Ionicons } from "@expo/vector-icons";
import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import {
  buildDefaultMatchmakingRequest,
  classifyScoreBenchmark,
  KOOTA_DEFINITIONS,
} from "@taravya/shared/helpers/milestone4-helpers";
import type {
  ManglikEvaluationPayload,
  MatchmakingPayload,
} from "@taravya/shared/types/milestone4";
import type { ProfileResponse } from "@taravya/shared/types/taravya";
import type { AyanamsaOption } from "@taravya/shared/types/vedic";
import { router } from "expo-router";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ArchivalBadge, type ArchivalBadgeTone } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { mobileApi } from "@/lib/api";
import { resolveInitialMatchmakingPair } from "@/lib/m4-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export interface MatchmakingPanelProps {
  visibleProfiles: readonly ProfileResponse[];
  activeProfile: ProfileResponse | null;
  ayanamsa: AyanamsaOption;
}

function benchmarkTone(tone: "strong" | "acceptable" | "caution"): ArchivalBadgeTone {
  if (tone === "strong") {
    return "sage";
  }
  if (tone === "acceptable") {
    return "gold";
  }
  return "crimson";
}

function ManglikPartnerCard({
  roleTitle,
  profile,
  evaluation,
}: {
  roleTitle: string;
  profile: ProfileResponse | undefined;
  evaluation: ManglikEvaluationPayload;
}) {
  const cancelled = evaluation.is_manglik_raw && !evaluation.is_manglik_effective;
  return (
    <ArchivalCard style={styles.cardGap}>
      <View style={styles.rowBetween}>
        <View style={styles.flexOne}>
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>{roleTitle}</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle} numberOfLines={1}>
            {profile?.name ?? "Selected Partner"}
          </Text>
          {profile ? (
            <Text style={styles.monoSmall}>
              {profile.birth_date} · {profile.birth_time}
            </Text>
          ) : null}
        </View>
        <ArchivalBadge
          label={
            evaluation.is_manglik_effective
              ? "Manglik"
              : cancelled
                ? "Cancelled"
                : "Clear"
          }
          tone={
            evaluation.is_manglik_effective
              ? "crimson"
              : cancelled
                ? "gold"
                : "sage"
          }
        />
      </View>

      <View style={styles.marsGrid}>
        <View style={styles.marsTile}>
          <Text style={styles.marsLabel}>From Lagna</Text>
          <Text style={styles.marsHouse}>House {evaluation.mars_house_from_lagna}</Text>
          <Text style={evaluation.is_manglik_from_lagna ? styles.crimsonSmall : styles.monoSmall}>
            {evaluation.is_manglik_from_lagna ? "Dosha" : "Clear"}
          </Text>
        </View>

        <View style={styles.marsTile}>
          <Text style={styles.marsLabel}>From Moon</Text>
          <Text style={styles.marsHouse}>House {evaluation.mars_house_from_moon}</Text>
          <Text style={evaluation.is_manglik_from_moon ? styles.crimsonSmall : styles.monoSmall}>
            {evaluation.is_manglik_from_moon ? "Dosha" : "Clear"}
          </Text>
        </View>

        <View style={styles.marsTile}>
          <Text style={styles.marsLabel}>From Venus</Text>
          <Text style={styles.marsHouse}>House {evaluation.mars_house_from_venus}</Text>
          <Text style={evaluation.is_manglik_from_venus ? styles.crimsonSmall : styles.monoSmall}>
            {evaluation.is_manglik_from_venus ? "Dosha" : "Clear"}
          </Text>
        </View>
      </View>

      {evaluation.cancellation_reasons.length > 0 ? (
        <View style={styles.notesBox}>
          <Text style={styles.notesHeader}>Cancellation Basis</Text>
          {evaluation.cancellation_reasons.map((reason, idx) => (
            <Text key={idx} style={styles.notesItem}>
              • {reason}
            </Text>
          ))}
        </View>
      ) : (
        <Text style={styles.monoSmall}>
          {evaluation.is_manglik_raw
            ? "No classical cancellation rules triggered."
            : "Mars sits outside classical Manglik trigger houses."}
        </Text>
      )}
    </ArchivalCard>
  );
}

export function MatchmakingPanel({
  visibleProfiles,
  activeProfile,
  ayanamsa,
}: MatchmakingPanelProps) {
  const initialPair = useMemo(
    () => resolveInitialMatchmakingPair(visibleProfiles, activeProfile?.id ?? null),
    [visibleProfiles, activeProfile],
  );

  const [selectedAId, setSelectedAId] = useState<string | null>(null);
  const [selectedBId, setSelectedBId] = useState<string | null>(null);
  const [pickingRole, setPickingRole] = useState<"A" | "B" | null>(null);

  const partnerAId =
    selectedAId && visibleProfiles.some((p) => p.id === selectedAId)
      ? selectedAId
      : initialPair.partnerAId;
  const partnerBId =
    selectedBId && visibleProfiles.some((p) => p.id === selectedBId)
      ? selectedBId
      : initialPair.partnerBId;

  const partnerA = visibleProfiles.find((p) => p.id === partnerAId);
  const partnerB = visibleProfiles.find((p) => p.id === partnerBId);
  const canEvaluate = Boolean(partnerAId && partnerBId && visibleProfiles.length >= 2);

  const [cache, setCache] = useState<Record<string, MatchmakingPayload>>({});
  const [errorByKey, setErrorByKey] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);

  const cacheKey = useMemo(
    () => (canEvaluate ? `${partnerAId}::${partnerBId}::${ayanamsa}` : null),
    [canEvaluate, partnerAId, partnerBId, ayanamsa],
  );

  const activeResult = cacheKey ? cache[cacheKey] ?? null : null;
  const activeError = cacheKey ? errorByKey[cacheKey] ?? null : null;

  const evaluateMatchmaking = useCallback(async () => {
    if (!canEvaluate || !cacheKey) {
      return;
    }
    const targetKey = cacheKey;
    setLoading(true);
    setErrorByKey((prev) => {
      const next = { ...prev };
      delete next[targetKey];
      return next;
    });

    try {
      const req = {
        ...buildDefaultMatchmakingRequest(partnerAId, partnerBId),
        ayanamsa,
      };
      const res = await mobileApi.fetchMatchmaking(req);
      setCache((prev) => ({ ...prev, [targetKey]: res.chart.payload }));
    } catch (err) {
      setErrorByKey((prev) => ({
        ...prev,
        [targetKey]: extractApiErrorMessage(
          err,
          "Unable to evaluate Ashtakoota matchmaking right now.",
        ),
      }));
    } finally {
      setLoading(false);
    }
  }, [canEvaluate, cacheKey, partnerAId, partnerBId, ayanamsa]);

  useEffect(() => {
    if (!cacheKey || activeResult || activeError) {
      return;
    }
    let active = true;
    void (async () => {
      setLoading(true);
      try {
        const req = {
          ...buildDefaultMatchmakingRequest(partnerAId, partnerBId),
          ayanamsa,
        };
        const res = await mobileApi.fetchMatchmaking(req);
        if (active) {
          setCache((prev) => ({ ...prev, [cacheKey]: res.chart.payload }));
        }
      } catch (err) {
        if (active) {
          setErrorByKey((prev) => ({
            ...prev,
            [cacheKey]: extractApiErrorMessage(
              err,
              "Unable to evaluate Ashtakoota matchmaking right now.",
            ),
          }));
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    })();

    return () => {
      active = false;
    };
  }, [cacheKey, activeResult, activeError, partnerAId, partnerBId, ayanamsa]);

  const benchmark = activeResult
    ? classifyScoreBenchmark(activeResult.ashtakoota.total_points)
    : null;

  return (
    <View style={styles.stack}>
      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>36-Point Synastry & Manglik</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Partner Selection</Text>
          </View>
          {canEvaluate ? (
            <ArchivalButton
              label="Swap"
              variant="secondary"
              compact
              onPress={() => {
                setSelectedAId(partnerBId);
                setSelectedBId(partnerAId);
              }}
            />
          ) : null}
        </View>

        <View style={styles.partnerRow}>
          <Pressable
            onPress={() => setPickingRole("A")}
            style={styles.partnerBox}
          >
            <Text style={styles.marsLabel}>Partner A (Bride Slot)</Text>
            <Text style={styles.partnerName} numberOfLines={1}>
              {partnerA?.name ?? "Select Profile"}
            </Text>
            <Text style={styles.monoSmall}>
              {partnerA ? partnerA.birth_date : "Tap to select"}
            </Text>
          </Pressable>

          <Pressable
            onPress={() => setPickingRole("B")}
            disabled={visibleProfiles.length < 2}
            style={[
              styles.partnerBox,
              visibleProfiles.length < 2 && styles.partnerBoxDisabled,
            ]}
          >
            <Text style={styles.marsLabel}>Partner B (Groom Slot)</Text>
            <Text style={styles.partnerName} numberOfLines={1}>
              {partnerB?.name ?? "Add 2nd Profile"}
            </Text>
            <Text style={styles.monoSmall}>
              {partnerB ? partnerB.birth_date : "Vault needed"}
            </Text>
          </Pressable>
        </View>

        {visibleProfiles.length < 2 ? (
          <View style={styles.insufficientBox}>
            <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
              Bilateral Gun Milan compares two saved Birth Profiles. Add a second record in the Vault to compare compatibility.
            </Text>
            <ArchivalButton
              label="Open Vault to Add Partner B"
              onPress={() => router.push("/(tabs)/vault")}
            />
          </View>
        ) : (
          <ArchivalButton
            label={loading ? "Evaluating Match…" : "Evaluate Ashtakoota Match"}
            loading={loading}
            onPress={() => void evaluateMatchmaking()}
          />
        )}
      </ArchivalCard>

      {activeError ? (
        <ArchivalCard variant="crimson" style={styles.cardGap}>
          <Text style={styles.crimsonSmall}>{activeError}</Text>
          <ArchivalButton
            label="Retry Matchmaking"
            variant="secondary"
            compact
            onPress={() => void evaluateMatchmaking()}
          />
        </ArchivalCard>
      ) : null}

      {loading && !activeResult && canEvaluate ? (
        <ArchivalCard style={styles.loadingRow}>
          <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Computing 36-point Ashtakoota & Manglik comparison…
          </Text>
        </ArchivalCard>
      ) : null}

      {activeResult && benchmark ? (
        <>
          {/* Hero Score Card */}
          <ArchivalCard style={styles.cardGap}>
            <View style={styles.rowBetween}>
              <View style={styles.flexOne}>
                <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Ashtakoota Gun Milan</Text>
                <Text style={styles.heroScore}>
                  {activeResult.ashtakoota.total_points.toFixed(1)}{" "}
                  <Text style={styles.heroMax}>/ {activeResult.ashtakoota.max_points}</Text>
                </Text>
              </View>
              <ArchivalBadge label={benchmark.label} tone={benchmarkTone(benchmark.tone)} />
            </View>

            <View style={styles.doshaFlagRow}>
              <ArchivalBadge
                label={
                  activeResult.ashtakoota.nadi_dosha ? "Nadi Dosha Present" : "Nadi Clear"
                }
                tone={activeResult.ashtakoota.nadi_dosha ? "crimson" : "sage"}
              />
              <ArchivalBadge
                label={
                  activeResult.ashtakoota.bhakoot_dosha
                    ? "Bhakoot Dosha Present"
                    : "Bhakoot Clear"
                }
                tone={activeResult.ashtakoota.bhakoot_dosha ? "crimson" : "sage"}
              />
            </View>

            {activeResult.ashtakoota.nadi_exception_reasons.length > 0 ? (
              <Text style={styles.notesItem}>
                Nadi Notes: {activeResult.ashtakoota.nadi_exception_reasons.join("; ")}
              </Text>
            ) : null}
            {activeResult.ashtakoota.bhakoot_exception_reasons.length > 0 ? (
              <Text style={styles.notesItem}>
                Bhakoot Notes: {activeResult.ashtakoota.bhakoot_exception_reasons.join("; ")}
              </Text>
            ) : null}
          </ArchivalCard>

          {/* 8-Koota Breakdown Table */}
          <ArchivalCard style={styles.cardGap}>
            <View style={styles.rowBetween}>
              <View style={styles.flexOne}>
                <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Eight Kootas</Text>
                <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Score Breakdown</Text>
              </View>
            </View>

            {KOOTA_DEFINITIONS.map((def) => {
              const obtained = activeResult.ashtakoota[def.key];
              const isCriticalZero =
                (def.key === "nadi" || def.key === "bhakoot" || def.key === "gana") &&
                obtained === 0;
              return (
                <View key={def.key} style={styles.kootaRow}>
                  <View style={styles.flexOne}>
                    <View style={styles.kootaTitleRow}>
                      <Text style={styles.kootaLabel}>{def.label}</Text>
                      {isCriticalZero ? (
                        <ArchivalBadge label="Flagged" tone="crimson" />
                      ) : null}
                    </View>
                    <Text style={styles.monoSmall}>{def.domain}</Text>
                  </View>
                  <Text style={styles.kootaScore}>
                    {obtained.toFixed(1)} / {def.maxPoints}
                  </Text>
                </View>
              );
            })}
          </ArchivalCard>

          {/* Dual Manglik Comparison */}
          <ManglikPartnerCard
            roleTitle="Partner A · Kuja (Manglik) Audit"
            profile={partnerA}
            evaluation={activeResult.bride_manglik}
          />
          <ManglikPartnerCard
            roleTitle="Partner B · Kuja (Manglik) Audit"
            profile={partnerB}
            evaluation={activeResult.groom_manglik}
          />
        </>
      ) : null}

      {/* Inline Partner Picker Modal */}
      <Modal
        visible={pickingRole !== null}
        animationType="fade"
        transparent
        onRequestClose={() => setPickingRole(null)}
      >
        <Pressable style={styles.backdrop} onPress={() => setPickingRole(null)}>
          <SafeAreaView style={styles.sheetWrap} edges={["bottom", "left", "right"]}>
            <Pressable style={styles.sheetCard} onPress={(e) => e.stopPropagation()}>
              <View style={styles.sheetHeader}>
                <View style={styles.flexOne}>
                  <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Birth Vault Registry</Text>
                  <Text style={styles.sheetTitle}>
                    Select Partner {pickingRole}
                  </Text>
                </View>
                <ArchivalButton
                  label="Done"
                  variant="secondary"
                  compact
                  onPress={() => setPickingRole(null)}
                />
              </View>

              <ScrollView style={styles.modalScroll} contentContainerStyle={styles.modalContent}>
                {visibleProfiles.map((prof) => {
                  const selectedId = pickingRole === "A" ? partnerAId : partnerBId;
                  const active = prof.id === selectedId;
                  return (
                    <Pressable
                      key={prof.id}
                      onPress={() => {
                        if (pickingRole === "A") {
                          setSelectedAId(prof.id);
                        } else {
                          setSelectedBId(prof.id);
                        }
                        setPickingRole(null);
                      }}
                      style={[styles.profRow, active && styles.profRowActive]}
                    >
                      <View style={styles.flexOne}>
                        <Text style={styles.profName} numberOfLines={1}>
                          {prof.name}
                        </Text>
                        <Text style={styles.monoSmall}>
                          {prof.birth_date} · {prof.birth_time}
                        </Text>
                      </View>
                      <Ionicons
                        name={active ? "checkmark-circle" : "ellipse-outline"}
                        size={18}
                        color={active ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.borderStrong}
                      />
                    </Pressable>
                  );
                })}
              </ScrollView>
            </Pressable>
          </SafeAreaView>
        </Pressable>
      </Modal>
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
  partnerRow: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  partnerBox: {
    flex: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: ARCHIVAL_SPACING.sm,
    gap: 2,
  },
  partnerBoxDisabled: {
    opacity: 0.6,
  },
  partnerName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  insufficientBox: {
    gap: ARCHIVAL_SPACING.sm,
    paddingTop: ARCHIVAL_SPACING.xs,
  },
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  heroScore: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 28,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.crimson,
    marginTop: 2,
  },
  heroMax: {
    fontSize: 16,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  doshaFlagRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.xs,
  },
  kootaRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
  },
  kootaTitleRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  kootaLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  kootaScore: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 13,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  marsGrid: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.xs,
  },
  marsTile: {
    flex: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: ARCHIVAL_SPACING.xs,
    gap: 1,
  },
  marsLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 9.5,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  marsHouse: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
  },
  notesBox: {
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    gap: 2,
  },
  notesHeader: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  notesItem: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.ink,
  },
  monoSmall: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  crimsonSmall: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    color: ARCHIVAL_COLORS.crimson,
  },
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(30, 27, 24, 0.45)",
    justifyContent: "flex-end",
  },
  sheetWrap: {
    maxHeight: "70%",
    width: "100%",
  },
  sheetCard: {
    backgroundColor: ARCHIVAL_COLORS.surface,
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
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.md,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
  },
  sheetTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 18,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  modalScroll: {
    maxHeight: 360,
  },
  modalContent: {
    padding: ARCHIVAL_SPACING.lg,
    gap: ARCHIVAL_SPACING.sm,
  },
  profRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: ARCHIVAL_SPACING.md,
  },
  profRowActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  profName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 15,
    color: ARCHIVAL_COLORS.ink,
  },
});
