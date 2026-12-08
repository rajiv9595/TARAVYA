import {
  IBMPlexMono_400Regular,
  IBMPlexMono_500Medium,
  IBMPlexMono_600SemiBold,
} from "@expo-google-fonts/ibm-plex-mono";
import {
  IBMPlexSans_400Regular,
  IBMPlexSans_500Medium,
  IBMPlexSans_600SemiBold,
  IBMPlexSans_700Bold,
} from "@expo-google-fonts/ibm-plex-sans";
import {
  NotoSerif_400Regular,
  NotoSerif_500Medium,
  NotoSerif_600SemiBold,
  NotoSerif_700Bold,
} from "@expo-google-fonts/noto-serif";
import { useFonts } from "expo-font";
import { Stack, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import * as SystemUI from "expo-system-ui";
import { useEffect } from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { ProfileProvider } from "@/context/ProfileContext";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

void SplashScreen.preventAutoHideAsync().catch(() => undefined);

function RootNavigator({ fontsReady }: { fontsReady: boolean }) {
  const { status } = useAuth();
  const segments = useSegments();
  const router = useRouter();

  useEffect(() => {
    void SystemUI.setBackgroundColorAsync(ARCHIVAL_COLORS.parchment).catch(
      () => undefined,
    );
  }, []);

  useEffect(() => {
    if (fontsReady && status !== "hydrating") {
      void SplashScreen.hideAsync().catch(() => undefined);
    }
  }, [fontsReady, status]);

  useEffect(() => {
    if (!fontsReady || status === "hydrating") {
      return;
    }

    const firstSegment = segments[0] as string | undefined;
    const inAuthGroup = firstSegment === "(auth)";

    if (status === "unauthenticated" && !inAuthGroup) {
      router.replace("/(auth)/login");
    } else if (status === "authenticated" && (inAuthGroup || !firstSegment)) {
      router.replace("/(tabs)");
    }
  }, [fontsReady, status, segments, router]);

  return (
    <View style={styles.root}>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerShown: false,
          contentStyle: { backgroundColor: ARCHIVAL_COLORS.parchment },
          animation: "fade",
        }}
      >
        <Stack.Screen name="index" />
        <Stack.Screen name="(auth)" />
        <Stack.Screen name="(tabs)" />
      </Stack>

      {!fontsReady || status === "hydrating" ? (
        <View style={styles.loadingOverlay} pointerEvents="auto">
          <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
          <Text style={styles.loadingCaption}>Preparing TARAVYA…</Text>
        </View>
      ) : null}
    </View>
  );
}

export default function RootLayout() {
  const [fontsLoaded, fontError] = useFonts({
    NotoSerif_400Regular,
    NotoSerif_500Medium,
    NotoSerif_600SemiBold,
    NotoSerif_700Bold,
    IBMPlexSans_400Regular,
    IBMPlexSans_500Medium,
    IBMPlexSans_600SemiBold,
    IBMPlexSans_700Bold,
    IBMPlexMono_400Regular,
    IBMPlexMono_500Medium,
    IBMPlexMono_600SemiBold,
  });

  const fontsReady = fontsLoaded || Boolean(fontError);

  return (
    <SafeAreaProvider>
      <AuthProvider>
        <ProfileProvider>
          <RootNavigator fontsReady={fontsReady} />
        </ProfileProvider>
      </AuthProvider>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  loadingOverlay: {
    ...StyleSheet.absoluteFill,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    alignItems: "center",
    justifyContent: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  loadingCaption: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 12,
    letterSpacing: 0.8,
    color: ARCHIVAL_COLORS.inkMuted,
  },
});
