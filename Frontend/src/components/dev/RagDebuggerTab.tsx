"use client";

import { useState } from "react";
import { searchDevRag } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import {
  ASTRO_DOMAIN_OPTIONS,
  ASTRO_SYSTEM_OPTIONS,
  formatRrfScoreBreakdown,
} from "@/lib/dev-helpers";
import type { ApiFetchAuthContext } from "@/lib/api-client";
import type { AstroDomain, AstroSystem, RagSearchResponsePayload } from "@/types/dev";

interface RagDebuggerTabProps {
  apiAuth: ApiFetchAuthContext;
}

export function RagDebuggerTab({ apiAuth }: RagDebuggerTabProps) {
  const [query, setQuery] = useState("Jupiter in Kendra from Moon Gaja Kesari Yoga");
  const [system, setSystem] = useState<AstroSystem | "all">("all");
  const [domain, setDomain] = useState<AstroDomain | "all">("all");
  const [limit, setLimit] = useState(10);
  const [rrfK, setRrfK] = useState(60);

  const [searching, setSearching] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<RagSearchResponsePayload | null>(null);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) {
      setErrorMsg("Enter a natural-language or classical concept query.");
      return;
    }
    setSearching(true);
    setErrorMsg(null);
    try {
      const response = await searchDevRag(apiAuth, {
        query: query.trim(),
        system: system === "all" ? null : system,
        domain: domain === "all" ? null : domain,
        limit,
        rrf_k: rrfK,
      });
      setResult(response);
    } catch (err) {
      setErrorMsg(err instanceof TaravyaApiError ? err.message : "Hybrid RAG search failed.");
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="space-y-5">
      <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 space-y-4">
        <div>
          <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
            Hybrid RAG Retrieval Debugger (HNSW + TSVECTOR + RRF)
          </h2>
          <p className="text-[12px] text-[#5C5449]">
            Inspect live cosine similarity ranks, PostgreSQL lexical BM25 scores, and fused Reciprocal Rank Fusion rankings across approved rules.
          </p>
        </div>

        <form onSubmit={handleSearch} className="space-y-3">
          <div className="flex flex-col sm:flex-row gap-2.5">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g. Sade Sati Ashtakavarga bindus OR KP 10th cusp sublord career..."
              className="flex-1 border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[13px] text-[#1E1B18] rounded-[2px]"
            />
            <button
              type="submit"
              disabled={searching}
              className="border border-[#7C241D] bg-[#7C241D] px-5 py-2 text-[13px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer disabled:opacity-50 shrink-0"
            >
              {searching ? "Retrieving..." : "Run Hybrid Search"}
            </button>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <label className="space-y-1 text-[11px] text-[#5C5449]">
              <span>System Filter</span>
              <select
                value={system}
                onChange={(e) => setSystem(e.target.value as AstroSystem | "all")}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                <option value="all">All Systems</option>
                {ASTRO_SYSTEM_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-[11px] text-[#5C5449]">
              <span>Domain Filter</span>
              <select
                value={domain}
                onChange={(e) => setDomain(e.target.value as AstroDomain | "all")}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                <option value="all">All Domains</option>
                {ASTRO_DOMAIN_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-[11px] text-[#5C5449]">
              <span>Top K Results</span>
              <select
                value={limit}
                onChange={(e) => setLimit(Number(e.target.value))}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px]"
              >
                <option value={5}>5 hits</option>
                <option value={10}>10 hits</option>
                <option value={20}>20 hits</option>
              </select>
            </label>
            <label className="space-y-1 text-[11px] text-[#5C5449]">
              <span>RRF Constant (k)</span>
              <input
                type="number"
                min={1}
                max={200}
                value={rrfK}
                onChange={(e) => setRrfK(Math.max(1, Number(e.target.value) || 60))}
                className="w-full border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px]"
              />
            </label>
          </div>
        </form>
      </section>

      {errorMsg && (
        <div className="border border-[#7C241D] bg-[#FAF0EE] px-4 py-2.5 text-[13px] text-[#7C241D] rounded-[3px]">
          {errorMsg}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          {/* Pipeline Latency & Candidate Bar */}
          <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] px-4 py-3 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <div>
              <p className="font-mono text-[10px] uppercase text-[#5C5449]">Model</p>
              <p className="font-mono text-[12px] text-[#1E1B18] truncate" title={result.embedding_model}>
                {result.embedding_model}
              </p>
            </div>
            <div>
              <p className="font-mono text-[10px] uppercase text-[#5C5449]">Embed Latency</p>
              <p className="font-mono text-[12px] tabular-nums text-[#1E1B18]">
                {result.embed_latency_ms.toFixed(1)} ms
              </p>
            </div>
            <div>
              <p className="font-mono text-[10px] uppercase text-[#5C5449]">Dense HNSW</p>
              <p className="font-mono text-[12px] tabular-nums text-[#1E1B18]">
                {result.dense_candidate_count} hits · {result.dense_latency_ms.toFixed(1)} ms
              </p>
            </div>
            <div>
              <p className="font-mono text-[10px] uppercase text-[#5C5449]">Sparse TSVECTOR</p>
              <p className="font-mono text-[12px] tabular-nums text-[#1E1B18]">
                {result.sparse_candidate_count} hits · {result.sparse_latency_ms.toFixed(1)} ms
              </p>
            </div>
            <div>
              <p className="font-mono text-[10px] uppercase text-[#5C5449]">RRF k</p>
              <p className="font-mono text-[12px] tabular-nums text-[#1E1B18]">{result.rrf_k}</p>
            </div>
            <div>
              <p className="font-mono text-[10px] uppercase text-[#5C5449]">Total Pipeline</p>
              <p className="font-mono text-[12px] font-semibold tabular-nums text-[#7C241D]">
                {result.total_latency_ms.toFixed(1)} ms
              </p>
            </div>
          </section>

          {/* Ranked Hits */}
          {result.hits.length === 0 ? (
            <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-8 text-center text-[13px] text-[#5C5449]">
              No approved, indexed rules matched that query. Verify starter seed rules or approve ingested candidates first.
            </div>
          ) : (
            <div className="space-y-3">
              {result.hits.map((hit, index) => {
                const metrics = formatRrfScoreBreakdown(hit);
                return (
                  <article
                    key={hit.rule.id}
                    className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="border border-[#7C241D] bg-[#7C241D] px-2 py-0.5 font-mono text-[11px] font-medium tabular-nums text-[#FAF7F0] rounded-[2px]">
                            #{index + 1} · RRF {metrics.rrfLabel}
                          </span>
                          <span className="border border-[#9A6B26] bg-[#FAF3E3] px-2 py-0.5 font-mono text-[10px] text-[#9A6B26] rounded-[2px]">
                            {metrics.fusionChannelsLabel}
                          </span>
                          <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 font-mono text-[10px] uppercase text-[#5C5449] rounded-[2px]">
                            {hit.rule.system} · {hit.rule.domain}
                          </span>
                        </div>
                        <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                          {hit.rule.title}
                        </h3>
                        <p className="font-mono text-[11px] text-[#5C5449]">
                          {hit.rule.rule_code} · {hit.rule.source_book}
                          {hit.rule.source_reference ? ` · ${hit.rule.source_reference}` : ""}
                        </p>
                      </div>

                      <div className="flex gap-4 font-mono text-[11px] tabular-nums text-[#5C5449] border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 rounded-[2px]">
                        <div>
                          <span className="block text-[9px] uppercase">Dense Cosine</span>
                          <span className="text-[#1E1B18]">{metrics.denseLabel}</span>
                        </div>
                        <div>
                          <span className="block text-[9px] uppercase">Sparse BM25</span>
                          <span className="text-[#1E1B18]">{metrics.sparseLabel}</span>
                        </div>
                      </div>
                    </div>

                    <p className="text-[13px] text-[#1E1B18] leading-relaxed">
                      {hit.rule.effect_text}
                    </p>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
