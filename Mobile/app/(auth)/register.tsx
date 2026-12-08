import { extractApiErrorMessage, TaravyaApiError } from "@taravya/shared/helpers/api-errors";
import { Link } from "expo-router";
import { useState } from "react";
import { StyleSheet, Text, View } from "react-native";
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

export default function RegisterScreen() {
  const { signUp, apiConfigError, apiBaseUrl } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const handleRegister = async () => {
    setErrorMsg(null);
    const nextErrors: Record<string, string> = {};
    const trimmedEmail = email.trim();

    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      nextErrors.email = "Enter a valid email address.";
    }
    if (password.length < 8 || !/[a-zA-Z]/.test(password) || !/\d/.test(password)) {
      nextErrors.password =
        "Password must be 8+ characters with at least one letter and one digit.";
    }
    if (password !== confirmPassword) {
      nextErrors.confirmPassword = "Passwords do not match.";
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors);
      return;
    }

    setSubmitting(true);
    try {
      await signUp(trimmedEmail, password);
    } catch (err) {
      setErrorMsg(extractApiErrorMessage(err, "Account registration failed."));
      if (err instanceof TaravyaApiError && Object.keys(err.fieldErrors).length > 0) {
        setFieldErrors(err.fieldErrors);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <ArchivalScreen contentContainerStyle={styles.container}>
      <View style={styles.headerBlock}>
        <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Account Creation</Text>
        <Text style={styles.wordmark}>Join TARAVYA</Text>
        <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
          Create your practitioner & personal Jyotish vault across Mobile and Web.
        </Text>
      </View>

      <ArchivalCard style={styles.formCard}>
        {errorMsg ? (
          <ArchivalCard variant="crimson" style={styles.errorBox}>
            <Text style={styles.errorText}>{errorMsg}</Text>
          </ArchivalCard>
        ) : null}

        <ArchivalInput
          label="Email Address"
          required
          placeholder="you@example.com"
          keyboardType="email-address"
          autoCapitalize="none"
          autoCorrect={false}
          autoComplete="email"
          value={email}
          onChangeText={(text) => {
            setEmail(text);
            setFieldErrors((p) => ({ ...p, email: "" }));
            setErrorMsg(null);
          }}
          error={fieldErrors.email}
        />

        <ArchivalInput
          label="Password"
          required
          placeholder="8+ chars, letter + digit"
          secureTextEntry
          autoCapitalize="none"
          autoCorrect={false}
          value={password}
          onChangeText={(text) => {
            setPassword(text);
            setFieldErrors((p) => ({ ...p, password: "" }));
            setErrorMsg(null);
          }}
          error={fieldErrors.password}
        />

        <ArchivalInput
          label="Confirm Password"
          required
          placeholder="Re-enter password"
          secureTextEntry
          autoCapitalize="none"
          autoCorrect={false}
          value={confirmPassword}
          onChangeText={(text) => {
            setConfirmPassword(text);
            setFieldErrors((p) => ({ ...p, confirmPassword: "" }));
            setErrorMsg(null);
          }}
          error={fieldErrors.confirmPassword}
        />

        <ArchivalButton
          label="Create Account"
          loading={submitting}
          disabled={Boolean(apiConfigError)}
          onPress={() => void handleRegister()}
        />

        <ArchivalDivider />

        <View style={styles.switchRow}>
          <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>Already registered?</Text>
          <Link href="/(auth)/login" asChild>
            <ArchivalButton label="Sign In" variant="secondary" compact onPress={() => undefined} />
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
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 24,
    color: ARCHIVAL_COLORS.ink,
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
