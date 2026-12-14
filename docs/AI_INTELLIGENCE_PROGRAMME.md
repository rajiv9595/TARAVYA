# TARAVYA — AI Intelligence Programme (working roadmap)

**North star:** Build a trustworthy, worldwide, production-ready AI astrologer with an accurate deterministic Jyotish calculation engine, natural adaptive conversations, a modular agentic reasoning layer, and a continually curated, reviewable knowledge system. Users should receive relevant, fact-grounded interpretations rather than repetitive templates or unsupported certainty.

This is a **delivery programme**, not a claim that statistical/astrological predictions have scientifically demonstrated reliability. The deterministic engine provides verifiable calculations; astrological interpretations must be labeled appropriately.

## Non-negotiable design principles

1. **Calculation lock:** Swiss Ephemeris, chart/divisional chart math, verified dashas, house lords, and transits come from the engine or approved deterministic calculators, never improvised by an LLM.
2. **Adaptive complexity:** Direct chart facts need no model; focused questions invoke only necessary skills; comprehensive consultations use multi-system specialists and a synthesis verifier.
3. **Evidence and provenance:** RAG results carry rule identifiers, original-source references, editions/pages when available, conflicting-rule notes, and date/version metadata.
4. **Source governance:** Books/PDFs, traditional texts, case studies, websites, and social media enter a quarantined ingestion and human-review pipeline. Licensed/permissioned sources only; never treat unverified social posts as authoritative rules.
5. **Cost-aware routing:** Minimize external tokens and latency; preserve low-cost models and deterministic shortcuts. Fall back when quotas, degraded functions or timeouts occur; log only safe metadata, not private prompts or keys.
6. **Privacy and consent:** User consultations are private. No case-study harvesting, model training or developer access to identifiable user data without explicit informed consent and an auditable access policy.
7. **Honesty:** Distinguish verified astrological *facts* (computed chart positions) from interpretive traditions; never promise a particular life event or timing as certain.

## Sprint 1 continuity checkpoint — 2026-12-13

- [x] User ran the isolated PR #9 provider-chain smoke in a temporary clone:
  **simulated Gemini 429 -> real NVIDIA Lightning** succeeded in both JSON
  (4.6s) and text (1.5s). Two real NVIDIA requests; no live Gemini call.
- [x] Added a bounded synthetic **full LangGraph Council** live probe in
  Backend/scripts/smoke_live_council.py, with an offline HTTP-mocked regression
  test and docs/AI_LIVE_COUNCIL_VALIDATION_RUNBOOK.md. The runner exercises
  intent routing, empty/mock RAG, focused Parashari specialist, answer judge,
  symbolic verifier, winning-model tracking and zero-call direct FactPack lookup.
  It prevents storage access, simulates Gemini 429, permits only real NVIDIA
  Lightning traffic, caps requests/tokens and prints sanitized metrics.
- [x] Diagnostic code CI green: GitHub Actions `49078174506` passed at commit `8e45c8b785890d9208008ef178bcd72586b0483c` (backend lint/type/unit/integration and client checks).
- [x] User ran a complete isolated synthetic live Council with `--reasoning-budget 512` and locally held NVIDIA key: **all 11 gates PASS**, exit code 0; 3 simulated Gemini 429s, 3 real NVIDIA requests (router JSON, Parashari JSON, judge text), 22.0s consultation, symbolic verifier passed and direct chart-fact shortcut required no provider calls. This is not a test of live database RAG or real chart computation.
- [ ] Conduct answer-quality benchmark and controlled staging consultation API
  tests, including nonempty source retrieval, real chart computation, concurrency,
  error handling, latency and rollback.
- [ ] Explicit release approval. Keep PR #9 **draft/unmerged** and production
  configuration unchanged until release gates pass.

## Sprint 1 diagnostic checkpoint — second live Council run (2026-12-13)

- [x] Initial real-model Council attempt: simulated Gemini 429 recovered at router
  but specialist NVIDIA JSON call timed out after 30 seconds.
- [x] Second real-model Council attempt: router fallback succeeded in 5.5s;
  NVIDIA specialist returned HTTP 200 in 15.6s but the completion was rejected
  with `FALLBACK_LLM_INVALID_PAYLOAD`. Two real NVIDIA JSON calls, no text
  generation, no judge or verifier run. **Full Council live gate remains FAIL.**
- [x] Added sanitized completion-envelope metadata to distinguish HTTP 200 with
  null/empty content, reasoning-only output, length-limited output or absent
  choices. Logs carry only status codes, bounded shape flags and character/token
  counts; never raw prompt, answer or reasoning text.
- [x] Added optional `--reasoning-budget 512` **diagnostic-only** switch:
  official NVIDIA Lightning docs state reasoning shares the total `max_tokens`
  limit. This tests whether a bounded thinking trace leaves room for final JSON
  and prose; production provider behavior is not changed.
- [x] Diagnostic CI passed at the code head (`49078174506`); isolated synthetic full-Council probe with `--reasoning-budget 512` passed all 11 checks.
- [ ] Next: evaluate actual model-generated answer quality and evidence provenance, nonempty RAG/engine integration on staging, failure handling, latency/concurrency/cost, and rollback before merging PR #9.

## Sprint 1 checkpoint — full live synthetic Council PASS (2026-12-13)

**User-observed exact diagnostic results:** `uv run python -m scripts.smoke_live_council --confirm-live --reasoning-budget 512` in an isolated PR checkout completed with **exit code 0**. All 11 quality/integration gates reported PASS:
`career_intent`, `focused_specialist`, `substantive_answer`,
`verifier_passed`, `winning_model_lightning`, `provider_failover`,
`rag_stage_executed_without_storage`, `direct_fact_from_engine_data`,
`direct_fact_zero_provider_calls`, `nvidia_request_budget`, and
`within_consultation_timeout`.

- Live NVIDIA Lightning routing JSON: HTTP 200 in **4.5s**, 53 content chars.
- Live NVIDIA Lightning Parashari specialist JSON: HTTP 200 in **7.2s**, 1,660 content chars.
- Live NVIDIA Lightning judge text: HTTP 200 in **10.3s**, 2,422 content chars.
- Consultation: **22.0s**, exactly **3** simulated Gemini HTTP 429s, **3** real NVIDIA requests (**2 JSON, 1 text**), **0** NVIDIA timeouts, **4** mock RAG searches, 1 verifier pass with 6.5ms symbolic verification stage, 0-model direct chart-fact shortcut.
- Test fixtures are synthetic; DB/Redis and real RAG source retrieval not exercised. A passing symbolic verifier on one model output does **not** prove interpretation truthfulness, comprehensive chart factuality, production latency SLOs, or quality in multiple consultations.
- The successful response is consistent with (but alone does not prove) the theory that bounding the NVIDIA model's reasoning budget prevents empty/invalid final content. **The 512-token reasoning budget is injected in the test gateway only**; production model adapter and Render environment have not been changed.
- **Next technical priority:** build staging quality and performance evaluation, and determine production-safe provider settings before deployment. Keep PR #9 draft/unmerged and seek explicit release approval.

## Sprint 1 reliability implementation checkpoint — 2026-12-13

**Original agreed next action:** model reliability & quota management, then
consultation budgets, then intelligence/performance benchmarking and staging.
Do not silently replace this sequence with a new benchmark count or roadmap.

- [x] Synthetic real-NVIDIA full Council: **11/11 PASS**, 22.0s,
  `--reasoning-budget 512` passed only in the diagnostic gateway.
- [x] Added **opt-in** `fallback_llm_reasoning_budget_tokens` to the actual
  fallback provider builder and only the verified NVIDIA Lightning model.
  Default is None, preserving production behavior.
- [x] Added an **opt-in** process-local Gemini chat 429 cooldown keyed by
  model + API-key digest, bounded numeric `Retry-After`, and new mocked tests.
  Default is 0, preserving production behavior. This does **not** coordinate
  across workers or enforce project-level limits.
- [x] **GitHub Actions CI passed** on implementation head `9de92d9162e16e9d24737a6775cf2c2e77053010` (run `49085692557`): backend Ruff, mypy, unit/golden, migrations/integration and web/mobile quality jobs. New opt-in cooldown, reasoning budget and consultation budget tests were included.
- [x] Added opt-in, turn-scoped shared logical LLM-call cap and requested
  output-token reservation cap across router, specialists and judge, including
  async-concurrency tests. Defaults None preserve production behavior. **These
  do not measure actual physical provider HTTP attempts or billed tokens.**
- [x] **Operator-confirmed actual-provider live pass** (2026-12-13):
  `--confirm-live --reasoning-budget 512 --quota-cooldown 60 --mode both`
  returned valid NVIDIA Lightning JSON (3.6s) and text (2.6s);
  **one** simulated Gemini 429, second Gemini attempt skipped with
  `GEMINI_QUOTA_COOLDOWN`, **two** real NVIDIA requests and **two**
  verified serialized reasoning-budget fields. This validates the narrowly
  scoped actual provider adapter, not real Gemini quota or full production
  Council/staging integration.
- [x] Added privacy-safe **physical HTTP request accounting** in actual
  Council chat transports across Gemini and OpenAI-compatible fallback.
  Optional per-turn cap (unset by default) counts actual requests including
  retries, timeouts, and multi-provider failure; numeric provider-reported
  usage is collected where available, including Gemini thinking tokens.
  No prompts, birth data, API keys, or responses are retained by the meter.
- [x] Added mocked deterministic 429/503/timeout, retries, budget and
  concurrent-task regression tests. **CI VERIFIED**: GitHub Actions run
  `49090201912` passed at implementation SHA `c3d23d8659e8a373d85625c517310f814bce4035`
  (backend lint/type/unit/integration and client-quality jobs). No
  live-model credits were consumed in this offline regression suite.
- [ ] Complete stage-level physical-request budgets, multi-worker distributed
  quota sharing, and actual billing/usage reconciliation. Upstream token
  metadata is **not** a reliable invoice or cost estimate.
- [ ] Verify real staging reliability/concurrency, latency, response
  correctness and costs before tuning limits or deploying. Existing
  consultation-wide timeout remains unchanged.
- [ ] Continue intelligence benchmarking and staging consultation
  validation **after** the reliability changes have passed their tests.
- [ ] Merge/deploy only with explicit release approval; keep PR #9 draft.
  Neither Render env nor production database has been changed.

Detailed notes: `docs/AI_MODEL_RELIABILITY_RUNBOOK.md`.

## Real-engine / local PostgreSQL RAG / Council integration — 2026-12-13

- [x] Added **combined offline integration test** using an actual
  Ephemeris-built FactPack and real HybridRAGService fusion, with only
  synthetic approved QA rules and a deterministic model stub.
- [x] Added disposable **local PostgreSQL 16+pgvector CI integration test**
  for actual dense cosine, TSVECTOR sparse and RRF retrieval; seeds two
  approved QA rules + one pending-review rule and verifies only approved
  rules reach the Council. All test writes are uncommitted and rolled back.
- [x] Verified direct Moon-sign path uses computed facts without model or
  RAG calls, while a career question reaches relevant rules, specialists,
  fact-bound prompts and the symbolic verifier. No production secrets,
  customer case studies or live AI calls were used.
- [x] Automated CI **SUCCESS**: run `49092783028` at code commit
  `e97a9be8190d88aea784408f3f90f403c2a4a324`;
  backend quality, unit/golden and real local DB integration plus
  web/mobile checks passed.
- [x] Added a bounded **optional real-NVIDIA full-Council** runner
  `scripts/smoke_real_chart_live_council.py` that uses a *real computed
  fictional* natal FactPack plus nonempty **synthetic QA-only** RAG material;
  it runs the real LangGraph, provider adapter and verifier while faking
  Gemini 429. Strictly at most six real NVIDIA requests, each capped at
  2048 output tokens, and opt-in `--confirm-live` required.
- [x] **Offline real-chart/full-LLM-transport regression CI PASS**:
  `49095156946` at implementation SHA `5518a7aba202a555ad4d3a7df4cc3fb8bdb541f3`.
  Actual Ephemeris, hybrid RAG, LangGraph and symbolic verifier run;
  NVIDIA HTTP is mocked with deterministic stub messages, and direct
  Moon-sign fact path makes zero HTTP calls. All backend + client jobs passed.
- [ ] Operator-run **real NVIDIA** full-Council smoke using the isolated
  fictional fixture. This new runner has **NOT YET** been executed with real
  model traffic. Do not treat offline test output as model quality proof.
- [ ] Full isolated staging with **real model inference**, approved and
  licensed source knowledge, API-authenticated test users, multi-turn
  consultation, latency/cost reporting and production-like concurrency.
  This new gate is NOT a live-model or real-source quality certification.

See `docs/AI_COUNCIL_REAL_ENGINE_RAG_STAGING_GATE.md` for exact test
boundaries and remaining release criteria. PR #9 remains draft/unmerged.

## Phase 1 — Reliability and controllable spend (current; PR #9)

- [x] Deterministic short path for direct chart-fact questions.
- [x] Question-adaptive routing and specialist selection.
- [x] Gemini-primary → external NVIDIA → Gemini-rescue order (code and mocked tests).
- [x] Treat NVIDIA `400 DEGRADED function cannot be invoked` as a model outage and try another hosted model.
- [x] Direct NVIDIA Lightning connectivity confirmed via user's isolated synthetic prompt, HTTP 200 (2026-12-13).
- [x] Place known-responding Lightning first in **code defaults**.
- [x] Introduce configurable per-operation primary and total failover time budgets for router and council calls; keep the consultation-wide timeout.
- [x] Code CI passed for tested diagnostic head `8e45c8b7` (run `49078174506`); review real-world performance and trade-offs remains open.
- [x] **Live** Lightning structured JSON-mode synthetic smoke: authenticated HTTP 200 and exact JSON response `{"status":"ok"}` (2026-12-13). The earlier simple text-probe received HTTP 200, but its body was not inspected; fully validated prose generation remains a release gate.
- [x] Full live prose generation through actual fallback client confirmed during synthetic Council test: judge stage returned HTTP 200 and 2,422 content characters (2026-12-13). Natural-answer quality is **not yet evaluated**.
- [ ] Staging end-to-end consult: verify Gemini 429/503 → NVIDIA Lightning, stage timings, response validation and redacted logs.
- [ ] Verify 1-turn and concurrent-user p50/p95 latency, token/request volume, and meaningful answer quality before release.
- [ ] Change explicitly configured production `TARAVYA_FALLBACK_LLM_MODELS` order only during approved rollout; code defaults do **not** override Render env.
- [ ] Graceful and honest error handling when **all** providers fail; no fabricated answer presented as verified.

**Release gate:** critical paths green in CI + isolated live provider smoke + staging consultations within timeout + secrets absent from logs + rollback path documented.

## Sprint 2A — Main-product intelligence implementation (2026-12-14)

- [x] **Multi-turn topic continuity:** conservative, zero-LLM
  `src/ai_council/conversation_context.py` resolver derives a prior
  explicitly named topic from **user-only** session history for short,
  elliptical follow-up questions such as "What about next year?".
  Explicit new topics override inheritance; greetings and direct factual
  lookups stay on existing fast paths.
- [x] Routed contextualized questions into Node0, fact-aware Hybrid RAG,
  selected specialist prompts, and Convergence Judge. The raw user
  question is preserved; source-calculated chart facts remain authoritative.
  No external model call, persistent user memory or extra API request is
  needed for topic resolution.
- [x] **Specialist citation allowlist:** `cited_rule_ids` from model JSON
  can contain only actual `rule_code` entries in the specialist's own
  retrieved scoped rules; invented source IDs are removed before synthesis.
- [x] Added offline unit tests for contextual follow-ups, explicit
  topic switches, user-only context isolation, RAG/specialist plumbing,
  and fabricated rule IDs.
- [ ] Evaluate realistic multi-turn follow-ups (dates, ambiguous pronouns,
  changing topics, concurrent sessions) with an independent evaluation
  set; this is a bounded heuristic, not full persistent conversation memory.
- [ ] Expand deterministic chart-fact evidence contracts beyond the current
  citation allowlist (planet/house/dasha attribution and verifier-compatible
  specialist summaries) and resolve the **observed** real-NVIDIA
  12/13 symbolic verification failure without weakening hard checks.
- [ ] Deepen vetted/permissioned Knowledge Vault ingestion with provenance,
  quality review, corrections and developer-only updates; evaluate actual
  answer quality before public release.

## Phase 2 — Natural, adaptive astrologer conversations

- Question intent/depth/classification and emotional nuance, with transparent user control of answer depth.
- Strong fact grounding: cite house, graha, dasha, divisional chart evidence from engine-produced FactPack.
- Dynamic agent selection; specialist deliberation only when justified; clear synthesis rather than repetitive headings.
- Model-based evaluations on curated prompts for relevance, factual invariance, tone and contradiction handling.
- Multi-turn context and follow-up tracking without silently altering chart inputs.

## Phase 3 — Knowledge and reasoning platform

- Curated scholarly source registry (source rights, original text provenance, citation metadata).
- Layered RAG: classical books, rule DB, vetted examples and user-consented anonymized case studies.
- Conflict/cancellation resolution, evidence ranking, adversarial evaluation and knowledge-version pinning.
- Ingestion review queues for PDFs/web/social sources. Human approval before rules affect production.
- Build curated training/evaluation data where permitted; fine-tune only after measured benefit over retrieval + tools.

## Phase 4 — Developer intelligence gateway

- Role-based developer dashboard for reviewing rules, approving ingestion and measuring eval performance.
- Auditable edits, re-index jobs, versioned rule sets and rollback.
- Privacy-first opt-in case-study workflow, redaction/anonymization, retention limits, permission scopes and deletion.
- No privileged user-data browsing by default.

## Phase 5 — Global product and scaling

- Production observability, SLOs, rate limiting, queueing and multi-region latency/cost planning.
- Localization, accessibility, web + mobile parity, abuse resilience and incident procedures.
- Sustainable free/paid tier model tied to *measured* cost, not assumed free API entitlements.
- Staged releases and regression evaluations for every model and rule-set update.

## Engineering operating loop

For each sprint: **define behavior → implement behind config → add isolated tests → check CI → test on synthetic data → stage → inspect cost/quality metrics → approve production rollout → monitor and roll back as needed.**

**Current boundary:** PR #9 is a draft and has **not** been merged or deployed. A successful Lightning HTTP 200 proves endpoint reachability with the tested key, not complete structured-output, deployment key, or workload reliability.
