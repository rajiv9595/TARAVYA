"use client";

import { type FormEvent, useState } from "react";
import {
  NoActiveProfileCard,
  SystemErrorBanner,
  SystemLedgerHeader,
  SystemLoadingPanel,
} from "@/components/workspace/shared/SystemSharedChrome";
import { useSystemChartCache } from "@/hooks/useSystemChartCache";
import { fetchNumerologyChart } from "@/lib/api-client";
import {
  NUMEROLOGY_SYSTEM_OPTIONS,
  NUMEROLOGY_VOWEL_RULE_OPTIONS,
  buildDefaultNumerologyRequest,
} from "@/lib/multi-system-helpers";
import type {
  NumerologyChartEnvelope,
  NumerologyChartRequestPayload,
  NumerologyNumberPair,
  NumerologySystemOption,
  VowelRuleOption,
} from "@/types/multi-system";
import type { ProfileResponse } from "@/types/taravya";

interface NumerologyWorkspaceProps {
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
}

const MASTER_NUMBERS = new Set([11, 22, 33]);

function NumerologyNumberCard({
  title,
  subtitle,
  pair,
}: {
  title: string;
  subtitle: string;
  pair: NumerologyNumberPair;
}) {
  const isMaster = MASTER_NUMBERS.has(pair.reduced);
  return (
    <article className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 flex flex-col justify-between space-y-3">
      <div className="flex items-start justify-between gap-2 border-b border-[#D8CFC0] pb-2">
        <div>
          <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">{title}</h3>
          <p className="text-[11px] text-[#5C5449]">{subtitle}</p>
        </div>
        {isMaster && (
          <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#7C241D] border border-[#7C241D]/40 bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px]">
            Master
          </span>
        )}
      </div>

      <div className="flex items-baseline justify-between gap-4 pt-1">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
            Root / Reduced
          </div>
          <div className="font-mono text-[32px] leading-none font-semibold text-[#7C241D] tabular-nums mt-1">
            {pair.reduced}
          </div>
        </div>
        <div className="text-right">
          <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
            Compound
          </div>
          <div className="font-mono text-[20px] leading-none font-medium text-[#1E1B18] tabular-nums mt-1">
            {pair.compound}
          </div>
        </div>
      </div>
    </article>
  );
}

export function NumerologyWorkspace({
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
}: NumerologyWorkspaceProps) {
  const profileId = activeProfile?.id ?? "";
  const [initialReq] = useState<NumerologyChartRequestPayload>(() =>
    buildDefaultNumerologyRequest(profileId, new Date().toISOString().slice(0, 10)),
  );
  const {
    requestConfig,
    chartState,
    isFetching,
    isWaitingFirstPayload,
    isUpdatingExisting,
    cacheBadgeLabel,
    errorBanner,
    applyConfig,
    replaceConfig,
    refresh,
  } = useSystemChartCache<NumerologyChartRequestPayload, NumerologyChartEnvelope>(
    profileId,
    initialReq,
    fetchNumerologyChart,
  );

  const [draftName, setDraftName] = useState<string>(activeProfile?.name ?? "");

  if (!activeProfile) {
    return (
      <NoActiveProfileCard
        systemTitle="Archival Numerology"
        description="Chaldean and Pythagorean compound numbers, Expression/Soul Urge/Personality values, and Personal Year/Month/Day cycles bind to an active Birth Profile."
        onOpenNewProfileDrawer={onOpenNewProfileDrawer}
        onSelectProfilesTab={onSelectProfilesTab}
      />
    );
  }

  const payload = chartState?.chart.payload ?? null;
  const usingCustomName =
    Boolean(requestConfig.full_name) &&
    requestConfig.full_name?.trim().toUpperCase() !== activeProfile.name.trim().toUpperCase();

  const handleEvaluateName = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = draftName.trim();
    replaceConfig({
      ...requestConfig,
      full_name:
        trimmed.length > 0 && trimmed !== activeProfile.name ? trimmed : null,
    });
  };

  const handleResetName = () => {
    setDraftName(activeProfile.name);
    replaceConfig({
      ...requestConfig,
      full_name: null,
    });
  };

  return (
    <div className="space-y-5">
      <SystemLedgerHeader
        eyebrow="Chaldean & Pythagorean Numerology"
        profile={activeProfile}
        cacheBadgeLabel={cacheBadgeLabel}
        accentReadout={
          payload ? `Normalized: ${payload.normalized_name}` : null
        }
        isFetching={isFetching}
        onRefresh={refresh}
      >
        {/* System, Vowel Rule, Master Preservation & Target Date */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Alphabet Value Table
            </span>
            <select
              aria-label="Numerology System"
              value={requestConfig.system}
              onChange={(e) =>
                applyConfig({ system: e.target.value as NumerologySystemOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {NUMEROLOGY_SYSTEM_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Vowel Classification Rule
            </span>
            <select
              aria-label="Vowel Rule"
              value={requestConfig.vowel_rule}
              onChange={(e) =>
                applyConfig({ vowel_rule: e.target.value as VowelRuleOption })
              }
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            >
              {NUMEROLOGY_VOWEL_RULE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Personal Cycle Target Date
            </span>
            <input
              type="date"
              aria-label="Target Date"
              value={requestConfig.target_date ?? ""}
              onChange={(e) => {
                if (e.target.value) {
                  applyConfig({ target_date: e.target.value });
                }
              }}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] font-mono tabular-nums text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            />
          </label>

          <div className="flex flex-col justify-end pb-1">
            <label className="inline-flex items-center gap-2 text-[12px] text-[#1E1B18] cursor-pointer">
              <input
                type="checkbox"
                checked={requestConfig.preserve_master_numbers}
                onChange={(e) =>
                  applyConfig({ preserve_master_numbers: e.target.checked })
                }
                className="accent-[#7C241D]"
              />
              <span>Preserve Master Numbers (11, 22, 33)</span>
            </label>
          </div>
        </div>

        {/* Non-Mutating Alternate Name Spelling Form */}
        <form
          onSubmit={handleEvaluateName}
          className="border-t border-[#D8CFC0] pt-3 flex flex-wrap items-end gap-3"
        >
          <label className="flex-1 min-w-[220px] flex flex-col gap-1">
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Test Alternate Name Spelling (Does Not Mutate Birth Profile)
            </span>
            <input
              type="text"
              maxLength={160}
              value={draftName}
              onChange={(e) => setDraftName(e.target.value)}
              placeholder={activeProfile.name}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[13px] font-mono text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            />
          </label>
          <button
            type="submit"
            disabled={isFetching || draftName.trim().length === 0}
            className="border border-[#7C241D] bg-[#7C241D] px-3.5 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-50 cursor-pointer"
          >
            Evaluate Name
          </button>
          <button
            type="button"
            onClick={handleResetName}
            disabled={isFetching || (!usingCustomName && draftName === activeProfile.name)}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] disabled:opacity-50 cursor-pointer"
          >
            Use Profile Name
          </button>
        </form>
      </SystemLedgerHeader>

      {errorBanner && <SystemErrorBanner error={errorBanner} onRetry={refresh} />}

      {isWaitingFirstPayload && (
        <SystemLoadingPanel
          label="Computing Numerology Ledger..."
          detail="Resolving Chaldean/Pythagorean name compounds, Life Path, and Personal Year/Month/Day cycles via POST /api/v1/charts/numerology."
        />
      )}

      {payload && (
        <div className="space-y-6">
          {/* Canonical Normalized Metadata Strip */}
          <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-[12px]">
            <div className="flex flex-wrap items-center gap-4 font-mono tabular-nums">
              <span>
                <span className="text-[#5C5449]">Normalized: </span>
                <strong className="text-[#1E1B18]">{payload.normalized_name}</strong>
              </span>
              <span>
                <span className="text-[#5C5449]">DOB: </span>
                <strong className="text-[#1E1B18]">{payload.birth_date}</strong>
              </span>
              <span>
                <span className="text-[#5C5449]">System: </span>
                <strong className="text-[#9A6B26] capitalize">
                  {payload.config.system}
                </strong>
              </span>
            </div>
            {isUpdatingExisting && (
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26]">
                Recalculating...
              </span>
            )}
          </div>

          {/* Core Natal Numbers */}
          <section aria-label="Core Natal Numbers" className="space-y-3">
            <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
              Core Natal &amp; Name Numbers
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
              <NumerologyNumberCard
                title="Birth Number"
                subtitle="Mulank · Day of Birth"
                pair={payload.birth_number}
              />
              <NumerologyNumberCard
                title="Life Path"
                subtitle="Bhagyank · Full Birth Date"
                pair={payload.life_path}
              />
              <NumerologyNumberCard
                title="Expression"
                subtitle="Name Destiny (All Letters)"
                pair={payload.expression_number}
              />
              <NumerologyNumberCard
                title="Soul Urge"
                subtitle="Inner Motivation (Vowels)"
                pair={payload.soul_urge}
              />
              <NumerologyNumberCard
                title="Personality"
                subtitle="Outer Impression (Consonants)"
                pair={payload.personality_number}
              />
            </div>
          </section>

          {/* Target Date Personal Cycles */}
          <section aria-label="Personal Cycle Numbers" className="space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
                Target Date Ephemeral Cycles
              </h2>
              <span className="font-mono text-[12px] text-[#5C5449] tabular-nums">
                Evaluated for {payload.target_date}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <NumerologyNumberCard
                title="Personal Year"
                subtitle="Birth Day/Month + Target Year"
                pair={payload.personal_year}
              />
              <NumerologyNumberCard
                title="Personal Month"
                subtitle="Personal Year + Target Month"
                pair={payload.personal_month}
              />
              <NumerologyNumberCard
                title="Personal Day"
                subtitle="Personal Month + Target Day"
                pair={payload.personal_day}
              />
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
