import {
  findActiveCharaDashaKey,
  getCharaDashaKey,
  KARAKA_ROLE_TITLES,
} from "@taravya/shared/helpers/multi-system-helpers";
import {
  formatDms,
  formatLabelToken,
  formatShortDateUtc,
  getRashiMeta,
  PLANET_DISPLAY,
} from "@taravya/shared/helpers/vedic-helpers";
import type { JaiminiChartPayload } from "@taravya/shared/types/multi-system";
import { useMemo, useState } from "react";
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

export interface JaiminiStudyPanelProps {
  chart: JaiminiChartPayload;
  ayanamsaLabel: string;
}

export function JaiminiStudyPanel({ chart, ayanamsaLabel }: JaiminiStudyPanelProps) {
  const activeMahaKey = useMemo(
    () => findActiveCharaDashaKey(chart.chara_dasha.mahadashas),
    [chart.chara_dasha.mahadashas],
  );
  const [expandedKey, setExpandedKey] = useState<string | null>(activeMahaKey);

  const karakamshaMeta = getRashiMeta(chart.chara_karakas.karakamsha_rashi);
  const arudhaLagnaMeta = getRashiMeta(chart.arudha_padas.arudha_lagna.pada_rashi);
  const upapadaMeta = getRashiMeta(chart.arudha_padas.upapada_lagna.pada_rashi);

  return (
    <View style={styles.stack}>
      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Jaimini Sutras</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Special Anchors & Padas</Text>
          </View>
          <ArchivalBadge label={ayanamsaLabel} tone="gold" />
        </View>

        <View style={styles.anchorGrid}>
          <View style={styles.anchorTile}>
            <Text style={styles.tileEyebrow}>Atmakaraka (AK)</Text>
            <Text style={styles.tileValue}>
              {PLANET_DISPLAY[chart.chara_karakas.atmakaraka].name}
            </Text>
            <Text style={styles.tileSub}>
              Karakamsha: {karakamshaMeta.sanskrit}
            </Text>
          </View>

          <View style={styles.anchorTile}>
            <Text style={styles.tileEyebrow}>Arudha Lagna (AL)</Text>
            <Text style={styles.tileValue}>{arudhaLagnaMeta.sanskrit}</Text>
            <Text style={styles.tileSub}>
              {arudhaLagnaMeta.english}
              {chart.arudha_padas.arudha_lagna.exception_applied ? " · Exception" : ""}
            </Text>
          </View>

          <View style={styles.anchorTile}>
            <Text style={styles.tileEyebrow}>Upapada Lagna (UL)</Text>
            <Text style={styles.tileValue}>{upapadaMeta.sanskrit}</Text>
            <Text style={styles.tileSub}>
              {upapadaMeta.english}
              {chart.arudha_padas.upapada_lagna.exception_applied ? " · Exception" : ""}
            </Text>
          </View>
        </View>
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Chara Karakas</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Significator Hierarchy</Text>
          </View>
          <ArchivalBadge
            label={formatLabelToken(chart.chara_karakas.scheme)}
            tone="neutral"
          />
        </View>

        {chart.chara_karakas.entries.map((entry, idx) => {
          const signMeta = getRashiMeta(entry.rashi);
          const isAk = entry.role === "AK";
          return (
            <View
              key={entry.role}
              style={[styles.karakaRow, idx > 0 && styles.rowBorder]}
            >
              <View style={styles.karakaLeft}>
                <ArchivalBadge label={entry.role} tone={isAk ? "crimson" : "gold"} />
                <View style={styles.flexOne}>
                  <Text style={styles.karakaPlanet}>
                    {PLANET_DISPLAY[entry.body].name}
                  </Text>
                  <Text style={styles.karakaRole}>
                    {KARAKA_ROLE_TITLES[entry.role] ?? entry.role}
                  </Text>
                </View>
              </View>
              <View style={styles.karakaRight}>
                <Text style={styles.degreeMono}>
                  {formatDms(entry.raw_degree_in_sign)}
                </Text>
                <Text style={styles.karakaRole}>{signMeta.sanskrit}</Text>
              </View>
            </View>
          );
        })}
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <View style={styles.rowBetween}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Rashi Dasha System</Text>
            <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Chara Dasha Timeline</Text>
          </View>
          <ArchivalBadge
            label={chart.chara_dasha.rule === "kn_rao" ? "K.N. Rao" : "Jaimini"}
            tone="gold"
          />
        </View>

        {chart.chara_dasha.mahadashas.map((maha) => {
          const key = getCharaDashaKey(maha);
          const isActive = key === activeMahaKey;
          const isExpanded = expandedKey === key;
          const signMeta = getRashiMeta(maha.rashi);

          return (
            <View
              key={key}
              style={[styles.dashaCard, isActive && styles.dashaCardActive]}
            >
              <Pressable
                onPress={() => setExpandedKey(isExpanded ? null : key)}
                style={styles.dashaHeader}
              >
                <View style={styles.flexOne}>
                  <View style={styles.dashaTitleRow}>
                    <Text style={styles.karakaPlanet}>
                      {signMeta.sanskrit} ({signMeta.english})
                    </Text>
                    {isActive ? <ArchivalBadge label="Active" tone="crimson" /> : null}
                  </View>
                  <Text style={styles.dashaDates}>
                    {formatShortDateUtc(maha.start_utc)} → {formatShortDateUtc(maha.end_utc)} ·{" "}
                    {maha.duration_years}y
                  </Text>
                </View>
                <Text style={styles.expandHint}>
                  {maha.sub_periods.length > 0 ? (isExpanded ? "Hide" : "Antar") : ""}
                </Text>
              </Pressable>

              {isExpanded && maha.sub_periods.length > 0 ? (
                <View style={styles.subList}>
                  {maha.sub_periods.map((sub) => {
                    const subSign = getRashiMeta(sub.rashi);
                    const subKey = getCharaDashaKey(sub);
                    return (
                      <View key={subKey} style={styles.subRow}>
                        <Text style={styles.subSign}>{subSign.sanskrit}</Text>
                        <Text style={styles.dashaDates}>
                          {formatShortDateUtc(sub.start_utc)} → {formatShortDateUtc(sub.end_utc)}
                        </Text>
                      </View>
                    );
                  })}
                </View>
              ) : null}
            </View>
          );
        })}
      </ArchivalCard>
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
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  flexOne: {
    flex: 1,
  },
  anchorGrid: {
    gap: ARCHIVAL_SPACING.sm,
  },
  anchorTile: {
    padding: ARCHIVAL_SPACING.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    gap: 2,
  },
  tileEyebrow: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10,
    textTransform: "uppercase",
    letterSpacing: 0.9,
    color: ARCHIVAL_COLORS.gold,
  },
  tileValue: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 16,
    color: ARCHIVAL_COLORS.ink,
  },
  tileSub: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  karakaRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: ARCHIVAL_SPACING.sm,
    gap: ARCHIVAL_SPACING.sm,
  },
  rowBorder: {
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
  },
  karakaLeft: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  karakaPlanet: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
  },
  karakaRole: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  karakaRight: {
    alignItems: "flex-end",
  },
  degreeMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  dashaCard: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    overflow: "hidden",
  },
  dashaCardActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  dashaHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    padding: ARCHIVAL_SPACING.sm,
    gap: ARCHIVAL_SPACING.sm,
  },
  dashaTitleRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  dashaDates: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  expandHint: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    color: ARCHIVAL_COLORS.crimson,
  },
  subList: {
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: ARCHIVAL_SPACING.xs,
    backgroundColor: ARCHIVAL_COLORS.surface,
    gap: 4,
  },
  subRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  subSign: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.ink,
  },
});
