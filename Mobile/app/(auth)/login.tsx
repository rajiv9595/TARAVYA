import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import { Link } from "expo-router";
import { useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { ArchivalDivider } from "@/components/ui/ArchivalDivider";
import { ArchivalInput } from "@/components/ui/ArchivalInput";
import { ArchivalScreen } from "@/components/ui/ArchivalScreen";
import { useAuth } from "@/context/AuthContext";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export default function LoginScreen() {
  const { signIn, apiBaseUrl, apiConfigError, updateRequired, healthLive } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleLogin = async () => {
    setErrorMsg(null);
    const trimmedEmail = email.trim();
    if (!trimmedEmail || !password) {
      setErrorMsg("Enter both email and password to sign in.");
      return;
    }

    setSubmitting(true);
    try {
      await signIn(trimmedEmail, password);
    } catch (err) {
      setErrorMsg(extractApiErrorMessage(err, "Sign in failed. Check your credentials."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <ArchivalScreen contentContainerStyle={styles.container}>
      <View style={styles.headerBlock}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Classical Jyotish & Horology</Text>
        <Text style={styles.wordmark}>TARAVYA</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
          Sign in to access your birth vault, Swiss Ephemeris charts, and AI Council consultations.
        </Text>
      </View>

      {updateRequired && healthLive ? (
        <ArchivalCard variant="inset">
          <ArchivalBadge label={`Update Available · Min v${healthLive.min_mobile_version}`} tone="gold" />
          <Text style={[ARCHIVAL_TYPOGRAPHY.bodyMuted, styles.bannerCopy]}>
            A newer release of TARAVYA Mobile is required for hosted API parity.
          </Text>
        </ArchivalCard>
      ) : null}

      {apiConfigError ? (
        <ArchivalCard variant="crimson">
          <Text style={styles.errorText}>{apiConfigError}</Text>
        </ArchivalCard>
      ) : null}

      <ArchivalCard style={styles.formCard}>
        <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>Sign In</Text>

        {errorMsg ? (
          <ArchivalCard variant="crimson" style={styles.errorBox}>
            <Text style={styles.errorText}>{errorMsg}</Text>
          </ArchivalCard>
        ) : null}

        <ArchivalInput
          label="Email Address"
          placeholder="you@example.com"
          keyboardType="email-address"
          autoCapitalize="none"
          autoCorrect={false}
          autoComplete="email"
          value={email}
          onChangeText={(text) => {
            setEmail(text);
            setErrorMsg(null);
          }}
        />

        <ArchivalInput
          label="Password"
          placeholder="Enter password"
          secureTextEntry
          autoCapitalize="none"
          autoCorrect={false}
          value={password}
          onChangeText={(text) => {
            setPassword(text);
            setErrorMsg(null);
          }}
        />

        <ArchivalButton
          label="Sign In"
          loading={submitting}
          disabled={Boolean(apiConfigError)}
          onPress={() => void handleLogin()}
        />

        <ArchivalDivider />

        <View style={styles.switchRow}>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>New to TARAVYA?</Text>
          <Link href="/(auth)/register" asChild>
            <ArchivalButton label="Create Account" variant="secondary" compact onPress={() => undefined} />
          </Link>
        </View>
      </ArchivalCard>

      <Text style={styles.endpointCaption}>API Host: {apiBaseUrl}</Text>
    </ArchivalScreen>
  );
}

const styles = StyleSheet.create({
  container: {
    flexGrow: 1,
    justifyContent: "center",
    paddingVertical: ARCHIVAL_SPACING.xl,
  },
  headerBlock: {
    gap: ARCHIVAL_SPACING.xs,
  },
  wordmark: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifBold,
    fontSize: 28,
    letterSpacing: 2.0,
    color: ARCHIVAL_COLORS.ink,
  },
  bannerCopy: {
    marginTop: ARCHIVAL_SPACING.xs,
  },
  formCard: {
    gap: ARCHIVAL_SPACING.md,
  },
  errorBox: {
    padding: ARCHIVAL_SPACING.md,
  },
  errorText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 13,
    lineHeight: 18,
    color: ARCHIVAL_COLORS.crimson,
  },
  switchRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.md,
  },
  endpointCaption: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.inkMuted,
    textAlign: "center",
  },
});
