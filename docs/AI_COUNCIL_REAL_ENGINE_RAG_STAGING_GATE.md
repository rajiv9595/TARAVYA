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

## Operator-confirmed full-Council test: verifier rejection (2026-12-14)

The developer ran the real-model probe locally with the fictional test chart,
synthetic RAG rules and a private NVIDIA key. **12 of 13 checks passed**;
`symbolic_verifier_passed` **FAILED**:

~~~text
PASS: actual_swiss_ephemeris_factpack
PASS: moon_direct_fact_matches_engine
PASS: direct_fact_zero_external_requests
PASS: actual_rag_rrf_nonempty
PASS: retrieved_source_allowlist
PASS: career_routed
PASS: focused_specialist_ran
FAIL: symbolic_verifier_passed
PASS: nonempty_final_answer
PASS: winning_real_nvidia_adapter
PASS: simulated_gemini_429_seen
PASS: real_request_budget_respected
PASS: within_turn_deadline
METRICS: duration_s=34.2 answer_chars=142 model=nvidia/nemotron-3.5-lightning-30b-a3b simulated_gemini_429=2 real_nvidia_requests=4 nvidia_json=2 nvidia_text=2 retrieved_rules=3
~~~

The returned 142-character answer was the **deliberate verifier fail-closed
response**:
`I could not reliably verify this interpretation against your chart. Please
try a narrower question; I will not present the conflicting answer.`

**Interpretation:** Real calculation, RAG, routing, specialist execution,
fallback, and request-budget checks passed. The first and retried judge draft
could not pass the **zero-LLM symbolic verifier**. The guardrail successfully
withheld an unverified answer. This is a **product quality failure**, not an
ephemeris download, Git clone, key, provider connectivity or PowerShell
problem. The PowerShell `throw` was caused by the smoke runner's intentional
nonzero exit status.

**The original test only printed the final safety response, not the verifier's
rejected claim codes or drafts. Therefore the exact root cause is still
unknown**: it could be unsupported model claims, invalid citations, or a
verifier false-positive. Do not relax the verifier or assume a particular
astrological placement from this output.

Follow-up instrumented test runner now **reports each verifier pass**, its
violation categories, up to 12 exact rejection codes, and (when
`--show-answer` was explicitly requested) the first 3000 characters of
each **fictional QA-only** rejected draft for root-cause triage. This is
ephemeral console output, not stored in production logs, DB, or remote files.
An additional **zero-credit mocked-LLM regression** deliberately sends an
incorrect Moon sign twice and asserts the unchanged verifier refuses it.

**Next gate:** run the already documented isolated temporary clone
PowerShell block again **only after reviewing the CI status of these
diagnostic updates** and accepting up to six small real NVIDIA requests.
Share the `VERIFIER:`, `VERIFIER_CODE:`, `PASS:`, `FAIL:`,
`METRICS:` and fictional QA draft blocks. Never share credentials. Use the
observed violation types to isolate any verifier false-positive or
model-prompt weakness before further rollout.

## Follow-up: opt-in real NVIDIA full-Council probe (no production data)

A separate **developer-controlled** smoke runner is available:

`Backend/scripts/smoke_real_chart_live_council.py`

This extends the green engine/RAG/Council integration tests by adding the
**actual NVIDIA Lightning model**, while retaining a calculated **fictional**
natal chart and nonempty, explicitly **synthetic QA-only** RAG material.
It calls the production Council provider builders and LangGraph/verifier
implementations but has **no production DB, real birth profile or reviewed
astrology-source access**. Gemini HTTP 429 remains **simulated** and cannot
consume real Gemini quota.

The gateway permits only NVIDIA Lightning completions and enforces at most
**6 real NVIDIA HTTP attempts**, each with a hard **2048 max_tokens** ceiling.
The real adapter sends the opted-in `reasoning_budget=512`; the diagnostic
gateway validates it and caps actual per-request output. Optional provider
quota or billing consumption still applies. Every response is checked for
a substantive Council answer, matching calculated direct Moon sign, a nonempty
RAG rule set, specialist participation and successful symbolic verification.
`--show-answer` prints *only* the fictional QA answer for qualitative review.

The **credit-free counterpart**
`Backend/tests/unit/test_real_chart_live_council_probe_unit.py` uses
`httpx.MockTransport` and deterministic stub-generated provider responses
against this same pathway. It checks request boundaries, no real-provider
traffic, no provider secrets in logs, direct Moon zero-LLM behavior and
synthetic rule provenance.

**CI evidence:** run `49095156946`, code SHA
`5518a7aba202a555ad4d3a7df4cc3fb8bdb541f3`, **SUCCESS**
(backend Ruff, mypy, unit/golden, migration/PostgreSQL/Redis integration,
and web/mobile). This validates the isolated **mocked** model pathway.
The new optional live script **has not yet received operator-confirmed
real-model responses**. Its first live run is the next validation gate.

### Optional isolated Windows PowerShell execution

This temporary clone does **not** switch or mutate the developer's current
TARAVYA working tree, main branch, Render or Supabase. Do not paste the API
key into a chat or source file.

~~~powershell
$originalLocation = (Get-Location).Path
$testDirectory = Join-Path $env:TEMP ("taravya-council-real-chart-" + [guid]::NewGuid().ToString("N").Substring(0,8))
try {
    git clone --quiet --depth 1 --single-branch --branch feat/ai-intelligence-sprint1-adaptive-planning https://github.com/rajiv9595/TARAVYA.git $testDirectory
    if ($LASTEXITCODE -ne 0) { throw "Could not clone PR #9." }
    Set-Location (Join-Path $testDirectory "Backend")

    uv run python scripts/fetch_ephemeris.py
    if ($LASTEXITCODE -ne 0) { throw "Ephemeris verification failed." }

    $secret = Read-Host "Enter NVIDIA API Key" -AsSecureString
    $env:TARAVYA_FALLBACK_LLM_API_KEY = [System.Net.NetworkCredential]::new("", $secret).Password

    uv run python -m scripts.smoke_real_chart_live_council --confirm-live --show-answer
    if ($LASTEXITCODE -ne 0) { throw "Real-chart Council probe failed." }
}
finally {
    Remove-Item Env:TARAVYA_FALLBACK_LLM_API_KEY -ErrorAction SilentlyContinue
    Remove-Variable secret -ErrorAction SilentlyContinue
    Set-Location $originalLocation
    if (Test-Path $testDirectory) {
        Remove-Item $testDirectory -Recurse -Force -ErrorAction SilentlyContinue
    }
}
~~~

**Do not interpret a passing run as validation of predictions.** This is
a narrow end-to-end *real model* compatibility and factual-source boundary
test. It cannot establish scholarly accuracy of synthetic rules, performance
with the actual vetted knowledge vault, multi-user security, real provider
429/503 behavior, or production release safety.
