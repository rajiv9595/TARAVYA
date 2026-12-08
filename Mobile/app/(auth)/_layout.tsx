import { Stack } from "expo-router";
import { ARCHIVAL_COLORS } from "@/theme/archival";

export default function AuthGroupLayout() {
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: ARCHIVAL_COLORS.parchment },
      }}
    >
      <Stack.Screen name="login" />
      <Stack.Screen name="register" />
    </Stack>
  );
}
