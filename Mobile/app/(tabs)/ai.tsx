import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import {
  AI_QUICK_PROMPTS,
  formatEmotionDisplayLabel,
  mapConsultResponseToAssistantMessage,
  validateKpHoraryInput,
} from "@taravya/shared/helpers/ai-helpers";
import type { AiMessagePayload, AiSessionPayload } from "@taravya/shared/types/ai";
import { router, useLocalSearchParams } from "expo-router";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ComponentRef,
} from "react";
import {
  ActivityIndicator,
  Keyboard,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { CouncilVerificationSheet } from "@/components/ai/CouncilVerificationSheet";
import { NativeArchivalMarkdown } from "@/components/ai/NativeArchivalMarkdown";
import { SavedSessionsSheet } from "@/components/ai/SavedSessionsSheet";
import { FLOATING_TAB_BAR_CLEARANCE } from "@/components/layout/FloatingGlassTabBar";
import { ArchivalBadge } from "@/components/ui/ArchivalBadge";
import { ArchivalButton } from "@/components/ui/ArchivalButton";
import { ArchivalCard } from "@/components/ui/ArchivalCard";
import { useProfiles } from "@/context/ProfileContext";
import { mobileApi } from "@/lib/api";
import { parseAiRouteHandoff } from "@/lib/m4-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
  ARCHIVAL_TYPOGRAPHY,
} from "@/theme/archival";

export default function AiCouncilScreen() {
  const { activeProfile, setSwitcherOpen } = useProfiles();
  const routeParams = useLocalSearchParams<{ kpHorary?: string; prompt?: string }>();
  const insets = useSafeAreaInsets();
  const scrollViewRef = useRef<ComponentRef<typeof ScrollView> | null>(null);

  const [sessionsByProfile, setSessionsByProfile] = useState<
    Record<string, AiSessionPayload[]>
  >({});
  const [selectedSessionByProfile, setSelectedSessionByProfile] = useState<
    Record<string, string | null>
  >({});
  const [messagesBySession, setMessagesBySession] = useState<
    Record<string, AiMessagePayload[]>
  >({});

  const [sessionsModalOpen, setSessionsModalOpen] = useState(false);
  const [loadingSessions, setLoadingSessions] = useState(false);
  const [creatingSession, setCreatingSession] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [draftPrompt, setDraftPrompt] = useState("");
  const [draftUseHorary, setDraftUseHorary] = useState(false);
  const [draftHoraryInput, setDraftHoraryInput] = useState("");
  const [keyboardVisible, setKeyboardVisible] = useState(false);

  const hasIncomingHandoff =
    routeParams.kpHorary !== undefined || routeParams.prompt !== undefined;
  const parsedHandoff = useMemo(
    () =>
      parseAiRouteHandoff({
        kpHorary: routeParams.kpHorary,
        prompt: routeParams.prompt,
      }),
    [routeParams.kpHorary, routeParams.prompt],
  );

  const promptInput = hasIncomingHandoff ? parsedHandoff.prompt : draftPrompt;
  const useHorary = hasIncomingHandoff
    ? parsedHandoff.kpHorary !== null
    : draftUseHorary;
  const horaryInput = hasIncomingHandoff
    ? parsedHandoff.kpHorary !== null
      ? String(parsedHandoff.kpHorary)
      : ""
    : draftHoraryInput;

  const consumeHandoffParams = useCallback(
    (overrides?: {
      prompt?: string;
      useHorary?: boolean;
      horaryInput?: string;
    }) => {
      if (hasIncomingHandoff) {
        setDraftPrompt(overrides?.prompt ?? parsedHandoff.prompt);
        setDraftUseHorary(
          overrides?.useHorary ?? parsedHandoff.kpHorary !== null,
        );
        setDraftHoraryInput(
          overrides?.horaryInput ??
            (parsedHandoff.kpHorary !== null ? String(parsedHandoff.kpHorary) : ""),
        );
        router.setParams({ kpHorary: undefined, prompt: undefined });
      }
    },
    [hasIncomingHandoff, parsedHandoff],
  );

  useEffect(() => {
    const showSub = Keyboard.addListener("keyboardDidShow", () =>
      setKeyboardVisible(true),
    );
    const hideSub = Keyboard.addListener("keyboardDidHide", () =>
      setKeyboardVisible(false),
    );
    return () => {
      showSub.remove();
      hideSub.remove();
    };
  }, []);

  const profileId = activeProfile?.id ?? null;
  const profileSessions = useMemo(
    () => (profileId ? sessionsByProfile[profileId] ?? [] : []),
    [profileId, sessionsByProfile],
  );
  const activeSessionId = profileId
    ? selectedSessionByProfile[profileId] ?? null
    : null;
  const messages = useMemo(
    () => (activeSessionId ? messagesBySession[activeSessionId] ?? [] : []),
    [activeSessionId, messagesBySession],
  );

  const loadSessionMessages = useCallback(async (sessionId: string) => {
    const transcript = await mobileApi.fetchAiSessionMessages(sessionId);
    setMessagesBySession((prev) => ({
      ...prev,
      [sessionId]: transcript.items,
    }));
  }, []);

  useEffect(() => {
    if (!profileId) {
      return;
    }
    let active = true;
    void (async () => {
      setLoadingSessions(true);
      setErrorMsg(null);
      try {
        const res = await mobileApi.fetchAiSessions(profileId);
        if (!active) {
          return;
        }
        setSessionsByProfile((prev) => ({ ...prev, [profileId]: res.items }));
        const preferred = res.items[0]?.id ?? null;
        setSelectedSessionByProfile((prev) => {
          const existing = prev[profileId];
          const validExisting =
            existing && res.items.some((item) => item.id === existing)
              ? existing
              : preferred;
          return { ...prev, [profileId]: validExisting };
        });

        if (preferred) {
          const transcript = await mobileApi.fetchAiSessionMessages(preferred);
          if (active) {
            setMessagesBySession((prev) => ({
              ...prev,
              [preferred]: transcript.items,
            }));
          }
        }
      } catch (err) {
        if (active) {
          setErrorMsg(
            extractApiErrorMessage(err, "Unable to load AI consultations."),
          );
        }
      } finally {
        if (active) {
          setLoadingSessions(false);
        }
      }
    })();

    return () => {
      active = false;
    };
  }, [profileId]);

  const handleSelectSession = useCallback(
    async (sessionId: string) => {
      if (!profileId) {
        return;
      }
      setSelectedSessionByProfile((prev) => ({ ...prev, [profileId]: sessionId }));
      if (!messagesBySession[sessionId]) {
        try {
          await loadSessionMessages(sessionId);
        } catch (err) {
          setErrorMsg(
            extractApiErrorMessage(err, "Unable to load session transcript."),
          );
        }
      }
    },
    [profileId, messagesBySession, loadSessionMessages],
  );

  const handleNewConsultation = useCallback(async () => {
    if (!profileId || creatingSession || submitting) {
      return;
    }
    setCreatingSession(true);
    setErrorMsg(null);
    try {
      const created = await mobileApi.createAiSession({ profile_id: profileId });
      setSessionsByProfile((prev) => ({
        ...prev,
        [profileId]: [created, ...(prev[profileId] ?? [])],
      }));
      setSelectedSessionByProfile((prev) => ({ ...prev, [profileId]: created.id }));
      setMessagesBySession((prev) => ({ ...prev, [created.id]: [] }));
      setSessionsModalOpen(false);
    } catch (err) {
      setErrorMsg(
        extractApiErrorMessage(err, "Unable to create consultation session."),
      );
    } finally {
      setCreatingSession(false);
    }
  }, [profileId, creatingSession, submitting]);

  const handlePromptChange = (text: string) => {
    if (hasIncomingHandoff) {
      consumeHandoffParams({ prompt: text });
    } else {
      setDraftPrompt(text);
    }
  };

  const handleToggleHorary = () => {
    const nextVal = !useHorary;
    if (hasIncomingHandoff) {
      consumeHandoffParams({ useHorary: nextVal });
    } else {
      setDraftUseHorary(nextVal);
    }
  };

  const handleHoraryInputChange = (text: string) => {
    if (hasIncomingHandoff) {
      consumeHandoffParams({ horaryInput: text });
    } else {
      setDraftHoraryInput(text);
    }
  };

  const handleSubmitConsult = async () => {
    if (!profileId || submitting) {
      return;
    }
    const cleanMessage = promptInput.trim();
    if (!cleanMessage) {
      setErrorMsg("Enter an astrological question to consult the Council.");
      return;
    }

    let kpSeed: number | null = null;
    if (useHorary) {
      const validated = validateKpHoraryInput(horaryInput);
      if (!validated.ok) {
        setErrorMsg(validated.error);
        return;
      }
      kpSeed = validated.value;
    }

    setErrorMsg(null);
    setSubmitting(true);
    Keyboard.dismiss();

    // Clear composer & deep-link params immediately upon submission.
    if (hasIncomingHandoff) {
      router.setParams({ kpHorary: undefined, prompt: undefined });
    }
    setDraftPrompt("");
    setDraftUseHorary(false);
    setDraftHoraryInput("");

    let targetSessionId = activeSessionId;
    const optimisticId = `optimistic-${Date.now()}`;

    try {
      if (!targetSessionId) {
        const created = await mobileApi.createAiSession({
          profile_id: profileId,
          title: cleanMessage.slice(0, 48),
        });
        targetSessionId = created.id;
        setSessionsByProfile((prev) => ({
          ...prev,
          [profileId]: [created, ...(prev[profileId] ?? [])],
        }));
        setSelectedSessionByProfile((prev) => ({
          ...prev,
          [profileId]: created.id,
        }));
      }

      const optimisticUserMsg: AiMessagePayload = {
        id: optimisticId,
        session_id: targetSessionId,
        role: "user",
        content: kpSeed ? `[KP Horary #${kpSeed}] ${cleanMessage}` : cleanMessage,
        emotion_state: null,
        domain: null,
        convergence_score: null,
        convergence_label: null,
        deep_rethink_mode: false,
        compassionate_remedy_mode: false,
        specialist_summaries: [],
        cited_rules: [],
        verification_report: null,
        safety_bypass: false,
        created_at: new Date().toISOString(),
      };

      const activeSessKey = targetSessionId;
      setMessagesBySession((prev) => ({
        ...prev,
        [activeSessKey]: [...(prev[activeSessKey] ?? []), optimisticUserMsg],
      }));

      setTimeout(() => {
        scrollViewRef.current?.scrollToEnd({ animated: true });
      }, 60);

      const consultRes = await mobileApi.consultAiAstrologer(activeSessKey, {
        message: cleanMessage,
        kp_horary_number: kpSeed,
      });

      const assistantMsg = mapConsultResponseToAssistantMessage(consultRes);
      setMessagesBySession((prev) => ({
        ...prev,
        [activeSessKey]: [
          ...(prev[activeSessKey] ?? []).map((item) =>
            item.id === optimisticId
              ? { ...item, id: consultRes.user_message_id }
              : item,
          ),
          assistantMsg,
        ],
      }));

      setTimeout(() => {
        scrollViewRef.current?.scrollToEnd({ animated: true });
      }, 80);
    } catch (err) {
      setErrorMsg(
        extractApiErrorMessage(err, "Unable to complete AI consultation right now."),
      );
      if (targetSessionId) {
        const sid = targetSessionId;
        setMessagesBySession((prev) => ({
          ...prev,
          [sid]: (prev[sid] ?? []).filter((item) => item.id !== optimisticId),
        }));
      }
      setDraftPrompt(cleanMessage);
      if (kpSeed !== null) {
        setDraftUseHorary(true);
        setDraftHoraryInput(String(kpSeed));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const horaryCheck = useHorary ? validateKpHoraryInput(horaryInput) : null;
  const bottomClearance = keyboardVisible
    ? ARCHIVAL_SPACING.sm
    : Math.max(insets.bottom, 12) + FLOATING_TAB_BAR_CLEARANCE - 12;

  return (
    <SafeAreaView style={styles.root} edges={["left", "right"]}>
      <KeyboardAvoidingView
        style={styles.flexOne}
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        keyboardVerticalOffset={Platform.OS === "ios" ? 96 : 24}
      >
        {/* Top Session & Context Header */}
        <View style={styles.topHeader}>
          <View style={styles.flexOne}>
            <Text style={ARCHIVAL_TYPOGRAPHY.eyebrow}>Neuro-Symbolic Synthesis</Text>
            <Text style={styles.pageTitle} numberOfLines={1}>
              {activeProfile ? `AI Council · ${activeProfile.name}` : "AI Jyotish Council"}
            </Text>
          </View>
          {activeProfile ? (
            <View style={styles.topActions}>
              <ArchivalButton
                label={`Sessions (${profileSessions.length})`}
                variant="secondary"
                compact
                onPress={() => setSessionsModalOpen(true)}
              />
              <ArchivalButton
                label="+ New"
                compact
                loading={creatingSession}
                onPress={() => void handleNewConsultation()}
              />
            </View>
          ) : (
            <ArchivalButton
              label="Switch"
              variant="secondary"
              compact
              onPress={() => setSwitcherOpen(true)}
            />
          )}
        </View>

        {!activeProfile ? (
          <View style={styles.emptyCenter}>
            <ArchivalCard variant="inset" style={styles.cardGap}>
              <ArchivalBadge label="Birth Profile Required" tone="gold" />
              <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                Select or Create a Birth Profile
              </Text>
              <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                The Multi-System Council grounds every consultation in your Swiss Ephemeris chart, Dashas, Yogas, and verified classical Rule Vault.
              </Text>
              <ArchivalButton
                label="Open Birth Profile Vault"
                onPress={() => router.push("/(tabs)/vault")}
              />
            </ArchivalCard>
          </View>
        ) : (
          <>
            <ScrollView
              ref={scrollViewRef}
              style={styles.threadScroll}
              contentContainerStyle={styles.threadContent}
              keyboardShouldPersistTaps="handled"
            >
              {messages.length === 0 && !loadingSessions && !submitting ? (
                <ArchivalCard variant="inset" style={styles.cardGap}>
                  <ArchivalBadge label="Ready to Consult" tone="gold" />
                  <Text style={ARCHIVAL_TYPOGRAPHY.sectionTitle}>
                    Ask Parashari, KP 249, Jaimini & Gochar
                  </Text>
                  <Text style={ARCHIVAL_TYPOGRAPHY.bodyMuted}>
                    Every answer checks deterministic Engine v1.4.0 fact-packs and cites classical rules transparently. Pick a topic chip below or enter your own question.
                  </Text>
                </ArchivalCard>
              ) : null}

              {messages.map((msg) => {
                const isUser = msg.role === "user";
                const emotionLabel = formatEmotionDisplayLabel(msg.emotion_state);
                return (
                  <View
                    key={msg.id}
                    style={[
                      styles.bubbleCard,
                      isUser ? styles.userBubble : styles.assistantBubble,
                    ]}
                  >
                    <View style={styles.bubbleMeta}>
                      <Text style={styles.bubbleRole}>
                        {isUser ? activeProfile.name : "Taravya AI Council"}
                      </Text>
                      {!isUser && emotionLabel ? (
                        <ArchivalBadge label={emotionLabel} tone="gold" />
                      ) : null}
                    </View>

                    {isUser ? (
                      <Text style={styles.userText}>{msg.content}</Text>
                    ) : (
                      <>
                        <NativeArchivalMarkdown content={msg.content} />
                        <CouncilVerificationSheet message={msg} />
                      </>
                    )}
                  </View>
                );
              })}

              {submitting ? (
                <ArchivalCard style={styles.loadingCouncilCard}>
                  <ActivityIndicator size="small" color={ARCHIVAL_COLORS.crimson} />
                  <View style={styles.flexOne}>
                    <Text style={styles.loadingTitle}>
                      Consulting Multi-System Council...
                    </Text>
                    <Text style={styles.loadingSub}>
                      Running Parashari, KP, Jaimini & Gochar convergence plus Symbolic Verifier audit.
                    </Text>
                  </View>
                </ArchivalCard>
              ) : null}

              {errorMsg ? (
                <ArchivalCard variant="crimson" style={styles.cardGap}>
                  <Text style={styles.errorText}>{errorMsg}</Text>
                </ArchivalCard>
              ) : null}
            </ScrollView>

            {/* Bottom Composer with Floating Tab Clearance */}
            <View style={[styles.composerBand, { paddingBottom: bottomClearance }]}>
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.chipsContent}
              >
                {AI_QUICK_PROMPTS.map((preset) => (
                  <Pressable
                    key={preset.id}
                    onPress={() => {
                      if (hasIncomingHandoff) {
                        consumeHandoffParams({ prompt: preset.prompt });
                      } else {
                        setDraftPrompt(preset.prompt);
                      }
                    }}
                    style={({ pressed }) => [
                      styles.chip,
                      pressed && styles.chipPressed,
                    ]}
                  >
                    <Text style={styles.chipLabel}>{preset.label}</Text>
                  </Pressable>
                ))}
              </ScrollView>

              <View style={styles.horaryRow}>
                <Pressable
                  onPress={handleToggleHorary}
                  style={[
                    styles.horaryToggle,
                    useHorary && styles.horaryToggleActive,
                  ]}
                >
                  <Text
                    style={[
                      styles.horaryToggleText,
                      useHorary && styles.horaryToggleTextActive,
                    ]}
                  >
                    {useHorary ? "KP Seed: ON" : "+ KP 1–249 Seed"}
                  </Text>
                </Pressable>

                {useHorary ? (
                  <View style={styles.horaryInputWrap}>
                    <TextInput
                      value={horaryInput}
                      onChangeText={handleHoraryInputChange}
                      placeholder="1–249"
                      placeholderTextColor={ARCHIVAL_COLORS.inkMuted}
                      keyboardType="number-pad"
                      maxLength={3}
                      style={[
                        styles.horarySeedInput,
                        horaryCheck && !horaryCheck.ok && styles.inputInvalid,
                      ]}
                    />
                    {horaryCheck && !horaryCheck.ok ? (
                      <Text style={styles.horaryError} numberOfLines={1}>
                        1–249 only
                      </Text>
                    ) : null}
                  </View>
                ) : null}
              </View>

              <View style={styles.inputRow}>
                <TextInput
                  value={promptInput}
                  onChangeText={handlePromptChange}
                  placeholder="Ask the Jyotish Council…"
                  placeholderTextColor={ARCHIVAL_COLORS.inkMuted}
                  multiline
                  maxLength={1200}
                  style={styles.promptBox}
                />
                <ArchivalButton
                  label="Consult"
                  compact
                  loading={submitting}
                  disabled={submitting || !promptInput.trim()}
                  onPress={() => void handleSubmitConsult()}
                />
              </View>
            </View>
          </>
        )}
      </KeyboardAvoidingView>

      <SavedSessionsSheet
        visible={sessionsModalOpen}
        onClose={() => setSessionsModalOpen(false)}
        sessions={profileSessions}
        activeSessionId={activeSessionId}
        loading={loadingSessions}
        creating={creatingSession}
        onSelectSession={(id) => void handleSelectSession(id)}
        onCreateSession={() => void handleNewConsultation()}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  flexOne: {
    flex: 1,
  },
  topHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.sm,
    paddingHorizontal: ARCHIVAL_SPACING.lg,
    paddingVertical: ARCHIVAL_SPACING.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
  },
  pageTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 17,
    color: ARCHIVAL_COLORS.ink,
    marginTop: 1,
  },
  topActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  emptyCenter: {
    flex: 1,
    padding: ARCHIVAL_SPACING.lg,
    justifyContent: "center",
  },
  cardGap: {
    gap: ARCHIVAL_SPACING.sm,
  },
  threadScroll: {
    flex: 1,
  },
  threadContent: {
    padding: ARCHIVAL_SPACING.lg,
    gap: ARCHIVAL_SPACING.md,
  },
  bubbleCard: {
    borderWidth: 1,
    borderRadius: ARCHIVAL_RADII.md,
    padding: ARCHIVAL_SPACING.md,
    gap: ARCHIVAL_SPACING.xs,
  },
  userBubble: {
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    alignSelf: "flex-end",
    maxWidth: "92%",
  },
  assistantBubble: {
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderColor: ARCHIVAL_COLORS.border,
  },
  bubbleMeta: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: ARCHIVAL_SPACING.xs,
    flexWrap: "wrap",
  },
  bubbleRole: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 10.5,
    textTransform: "uppercase",
    letterSpacing: 0.6,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  userText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 14,
    lineHeight: 20,
    color: ARCHIVAL_COLORS.ink,
  },
  loadingCouncilCard: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.md,
  },
  loadingTitle: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14.5,
    color: ARCHIVAL_COLORS.crimson,
  },
  loadingSub: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.inkMuted,
    marginTop: 2,
  },
  errorText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 12.5,
    color: ARCHIVAL_COLORS.crimson,
  },
  composerBand: {
    backgroundColor: ARCHIVAL_COLORS.surface,
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
    paddingHorizontal: ARCHIVAL_SPACING.md,
    paddingTop: ARCHIVAL_SPACING.sm,
    gap: ARCHIVAL_SPACING.xs,
  },
  chipsContent: {
    gap: 6,
  },
  chip: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  chipPressed: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  chipLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 11.5,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  horaryRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: ARCHIVAL_SPACING.sm,
  },
  horaryToggle: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
  horaryToggleActive: {
    borderColor: ARCHIVAL_COLORS.crimson,
    backgroundColor: ARCHIVAL_COLORS.crimsonSoft,
  },
  horaryToggleText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11,
    color: ARCHIVAL_COLORS.inkMuted,
  },
  horaryToggleTextActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    color: ARCHIVAL_COLORS.crimson,
  },
  horaryInputWrap: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  horarySeedInput: {
    width: 72,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: 8,
    paddingVertical: 4,
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12.5,
    fontVariant: ["tabular-nums"],
    color: ARCHIVAL_COLORS.ink,
    textAlign: "center",
  },
  inputInvalid: {
    borderColor: ARCHIVAL_COLORS.crimson,
  },
  horaryError: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 10.5,
    color: ARCHIVAL_COLORS.crimson,
  },
  inputRow: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: ARCHIVAL_SPACING.sm,
  },
  promptBox: {
    flex: 1,
    minHeight: 42,
    maxHeight: 96,
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.borderStrong,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: 8,
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 14,
    color: ARCHIVAL_COLORS.ink,
    textAlignVertical: "top",
  },
});
