"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { IngestionTab } from "@/components/dev/IngestionTab";
import { PracticeVaultTab } from "@/components/dev/PracticeVaultTab";
import { RagDebuggerTab } from "@/components/dev/RagDebuggerTab";
import { RuleVaultTab } from "@/components/dev/RuleVaultTab";
import { checkDevAccess } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import type { DevAccessResponsePayload, RuleSummaryCountsPayload } from "@/types/dev";

type DevTabId = "vault" | "ingest" | "rag" | "practice";

export function DevGatewayClient() {
  const router = useRouter();
  const { status, user, apiAuth, logout } = useAuth();

  const [activeTab, setActiveTab] = useState<DevTabId>("vault");
  const [accessState, setAccessState] = useState<
    | { kind: "checking" }
    | { kind: "authorized"; details: DevAccessResponsePayload }
    | { kind: "forbidden"; message: string }
    | { kind: "error"; message: string }
  >({ kind: "checking" });

  const [vaultRefreshSignal, setVaultRefreshSignal] = useState(0);
  const [summary, setSummary] = useState<RuleSummaryCountsPayload>({
    total: 0,
    approved: 0,
    pending_review: 0,
    rejected: 0,
    indexed_approved: 0,
  });

  useEffect(() => {
    if (status === "unauthenticated") {
      router.replace("/login");
    }
  }, [router, status]);

  useEffect(() => {
    if (status !== "authenticated") {
      return;
    }
    let active = true;
    checkDevAccess(apiAuth)
      .then((details) => {
        if (active) {
          setAccessState({ kind: "authorized", details });
        }
      })
      .catch((err: unknown) => {
        if (!active) {
          return;
        }
        if (err instanceof TaravyaApiError && err.status === 403) {
          setAccessState({
            kind: "forbidden",
            message:
              err.message ||
              "Developer authorization is required to open the TARAVYA Knowledge Gateway.",
          });
          return;
        }
        setAccessState({
          kind: "error",
          message:
            err instanceof TaravyaApiError
              ? err.message
              : "Unable to verify developer gateway permissions.",
        });
      });
    return () => {
      active = false;
    };
  }, [apiAuth, status]);

  const handleRulesChanged = useCallback(() => {
    setVaultRefreshSignal((prev) => prev + 1);
  }, []);

  if (status === "loading" || (status === "authenticated" && accessState.kind === "checking")) {
    return (
      <div className="min-h-screen bg-[#F5F0E6] text-[#5C5449] flex items-center justify-center font-mono text-[13px]">
        Verifying Developer Knowledge Gateway credentials...
      </div>
    );
  }

  if (status === "unauthenticated") {
    return null;
  }

  if (accessState.kind === "forbidden" || accessState.kind === "error") {
    return (
      <div className="min-h-screen bg-[#F5F0E6] text-[#1E1B18] flex items-center justify-center p-6">
        <div className="max-w-md w-full border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-6 space-y-4">
          <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-[#7C241D]">
            {accessState.kind === "forbidden" ? "403 · Access Restricted" : "Gateway Unavailable"}
          </p>
          <h1 className="font-serif text-[22px] font-semibold text-[#1E1B18]">
            Developer Gateway Protected
          </h1>
          <p className="text-[13px] text-[#5C5449] leading-relaxed">{accessState.message}</p>
          <div className="flex flex-wrap gap-3 pt-1">
            <Link
              href="/workspace"
              className="border border-[#7C241D] bg-[#7C241D] px-4 py-2 text-[13px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17]"
            >
              Return to Workspace
            </Link>
            <button
              type="button"
              onClick={() => void logout()}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2 text-[13px] text-[#5C5449] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
            >
              Sign Out
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (accessState.kind !== "authorized") {
    return null;
  }

  const tabs: readonly { id: DevTabId; label: string }[] = [
    { id: "vault", label: `Knowledge Vault (${summary.total})` },
    { id: "ingest", label: "Source Ingestion" },
    { id: "rag", label: "Hybrid RAG Debugger" },
    { id: "practice", label: "Practice Vault" },
  ];

  return (
    <div className="min-h-screen bg-[#F5F0E6] text-[#1E1B18] flex flex-col">
      <header className="border-b border-[#D8CFC0] bg-[#FAF7F0] px-6 py-3 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#9A6B26]">
              TARAVYA · AI Phase 1 Developer Gateway
            </p>
            <h1 className="font-serif text-[20px] font-semibold tracking-tight text-[#1E1B18]">
              pgvector Knowledge Vault &amp; Hybrid RAG
            </h1>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <span className="border border-[#2D6A4F] bg-[#EDF5F0] px-2.5 py-1 font-mono text-[11px] text-[#2D6A4F] rounded-[2px]">
            {accessState.details.email} ({accessState.details.auth_reason === "developer_role" ? "developer role" : "allowlisted"})
          </span>
          <Link
            href="/workspace"
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px] hover:border-[#7C241D]"
          >
            User Workspace
          </Link>
          <button
            type="button"
            onClick={() => void logout()}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] text-[#5C5449] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
          >
            {user?.email ? "Sign Out" : "Reset"}
          </button>
        </div>
      </header>

      <div className="max-w-6xl w-full mx-auto px-6 py-6 space-y-5 flex-1">
        {/* Vault Metrics Bar */}
        <section className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3">
            <p className="font-mono text-[10px] uppercase text-[#5C5449]">Total Rules</p>
            <p className="font-mono text-[20px] font-semibold tabular-nums text-[#1E1B18]">
              {summary.total}
            </p>
          </div>
          <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3">
            <p className="font-mono text-[10px] uppercase text-[#2D6A4F]">Approved</p>
            <p className="font-mono text-[20px] font-semibold tabular-nums text-[#2D6A4F]">
              {summary.approved}
            </p>
          </div>
          <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3">
            <p className="font-mono text-[10px] uppercase text-[#2D6A4F]">Indexed Vectors</p>
            <p className="font-mono text-[20px] font-semibold tabular-nums text-[#2D6A4F]">
              {summary.indexed_approved}
            </p>
          </div>
          <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3">
            <p className="font-mono text-[10px] uppercase text-[#9A6B26]">Pending Review</p>
            <p className="font-mono text-[20px] font-semibold tabular-nums text-[#9A6B26]">
              {summary.pending_review}
            </p>
          </div>
          <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-3">
            <p className="font-mono text-[10px] uppercase text-[#7C241D]">Rejected</p>
            <p className="font-mono text-[20px] font-semibold tabular-nums text-[#7C241D]">
              {summary.rejected}
            </p>
          </div>
        </section>

        {/* Sub-navigation Tabs */}
        <nav className="flex flex-wrap gap-2 border-b border-[#D8CFC0] pb-3">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`px-4 py-2 text-[13px] font-medium rounded-[2px] border cursor-pointer ${
                activeTab === tab.id
                  ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
                  : "border-[#D8CFC0] bg-[#FAF7F0] text-[#5C5449] hover:text-[#1E1B18] hover:border-[#7C241D]"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>

        {/* Active Panel */}
        {activeTab === "vault" && (
          <RuleVaultTab
            apiAuth={apiAuth}
            refreshSignal={vaultRefreshSignal}
            onSummaryChange={setSummary}
          />
        )}
        {activeTab === "ingest" && (
          <IngestionTab apiAuth={apiAuth} onRulesChanged={handleRulesChanged} />
        )}
        {activeTab === "rag" && <RagDebuggerTab apiAuth={apiAuth} />}
        {activeTab === "practice" && <PracticeVaultTab apiAuth={apiAuth} />}
      </div>
    </div>
  );
}
