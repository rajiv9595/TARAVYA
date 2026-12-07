"use client";

import type { ReactNode } from "react";
import type { SystemErrorBannerState } from "@/hooks/useSystemChartCache";
import type { ProfileResponse } from "@/types/taravya";

interface NoActiveProfileCardProps {
  systemTitle: string;
  description: string;
  onOpenNewProfileDrawer: () => void;
  onSelectProfilesTab: () => void;
}

export function NoActiveProfileCard({
  systemTitle,
  description,
  onOpenNewProfileDrawer,
  onSelectProfilesTab,
}: NoActiveProfileCardProps) {
  return (
    <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-6 space-y-4">
      <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-[#9A6B26]">
        {systemTitle} · No Active Native
      </p>
      <h1 className="font-serif text-[22px] font-semibold text-[#1E1B18]">
        Select or Record a Birth Profile First
      </h1>
      <p className="text-[13px] text-[#5C5449] max-w-xl leading-relaxed">{description}</p>
      <div className="flex flex-wrap gap-3 pt-1">
        <button
          type="button"
          onClick={onOpenNewProfileDrawer}
          className="border border-[#7C241D] bg-[#7C241D] px-4 py-2 text-[13px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
        >
          + New Birth Profile
        </button>
        <button
          type="button"
          onClick={onSelectProfilesTab}
          className="border border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2 text-[13px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
        >
          Browse Birth Profiles Registry
        </button>
      </div>
    </section>
  );
}

interface SystemLedgerHeaderProps {
  eyebrow: string;
  profile: ProfileResponse;
  engineVersion?: string;
  cacheBadgeLabel: string;
  accentReadout?: string | null;
  isFetching: boolean;
  onRefresh: () => void;
  rulesExpanded?: boolean;
  onToggleRules?: () => void;
  rulesButtonLabel?: string;
  children?: ReactNode;
}

export function SystemLedgerHeader({
  eyebrow,
  profile,
  engineVersion,
  cacheBadgeLabel,
  accentReadout,
  isFetching,
  onRefresh,
  rulesExpanded,
  onToggleRules,
  rulesButtonLabel = "Rules",
  children,
}: SystemLedgerHeaderProps) {
  return (
    <header className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#D8CFC0] pb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
              {eyebrow}
            </span>
            {engineVersion && (
              <span className="font-mono text-[10px] text-[#5C5449] border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] tabular-nums">
                Engine v{engineVersion}
              </span>
            )}
            <span className="font-mono text-[10px] text-[#5C5449] border border-[#D8CFC0] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px]">
              {cacheBadgeLabel}
            </span>
            {accentReadout && (
              <span className="font-mono text-[10px] text-[#7C241D] border border-[#7C241D]/30 bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] tabular-nums">
                {accentReadout}
              </span>
            )}
          </div>
          <h1 className="mt-1 font-serif text-[21px] font-semibold text-[#1E1B18]">
            {profile.name}
          </h1>
          <p className="font-mono text-[11px] text-[#5C5449] tabular-nums">
            {profile.birth_date} · {profile.birth_time} · {profile.iana_timezone}
            {profile.place_name ? ` · ${profile.place_name}` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {onToggleRules && (
            <button
              type="button"
              onClick={onToggleRules}
              aria-expanded={Boolean(rulesExpanded)}
              className={`border px-3 py-1.5 text-[12px] font-medium rounded-[2px] cursor-pointer ${
                rulesExpanded
                  ? "border-[#9A6B26] bg-[#F5F0E6] text-[#1E1B18]"
                  : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449] hover:border-[#7C241D] hover:text-[#1E1B18]"
              }`}
            >
              {rulesExpanded ? `Hide ${rulesButtonLabel}` : rulesButtonLabel}
            </button>
          )}
          <button
            type="button"
            onClick={onRefresh}
            disabled={isFetching}
            className="border border-[#7C241D] bg-[#FAF7F0] px-3 py-1.5 text-[12px] font-medium text-[#7C241D] rounded-[2px] hover:bg-[#7C241D] hover:text-[#FAF7F0] disabled:opacity-50 cursor-pointer"
          >
            {isFetching ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </div>

      {children}
    </header>
  );
}

interface SystemErrorBannerProps {
  error: SystemErrorBannerState;
  onRetry: () => void;
}

export function SystemErrorBanner({ error, onRetry }: SystemErrorBannerProps) {
  return (
    <div
      role="alert"
      className="border border-[#7C241D] bg-[#FAF7F0] rounded-[3px] p-4 flex flex-wrap items-center justify-between gap-3"
    >
      <div className="space-y-0.5">
        <div className="font-mono text-[11px] uppercase tracking-[0.08em] text-[#7C241D]">
          Backend Error · {error.code}
        </div>
        <p className="text-[13px] text-[#1E1B18]">{error.message}</p>
        {error.correlationId && (
          <p className="font-mono text-[11px] text-[#5C5449]">
            correlation_id: {error.correlationId}
          </p>
        )}
      </div>
      <button
        type="button"
        onClick={onRetry}
        className="border border-[#7C241D] bg-[#7C241D] px-3 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
      >
        Retry Calculation
      </button>
    </div>
  );
}

export function SystemLoadingPanel({ label, detail }: { label: string; detail: string }) {
  return (
    <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-8 text-center space-y-2">
      <div className="font-mono text-[12px] uppercase tracking-[0.1em] text-[#9A6B26]">
        {label}
      </div>
      <p className="text-[13px] text-[#5C5449]">{detail}</p>
    </div>
  );
}
