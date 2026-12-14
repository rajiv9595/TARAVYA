# TARAVYA — AI Model Reliability Sprint 1 (PR #9)

**Checkpoint:** 2026-12-13. This work continues the previously agreed sequence,
not a new roadmap: **model reliability and quota management → enforce
consultation budgets → compare intelligence/performance → staging → release.**

## Verified before this change

The isolated synthetic LangGraph Council test with real NVIDIA Nemotron
Lightning completed in **22.0 seconds**, all **11/11** integration gates passed,
three Gemini calls received *simulated* 429 errors, and there were three real
NVIDIA requests (router JSON, Parashari specialist JSON, judge text). It used
a **test-gateway-only** `reasoning_budget=512`. Synthetic FactPack and mocked RAG
mean this is **not** a real-chart or production workload validation.

## Implemented in draft PR #9 — opt-in, default disabled

### 1. NVIDIA Lightning reasoning budget

- `TARAVYA_FALLBACK_LLM_REASONING_BUDGET_TOKENS` defaults to **unset/None**;
  the normal provider request remains unchanged without an explicit setting.
- Allowed values: **0–4096**.
- Only requests to **`https://integrate.api.nvidia.com`** for exact model
  **`nvidia/nemotron-3.5-lightning-30b-a3b`** carry `reasoning_budget`.
  Other models and OpenAI-compatible endpoints do **not** receive it.
- If `max_output_tokens` is provided and >1, the reasoning budget is capped to
  `max_output_tokens - 1`, leaving some tokens for final visible content.
- The reference synthetic probe succeeded with **512**, but its one response
  is not proof that 512 is the optimal budget for other workloads.
- Never treat a JSON HTTP 200 with empty final content as a valid answer,
  nor surface the model's hidden reasoning content.

### 2. Gemini chat 429 cooldown

- `TARAVYA_GEMINI_CHAT_QUOTA_COOLDOWN_SECONDS` defaults to **0**, disabled.
  Opt-in range **0–300 seconds**.
- On a real Gemini *chat* HTTP 429, records a temporary in-memory cooldown
  for the **exact model** and **API-key digest**. Next calls in the **same
  Python process** bypass the exhausted model and let the existing chain
  attempt NVIDIA or another permitted fallback. No extra API call is made to
  the cooled-down model during that interval.
- If Gemini supplies a numeric `Retry-After`, the bounded duration is
  max(configured duration, Retry-After capped at 300 seconds).
- This guard does **not** change embedding or ingestion API retries, expose
  API keys or write user data. It bounds local cache entries at 512.
- This is **not** a distributed daily quota tracker: it is process-local, not
  shared across Render workers. API-key scope is also not equivalent to a
  provider's **project-level** quota scope. It prevents repeated local
  failures but does not solve production multi-worker quota accounting.
- Model cooldown after 503, concurrent-request limits, token cost accounting
  and per-consultation request caps still need staged design and tests.

### 3. Per-consultation logical call and requested-output budgets

- `TARAVYA_LLM_CONSULTATION_MAX_LOGICAL_CALLS` defaults to **unset/None**
  (allowed range **1–64**) and limits total logical `generate_json` /
  `generate_text` invocations across the router and all specialist/judge stages
  for **one consultation turn**, including parallel specialist calls.
- `TARAVYA_LLM_CONSULTATION_MAX_REQUESTED_OUTPUT_TOKENS` defaults to
  **unset/None** (range **1,024–262,144**) and caps the sum of requested output
  budgets reserved **before** calling models. Missing per-call token limits
  fail clearly rather than bypassing an explicitly enabled token cap.
- Reservations remain charged when a model request fails, since it may already
  have consumed provider resources. A new `ConsultationLLMBudget` instance is
  created for each turn and uses an async lock to protect concurrent agents.
- The budget **does not** meter actual provider-billed usage, internal retries,
  number of physical HTTP calls within a logical chain, or prompt/input tokens.
  Use provider metrics, additional physical attempt limits and load tests to
  complete cost governance.
- Disabled defaults preserve existing behavior, including detailed multi-system
  consultations, while allowing staged caps informed by measured load.
- Tests: `Backend/tests/unit/test_consultation_llm_budget_unit.py`.
  **Do not enable a low arbitrary cap on production; it would truncate the
  architecture's legitimate deep-analysis workflow.**

## How to validate without using real API credits

In the feature branch's `Backend` directory:

~~~bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
uv run pytest tests/unit/test_fallback_reasoning_budget_unit.py -q
uv run pytest tests/unit/test_gemini_chat_quota_cooldown_unit.py -q
uv run pytest tests/unit/test_consultation_llm_budget_unit.py -q
uv run pytest tests/unit/test_llm_physical_usage_unit.py -q
uv run pytest tests/unit tests/golden -q
~~~

GitHub Actions additionally runs integration, web and mobile quality checks.
A verified green workflow is required; do not declare tests passed based only
on code commits.

## Verified automation checkpoint — 2026-12-13

- GitHub Actions run **49085692557** completed **successfully** for the
  provider/cooldown/consultation-budget implementation at commit
  `9de92d9162e16e9d24737a6775cf2c2e77053010`.
- Backend job: Ruff lint and formatting, mypy, unit/golden, migrations and
  integration checks **passed**. Client-quality job: web/mobile **passed**.
- This is offline/mock-based verification of new guards, **not** a successful
  live-provider staging test of those settings. The earlier 11/11 live synthetic
  Council run occurred **before** the new settings were implemented.
- No new model credits were consumed by the offline checks.

## Controlled live validation of the actual provider adapter

An earlier probe modified NVIDIA requests inside the **diagnostic HTTP
gateway**, so it did not verify whether the real provider's new
`fallback_llm_reasoning_budget_tokens` setting is forwarded. This new probe
uses the existing production `build_council_llm_provider` and the real
`OpenAICompatibleLLMProvider`, with an explicitly configured synthetic test
`Settings` object. The gateway now **checks** the actual adapter's outgoing
reasoning-budget field, rather than injecting it.

**Privacy / spend limits:** No production API, DB, Redis, Google or user profiles;
Gemini is always simulated HTTP 429 and no Gemini request reaches the network.
The only possible external calls are **at most two NVIDIA Lightning requests**:
one JSON, one short text. NVIDIA free usage limits or chargeable quotas may
still apply. The test prints sanitized status/timing only, never birth details,
prompt, response body or a secret. It does not alter Render or the local
project working tree.

### Windows PowerShell (run as one paste)

Run this from PowerShell with Git and `uv` installed. The temporary clone
does not switch branches or change your current TARAVYA checkout.

~~~powershell
$originalLocation = (Get-Location).Path
$testDirectory = Join-Path $env:TEMP ("taravya-pr9-reliability-" + [guid]::NewGuid().ToString("N").Substring(0,8))
try {
    git clone --quiet --depth 1 --single-branch --branch feat/ai-intelligence-sprint1-adaptive-planning https://github.com/rajiv9595/TARAVYA.git $testDirectory
    if ($LASTEXITCODE -ne 0) { throw "Could not clone PR #9." }
    Set-Location (Join-Path $testDirectory "Backend")

    $secret = Read-Host "Enter NVIDIA API Key" -AsSecureString
    $env:TARAVYA_FALLBACK_LLM_API_KEY = [System.Net.NetworkCredential]::new("", $secret).Password
    uv run python -m scripts.smoke_live_provider_chain --confirm-live --reasoning-budget 512 --quota-cooldown 60 --mode both
    if ($LASTEXITCODE -ne 0) { throw "Controlled provider validation failed." }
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

Expected success signals: two `PASS: mode=` rows (JSON and text), one
`simulated_gemini_429` (the second Gemini attempt is skipped by the
**same-process opt-in 60s cooldown**), `real_nvidia_requests=2`, and
`reasoning_budget_checks=2`. The test uses `max_tokens=1024` with
`reasoning_budget=512`; the adapter automatically preserves final-token
room. An HTTP 200 alone is not enough: content schema is checked.

If unsuccessful, share only the `PASS`, `FAIL`, and `ROUTING` lines.
Never post the API key. A successful run validates this narrow provider path,
**not** multi-turn memory, real charts, nonempty RAG or real traffic.

For the **offline**, zero-credit counterpart, the CI test
`tests/unit/test_live_provider_reliability_probe_unit.py` runs the same
actual provider builder using mocked Google/NVIDIA responses.

## Operator-confirmed live provider-adapter result — PASS (2026-12-13)

The developer executed the bounded PowerShell probe from an isolated PR #9
checkout using their privately entered NVIDIA API key. **Actual model traffic
was limited to two NVIDIA Lightning requests; Gemini 429s were simulated.**
The following sanitized terminal results were supplied directly:

~~~text
Gemini council API returned HTTP 429 for model=gemini-3.8-flash (upstream_error_status=RESOURCE_EXHAUSTED): Simulated quota
llm_provider_attempt_failed provider=gemini model=gemini-3.8-flash operation=generate_json code=GEMINI_CHAT_ERROR elapsed_ms=0.0
llm_provider_attempt_failed provider=gemini model=gemini-3.8-flash operation=generate_text code=GEMINI_QUOTA_COOLDOWN elapsed_ms=0.0
PASS: mode=json model=nvidia/nemotron-3.5-lightning-30b-a3b duration_s=3.6
PASS: mode=text model=nvidia/nemotron-3.5-lightning-30b-a3b duration_s=2.6
ROUTING: simulated_gemini_429=1 real_nvidia_requests=2 reasoning_budget_checks=2
PASS: Gemini 429 -> NVIDIA Lightning failover using real NVIDIA API
~~~

**What this establishes:** The actual provider builder emitted the opted-in
`reasoning_budget=512` on both calls, produced an accepted JSON response and
brief prose response, recovered from simulated Gemini HTTP 429, and skipped the
second Gemini attempt because of the configured cooldown. Both requests
completed with the observed provider latencies above.

**What this does NOT establish:** Actual Gemini exhaustion or live Gemini
project quotas; multi-worker distributed cooldown; physical retries under
503/timeouts; actual token billing; complete LangGraph Council correctness
*with the newly configured adapter setting*; real natal chart, nonempty
production RAG, staging workload, or stable production performance. No
further live calls are required solely to repeat this already-passed narrow
test. PR #9 remains draft/unmerged pending staging and release approval.

## Physical HTTP attempt accounting and outage recovery (offline implementation)

New module: `Backend/src/integrations/llm_usage.py`. The actual Council chat
transport records every **physical outbound HTTP attempt before it starts**
across Gemini and OpenAI-compatible fallback providers. It includes nested
response-format retries, model attempts, and timeouts. A shared, per-turn
`ContextVar` propagates the same counters across LangGraph concurrent agents.
The asynchronous lock prevents parallel specialists overspending an enabled
cap. Gemini embedding and knowledge-ingestion requests are explicitly excluded
from this **Council chat** budget and require separate governance.

**Optional setting:** `TARAVYA_LLM_CONSULTATION_MAX_PHYSICAL_REQUESTS`
(default **unset**; range **1–128**). With a cap set, an exhausted turn fails
**before any additional network call** with
`CONSULTATION_PHYSICAL_REQUEST_BUDGET_EXCEEDED`; without a cap, normal request
behavior is unchanged and numeric per-turn metrics are still measured.

At consultation exit (including timeout/error), the Council logs a numeric-only
`ai_council_provider_usage` summary: requests by provider, HTTP 429/503,
other HTTP failures, timeouts, transport errors, and whether successful
responses included provider-reported token usage. Where available, it sums
OpenAI-compatible `usage.prompt_tokens`, `completion_tokens`, `total_tokens`
and Gemini `usageMetadata.promptTokenCount`, `candidatesTokenCount`,
`thoughtsTokenCount`, `totalTokenCount`. Missing usage remains **missing**;
it is not fabricated from characters or billed as zero. No prompts, personal
birth details, returned text, API keys or raw provider payloads are stored.

**Accuracy boundary:** These are request counts within one in-process
consultation, plus available upstream *reported usage*, not an invoice,
financial-cost estimate, distributed rate limiter or globally accurate Gemini
project quota. A physically sent request can be billed despite a local
timeout; reservation is intentionally not refunded. No new call is generated
by accounting itself. Separate provider billing/observability integration and
multi-worker shared quota policy remain future stages.

Regression tests are **offline using mocked HTTP**:
`tests/unit/test_llm_physical_usage_unit.py` covers Gemini 503 -> NVIDIA,
Gemini transport timeout -> NVIDIA, double provider outage, 429+503, global
physical cap, NVIDIA structured-output retry, Gemini thought tokens and
concurrent reservations/context isolation. These tests cannot spend credits.

## Verified offline recovery test checkpoint — 2026-12-13

GitHub Actions **run 49090201912** completed **SUCCESS** at implementation
commit `c3d23d8659e8a373d85625c517310f814bce4035`.
The Python lint/format, mypy, unit/golden, migration and database integration
job passed, as did the web/mobile client-quality job. The eight new
mock-transport regression cases for physical counting, 503/timeout/429
recovery, response-format retries, token metadata, concurrency and config
bounds were included in the successful unit suite.

These tests are **offline** and made no NVIDIA/Gemini API calls. They do not
establish the model's answer quality, production readiness, provider-level
invoice accuracy or quota behavior across multiple Render workers.

## Next engineering checkpoints

1. **Passed:** CI for the implemented opt-in guards (run 49085692557).
   Defaults remain disabled. No production/customer credential changes.
2. **Implemented and CI-verified** per-turn logical-call, requested-output
   and physical HTTP request counters, with an opt-in hard cap across provider
   failover/retries. Actual billed-cost reconciliation and multi-worker
   distributed project-level quotas remain out of scope. Keep deep-analysis
   capacity and verifier requirements intact.
3. Run controlled staging consultations using non-production accounts,
   approved knowledge and deterministic engine calculations; compare
   reasoning, relevance, source citations, token requests, response quality
   and latency across question types.
4. Only after staging gates pass, seek explicit approval for configuring
   reasoning budget and cooldown in the deployed backend. Do not merge PR #9
   or change Render settings automatically.
