"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { ArchivalMarkdown } from "@/components/workspace/ai/ArchivalMarkdown";
import { CouncilVerificationDrawer } from "@/components/workspace/ai/CouncilVerificationDrawer";
import { NoActiveProfileCard } from "@/components/workspace/shared/SystemSharedChrome";
import {
  captureDevCaseStudy,
  checkDevAccess,
  consultAiAstrologer,
  createAiSession,
  fetchAiSessionMessages,
  fetchAiSessions,
} from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import {
  AI_QUICK_PROMPTS,
  formatEmotionDisplayLabel,
  mapConsultResponseToAssistantMessage,
  validateKpHoraryInput,
} from "@/lib/ai-helpers";
import type { AiMessagePayload, AiSessionPayload } from "@/types/ai";
import type { ProfileResponse } from "@/types/taravya";

interface AiAstrologerWorkspaceProps {
  activeProfile: ProfileResponse | null;
  initialKpHorary?: number | null;
  initialPrompt?: string | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
}

export function AiAstrologerWorkspace({
  activeProfile,
  initialKpHorary = null,
  initialPrompt = null,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
}: AiAstrologerWorkspaceProps) {
  const { apiAuth } = useAuth();

  const [sessions, setSessions] = useState<AiSessionPayload[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<AiMessagePayload[]>([]);

  const [promptInput, setPromptInput] = useState(initialPrompt ?? "");
  const [useHorary, setUseHorary] = useState(
    initialKpHorary !== null && initialKpHorary !== undefined,
  );
  const [horaryInput, setHoraryInput] = useState(
    initialKpHorary !== null && initialKpHorary !== undefined ? String(initialKpHorary) : "",
  );

  const [loadingTranscript, setLoadingTranscript] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isDeveloper, setIsDeveloper] = useState(false);
  const [capturingMsgId, setCapturingMsgId] = useState<string | null>(null);
  const [capturedMsgIds, setCapturedMsgIds] = useState<Record<string, boolean>>({});

  useEffect(() => {
    let active = true;
    checkDevAccess(apiAuth)
      .then((res) => {
        if (active) {
          setIsDeveloper(Boolean(res.authorized));
        }
      })
      .catch(() => {
        if (active) {
          setIsDeveloper(false);
        }
      });
    return () => {
      active = false;
    };
  }, [apiAuth]);

  const loadSessionsForProfile = useCallback(
    async (profileId: string, preferredSessionId?: string | null) => {
      try {
        const res = await fetchAiSessions(apiAuth, profileId);
        setSessions(res.items);
        const targetId =
          preferredSessionId && res.items.some((s) => s.id === preferredSessionId)
            ? preferredSessionId
            : (res.items[0]?.id ?? null);
        setActiveSessionId(targetId);
        if (targetId) {
          setLoadingTranscript(true);
          const transcript = await fetchAiSessionMessages(apiAuth, targetId);
          setMessages(transcript.items);
        } else {
          setMessages([]);
        }
      } catch (err) {
        setErrorMsg(
          err instanceof TaravyaApiError ? err.message : "Unable to load AI consultations.",
        );
      } finally {
        setLoadingTranscript(false);
      }
    },
    [apiAuth],
  );

  useEffect(() => {
    if (!activeProfile) {
      return;
    }
    let active = true;
    fetchAiSessions(apiAuth, activeProfile.id)
      .then(async (res) => {
        if (!active) {
          return;
        }
        setSessions(res.items);
        const firstId = res.items[0]?.id ?? null;
        setActiveSessionId(firstId);
        if (firstId) {
          const transcript = await fetchAiSessionMessages(apiAuth, firstId);
          if (active) {
            setMessages(transcript.items);
          }
        } else {
          setMessages([]);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setErrorMsg(
            err instanceof TaravyaApiError ? err.message : "Unable to load AI consultations.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [activeProfile, apiAuth]);

  const handleSelectSession = async (sessionId: string) => {
    setActiveSessionId(sessionId);
    setErrorMsg(null);
    setLoadingTranscript(true);
    try {
      const transcript = await fetchAiSessionMessages(apiAuth, sessionId);
      setMessages(transcript.items);
    } catch (err) {
      setErrorMsg(err instanceof TaravyaApiError ? err.message : "Failed to load transcript.");
    } finally {
      setLoadingTranscript(false);
    }
  };

  const handleNewConsultation = async () => {
    if (!activeProfile || submitting) {
      return;
    }
    setErrorMsg(null);
    try {
      const created = await createAiSession(apiAuth, {
        profile_id: activeProfile.id,
      });
      setSessions((prev) => [created, ...prev]);
      setActiveSessionId(created.id);
      setMessages([]);
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError ? err.message : "Unable to start a new consultation.",
      );
    }
  };

  const handleCaptureToPracticeVault = async (msg: AiMessagePayload) => {
    if (!isDeveloper || capturingMsgId) {
      return;
    }
    setCapturingMsgId(msg.id);
    setErrorMsg(null);
    try {
      await captureDevCaseStudy(apiAuth, {
        session_id: activeSessionId ?? msg.session_id,
        message_id: msg.id,
      });
      setCapturedMsgIds((prev) => ({ ...prev, [msg.id]: true }));
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError
          ? err.message
          : "Unable to save consultation turn to Practice Vault.",
      );
    } finally {
      setCapturingMsgId(null);
    }
  };

  const handleSendConsultation = async (overrideMessage?: string) => {
    if (!activeProfile || submitting) {
      return;
    }
    const text = (overrideMessage ?? promptInput).trim();
    if (!text) {
      return;
    }

    let kpNumber: number | null = null;
    if (useHorary) {
      const check = validateKpHoraryInput(horaryInput);
      if (!check.ok) {
        setErrorMsg(check.error);
        return;
      }
      kpNumber = check.value;
    }

    setErrorMsg(null);
    setSubmitting(true);

    try {
      let targetSessionId = activeSessionId;
      if (!targetSessionId) {
        const created = await createAiSession(apiAuth, {
          profile_id: activeProfile.id,
        });
        targetSessionId = created.id;
        setActiveSessionId(created.id);
        setSessions((prev) => [created, ...prev]);
      }

      const optimisticUserMsg: AiMessagePayload = {
        id: `temp-${Date.now()}`,
        session_id: targetSessionId,
        role: "user",
        content: text,
        emotion_state: null,
        domain: null,
        convergence_score: null,
        convergence_label: null,
        deep_rethink_mode: false,
        compassionate_remedy_mode: false,
        specialist_summaries: [],
        cited_rules: [],
        cited_case_studies: [],
        verification_report: null,
        safety_bypass: false,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, optimisticUserMsg]);
      if (!overrideMessage) {
        setPromptInput("");
      }

      const consultRes = await consultAiAstrologer(apiAuth, targetSessionId, {
        message: text,
        kp_horary_number: kpNumber,
      });

      const verifiedUserMsg: AiMessagePayload = {
        ...optimisticUserMsg,
        id: consultRes.user_message_id,
      };
      const assistantMsg = mapConsultResponseToAssistantMessage(consultRes);

      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticUserMsg.id),
        verifiedUserMsg,
        assistantMsg,
      ]);

      // Refresh session titles cleanly if an untitled session auto-titled.
      await loadSessionsForProfile(activeProfile.id, targetSessionId);
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError
          ? err.message
          : "Consultation could not be completed. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  if (!activeProfile) {
    return (
      <NoActiveProfileCard
        systemTitle="Neuro-Symbolic AI Astrologer"
        description="Select or create a Birth Profile so TARAVYA can ground multi-system AI interpretations strictly in computed Parashari, KP, Jaimini, Gochar, and Safe Remedy facts."
        onOpenNewProfileDrawer={onOpenNewProfileDrawer}
        onSelectProfilesTab={onSelectProfilesTab}
      />
    );
  }

  return (
    <div className="space-y-4">
      {/* Header Ribbon */}
      <header className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
            Multi-System Consultation · {activeProfile.name}
          </p>
          <h1 className="font-serif text-[21px] font-semibold text-[#1E1B18]">
            AI Astrologer Council
          </h1>
          <p className="text-[12px] text-[#5C5449]">
            Cross-checks Parashari, KP, Jaimini, Gochar &amp; Varshaphal against curated classical rules with deterministic safety verification.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleNewConsultation()}
          disabled={submitting}
          className="border border-[#7C241D] bg-[#7C241D] px-3.5 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer disabled:opacity-50"
        >
          + New Consultation
        </button>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Session History Column */}
        <aside className="lg:col-span-3 border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3 space-y-2">
          <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#5C5449] px-1">
            Saved Sessions ({sessions.length})
          </div>
          {sessions.length === 0 ? (
            <p className="text-[12px] text-[#5C5449] px-1 py-3">
              Ask a question below to begin your first saved consultation for {activeProfile.name}.
            </p>
          ) : (
            <ul className="space-y-1 max-h-[420px] overflow-y-auto">
              {sessions.map((sess) => {
                const isSelected = sess.id === activeSessionId;
                return (
                  <li key={sess.id}>
                    <button
                      type="button"
                      onClick={() => void handleSelectSession(sess.id)}
                      className={`w-full text-left px-2.5 py-2 rounded-[2px] border cursor-pointer ${
                        isSelected
                          ? "border-[#7C241D] bg-[#F5F0E6] text-[#1E1B18]"
                          : "border-transparent hover:border-[#D8CFC0] text-[#5C5449]"
                      }`}
                    >
                      <span className="block text-[12px] font-medium truncate">
                        {sess.title}
                      </span>
                      <span className="block font-mono text-[10px] tabular-nums opacity-75">
                        {new Date(sess.updated_at).toLocaleDateString()}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </aside>

        {/* Conversation Ledger & Composer */}
        <section className="lg:col-span-9 border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] flex flex-col min-h-[540px]">
          {/* Quick-Prompt Chips & Optional KP Horary Seed */}
          <div className="border-b border-[#D8CFC0] px-4 py-3 space-y-2.5 bg-[#F5F0E6]/60">
            <div className="flex flex-wrap items-center gap-2">
              {AI_QUICK_PROMPTS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  disabled={submitting}
                  onClick={() => setPromptInput(preset.prompt)}
                  className="border border-[#D8CFC0] bg-[#FAF7F0] px-2.5 py-1 text-[11px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] hover:text-[#7C241D] cursor-pointer disabled:opacity-50"
                >
                  {preset.label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-3 text-[12px] text-[#5C5449]">
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={useHorary}
                  onChange={(e) => setUseHorary(e.target.checked)}
                  className="accent-[#7C241D]"
                />
                <span>Include KP Horary Number (1–249)</span>
              </label>
              {useHorary && (
                <input
                  type="number"
                  min={1}
                  max={249}
                  value={horaryInput}
                  onChange={(e) => setHoraryInput(e.target.value)}
                  placeholder="1..249"
                  className="w-24 border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-1 font-mono text-[12px] tabular-nums text-[#1E1B18] rounded-[2px]"
                />
              )}
            </div>
          </div>

          {errorMsg && (
            <div className="mx-4 mt-3 border border-[#7C241D] bg-[#FAF0EE] px-3.5 py-2 text-[12px] text-[#7C241D] rounded-[2px]">
              {errorMsg}
            </div>
          )}

          {/* Messages Stream */}
          <div className="flex-1 p-4 space-y-4 overflow-y-auto max-h-[520px]">
            {loadingTranscript ? (
              <p className="font-mono text-[12px] text-[#5C5449] py-8 text-center">
                Loading consultation ledger...
              </p>
            ) : messages.length === 0 ? (
              <div className="py-10 text-center space-y-2 max-w-md mx-auto">
                <p className="font-serif text-[16px] text-[#1E1B18]">
                  Ask About Timing, Career, Relationships, or Remedies
                </p>
                <p className="text-[12px] text-[#5C5449] leading-relaxed">
                  Select any prompt above or write your own question below. Responses cite verified Dasha periods, KP cusp sub-lords, Gochar transits, and safe classical remedies.
                </p>
              </div>
            ) : (
              messages.map((msg) => {
                if (msg.role === "user") {
                  return (
                    <div key={msg.id} className="flex justify-end">
                      <div className="max-w-[85%] border border-[#D8CFC0] bg-[#F5F0E6] rounded-[3px] px-4 py-2.5 text-[13px] text-[#1E1B18]">
                        {msg.content}
                      </div>
                    </div>
                  );
                }

                const emotionBadge = formatEmotionDisplayLabel(msg.emotion_state);
                return (
                  <article
                    key={msg.id}
                    className={`border rounded-[3px] p-4 space-y-2 ${
                      msg.safety_bypass
                        ? "border-[#7C241D] bg-[#FAF0EE]"
                        : "border-[#D8CFC0] bg-[#FAF7F0]"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 pb-1">
                      <span className="font-serif text-[14px] font-semibold text-[#1E1B18]">
                        TARAVYA Council
                      </span>
                      <div className="flex items-center gap-2">
                        {emotionBadge && (
                          <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 font-mono text-[10px] text-[#5C5449] rounded-[2px]">
                            {emotionBadge}
                          </span>
                        )}
                        {msg.domain && !msg.safety_bypass && (
                          <span className="font-mono text-[10px] uppercase text-[#9A6B26]">
                            {msg.domain}
                          </span>
                        )}
                      </div>
                    </div>

                    <ArchivalMarkdown content={msg.content} />

                    {isDeveloper &&
                      !msg.safety_bypass &&
                      !msg.verification_report?.is_greeting &&
                      !msg.id.startsWith("temp-") && (
                        <div className="flex justify-end pt-1">
                          {capturedMsgIds[msg.id] ? (
                            <span className="border border-[#2D6A4F] bg-[#EDF5F0] px-2.5 py-0.5 font-mono text-[10px] text-[#2D6A4F] rounded-[2px]">
                              Captured (PII-Stripped)
                            </span>
                          ) : (
                            <button
                              type="button"
                              disabled={capturingMsgId === msg.id}
                              onClick={() => void handleCaptureToPracticeVault(msg)}
                              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 font-mono text-[10px] text-[#5C5449] rounded-[2px] hover:border-[#9A6B26] hover:text-[#1E1B18] cursor-pointer disabled:opacity-50"
                            >
                              {capturingMsgId === msg.id
                                ? "Capturing..."
                                : "Save to Practice Vault"}
                            </button>
                          )}
                        </div>
                      )}

                    <CouncilVerificationDrawer message={msg} />
                  </article>
                );
              })
            )}

            {submitting && (
              <div className="border border-[#D8CFC0] bg-[#F5F0E6] rounded-[3px] px-4 py-3 font-mono text-[12px] text-[#5C5449]">
                Evaluating verified Fact-Pack across Parashari, KP, Jaimini, Gochar &amp; Symbolic Verifier...
              </div>
            )}
          </div>

          {/* Composer */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleSendConsultation();
            }}
            className="border-t border-[#D8CFC0] p-3.5 bg-[#FAF7F0] flex flex-col sm:flex-row gap-2.5"
          >
            <textarea
              rows={2}
              value={promptInput}
              onChange={(e) => setPromptInput(e.target.value)}
              onKeyDown={(e) => {
                if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
                  e.preventDefault();
                  void handleSendConsultation();
                }
              }}
              placeholder={`Ask about ${activeProfile.name}'s chart, Dashas, transits, or safe remedies...`}
              className="flex-1 border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[13px] text-[#1E1B18] rounded-[2px] resize-none focus:border-[#7C241D] focus:outline-none"
            />
            <button
              type="submit"
              disabled={submitting || !promptInput.trim()}
              className="border border-[#7C241D] bg-[#7C241D] px-5 py-2 text-[13px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer disabled:opacity-45 shrink-0 self-end sm:self-stretch"
            >
              {submitting ? "Consulting..." : "Consult Council"}
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
