import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import {
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { useProfiles } from "@/context/ProfileContext";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export function ProfileSwitcherModal() {
  const {
    visibleProfiles,
    activeProfile,
    switcherOpen,
    setSwitcherOpen,
    selectProfile,
  } = useProfiles();

  const closeModal = () => setSwitcherOpen(false);

  return (
    <Modal
      visible={switcherOpen}
      animationType="fade"
      transparent
      onRequestClose={closeModal}
    >
      <Pressable style={styles.backdrop} onPress={closeModal}>
        <SafeAreaView style={styles.sheetContainer} edges={["top", "left", "right"]}>
          <Pressable
            onPress={(e) => e.stopPropagation()}
            style={styles.sheetCard}
          >
            <View style={styles.sheetHeader}>
              <View>
                <Text style={styles.eyebrow}>Active Chart Context</Text>
                <Text style={styles.sheetTitle}>Switch Birth Profile</Text>
              </View>
              <ArchivalButton label="Done" variant="secondary" compact onPress={closeModal} />
            </View>

            <ScrollView style={styles.listScroll} contentContainerStyle={styles.listContent}>
              {visibleProfiles.length === 0 ? (
                <ArchivalCard variant="inset">
                  <Text style={styles.emptyTitle}>No active profiles visible</Text>
                  <Text style={styles.emptySubtitle}>
                    Create your first birth record in the Vault tab to compute charts and AI consultations.
                  </Text>
                </ArchivalCard>
              ) : (
                visibleProfiles.map((item) => {
                  const isActive = activeProfile?.id === item.id;
                  return (
                    <Pressable
                      key={item.id}
                      onPress={() => {
                        void selectProfile(item.id);
                        closeModal();
                      }}
                      style={({ pressed }) => [
                        styles.row,
                        isActive && styles.rowActive,
                        pressed && styles.rowPressed,
                      ]}
                    >
                      <View style={styles.rowMain}>
                        <View style={styles.nameRow}>
                          <Text style={styles.name}>{item.name}</Text>
                          {isActive ? <ArchivalBadge label="Active" tone="crimson" /> : null}
                        </View>
                        <Text style={styles.meta}>
                          {item.birth_date} · {item.birth_time} · {item.iana_timezone}
                        </Text>
                        {item.place_name ? (
                          <Text style={styles.place} numberOfLines={1}>
                            {item.place_name}
                          </Text>
                        ) : null}
                      </View>
                      <Ionicons
                        name={isActive ? "checkmark-circle" : "ellipse-outline"}
                        size={20}
                        color={isActive ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.borderStrong}
                      />
                    </Pressable>
                  );
                })
              )}
            </ScrollView>

            <View style={styles.sheetFooter}>
              <ArchivalButton
                label="Open Birth Profile Vault"
                variant="secondary"
                onPress={() => {
                  closeModal();
                  router.push("/(tabs)/vault");
                }}
              />
            </View>
          </Pressable>
        </SafeAreaView>
      </Pressable>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(30, 27, 24, 0.42)",
    justifyContent: "flex-start",
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingTop: ARCHIVAL_SPACING.xl,
  },
  sheetContainer: {
    width: "100%",
    maxHeight: "82%",
  },
  sheetCard: {
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.lg,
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
  eyebrow: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10,
    letterSpacing: 1.0,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.gold,
  },
  sheetTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 18,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  listScroll: {
    maxHeight: 360,
  },
  listContent: {
    padding: ARCHIVAL_SPACING.md,
    gap: ARCHIVAL_SPACING.sm,
  },
  emptyTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 15,
    color: ARCHIVAL_COLORS.ink,
    marginBottom: 4,
  },
  emptySubtitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 13,
    lineHeight: 18,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  row: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: ARCHIVAL_SPACING.md,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.md,
    gap: ARCHIVAL_SPACING.md,
  },
  rowActive: {
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
    borderColor: ARCHIVAL_COLORS.crimson,
  },
  rowPressed: {
    opacity: 0.85,
  },
  rowMain: {
    flex: 1,
    gap: 2,
  },
  nameRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  name: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 15,
    color: ARCHIVAL_COLORS.ink,
  },
  meta: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
  },
  place: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  sheetFooter: {
    padding: ARCHIVAL_SPACING.md,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
});
