# TARAVYA — Real-engine + approved-rule RAG + Council staging gate

**Engineering checkpoint: 2026-12-13.** Scope: **draft PR #9**, no production changes.

## What was implemented and verified

The missing test was not another synthetic FactPack-only Council smoke. The
repository already had tested individual components: real Swiss Ephemeris
FactPack calculation, Hybrid RAG and Council routing. We added combined tests
that feed **actual calculated charts** through **actual RAG fusion** and the
**actual five-stage LangGraph** with deterministic model stubs.

1. `Backend/tests/unit/test_real_engine_rag_council_staging_unit.py`
   - Uses `AiFactPackBuilder.build` with real ephemeris calculations (Lahiri /
     mean node defaults), fixed UTC evaluation date and a **fictional** test
     birth profile. Checks Moon sign, D10, 10th KP cusp, dasha and 12 houses.
   - Exercises real `HybridRAGService.search_rules` with 768-dimensional
     deterministic embeddings and repository responses containing three
     explicitly approved **synthetic QA-only** career rules.
   - Calls real `NeuroSymbolicCouncilService.consult` with a deterministic
     offline LLM stub. Confirms direct Moon-sign answer comes from the
     calculated FactPack with **zero LLM calls and zero RAG queries**; a career
     prompt reaches RAG, specialists and symbolic verification.
   - Verifies that generated specialist prompts contain a computed Moon sign
     and synthetic rule codes, and the Council returns rule codes and source
     references from the RAG response.
   - **Does not call PostgreSQL or external LLMs.** The model output is a
     deterministic test stub, not evidence of real-model reasoning quality.

2. `Backend/tests/integration/test_ai_engine_rag_council_staging.py`
   - Runs on the CI job's **disposable, local PostgreSQL 16 + pgvector**
     instance after Alembic migrations. Explicitly fails if configured to
     connect to a remote database.
   - Inserts two `approved` synthetic QA career rules plus one
     `pending_review` QA rule into an uncommitted transaction. Computes
     embeddings locally; exercises actual pgvector cosine selection,
     PostgreSQL full-text TSVECTOR/GIN selection, RRF fusion and ORM hydration.
   - Asserts the two approved fixture rules are present and that pending
     review is excluded from retrieval.
   - Computes an actual ephemeral chart FactPack, invokes the direct
     Moon-sign path and multi-agent career path with deterministic LLMs,
     checks citations/source provenance and symbolic verification.
   - **Rolls back** all fixture inserts and closes the temporary engine.
     No customer data, real books, Supabase, Render or production credentials
     are accessed or changed. Analog case-study lookup is mocked to return
     no customer cases.

## Automated validation evidence

- **Unit test checkpoint:** run `49092561387`, **SUCCESS**, at source commit
  `110d1385a0f0d7515115bd9917aaf044f85835bd`.
- **Combined unit + PostgreSQL integration checkpoint:** GitHub Actions run
  `49092783028`, **SUCCESS**, at commit
  `e97a9be8190d88aea784408f3f90f403c2a4a324`.
  Backend Ruff/mypy/unit/golden/migration/Postgres+Redis integration and
  web/mobile quality jobs all passed.
- No external AI calls or consumed NVIDIA/Gemini credits in these tests.

For an offline code test from `Backend`:

~~~bash
uv run pytest tests/unit/test_real_engine_rag_council_staging_unit.py -q
~~~

The PostgreSQL test is run by GitHub Actions on its **disposable CI database**.
For local reproduction, use an isolated non-production Docker PostgreSQL 16
pgvector installation with migrations and local test credentials. **Never
point this test at the production database**.

## Remaining release gates — NOT YET VERIFIED

1. Non-production, real-model **full** Council runs with actual computed
   charts and **permissioned, reviewed, nonempty** knowledge (not QA-only rules).
2. Real API authentication, session lifecycle, Follow-up context and citations
   end-to-end with isolated test users; verify no cross-user data leakage.
3. Quality regression set over simple, focused, cross-system and multi-turn
   questions. Check unsupported dates, false citations, contradictions,
   verifier rejects, prompt injection and sensitive advisory guardrails.
4. Concurrent-user load tests; report p50/p95 latency, failures, actual model
   requests, returned provider usage and missing usage separately.
5. Model/provider quota and multi-worker behavior, rollback, least-privilege
   secrets and explicit go/no-go release approval.

This gate validates a **real computation + real RAG retrieval + mock-model
Council integration path**. It does **not** establish astrological predictive
accuracy, model judgment quality or production readiness. **Keep PR #9 draft
and unmerged.**
