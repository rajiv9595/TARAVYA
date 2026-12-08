import { Ionicons } from "@expo/vector-icons";
import { ALL_VARGA_META } from "@taravya/shared/helpers/vedic-helpers";
import type { VargaDivisionKey } from "@taravya/shared/types/vedic";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export interface VargaPickerModalProps {
  visible: boolean;
  selected: VargaDivisionKey;
  onSelect: (division: VargaDivisionKey) => void;
  onClose: () => void;
}

export function VargaPickerModal({
  visible,
  selected,
  onSelect,
  onClose,
}: VargaPickerModalProps) {
  return (
    <Modal visible={visible} animationType="fade" transparent onRequestClose={onClose}>
      <Pressable style={styles.backdrop} onPress={onClose}>
        <SafeAreaView style={styles.sheetWrap} edges={["bottom", "left", "right"]}>
          <Pressable style={styles.sheetCard} onPress={(e) => e.stopPropagation()}>
            <View style={styles.header}>
              <View>
                <Text style={styles.eyebrow}>Shodashvarga Divisions</Text>
                <Text style={styles.title}>Select Chart (D1–D60)</Text>
              </View>
              <ArchivalButton label="Done" variant="secondary" compact onPress={onClose} />
            </View>

            <ScrollView style={styles.listScroll} contentContainerStyle={styles.listContent}>
              {ALL_VARGA_META.map((item) => {
                const active = item.key === selected;
                return (
                  <Pressable
                    key={item.key}
                    onPress={() => {
                      onSelect(item.key);
                      onClose();
                    }}
                    style={({ pressed }) => [
                      styles.row,
                      active && styles.rowActive,
                      pressed && styles.rowPressed,
                    ]}
                  >
                    <View style={styles.rowTextWrap}>
                      <Text style={[styles.rowKey, active && styles.rowKeyActive]}>
                        {item.key}
                      </Text>
                      <Text style={styles.rowTitle}>{item.title}</Text>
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
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(30, 27, 24, 0.45)",
    justifyContent: "flex-end",
  },
  sheetWrap: {
    maxHeight: "78%",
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
  title: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 18,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  listScroll: {
    maxHeight: 420,
  },
  listContent: {
    padding: ARCHIVAL_SPACING.md,
    gap: ARCHIVAL_SPACING.xs,
  },
  row: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: ARCHIVAL_SPACING.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    gap: ARCHIVAL_SPACING.md,
  },
  rowActive: {
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
    borderColor: ARCHIVAL_COLORS.crimson,
  },
  rowPressed: {
    opacity: 0.85,
  },
  rowTextWrap: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.md,
  },
  rowKey: {
    width: 38,
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    fontSize: 13,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
  },
  rowKeyActive: {
    color: ARCHIVAL_COLORS.crimson,
  },
  rowTitle: {
    flex: 1,
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 13,
    color: ARCHIVAL_COLORS.ink,
  },
});
