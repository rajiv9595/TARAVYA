import { parseTaravyaError } from "@taravya/shared/helpers/api-errors";
import {
  buildMuhurtaVargaAdapter,
  buildPatrikaPdfRequestFromWindow,
  formatMuhurtaDuration,
  formatMuhurtaLocalTimeRange,
  getWindowHighlights,
  PATRIKA_SCRIPT_OPTIONS,
  PRIEST_TIER_STYLES,
  resolveWindowPriestTier,
  summarizeBalaTraya,
  summarizeDoshaBhangas,
  summarizeM6AuditProofs,
} from "@taravya/shared/helpers/muhurta-helpers";
import { formatLabelToken, getRashiMeta, PLANET_DISPLAY } from "@taravya/shared/helpers/vedic-helpers";
import type {
  MuhurtaSearchRequestPayload,
  MuhurtaSearchResponsePayload,
  MuhurtaWindowPayload,
  PatrikaChartStyle,
  PatrikaScript,
} from "@taravya/shared/types/muhurta";
import type { VedicPlanetKey } from "@taravya/shared/types/vedic";
import { File, Paths } from "expo-file-system";
import * as Sharing from "expo-sharing";
import { useState } from "react";
import { Platform, Pressable, StyleSheet, Text, View } from "react-native";
import Svg, { Circle, Defs, Ellipse, Path, RadialGradient, Stop } from "react-native-svg";
import { NativeNorthIndianChartSvg } from "@/components/charts/NativeNorthIndianChartSvg";
import { NativeSouthIndianChartSvg } from "@/components/charts/NativeSouthIndianChartSvg";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { mobileApi, mobileApiConfig } from "@/lib/api";
import {
  buildPatrikaShareFilename,
  formatMobileTraditionLabel,
  getMobileLayer6Chips,
  getMobileLocalizedPatrikaLabels,
  getMobileM6ProofTone,
} from "@/lib/muhurta-mobile-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export interface NativeSumuhurtamPatrikaCardProps {
  searchRequest: MuhurtaSearchRequestPayload;
  searchResponse: MuhurtaSearchResponsePayload;
  slot: MuhurtaWindowPayload;
}

type CornerKey = "tl" | "tr" | "bl" | "br";

function PasupuCornerSvg({ corner }: { corner: CornerKey }) {
  const isRight = corner === "tr" || corner === "br";
  const isBottom = corner === "bl" || corner === "br";
  const gradId = `pasupu-${corner}`;

  const transforms: ({ scaleX: number } | { scaleY: number })[] = [];
  if (isRight) {
    transforms.push({ scaleX: -1 });
  }
  if (isBottom) {
    transforms.push({ scaleY: -1 });
  }

  return (
    <View
      pointerEvents="none"
      style={[
        styles.cornerWrap,
        isBottom ? styles.cornerBottom : styles.cornerTop,
        isRight ? styles.cornerRight : styles.cornerLeft,
        transforms.length > 0 ? { transform: transforms } : undefined,
      ]}
    >
      <Svg width={78} height={78} viewBox="0 0 110 110">
        <Defs>
          <RadialGradient id={gradId} cx="0%" cy="0%" r="100%" fx="6%" fy="6%">
            <Stop offset="0%" stopColor="#D4A005" stopOpacity="0.6" />
            <Stop offset="38%" stopColor="#E2B007" stopOpacity="0.34" />
            <Stop offset="70%" stopColor="#F4D03F" stopOpacity="0.14" />
            <Stop offset="100%" stopColor="#F4D03F" stopOpacity="0" />
          </RadialGradient>
        </Defs>
        <Path
          d="M 0 0 L 106 0 C 86 24 66 56 36 74 C 20 84 8 96 0 106 Z"
          fill={`url(#${gradId})`}
        />
        <Ellipse cx="22" cy="18" rx="34" ry="20" fill="#E2B007" opacity={0.22} />
        <Ellipse cx="14" cy="30" rx="18" ry="26" fill="#F4D03F" opacity={0.18} />
        <Circle cx="19" cy="19" r="4.6" fill="#8E1B1B" opacity={0.92} />
        <Circle cx="18" cy="17.8" r="1.3" fill="#FAF0EE" opacity={0.65} />
      </Svg>
    </View>
  );
}

function formatBodiesAbbr(bodies: readonly VedicPlanetKey[]): string {
  return bodies.length === 0 ? "Clean" : bodies.map((b) => PLANET_DISPLAY[b].abbr).join(", ");
}

export function NativeSumuhurtamPatrikaCard({
  searchRequest,
  searchResponse,
  slot,
}: NativeSumuhurtamPatrikaCardProps) {
  const [script, setScript] = useState<PatrikaScript>("en");
  const [chartStyle, setChartStyle] = useState<PatrikaChartStyle>("south");
  const [sharingPdf, setSharingPdf] = useState(false);
  const [shareNote, setShareNote] = useState<string | null>(null);
  const [shareError, setShareError] = useState<string | null>(null);

  const labels = getMobileLocalizedPatrikaLabels(script);
  const priestTier = resolveWindowPriestTier(slot);
  const tierStyle = PRIEST_TIER_STYLES[priestTier];
  const lagnaMeta = getRashiMeta(slot.lagna_rashi);
  const d9Meta = getRashiMeta(slot.d9_lagna_rashi);
  const timeRange = formatMuhurtaLocalTimeRange(slot);
  const boosters = getMobileLayer6Chips(slot);
  const highlights = getWindowHighlights(slot);
  const { varga, basePlanets } = buildMuhurtaVargaAdapter(slot.kundli_snapshot);

  const l1 = slot.scorecard.layer_1_macro;
  const l2 = slot.scorecard.layer_2_panchanga;
  const l3 = slot.scorecard.layer_3_compatibility;
  const l4 = slot.scorecard.layer_4_lagna;
  const balaLines = summarizeBalaTraya(slot.bala_traya ?? slot.scorecard.bala_traya);
  const doshaBhangaLines = summarizeDoshaBhangas(
    slot.dosha_bhangas ?? slot.scorecard.dosha_bhangas,
  );
  const m6Proofs = summarizeM6AuditProofs(slot, {
    strictness_mode: searchRequest.strictness_mode,
    house_entry_type: searchRequest.house_entry_type,
    door_facing: searchRequest.door_facing,
  }).filter((p) => p.key !== "strictness_mode" && p.status !== "caution");

  const handleSharePatrikaPdf = async () => {
    if (sharingPdf) {
      return;
    }
    setSharingPdf(true);
    setShareError(null);
    setShareNote(null);

    let webObjectUrl: string | null = null;
    try {
      const payload = buildPatrikaPdfRequestFromWindow({
        slot,
        searchRequest,
        script,
        chart_style: chartStyle,
      });
      const cleanFilename = buildPatrikaShareFilename(
        searchResponse.event_type,
        script,
        slot.local_date,
      );

      if (Platform.OS === "web") {
        const { blob, filename } = await mobileApi.downloadMuhurtaPatrikaPdf(
          payload,
          cleanFilename,
        );
        if (
          typeof document !== "undefined" &&
          typeof URL !== "undefined" &&
          typeof URL.createObjectURL === "function"
        ) {
          webObjectUrl = URL.createObjectURL(blob);
          const anchor = document.createElement("a");
          anchor.href = webObjectUrl;
          anchor.download = filename || cleanFilename;
          document.body.appendChild(anchor);
          anchor.click();
          document.body.removeChild(anchor);
          setShareNote(`Downloaded ${filename || cleanFilename}.`);
        } else {
          setShareError("PDF download is unavailable in this web context.");
        }
        return;
      }

      const canShare = await Sharing.isAvailableAsync();
      if (!canShare) {
        setShareError("System share sheet is unavailable on this device.");
        return;
      }

      if (!mobileApiConfig.baseUrl) {
        setShareError("API host is unconfigured for Patrika PDF export.");
        return;
      }

      const response = await mobileApi.fetchRawWithAuthRetry("/api/v1/muhurta/patrika-pdf", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/pdf",
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        let parsedBody: unknown = null;
        try {
          parsedBody = await response.json();
        } catch {
          parsedBody = null;
        }
        throw parseTaravyaError(response.status, parsedBody, response.headers);
      }

      const buffer = await response.arrayBuffer();
      const bytes = new Uint8Array(buffer);
      if (bytes.byteLength === 0) {
        throw new Error("Server returned an empty Patrika PDF stream.");
      }

      const destFile = new File(Paths.cache, cleanFilename);
      destFile.create({ intermediates: true, overwrite: true });
      await destFile.write(bytes);

      await Sharing.shareAsync(destFile.uri, {
        mimeType: "application/pdf",
        UTI: "com.adobe.pdf",
        dialogTitle: `${labels.title} (${slot.local_date})`,
      });
      setShareNote(`Prepared ${cleanFilename} for OS Share & WhatsApp.`);
    } catch (err) {
      setShareError(
        err instanceof Error && err.message.trim().length > 0
          ? err.message
          : "Unable to export Sumuhurtam Patrika PDF.",
      );
    } finally {
      if (webObjectUrl !== null && typeof URL !== "undefined") {
        URL.revokeObjectURL(webObjectUrl);
      }
      setSharingPdf(false);
    }
  };

  return (
    <View style={styles.wrapper}>
      {/* Outside Controls */}
      <ArchivalCard style={styles.controlCard}>
        <Text style={styles.controlLabel}>Patrika Script & Chart Layout</Text>
        <View style={styles.pillRow}>
          {PATRIKA_SCRIPT_OPTIONS.map((opt) => {
            const active = script === opt.value;
            return (
              <Pressable
                key={opt.value}
                onPress={() => setScript(opt.value)}
                style={[styles.scriptPill, active && styles.scriptPillActive]}
              >
                <Text
                  style={[styles.scriptText, active && styles.scriptTextActive]}
                  numberOfLines={1}
                >
                  {opt.nativeLabel}
                </Text>
              </Pressable>
            );
          })}
        </View>

        <View style={styles.styleAndShareRow}>
          <View style={styles.chartToggleRow}>
            {(["south", "north"] as const).map((styleOpt) => {
              const active = chartStyle === styleOpt;
              return (
                <Pressable
                  key={styleOpt}
                  onPress={() => setChartStyle(styleOpt)}
                  style={[styles.stylePill, active && styles.stylePillActive]}
                >
                  <Text style={[styles.styleText, active && styles.styleTextActive]}>
                    {styleOpt === "south" ? "South" : "North"}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          <ArchivalButton
            label={sharingPdf ? "Preparing PDF…" : "Share Patrika PDF"}
            loading={sharingPdf}
            compact
            onPress={() => void handleSharePatrikaPdf()}
          />
        </View>

        {shareError ? <Text style={styles.errorText}>{shareError}</Text> : null}
        {shareNote ? <Text style={styles.noteText}>{shareNote}</Text> : null}
      </ArchivalCard>

      {/* Ceremonial Handmade Cotton-Paper Card */}
      <View style={styles.outerGoldFrame}>
        <PasupuCornerSvg corner="tl" />
        <PasupuCornerSvg corner="tr" />
        <PasupuCornerSvg corner="bl" />
        <PasupuCornerSvg corner="br" />

        <View style={styles.innerVermilionFrame}>
          {/* Sacred Invocation Header */}
          <View style={styles.sacredHeader}>
            <Text style={styles.omSymbol}>ॐ</Text>
            <Text style={styles.invocation}>{labels.invocation}</Text>
            <Text style={styles.patrikaTitle}>{labels.title}</Text>
            <Text style={styles.patrikaSubtitle}>{labels.subtitle}</Text>
            <View
              style={[
                styles.verdictSeal,
                {
                  backgroundColor: tierStyle.badgeBg,
                  borderColor: tierStyle.badgeBorder,
                },
              ]}
            >
              <Text style={[styles.verdictSealText, { color: tierStyle.badgeText }]}>
                {labels.priestSeals[priestTier]}
              </Text>
            </View>
          </View>

          {/* Sankalpam & Native Identity */}
          <View style={styles.paperBox}>
            <Text style={styles.boxHeading}>{labels.sankalpam}</Text>
            <Text style={styles.kvLine}>
              <Text style={styles.kvKey}>{labels.event}: </Text>
              {labels.eventNames[searchResponse.event_type]}
            </Text>

            {searchResponse.primary_profile ? (
              <View style={styles.nativeBlock}>
                <Text style={styles.nativeName}>{searchResponse.primary_profile.name}</Text>
                <Text style={styles.monoDetail}>
                  {searchResponse.primary_profile.janma_rashi} ·{" "}
                  {searchResponse.primary_profile.janma_nakshatra}
                </Text>
              </View>
            ) : null}

            {searchResponse.secondary_profile ? (
              <View style={styles.nativeBlock}>
                <Text style={styles.nativeName}>{searchResponse.secondary_profile.name}</Text>
                <Text style={styles.monoDetail}>
                  {searchResponse.secondary_profile.janma_rashi} ·{" "}
                  {searchResponse.secondary_profile.janma_nakshatra}
                </Text>
              </View>
            ) : null}

            <Text style={styles.monoDetail}>
              {labels.location}:{" "}
              {searchResponse.location.name ??
                `${searchResponse.location.latitude.toFixed(3)}, ${searchResponse.location.longitude.toFixed(3)}`}{" "}
              ({searchResponse.location.iana_timezone})
            </Text>
          </View>

          {/* Highlighted Sumuhurtam Timing Block */}
          <View style={styles.timingHighlightBox}>
            <View style={styles.rowBetweenWrap}>
              <Text style={styles.timingHeading}>{labels.timing}</Text>
              <Text style={styles.monoDetail}>
                {slot.local_date} ({l2.vara_name}) · {slot.period === "day" ? "Day" : "Night"} ·{" "}
                {formatMuhurtaDuration(slot.duration_minutes)}
              </Text>
            </View>
            <Text style={styles.timingWindow}>{timeRange}</Text>
            <Text style={styles.monoDetail}>
              {labels.lagna}: {lagnaMeta.english} ({lagnaMeta.sanskrit}){" "}
              {slot.lagna_start_deg_in_sign.toFixed(1)}°–{slot.lagna_end_deg_in_sign.toFixed(1)}° ·
              D9: {d9Meta.english}
            </Text>
            <Text style={styles.monoDetail}>
              {labels.panchaka}: {slot.panchaka_rahita.label} (rem {slot.panchaka_rahita.remainder})
            </Text>
          </View>

          {/* Panchanga & Compatibility Line */}
          <View style={styles.paperBox}>
            <Text style={styles.boxHeading}>{labels.panchanga}</Text>
            <Text style={styles.monoDetail}>
              {l1.amanta_masa} · {formatLabelToken(l2.paksha)} {l2.tithi_name} (#{l2.tithi_number})
              {" · "}
              {l2.nakshatra_name} · {l2.yoga_name} · {l2.karana_name}
            </Text>

            {l3.length > 0 ? (
              <View style={styles.compatSection}>
                <Text style={styles.boxHeading}>{labels.compat}</Text>
                {l3.map((row) => (
                  <Text key={row.label} style={styles.monoDetail}>
                    {row.label}: Tara {row.tara_name} P{row.tarabala_paryaya ?? 1} ({row.tara_status}) ·
                    Chandra H{row.moon_house_from_natal_moon} ({row.chandrabala_status})
                  </Text>
                ))}
                {balaLines.length > 0 ? (
                  <Text style={styles.monoDetail}>Bala Traya: {balaLines.join(" · ")}</Text>
                ) : null}
              </View>
            ) : null}

            {/* Embedded 8th / 7th House Purity Callout Badges */}
            <View style={styles.badgeWrap}>
              <ArchivalBadge
                label={`8th: ${formatBodiesAbbr(l4.eighth_house_planets)}`}
                tone={l4.eighth_house_planets.length === 0 ? "sage" : "crimson"}
              />
              <ArchivalBadge
                label={`7th: ${formatBodiesAbbr(l4.seventh_house_planets)}`}
                tone={l4.seventh_house_planets.length === 0 ? "sage" : "gold"}
              />
              {(boosters.length > 0 ? boosters : highlights).slice(0, 3).map((b) => (
                <ArchivalBadge key={b} label={b} tone="gold" />
              ))}
              {doshaBhangaLines.length > 0 ? (
                <ArchivalBadge label={`Dosha Bhanga (${doshaBhangaLines.length})`} tone="sage" />
              ) : null}
              {m6Proofs.map((proof) => (
                <ArchivalBadge
                  key={proof.key}
                  label={`${proof.label}: ${proof.value}`}
                  tone={getMobileM6ProofTone(proof.status)}
                />
              ))}
            </View>
            {doshaBhangaLines.length > 0 ? (
              <Text style={styles.monoDetail}>
                Dosha Bhanga: {doshaBhangaLines[0]}
              </Text>
            ) : null}
          </View>

          {/* Embedded Muhurta Kundli SVG */}
          {chartStyle === "south" ? (
            <NativeSouthIndianChartSvg
              varga={varga}
              basePlanets={basePlanets}
              title={labels.chartSouth}
              ayanamsaLabel={(searchRequest.ayanamsa ?? "lahiri").toUpperCase()}
              centerLabel={`${lagnaMeta.english}\n${timeRange}`}
              showAnchorDegree
            />
          ) : (
            <NativeNorthIndianChartSvg
              varga={varga}
              basePlanets={basePlanets}
              title={labels.chartNorth}
              footerRightText={`D9: ${d9Meta.english}`}
              showAnchorDegree
            />
          )}

          {/* Footer Verification Stamp */}
          <View style={styles.footerRow}>
            <Text style={styles.footerText}>
              {labels.footerVerifiedPrefix} v{searchResponse.engine_version} ·{" "}
              {searchResponse.calendar_system === "amanta" || !searchResponse.calendar_system
                ? "Telugu Amanta"
                : formatLabelToken(searchResponse.calendar_system)}
            </Text>
            <Text style={styles.footerMono} numberOfLines={1}>
              {formatMobileTraditionLabel(searchResponse.methodology_id)}
            </Text>
          </View>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    gap: ARCHIVAL_SPACING.sm,
  },
  controlCard: {
    gap: ARCHIVAL_SPACING.xs,
  },
  controlLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10.5,
    textTransform: "uppercase",
    letterSpacing: 0.8,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  pillRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  scriptPill: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  scriptPillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimson,
  },
  scriptText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.ink,
  },
  scriptTextActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.surface,
  },
  styleAndShareRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.xs,
    paddingTop: 2,
  },
  chartToggleRow: {
    flexDirection: "row",
    gap: 6,
  },
  stylePill: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  stylePillActive: {
    borderColor: ARCHIVAL_COLORS.gold,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  styleText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  styleTextActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    color: ARCHIVAL_COLORS.ink,
  },
  errorText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: "#9E1B1B",
  },
  noteText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: "#1F6E4A",
  },
  outerGoldFrame: {
    position: "relative",
    overflow: "hidden",
    backgroundColor: "#FBF6E8",
    borderWidth: 2,
    borderColor: ARCHIVAL_COLORS.gold,
    borderRadius: ARCHIVAL_RADII.md,
    padding: 6,
  },
  cornerWrap: {
    position: "absolute",
    width: 78,
    height: 78,
    zIndex: 1,
  },
  cornerTop: { top: 0 },
  cornerBottom: { bottom: 0 },
  cornerLeft: { left: 0 },
  cornerRight: { right: 0 },
  innerVermilionFrame: {
    position: "relative",
    zIndex: 2,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.crimson,
    paddingHorizontal: 14,
    paddingVertical: 16,
    gap: ARCHIVAL_SPACING.sm,
  },
  sacredHeader: {
    alignItems: "center",
    borderBottomWidth: 1,
    borderBottomColor: "#D8CFC0",
    paddingBottom: ARCHIVAL_SPACING.sm,
    gap: 3,
  },
  omSymbol: {
    fontSize: 24,
    lineHeight: 28,
    color: ARCHIVAL_COLORS.crimson,
  },
  invocation: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 13,
    color: ARCHIVAL_COLORS.gold,
    textAlign: "center",
  },
  patrikaTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifBold,
    fontSize: 20,
    color: ARCHIVAL_COLORS.ink,
    textAlign: "center",
  },
  patrikaSubtitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.inkMuted,
    textAlign: "center",
  },
  verdictSeal: {
    marginTop: 4,
    borderWidth: 1,
    borderRadius: ARCHIVAL_RADII.sm,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  verdictSealText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
  },
  paperBox: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
    padding: ARCHIVAL_SPACING.sm,
    gap: 4,
  },
  boxHeading: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 12,
    color: ARCHIVAL_COLORS.crimson,
  },
  kvLine: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.ink,
  },
  kvKey: {
    color: ARCHIVAL_COLORS.inkMuted,
  },
  nativeBlock: {
    borderLeftWidth: 2,
    borderLeftColor: ARCHIVAL_COLORS.gold,
    paddingLeft: 8,
    gap: 1,
  },
  nativeName: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 13.5,
    color: ARCHIVAL_COLORS.ink,
  },
  monoDetail: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    lineHeight: 16,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  timingHighlightBox: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.gold,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: "#FDF6E7",
    padding: ARCHIVAL_SPACING.sm,
    gap: 3,
  },
  rowBetweenWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    gap: 4,
  },
  timingHeading: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    fontSize: 12,
    color: ARCHIVAL_COLORS.gold,
  },
  timingWindow: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 22,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.crimson,
    paddingVertical: 2,
  },
  compatSection: {
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    paddingTop: 5,
    gap: 2,
  },
  badgeWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 5,
    paddingTop: 4,
  },
  footerRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    paddingTop: 6,
    gap: 4,
  },
  footerText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  footerMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
});
