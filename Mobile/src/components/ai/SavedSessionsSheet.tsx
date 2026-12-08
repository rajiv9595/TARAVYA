import { Ionicons } from "@expo/vector-icons";
import { formatShortDateUtc } from "@taravya/shared/helpers/vedic-helpers";
import type { AiSessionPayload } from "@taravya/shared/types/ai";
import { ActivityIndicator, Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export interface SavedSessionsSheetProps {
  visible: boolean;
  onClose: () => void;
  sessions: readonly AiSessionPayload[];
  activeSessionId: string | null;
  loading: boolean;
  creating: boolean;
  onSelectSession: (sessionId: string) => void;
  onCreateSession: () => void;
}

export function SavedSessionsSheet({
  visible,
  onClose,
  sessions,
  activeSessionId,
  loading,
  creating,
  onSelectSession,
  onCreateSession,
}: SavedSessionsSheetProps) {
  return (
    <Modal visible={visible} animationType="fade" transparent onRequestClose={onClose}>
      <Pressable style={styles.backdrop} onPress={onClose}>
        <SafeAreaView style={styles.sheetWrap} edges={["bottom", "left", "right"]}>
          <Pressable style={styles.sheetCard} onPress={(e) => e.stopPropagation()}>
            <View style={styles.header}>
              <View style={styles.flexOne}>
                <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Consultation Archive</Text>
                <Text style={styles.title}>Saved AI Sessions</Text>
              </View>
              <View style={styles.headerActions}>
                <ArchivalButton
                  label={creating ? "Creating…" : "+ New"}
                  compact
                  loading={creating}
                  onPress={onCreateSession}
                />
                <ArchivalButton
                  label="Done"
                  variant="secondary"
                  compact
                  onPress={onClose}
                />
              </View>
            </View>

            <ScrollView style={styles.scroll} contentContainerStyle={styles.scrollContent}>
              {loading ? (
                <View style={styles.loadingRow}>
                  <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
                  <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                    Loading consultation sessions…
                  </Text>
                </View>
              ) : sessions.length === 0 ? (
                <View style={styles.emptyWrap}>
                  <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                    No saved consultations for this Birth Profile yet. Send a question or tap + New to start.
                  </Text>
                </View>
              ) : (
                sessions.map((session) => {
                  const active = session.id === activeSessionId;
                  return (
                    <Pressable
                      key={session.id}
                      onPress={() => {
                        onSelectSession(session.id);
                        onClose();
                      }}
                      style={({ pressed }) => [
                        styles.sessionRow,
                        active && styles.sessionRowActive,
                        pressed && styles.sessionPressed,
                      ]}
                    >
                      <View style={styles.flexOne}>
                        <Text
                          style={[styles.sessionTitle, active && styles.sessionTitleActive]}
                          numberOfLines={1}
                        >
                          {session.title || "Jyotish Consultation"}
                        </Text>
                        <Text style={styles.sessionDate}>
                          Updated {formatShortDateUtc(session.updated_at)}
                        </Text>
                      </View>
                      <Ionicons
                        name={active ? "checkmark-circle" : "chevron-forward"}
                        size={18}
                        color={active ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.inkMuted}
                      />
                    </Pressable>
                  );
                })
              )}
            </ScrollView>
          </Pressable>
        </SafeAreaView>
      </Pressable>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(30, 27, 24, 0.45)",
    justifyContent: "flex-end",
  },
  sheetWrap: {
    maxHeight: "75%",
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
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.md,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
  },
  flexOne: {
    flex: 1,
  },
  title: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 18,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  headerActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.xs,
  },
  scroll: {
    maxHeight: 420,
  },
  scrollContent: {
    padding: ARCHIVAL_SPACING.lg,
    gap: ARCHIVAL_SPACING.sm,
  },
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  emptyWrap: {
    paddingVertical: ARCHIVAL_SPACING.md,
  },
  sessionRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: ARCHIVAL_SPACING.sm,
  },
  sessionRowActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  sessionPressed: {
    opacity: 0.8,
  },
  sessionTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14.5,
    color: ARCHIVAL_COLORS.ink,
  },
  sessionTitleActive: {
    color: ARCHIVAL_COLORS.crimson,
  },
  sessionDate: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
    marginTop: 2,
  },
});
