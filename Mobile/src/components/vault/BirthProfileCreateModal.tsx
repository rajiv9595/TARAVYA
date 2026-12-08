import { extractApiErrorMessage, TaravyaApiError } from "@taravya/shared/helpers/api-errors";
import { mapSuggestionToFormFields } from "@taravya/shared/helpers/location-helpers";
import type { LocationSuggestion } from "@taravya/shared/types/locations";
import type {
  DstAmbiguityPolicy,
  ProfileCreateRequest,
  ProfileResponse,
} from "@taravya/shared/types/taravya";
import { useRef, useState } from "react";
import {
  KeyboardAvoidingView,
  Modal,
  Platform,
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
import { ArchivalInput } from "@/components/ui/ArchivalInput";
import { LocationAutocompleteField } from "@/components/vault/LocationAutocompleteField";
import { mobileApi } from "@/lib/api";
import { generateIdempotencyKey } from "@/lib/idempotency";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export interface BirthProfileCreateModalProps {
  visible: boolean;
  prefill?: ProfileResponse | null;
  onClose: () => void;
  onCreated: (profile: ProfileResponse, replayed: boolean) => Promise<void> | void;
}

const TIMEZONE_PRESETS = [
  "Asia/Kolkata",
  "America/New_York",
  "Europe/London",
  "Asia/Tokyo",
  "UTC",
] as const;

const DST_POLICIES: readonly { value: DstAmbiguityPolicy; label: string }[] = [
  { value: "raise", label: "Strict (Raise)" },
  { value: "earlier", label: "Earlier Offset" },
  { value: "later", label: "Later Offset" },
];

interface FormValues {
  name: string;
  birth_date: string;
  birth_time: string;
  latitude: string;
  longitude: string;
  iana_timezone: string;
  dst_ambiguity_policy: DstAmbiguityPolicy;
  place_name: string;
}

function buildInitialValues(prefill?: ProfileResponse | null): FormValues {
  if (!prefill) {
    return {
      name: "",
      birth_date: "",
      birth_time: "",
      latitude: "",
      longitude: "",
      iana_timezone: "Asia/Kolkata",
      dst_ambiguity_policy: "raise",
      place_name: "",
    };
  }
  const policy: DstAmbiguityPolicy =
    prefill.dst_ambiguity_policy === "earlier" || prefill.dst_ambiguity_policy === "later"
      ? prefill.dst_ambiguity_policy
      : "raise";
  return {
    name: `${prefill.name} (Copy)`,
    birth_date: prefill.birth_date,
    birth_time: prefill.birth_time,
    latitude: String(prefill.latitude),
    longitude: String(prefill.longitude),
    iana_timezone: prefill.iana_timezone || "Asia/Kolkata",
    dst_ambiguity_policy: policy,
    place_name: prefill.place_name ?? "",
  };
}

function BirthProfileCreateForm({
  prefill,
  onClose,
  onCreated,
}: Omit<BirthProfileCreateModalProps, "visible">) {
  const [values, setValues] = useState<FormValues>(() => buildInitialValues(prefill));
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const idemKeyRef = useRef<string | null>(null);
  const payloadSigRef = useRef<string>("");

  const updateField = <K extends keyof FormValues>(key: K, val: FormValues[K]) => {
    setValues((prev) => ({ ...prev, [key]: val }));
    setFieldErrors((prev) => ({ ...prev, [key]: "" }));
    setErrorMsg(null);
    idemKeyRef.current = null;
  };

  const applyResolvedLocation = (suggestion: LocationSuggestion) => {
    const mapped = mapSuggestionToFormFields(suggestion);
    setValues((prev) => ({
      ...prev,
      place_name: mapped.place_name,
      latitude: mapped.latitude,
      longitude: mapped.longitude,
      iana_timezone: mapped.iana_timezone,
    }));
    setFieldErrors((prev) => ({
      ...prev,
      place_name: "",
      latitude: "",
      longitude: "",
      iana_timezone: "",
    }));
    setErrorMsg(null);
    idemKeyRef.current = null;
  };

  const handleSubmit = async () => {
    setErrorMsg(null);
    const nextFieldErrors: Record<string, string> = {};

    if (!values.name.trim()) {
      nextFieldErrors.name = "Full name is required.";
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(values.birth_date.trim())) {
      nextFieldErrors.birth_date = "Enter birth date as YYYY-MM-DD.";
    }
    if (!/^\d{2}:\d{2}(:\d{2})?$/.test(values.birth_time.trim())) {
      nextFieldErrors.birth_time = "Enter local time as HH:MM:SS or HH:MM.";
    }
    const latNum = Number(values.latitude);
    if (!values.latitude.trim() || Number.isNaN(latNum) || latNum < -90 || latNum > 90) {
      nextFieldErrors.latitude = "Latitude must be between -90.0 and 90.0.";
    }
    const lonNum = Number(values.longitude);
    if (!values.longitude.trim() || Number.isNaN(lonNum) || lonNum < -180 || lonNum > 180) {
      nextFieldErrors.longitude = "Longitude must be between -180.0 and 180.0.";
    }

    if (Object.keys(nextFieldErrors).length > 0) {
      setFieldErrors(nextFieldErrors);
      return;
    }

    const rawTime = values.birth_time.trim();
    const normalizedTime = /^\d{2}:\d{2}$/.test(rawTime) ? `${rawTime}:00` : rawTime;

    const payload: ProfileCreateRequest = {
      name: values.name.trim(),
      birth_date: values.birth_date.trim(),
      birth_time: normalizedTime,
      latitude: latNum,
      longitude: lonNum,
      iana_timezone: values.iana_timezone.trim() || null,
      dst_ambiguity_policy: values.dst_ambiguity_policy,
      place_name: values.place_name.trim() || null,
      user_id: null,
    };

    const sig = JSON.stringify(payload);
    if (!idemKeyRef.current || payloadSigRef.current !== sig) {
      idemKeyRef.current = generateIdempotencyKey();
      payloadSigRef.current = sig;
    }

    setSubmitting(true);
    try {
      const { profile, replayed } = await mobileApi.createBirthProfile(
        payload,
        idemKeyRef.current,
      );
      await onCreated(profile, replayed);
      onClose();
    } catch (err) {
      setErrorMsg(
        extractApiErrorMessage(err, "Unable to save birth profile right now."),
      );
      if (err instanceof TaravyaApiError && Object.keys(err.fieldErrors).length > 0) {
        setFieldErrors(err.fieldErrors);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <SafeAreaView style={styles.safeRoot}>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <View style={styles.header}>
          <View style={styles.headerTextWrap}>
            <Text style={styles.eyebrow}>
              {prefill ? "Duplicate / Supersede Record" : "New Immutable Entry"}
            </Text>
            <Text style={styles.title}>
              {prefill ? "Create Corrected Birth Profile" : "New Birth Profile"}
            </Text>
          </View>
          <ArchivalButton label="Close" variant="secondary" compact onPress={onClose} />
        </View>

        <ScrollView
          style={styles.flex}
          contentContainerStyle={styles.formBody}
          keyboardShouldPersistTaps="handled"
        >
          <ArchivalCard variant="inset" style={styles.immutabilityCard}>
            <View style={styles.badgeRow}>
              <ArchivalBadge label="Immutable Server Record" tone="gold" />
            </View>
            <Text style={styles.immutabilityText}>
              Saved birth records cannot be mutated on the backend so historical calculations remain reproducible. Use Duplicate / New Entry if you ever need a corrected time or location.
            </Text>
          </ArchivalCard>

          {errorMsg ? (
            <ArchivalCard variant="crimson">
              <Text style={styles.errorAlert}>{errorMsg}</Text>
            </ArchivalCard>
          ) : null}

          <ArchivalInput
            label="Full Name"
            required
            placeholder="e.g. Aarav Sharma"
            value={values.name}
            onChangeText={(text) => updateField("name", text)}
            error={fieldErrors.name}
          />

          <View style={styles.row}>
            <ArchivalInput
              label="Birth Date"
              required
              mono
              placeholder="YYYY-MM-DD"
              autoCapitalize="none"
              value={values.birth_date}
              onChangeText={(text) => updateField("birth_date", text)}
              error={fieldErrors.birth_date}
              containerStyle={styles.halfCol}
            />
            <ArchivalInput
              label="Local Birth Time"
              required
              mono
              placeholder="HH:MM:SS"
              autoCapitalize="none"
              value={values.birth_time}
              onChangeText={(text) => updateField("birth_time", text)}
              error={fieldErrors.birth_time}
              containerStyle={styles.halfCol}
            />
          </View>

          <LocationAutocompleteField
            value={values.place_name}
            onChangeText={(text) => updateField("place_name", text)}
            onSelectSuggestion={applyResolvedLocation}
            error={fieldErrors.place_name}
          />

          <View style={styles.row}>
            <ArchivalInput
              label="Latitude (°)"
              required
              mono
              keyboardType="numbers-and-punctuation"
              placeholder="25.3176"
              value={values.latitude}
              onChangeText={(text) => updateField("latitude", text)}
              error={fieldErrors.latitude}
              containerStyle={styles.halfCol}
            />
            <ArchivalInput
              label="Longitude (°)"
              required
              mono
              keyboardType="numbers-and-punctuation"
              placeholder="82.9739"
              value={values.longitude}
              onChangeText={(text) => updateField("longitude", text)}
              error={fieldErrors.longitude}
              containerStyle={styles.halfCol}
            />
          </View>

          <ArchivalInput
            label="IANA Timezone"
            mono
            placeholder="Asia/Kolkata"
            autoCapitalize="none"
            autoCorrect={false}
            value={values.iana_timezone}
            onChangeText={(text) => updateField("iana_timezone", text)}
            error={fieldErrors.iana_timezone}
          />

          <View style={styles.chipSection}>
            <Text style={styles.chipLabel}>Timezone Presets</Text>
            <View style={styles.chipWrap}>
              {TIMEZONE_PRESETS.map((tz) => {
                const active = values.iana_timezone === tz;
                return (
                  <Pressable
                    key={tz}
                    onPress={() => updateField("iana_timezone", tz)}
                    style={[styles.chip, active && styles.chipActive]}
                  >
                    <Text style={[styles.chipText, active && styles.chipTextActive]}>
                      {tz}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          </View>

          <View style={styles.chipSection}>
            <Text style={styles.chipLabel}>DST Ambiguity Policy</Text>
            <View style={styles.chipWrap}>
              {DST_POLICIES.map((pol) => {
                const active = values.dst_ambiguity_policy === pol.value;
                return (
                  <Pressable
                    key={pol.value}
                    onPress={() => updateField("dst_ambiguity_policy", pol.value)}
                    style={[styles.chip, active && styles.chipActive]}
                  >
                    <Text style={[styles.chipText, active && styles.chipTextActive]}>
                      {pol.label}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          </View>

          <View style={styles.footerActions}>
            <ArchivalButton
              label="Save Birth Profile"
              loading={submitting}
              onPress={() => void handleSubmit()}
            />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

export function BirthProfileCreateModal({
  visible,
  prefill,
  onClose,
  onCreated,
}: BirthProfileCreateModalProps) {
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
      {visible ? (
        <BirthProfileCreateForm
          key={prefill?.id ?? "new-profile"}
          prefill={prefill}
          onClose={onClose}
          onCreated={onCreated}
        />
      ) : null}
    </Modal>
  );
}

const styles = StyleSheet.create({
  safeRoot: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  flex: {
    flex: 1,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.md,
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
  },
  headerTextWrap: {
    flex: 1,
    paddingRight: ARCHIVAL_SPACING.md,
  },
  eyebrow: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10,
    letterSpacing: 1.1,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.gold,
  },
  title: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 18,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 2,
  },
  formBody: {
    padding: ARCHIVAL_SPACING.lg,
    gap: ARCHIVAL_SPACING.md,
    paddingBottom: ARCHIVAL_SPACING.xxl,
  },
  immutabilityCard: {
    gap: ARCHIVAL_SPACING.xs,
  },
  badgeRow: {
    flexDirection: "row",
  },
  immutabilityText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  errorAlert: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 13,
    lineHeight: 18,
    color: ARCHIVAL_COLORS.crimson,
  },
  row: {
    flexDirection: "row",
    gap: ARCHIVAL_SPACING.md,
  },
  halfCol: {
    flex: 1,
  },
  chipSection: {
    gap: ARCHIVAL_SPACING.xs,
  },
  chipLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    letterSpacing: 0.9,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  chipWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: ARCHIVAL_SPACING.sm,
  },
  chip: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderRadius: ARCHIVAL_RADII.sm,
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingVertical: 7,
  },
  chipActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  chipText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  chipTextActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoSemiBold,
    color: ARCHIVAL_COLORS.crimson,
  },
  footerActions: {
    marginTop: ARCHIVAL_SPACING.sm,
  },
});
