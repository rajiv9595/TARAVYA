import { ActivityIndicator, StyleSheet, Text, View } from "react-native";
import { ARCHIVAL_COLORS, ARCHIVAL_FONT_FAMILIES, ARCHIVAL_SPACING } from "@/theme/archival";

export default function IndexGateScreen() {
  return (
    <View style={styles.container}>
      <Text style={styles.wordmark}>TARAVYA</Text>
      <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    alignItems: "center",
    justifyContent: "center",
    gap: ARCHIVAL_SPACING.md,
  },
  wordmark: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifBold,
    fontSize: 22,
    letterSpacing: 2.0,
    color: ARCHIVAL_COLORS.ink,
  },
});
