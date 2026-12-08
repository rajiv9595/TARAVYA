"use client";

import { useCallback, useEffect, useState } from "react";
import { createDevRule, fetchDevRules, patchDevRule } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import {
  ASTRO_DOMAIN_OPTIONS,
  ASTRO_SYSTEM_OPTIONS,
  RULE_STATUS_OPTIONS,
  buildRulesQueryString,
  getRuleStatusBadgeStyle,
  validateConditionJsonText,
} from "@/lib/dev-helpers";
import type { ApiFetchAuthContext } from "@/lib/api-client";
import type {
  AstroDomain,
  AstroSystem,
  AstrologicalRulePayload,
  RuleStatus,
  RuleSummaryCountsPayload,
} from "@/types/dev";

interface RuleVaultTabProps {
  apiAuth: ApiFetchAuthContext;
  refreshSignal: number;
  onSummaryChange: (summary: RuleSummaryCountsPayload) => void;
}

const PAGE_LIMIT = 25;

export function RuleVaultTab({
  apiAuth,
  refreshSignal,
  onSummaryChange,
}: RuleVaultTabProps) {
  const [rules, setRules] = useState<AstrologicalRulePayload[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [actionRuleId, setActionRuleId] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState<RuleStatus | "all">("all");
  const [systemFilter, setSystemFilter] = useState<AstroSystem | "all">("all");
  const [domainFilter, setDomainFilter] = useState<AstroDomain | "all">("all");
  const [searchInput, setSearchInput] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");

  // Create Rule drawer state
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newCode, setNewCode] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newSystem, setNewSystem] = useState<AstroSystem>("vedic");
  const [newDomain, setNewDomain] = useState<AstroDomain>("career");
  const [newBook, setNewBook] = useState("");
  const [newRef, setNewRef] = useState("");
  const [newConfidence, setNewConfidence] = useState("0.90");
  const [newStatus, setNewStatus] = useState<RuleStatus>("approved");
  const [newCondText, setNewCondText] = useState('{\n  "planets": [],\n  "houses": []\n}');
  const [newEffect, setNewEffect] = useState("");
  const [creating, setCreating] = useState(false);

  // Inline Edit Rule state
  const [editingRuleId, setEditingRuleId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editSystem, setEditSystem] = useState<AstroSystem>("vedic");
  const [editDomain, setEditDomain] = useState<AstroDomain>("general");
  const [editBook, setEditBook] = useState("");
  const [editRef, setEditRef] = useState("");
  const [editConfidence, setEditConfidence] = useState("0.85");
  const [editCondText, setEditCondText] = useState("{}");
  const [editEffect, setEditEffect] = useState("");

  const rulesQueryString = buildRulesQueryString({
    status: statusFilter,
    system: systemFilter,
    domain: domainFilter,
    search: appliedSearch,
    limit: PAGE_LIMIT,
    offset,
  });

  const loadRules = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await fetchDevRules(apiAuth, rulesQueryString);
      setRules(data.items);
      setTotal(data.total);
      onSummaryChange(data.summary);
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError ? err.message : "Failed to load rules from vault.",
      );
    } finally {
      setLoading(false);
    }
  }, [apiAuth, onSummaryChange, rulesQueryString]);

  useEffect(() => {
    let active = true;
    fetchDevRules(apiAuth, rulesQueryString)
      .then((data) => {
        if (active) {
          setRules(data.items);
          setTotal(data.total);
          onSummaryChange(data.summary);
          setErrorMsg(null);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setErrorMsg(
            err instanceof TaravyaApiError ? err.message : "Failed to load rules from vault.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [apiAuth, onSummaryChange, rulesQueryString, refreshSignal]);

  const handleStartEdit = (rule: AstrologicalRulePayload) => {
    setEditingRuleId(rule.id);
    setEditTitle(rule.title);
    setEditSystem(rule.system);
    setEditDomain(rule.domain);
    setEditBook(rule.source_book);
    setEditRef(rule.source_reference);
    setEditConfidence(rule.confidence.toFixed(2));
    setEditCondText(JSON.stringify(rule.condition_json, null, 2));
    setEditEffect(rule.effect_text);
    setErrorMsg(null);
  };

  const handleModerate = async (ruleId: string, nextStatus: RuleStatus) => {
    setActionRuleId(ruleId);
    setErrorMsg(null);
    try {
      await patchDevRule(apiAuth, ruleId, { status: nextStatus });
      await loadRules();
    } catch (err) {
      setErrorMsg(
        err instanceof TaravyaApiError ? err.message : "Failed to update rule moderation state.",
      );
    } finally {
      setActionRuleId(null);
    }
  };

  const handleSaveEdit = async (ruleId: string, approveImmediately: boolean) => {
    const condCheck = validateConditionJsonText(editCondText);
    if (!condCheck.ok) {
      setErrorMsg(condCheck.error);
      return;
    }
    const conf = Number.parseFloat(editConfidence);
    if (!Number.isFinite(conf) || conf < 0 || conf > 1) {
      setErrorMsg("Confidence must be a number between 0.00 and 1.00.");
      return;
    }
    setActionRuleId(ruleId);
    setErrorMsg(null);
    try {
      await patchDevRule(apiAuth, ruleId, {
        title: editTitle.trim(),
        system: editSystem,
        domain: editDomain,
        source_book: editBook.trim(),
        source_reference: editRef.trim(),
        confidence: conf,
        condition_json: condCheck.value,
        effect_text: editEffect.trim(),
        ...(approveImmediately ? { status: "approved" as const } : {}),
      });
      setEditingRuleId(null);
      await loadRules();
    } catch (err) {
      setErrorMsg(err instanceof TaravyaApiError ? err.message : "Failed to save rule updates.");
    } finally {
      setActionRuleId(null);
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    const condCheck = validateConditionJsonText(newCondText);
    if (!condCheck.ok) {
      setErrorMsg(condCheck.error);
      return;
    }
    const conf = Number.parseFloat(newConfidence);
    if (!Number.isFinite(conf) || conf < 0 || conf > 1) {
      setErrorMsg("Confidence must be between 0.00 and 1.00.");
      return;
    }
    setCreating(true);
    setErrorMsg(null);
    try {
      await createDevRule(apiAuth, {
        rule_code: newCode.trim(),
        title: newTitle.trim(),
        system: newSystem,
        domain: newDomain,
        source_book: newBook.trim(),
        source_reference: newRef.trim(),
        confidence: conf,
        status: newStatus,
        condition_json: condCheck.value,
        effect_text: newEffect.trim(),
      });
      setNewCode("");
      setNewTitle("");
      setNewRef("");
      setNewEffect("");
      setShowCreateForm(false);
      setOffset(0);
      await loadRules();
    } catch (err) {
      setErrorMsg(err instanceof TaravyaApiError ? err.message : "Failed to create rule.");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Filter & Action Toolbar */}
      <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
              Atomic Rule Vault &amp; Curation Queue
            </h2>
            <p className="text-[12px] text-[#5C5449]">
              Approving a rule automatically computes and indexes its normalized 768-dim vector in PostgreSQL.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void loadRules()}
              disabled={loading}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer disabled:opacity-50"
            >
              {loading ? "Refreshing..." : "Refresh Vault"}
            </button>
            <button
              type="button"
              onClick={() => setShowCreateForm((prev) => !prev)}
              className="border border-[#7C241D] bg-[#7C241D] px-3.5 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
            >
              {showCreateForm ? "Close New Rule" : "+ Manual Rule"}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 pt-1">
          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as RuleStatus | "all");
              setOffset(0);
            }}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
          >
            <option value="all">All Statuses</option>
            {RULE_STATUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by system"
            value={systemFilter}
            onChange={(e) => {
              setSystemFilter(e.target.value as AstroSystem | "all");
              setOffset(0);
            }}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
          >
            <option value="all">All Systems</option>
            {ASTRO_SYSTEM_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by domain"
            value={domainFilter}
            onChange={(e) => {
              setDomainFilter(e.target.value as AstroDomain | "all");
              setOffset(0);
            }}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
          >
            <option value="all">All Domains</option>
            {ASTRO_DOMAIN_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              setOffset(0);
              setAppliedSearch(searchInput);
            }}
            className="flex gap-2"
          >
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Filter code, title, or source..."
              className="flex-1 min-w-0 border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
            />
            <button
              type="submit"
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
            >
              Find
            </button>
          </form>
        </div>
      </section>

      {errorMsg && (
        <div className="border border-[#7C241D] bg-[#FAF0EE] px-4 py-2.5 text-[13px] text-[#7C241D] rounded-[3px]">
          {errorMsg}
        </div>
      )}

      {/* Manual Rule Creation Drawer */}
      {showCreateForm && (
        <form
          onSubmit={handleCreateRule}
          className="border border-[#9A6B26] bg-[#FAF7F0] rounded-[3px] p-5 space-y-4"
        >
          <p className="font-mono text-[11px] uppercase tracking-[0.1em] text-[#9A6B26]">
            Author Atomic Rule
          </p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Unique Rule Code *</span>
              <input
                required
                value={newCode}
                onChange={(e) => setNewCode(e.target.value)}
                placeholder="vedic_custom_yoga_01"
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px]"
              />
            </label>
            <label className="space-y-1 text-[12px] text-[#5C5449] md:col-span-2">
              <span>Rule Title *</span>
              <input
                required
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="Descriptive classical principle heading"
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>System</span>
              <select
                value={newSystem}
                onChange={(e) => setNewSystem(e.target.value as AstroSystem)}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                {ASTRO_SYSTEM_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Domain</span>
              <select
                value={newDomain}
                onChange={(e) => setNewDomain(e.target.value as AstroDomain)}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                {ASTRO_DOMAIN_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Confidence (0-1)</span>
              <input
                type="number"
                step="0.01"
                min="0"
                max="1"
                value={newConfidence}
                onChange={(e) => setNewConfidence(e.target.value)}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px]"
              />
            </label>
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Initial Status</span>
              <select
                value={newStatus}
                onChange={(e) => setNewStatus(e.target.value as RuleStatus)}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                {RULE_STATUS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Source Book / Treatise *</span>
              <input
                required
                value={newBook}
                onChange={(e) => setNewBook(e.target.value)}
                placeholder="e.g. Brihat Parashara Hora Shastra"
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              />
            </label>
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Chapter / Verse Reference</span>
              <input
                value={newRef}
                onChange={(e) => setNewRef(e.target.value)}
                placeholder="e.g. Ch. 36 · Sloka 1-4"
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Condition JSON Schema</span>
              <textarea
                rows={4}
                value={newCondText}
                onChange={(e) => setNewCondText(e.target.value)}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] p-2.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px]"
              />
            </label>
            <label className="space-y-1 text-[12px] text-[#5C5449]">
              <span>Classical Effect / Interpretation *</span>
              <textarea
                required
                rows={4}
                value={newEffect}
                onChange={(e) => setNewEffect(e.target.value)}
                placeholder="Authoritative effect statement and classical cancellations..."
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] p-2.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              />
            </label>
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreateForm(false)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] text-[#5C5449] rounded-[2px] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={creating}
              className="border border-[#7C241D] bg-[#7C241D] px-4 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer disabled:opacity-50"
            >
              {creating ? "Saving & Indexing..." : "Save Rule"}
            </button>
          </div>
        </form>
      )}

      {/* Rules Ledger */}
      <div className="space-y-3">
        {rules.length === 0 && !loading ? (
          <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-8 text-center text-[13px] text-[#5C5449]">
            No rules match the current filters. Adjust filters, seed starter rules, or submit a source in Ingestion.
          </div>
        ) : (
          rules.map((rule) => {
            const statusStyle = getRuleStatusBadgeStyle(rule.status);
            const isEditing = editingRuleId === rule.id;
            const isBusy = actionRuleId === rule.id;

            return (
              <article
                key={rule.id}
                className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`border px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.06em] rounded-[2px] ${statusStyle.className}`}
                      >
                        {statusStyle.label}
                      </span>
                      <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 font-mono text-[10px] uppercase text-[#5C5449] rounded-[2px]">
                        {rule.system} · {rule.domain}
                      </span>
                      <span
                        className={`border px-2 py-0.5 font-mono text-[10px] rounded-[2px] ${
                          rule.has_embedding
                            ? "border-[#2D6A4F] bg-[#EDF5F0] text-[#2D6A4F]"
                            : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449]"
                        }`}
                      >
                        {rule.has_embedding
                          ? `VECTOR INDEXED (${rule.embedding_model ?? "768d"})`
                          : "UNINDEXED"}
                      </span>
                      <span className="font-mono text-[11px] tabular-nums text-[#5C5449]">
                        conf {rule.confidence.toFixed(2)}
                      </span>
                    </div>
                    <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                      {rule.title}
                    </h3>
                    <p className="font-mono text-[11px] text-[#5C5449]">
                      {rule.rule_code} · {rule.source_book}
                      {rule.source_reference ? ` · ${rule.source_reference}` : ""}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {rule.status !== "approved" && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleModerate(rule.id, "approved")}
                        className="border border-[#2D6A4F] bg-[#2D6A4F] px-3 py-1 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:opacity-90 cursor-pointer disabled:opacity-50"
                      >
                        {isBusy ? "Indexing..." : "Approve & Embed"}
                      </button>
                    )}
                    {rule.status !== "rejected" && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleModerate(rule.id, "rejected")}
                        className="border border-[#7C241D] bg-[#FAF0EE] px-2.5 py-1 text-[12px] text-[#7C241D] rounded-[2px] hover:bg-[#F5E1DD] cursor-pointer disabled:opacity-50"
                      >
                        Reject
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        isEditing ? setEditingRuleId(null) : handleStartEdit(rule)
                      }
                      className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 text-[12px] text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
                    >
                      {isEditing ? "Cancel Edit" : "Edit"}
                    </button>
                  </div>
                </div>

                {!isEditing ? (
                  <div className="space-y-2">
                    <p className="text-[13px] text-[#1E1B18] leading-relaxed">
                      {rule.effect_text}
                    </p>
                    <details className="text-[12px] text-[#5C5449]">
                      <summary className="cursor-pointer font-mono text-[11px] text-[#9A6B26] select-none">
                        Inspect condition JSON
                      </summary>
                      <pre className="mt-2 border border-[#D8CFC0] bg-[#F5F0E6] p-2.5 font-mono text-[11px] text-[#1E1B18] overflow-x-auto rounded-[2px]">
                        {JSON.stringify(rule.condition_json, null, 2)}
                      </pre>
                    </details>
                  </div>
                ) : (
                  <div className="border-t border-[#D8CFC0] pt-3 space-y-3">
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                      <label className="space-y-1 text-[12px] text-[#5C5449] md:col-span-2">
                        <span>Title</span>
                        <input
                          value={editTitle}
                          onChange={(e) => setEditTitle(e.target.value)}
                          className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
                        />
                      </label>
                      <label className="space-y-1 text-[12px] text-[#5C5449]">
                        <span>Confidence (0-1)</span>
                        <input
                          type="number"
                          step="0.01"
                          min="0"
                          max="1"
                          value={editConfidence}
                          onChange={(e) => setEditConfidence(e.target.value)}
                          className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px]"
                        />
                      </label>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                      <select
                        value={editSystem}
                        onChange={(e) => setEditSystem(e.target.value as AstroSystem)}
                        className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
                      >
                        {ASTRO_SYSTEM_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                      <select
                        value={editDomain}
                        onChange={(e) => setEditDomain(e.target.value as AstroDomain)}
                        className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
                      >
                        {ASTRO_DOMAIN_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                      <input
                        value={editBook}
                        onChange={(e) => setEditBook(e.target.value)}
                        placeholder="Source book"
                        className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
                      />
                      <input
                        value={editRef}
                        onChange={(e) => setEditRef(e.target.value)}
                        placeholder="Chapter / Verse"
                        className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
                      />
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <textarea
                        rows={4}
                        value={editCondText}
                        onChange={(e) => setEditCondText(e.target.value)}
                        className="w-full border border-[#D8CFC0] bg-[#F5F0E6] p-2 font-mono text-[11px] text-[#1E1B18] rounded-[2px]"
                      />
                      <textarea
                        rows={4}
                        value={editEffect}
                        onChange={(e) => setEditEffect(e.target.value)}
                        className="w-full border border-[#D8CFC0] bg-[#F5F0E6] p-2 text-[12px] text-[#1E1B18] rounded-[2px]"
                      />
                    </div>
                    <div className="flex flex-wrap justify-end gap-2">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleSaveEdit(rule.id, false)}
                        className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] cursor-pointer"
                      >
                        Save Edits
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleSaveEdit(rule.id, true)}
                        className="border border-[#2D6A4F] bg-[#2D6A4F] px-3.5 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:opacity-90 cursor-pointer"
                      >
                        Save, Approve &amp; Re-Embed
                      </button>
                    </div>
                  </div>
                )}
              </article>
            );
          })
        )}
      </div>

      {/* Pagination Footer */}
      {total > PAGE_LIMIT && (
        <div className="flex items-center justify-between border border-[#D8CFC0] bg-[#FAF7F0] px-4 py-2.5 rounded-[3px] text-[12px] text-[#5C5449]">
          <span className="font-mono tabular-nums">
            Showing {offset + 1}–{Math.min(offset + rules.length, total)} of {total}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={offset === 0 || loading}
              onClick={() => setOffset(Math.max(0, offset - PAGE_LIMIT))}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 rounded-[2px] disabled:opacity-40 cursor-pointer"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={offset + PAGE_LIMIT >= total || loading}
              onClick={() => setOffset(offset + PAGE_LIMIT)}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 rounded-[2px] disabled:opacity-40 cursor-pointer"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
