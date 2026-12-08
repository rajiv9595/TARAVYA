import type {
  NumerologyChartPayload,
  NumerologyNumberPair,
} from "@taravya/shared/types/multi-system";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

type NumerologyViewMode = "chaldean" | "pythagorean" | "compare";

export interface NumerologyStudyPanelProps {
  chaldean: NumerologyChartPayload | null;
  pythagorean: NumerologyChartPayload | null;
}

const METRIC_FIELDS: readonly {
  key: keyof Pick<
    NumerologyChartPayload,
    | "life_path"
    | "expression_number"
    | "soul_urge"
    | "personality_number"
    | "birth_number"
    | "personal_year"
    | "personal_month"
    | "personal_day"
  >;
  label: string;
  subtitle: string;
}[] = [
  { key: "life_path", label: "Life Path (Bhagyank)", subtitle: "Birth date sum" },
  {
    key: "expression_number",
    label: "Expression / Destiny",
    subtitle: "Full name total",
  },
  { key: "soul_urge", label: "Soul Urge (Heart)", subtitle: "Vowels vibration" },
  {
    key: "personality_number",
    label: "Personality",
    subtitle: "Consonants expression",
  },
  { key: "birth_number", label: "Birth Number (Moolank)", subtitle: "Day of birth" },
  { key: "personal_year", label: "Personal Year", subtitle: "Current annual cycle" },
  { key: "personal_month", label: "Personal Month", subtitle: "Active monthly cycle" },
  { key: "personal_day", label: "Personal Day", subtitle: "Daily vibration" },
];

function formatPair(pair: NumerologyNumberPair): string {
  return pair.compound !== pair.reduced
    ? `${pair.reduced} (${pair.compound})`
    : `${pair.reduced}`;
}

export function NumerologyStudyPanel({
  chaldean,
  pythagorean,
}: NumerologyStudyPanelProps) {
  const [mode, setMode] = useState<NumerologyViewMode>("chaldean");

  const activeSingle = mode === "pythagorean" ? pythagorean : chaldean;
  const headerSource = chaldean ?? pythagorean;

  return (
    <View style={styles.stack}>
      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Sacred Numerology</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Chaldean & Pythagorean</Text>
          </View>
          {headerSource ? (
            <ArchivalBadge label={headerSource.target_date} tone="gold" />
          ) : null}
        </View>

        {headerSource ? (
          <Text style={styles.metaLine}>
            Name: {headerSource.normalized_name} · Born {headerSource.birth_date}
          </Text>
        ) : null}

        <View style={styles.modeRow}>
          {(
            [
              { key: "chaldean", label: "Chaldean" },
              { key: "pythagorean", label: "Pythagorean" },
              { key: "compare", label: "Compare" },
            ] as const
          ).map((item) => {
            const active = mode === item.key;
            return (
              <Pressable
                key={item.key}
                onPress={() => setMode(item.key)}
                style={[styles.modePill, active && styles.modePillActive]}
              >
                <Text style={[styles.modeText, active && styles.modeTextActive]}>
                  {item.label}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </ArchivalCard>

      {mode === "compare" ? (
        <ArchivalCard style={styles.cardGap}>
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Side-by-Side Comparison</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Reduced (Compound)</Text>

          {METRIC_FIELDS.map((field, idx) => (
            <View
              key={field.key}
              style={[styles.compareRow, idx > 0 && styles.rowBorder]}
            >
              <View style={styles.flexOne}>
                <Text style={styles.metricTitle}>{field.label}</Text>
                <Text style={styles.metricSub}>{field.subtitle}</Text>
              </View>
              <View style={styles.compareValues}>
                <View style={styles.compareCell}>
                  <Text style={styles.compareHeader}>Chaldean</Text>
                  <Text style={styles.compareNum}>
                    {chaldean ? formatPair(chaldean[field.key]) : "—"}
                  </Text>
                </View>
                <View style={styles.compareCell}>
                  <Text style={styles.compareHeader}>Pythagorean</Text>
                  <Text style={styles.compareNum}>
                    {pythagorean ? formatPair(pythagorean[field.key]) : "—"}
                  </Text>
                </View>
              </View>
            </View>
          ))}
        </ArchivalCard>
      ) : activeSingle ? (
        <View style={styles.gridWrap}>
          {METRIC_FIELDS.map((field) => {
            const pair = activeSingle[field.key];
            return (
              <ArchivalCard key={field.key} style={styles.metricTile}>
                <Text style={styles.tileLabel}>{field.label}</Text>
                <Text style={styles.tileBig}>{pair.reduced}</Text>
                <Text style={styles.tileCompound}>
                  Compound: {pair.compound} · {field.subtitle}
                </Text>
              </ArchivalCard>
            );
          })}
        </View>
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
  metaLine: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  modeRow: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.xs,
  },
  modePill: {
    flex: 1,
    paddingVertical: 7,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    alignItems: "center",
  },
  modePillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  modeText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  modeTextActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  gridWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.sm,
  },
  metricTile: {
    flexBasis: "47.5%",
    flexGrow: 1,
    padding: ARCHIVAL_SPACING.md,
    gap: 3,
  },
  tileLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10.5,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.gold,
  },
  tileBig: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifBold,
    fontSize: 26,
    color: ARCHIVAL_COLORS.crimson,
  },
  tileCompound: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  compareRow: {
    paddingVertical: ARCHIVAL_SPACING.sm,
    gap: ARCHIVAL_SPACING.xs,
  },
  rowBorder: {
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
  },
  metricTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  metricSub: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  compareValues: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  compareCell: {
    flex: 1,
    padding: ARCHIVAL_SPACING.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    gap: 2,
  },
  compareHeader: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.gold,
  },
  compareNum: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 14,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
});
