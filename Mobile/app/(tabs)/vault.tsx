import { SIDEREAL_AYANAMSA_OPTIONS } from "@taravya/shared/helpers/vedic-helpers";
import type { ProfileResponse } from "@taravya/shared/types/taravya";
import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalDivider } from "@/components/ui/ArchivalDivider";
import { ArchivalScreen } from "@/components/ui/ArchivalScreen";
import { BirthProfileCreateModal } from "@/components/vault/BirthProfileCreateModal";
import { KundliPdfExportCard } from "@/components/vault/KundliPdfExportCard";
import { useAuth } from "@/context/AuthContext";
import { useProfiles } from "@/context/ProfileContext";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export default function VaultScreen() {
  const {
    user,
    appVersion,
    healthLive,
    lastHealthError,
    apiBaseUrl,
    apiSource,
    apiConfigError,
    refreshHealth,
    signOut,
  } = useAuth();
  const {
    visibleProfiles,
    hiddenProfiles,
    totalCount,
    activeProfile,
    preferences,
    loadingProfiles,
    profilesError,
    refreshProfiles,
    selectProfile,
    prependProfile,
    setChartStyle,
    setAyanamsa,
    toggleHideProfile,
  } = useProfiles();

  const [createOpen, setCreateOpen] = useState(false);
  const [prefillProfile, setPrefillProfile] = useState<ProfileResponse | null>(null);
  const [showHidden, setShowHidden] = useState(false);
  const [replayedNotice, setReplayedNotice] = useState<string | null>(null);
  const [signingOut, setSigningOut] = useState(false);

  const openCreateBlank = () => {
    setPrefillProfile(null);
    setCreateOpen(true);
  };

  const openDuplicate = (source: ProfileResponse) => {
    setPrefillProfile(source);
    setCreateOpen(true);
  };

  const handleCreated = async (profile: ProfileResponse, replayed: boolean) => {
    setReplayedNotice(
      replayed
        ? `Idempotency replay returned existing record for ${profile.name}.`
        : `Saved ${profile.name} to your Birth Profile Vault.`,
    );
    await prependProfile(profile);
  };

  const handleSignOut = async () => {
    setSigningOut(true);
    try {
      await signOut();
    } finally {
      setSigningOut(false);
    }
  };

  return (
    <ArchivalScreen
      edges={["left", "right"]}
      bottomPadding="floatingTab"
      refreshing={loadingProfiles}
      onRefresh={() => {
        void refreshProfiles();
        void refreshHealth();
      }}
    >
      <View style={styles.sectionHeaderRow}>
        <View style={styles.headerTextWrap}>
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Birth Record Vault</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.pageTitle}>Profiles & Preferences</Text>
        </View>
        <ArchivalButton label="+ New Profile" compact onPress={openCreateBlank} />
      </View>

      {replayedNotice ? (
        <ArchivalCard variant="inset">
          <Text style={styles.noticeText}>{replayedNotice}</Text>
        </ArchivalCard>
      ) : null}

      {profilesError ? (
        <ArchivalCard variant="crimson" style={styles.cardGap}>
          <Text style={styles.errorText}>{profilesError}</Text>
          <ArchivalButton
            label="Retry Loading Profiles"
            variant="secondary"
            compact
            onPress={() => void refreshProfiles()}
          />
        </ArchivalCard>
      ) : null}

      <View style={styles.metaBar}>
        <ArchivalBadge label={`${visibleProfiles.length} Visible`} tone="neutral" />
        <ArchivalBadge label={`${totalCount} Server Total`} tone="gold" />
      </View>

      {visibleProfiles.length === 0 ? (
        <ArchivalCard variant="inset" style={styles.cardGap}>
          <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>No Birth Profiles Visible</Text>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
            Add your birth record to compute accurate ascendants, Vargas, Panchang timings, and AI guidance.
          </Text>
          <ArchivalButton label="Create First Birth Profile" onPress={openCreateBlank} />
        </ArchivalCard>
      ) : (
        visibleProfiles.map((item) => {
          const isActive = activeProfile?.id === item.id;
          return (
            <ArchivalCard
              key={item.id}
              style={[styles.cardGap, isActive && styles.activeProfileCard]}
            >
              <View style={styles.profileTopRow}>
                <View style={styles.headerTextWrap}>
                  <Text style={styles.profileTitle}>{item.name}</Text>
                  <Text style={styles.profileMono}>
                    {item.birth_date} · {item.birth_time} · {item.iana_timezone}
                  </Text>
                </View>
                {isActive ? <ArchivalBadge label="Active" tone="crimson" /> : null}
              </View>

              <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                {item.place_name ?? "Custom Coordinates"} ({item.latitude.toFixed(4)}°,{" "}
                {item.longitude.toFixed(4)}°)
              </Text>
              <Text style={ARCHIVAL_TYPOGRAPHY.monoCaption}>
                Immutable Server Record · DST: {item.dst_ambiguity_policy}
              </Text>

              <ArchivalDivider verticalSpace="sm" />

              <View style={styles.actionRow}>
                {!isActive ? (
                  <ArchivalButton
                    label="Set Active"
                    compact
                    onPress={() => void selectProfile(item.id)}
                  />
                ) : null}
                <ArchivalButton
                  label="Duplicate / New Entry"
                  variant="secondary"
                  compact
                  onPress={() => openDuplicate(item)}
                />
                <ArchivalButton
                  label="Hide"
                  variant="ghost"
                  compact
                  onPress={() => void toggleHideProfile(item.id, true)}
                />
              </View>
            </ArchivalCard>
          );
        })
      )}

      {hiddenProfiles.length > 0 ? (
        <ArchivalCard variant="inset" style={styles.cardGap}>
          <View style={styles.profileTopRow}>
            <Text style={ARCHIVAL_TYPOGRAPHY.label}>
              Hidden Local Archive ({hiddenProfiles.length})
            </Text>
            <ArchivalButton
              label={showHidden ? "Collapse" : "Show Hidden"}
              variant="secondary"
              compact
              onPress={() => setShowHidden((v) => !v)}
            />
          </View>
          {showHidden
            ? hiddenProfiles.map((hiddenItem) => (
                <View key={hiddenItem.id} style={styles.hiddenRow}>
                  <View style={styles.headerTextWrap}>
                    <Text style={ARCHIVAL_TYPOGRAPHY.label}>{hiddenItem.name}</Text>
                    <Text style={styles.profileMono}>
                      {hiddenItem.birth_date} · {hiddenItem.birth_time}
                    </Text>
                  </View>
                  <ArchivalButton
                    label="Restore"
                    variant="secondary"
                    compact
                    onPress={() => void toggleHideProfile(hiddenItem.id, false)}
                  />
                </View>
              ))
            : null}
        </ArchivalCard>
      ) : null}

      <ArchivalDivider verticalSpace="md" />

      <KundliPdfExportCard
        activeProfile={activeProfile}
        ayanamsa={preferences.ayanamsa}
      />

      <ArchivalCard style={styles.cardGap}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Chart Calculation Defaults</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Layout & Ayanamsa</Text>

        <Text style={styles.fieldGroupLabel}>Chart Style</Text>
        <View style={styles.toggleRow}>
          {(
            [
              { value: "north", label: "North Indian (Diamond)" },
              { value: "south", label: "South Indian (Fixed)" },
            ] as const
          ).map((opt) => {
            const active = preferences.chartStyle === opt.value;
            return (
              <Pressable
                key={opt.value}
                onPress={() => void setChartStyle(opt.value)}
                style={[styles.togglePill, active && styles.togglePillActive]}
              >
                <Text
                  style={[styles.toggleText, active && styles.toggleTextActive]}
                >
                  {opt.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        <Text style={styles.fieldGroupLabel}>Default Sidereal Ayanamsa</Text>
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.ayanamsaRow}
        >
          {SIDEREAL_AYANAMSA_OPTIONS.map((opt) => {
            const active = preferences.ayanamsa === opt.value;
            return (
              <Pressable
                key={opt.value}
                onPress={() => void setAyanamsa(opt.value)}
                style={[styles.chipPill, active && styles.togglePillActive]}
              >
                <Text
                  style={[styles.toggleText, active && styles.toggleTextActive]}
                >
                  {opt.label}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <View style={styles.profileTopRow}>
          <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>API & Engine Status</Text>
          <ArchivalBadge
            label={
              apiConfigError
                ? "Config Required"
                : healthLive
                  ? `Online · Engine v${healthLive.engine_version}`
                  : "Offline / Unreachable"
            }
            tone={apiConfigError ? "crimson" : healthLive ? "sage" : "gold"}
          />
        </View>

        <Text style={styles.profileMono}>URL: {apiBaseUrl}</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.monoCaption}>
          Resolution Source: {apiSource} · App v{appVersion}
          {healthLive ? ` · Min Supported v${healthLive.min_mobile_version}` : ""}
        </Text>

        {lastHealthError ? (
          <Text style={styles.errorText}>{lastHealthError}</Text>
        ) : null}

        <ArchivalButton
          label="Refresh Connection Check"
          variant="secondary"
          compact
          onPress={() => void refreshHealth()}
        />
      </ArchivalCard>

      <ArchivalCard style={styles.cardGap}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Account Session</Text>
        {user ? (
          <View style={styles.profileTopRow}>
            <View style={styles.headerTextWrap}>
              <Text style={ARCHIVAL_TYPOGRAPHY.label}>{user.email}</Text>
              <Text style={ARCHIVAL_TYPOGRAPHY.monoCaption}>Role: {user.role}</Text>
            </View>
            <ArchivalButton
              label="Sign Out"
              variant="dangerOutline"
              compact
              loading={signingOut}
              onPress={() => void handleSignOut()}
            />
          </View>
        ) : null}
      </ArchivalCard>

      <BirthProfileCreateModal
        visible={createOpen}
        prefill={prefillProfile}
        onClose={() => setCreateOpen(false)}
        onCreated={handleCreated}
      />
    </ArchivalScreen>
  );
}

const styles = StyleSheet.create({
  sectionHeaderRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.md,
  },
  headerTextWrap: {
    flex: 1,
    gap: 2,
  },
  metaBar: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  cardGap: {
    gap: ARCHIVAL_SPACING.sm,
  },
  activeProfileCard: {
    borderColor: ARCHIVAL_COLORS.crimson,
  },
  profileTopRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
  },
  profileTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 17,
    color: ARCHIVAL_COLORS.ink,
  },
  profileMono: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 12,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  actionRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.sm,
  },
  hiddenRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingTop: ARCHIVAL_SPACING.xs,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
  },
  fieldGroupLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    letterSpacing: 0.9,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
    marginTop: ARCHIVAL_SPACING.xs,
  },
  toggleRow: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.sm,
  },
  togglePill: {
    flex: 1,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: ARCHIVAL_SPACING.sm,
    alignItems: "center",
  },
  chipPill: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: 7,
  },
  togglePillActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  toggleText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  toggleTextActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  ayanamsaRow: {
    gap: ARCHIVAL_SPACING.sm,
    paddingVertical: 2,
  },
  noticeText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 13,
    color: ARCHIVAL_COLORS.sage,
  },
  errorText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.crimson,
  },
});
