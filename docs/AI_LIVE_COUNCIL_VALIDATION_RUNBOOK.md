# TARAVYA — synthetic live Council validation (PR #9)

This is the **next gate after the passed provider-chain smoke test**. The
standalone chain probe verified two real NVIDIA calls; this new runner exercises
the actual LangGraph Council: LLM routing, empty RAG stage, focused specialist,
judge, symbolic verifier, and a deterministic direct chart-fact shortcut.

**This is not a production API or genuine astrology quality test.** It uses a
fabricated FactPack. All DB, Redis, Google, and customer-data access is blocked
or replaced by synthetic data. It does not test live RAG or persistent memory.

## Limits, privacy, and expected behavior

- Real Gemini is **never called**: every attempted Gemini request receives an
  in-process synthetic HTTP 429.
- Only NVIDIA's https://integrate.api.nvidia.com/v1/chat/completions
  is permitted to leave the process.
- Up to **eight** real NVIDIA HTTP requests, with a cap of 2,048 output tokens
  per request. This diagnostic cap is not a change to the production agent's prompts. The test can therefore consume NVIDIA quota. A short-output
  retry or invalid-output retry can increase request count.
- Consultation has a 115-second overall graph timeout; individual NVIDIA
  requests use a 40-second HTTP timeout and the Council chain has a 45-second
  budget. These values are for the probe only, **not** production deployment.
- Every NVIDIA HTTP call prints a safe stage label, JSON/text mode, elapsed
  time and HTTP status or timeout, with no prompt, response or credential.
- Outputs contain **only pass/fail gate names**, stage durations, request
  counts, final response character count and winning model. They never contain
  a prompt, model-generated answer, API key, birth details or response body.
  Completion metadata contains lengths and enumerated statuses only.
- Empty RAG is an intentional mock. Passing this test **does not** establish
  production retrieval quality or full birth-chart consistency.

## One-time operator action — Windows PowerShell 7

Run from your existing TARAVYA repository folder. This makes a **temporary
shallow clone of PR #9** and does not switch branches or modify your current
working tree. It does not change Render, Supabase or any billing settings.

~~~powershell
$originalLocation = (Get-Location).Path
$testDirectory = Join-Path $env:TEMP ("taravya-pr9-council-" + [guid]::NewGuid().ToString("N").Substring(0,8))
try {
    git clone --quiet --depth 1 --single-branch --branch feat/ai-intelligence-sprint1-adaptive-planning https://github.com/rajiv9595/TARAVYA.git $testDirectory
    if ($LASTEXITCODE -ne 0) { throw "PR #9 branch clone failed." }
    Set-Location (Join-Path $testDirectory "Backend")

    $secret = Read-Host "Enter NVIDIA API Key" -AsSecureString
    $env:TARAVYA_FALLBACK_LLM_API_KEY = [System.Net.NetworkCredential]::new("", $secret).Password
    uv run python -m scripts.smoke_live_council --confirm-live --reasoning-budget 512
    if ($LASTEXITCODE -ne 0) { throw "Council validation failed; see sanitized FAIL/ROUTING lines." }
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

**Do not paste the API key into chat, GitHub, or a logfile.** The test will
ask for it locally and remove the process environment variable afterwards.

## Safe result format

A fully passing run prints one PASS line per gate, stage timings and counts.
Representative gate names:

~~~text
PASS: career_intent
PASS: focused_specialist
PASS: substantive_answer
PASS: verifier_passed
PASS: winning_model_lightning
PASS: provider_failover
PASS: rag_stage_executed_without_storage
PASS: direct_fact_from_engine_data
PASS: direct_fact_zero_provider_calls
PASS: nvidia_request_budget
PASS: within_consultation_timeout
PROVIDER: stage=router mode=json http=200 elapsed_s=... max_tokens=1024
PROVIDER: stage=specialist mode=json http=200 elapsed_s=... max_tokens=2048
PROVIDER: stage=judge mode=text http=200 elapsed_s=... max_tokens=2048
METRICS: consultation_duration_s=... response_chars=... model=nvidia/nemotron-3.5-lightning-30b-a3b
STAGE: name=node_emotion_intent_router calls=2 total_ms=...
ROUTING: simulated_gemini_429=... real_nvidia_requests=... json_requests=... text_requests=... mock_rag_searches=...
~~~

A FAIL code or FAIL error_type means the run did not pass. A per-gate FAIL
means real model behavior did not meet that acceptance gate. Do **not** weaken
a failing gate without examining the cause. Share only the sanitized PASS, FAIL, PROVIDER, PROVIDER_META, METRICS,
STAGE and ROUTING lines.

## Failure observed in the first live full-Council probe (2026-12-13)

The user's first full-Council test stopped with FALLBACK_LLM_TIMEOUT.
The router had succeeded through the NVIDIA fallback, then the focused
Parashari specialist's structured JSON request hit the probe's 30-second HTTP
limit. Observed: two simulated Gemini 429s, two real NVIDIA JSON requests,
zero text requests, and four mocked RAG searches. This is not evidence of
invalid credentials, failed Gemini simulation, or answer-quality failure.

The follow-up diagnostic probe caps generated tokens at 2,048 (previously
4,096), extends the per-request limit to 40s within an overall 115s deadline,
and always shows sanitized per-stage durations even on failure. Do not treat a
longer timeout as a production performance fix: acceptance still requires
verified results at sustainable latency and cost.

## Second live Council observation — HTTP 200 without usable completion

The next user-run smoke produced a successful Gemini-to-NVIDIA router fallback
(HTTP 200 in 5.5s), then a specialist HTTP 200 in 15.6s, but the provider
rejected the latter reply as `FALLBACK_LLM_INVALID_PAYLOAD`. The graph did
not reach the judge or verifier. Unlike the first run, **there was no HTTP
request timeout**. Two simulated Gemini quota errors, two real NVIDIA JSON
requests, and four mocked RAG searches were recorded. This establishes that
HTTP 200 is insufficient evidence of a valid assistant response.

The reason for the unusable reply remains **unconfirmed**. NVIDIA documents
that the Lightning model's `max_tokens` budget includes internal reasoning;
it may return missing/empty final `content` with `finish_reason=length`.
NVIDIA also supports explicit `reasoning_budget` controls. We must diagnose
whether this occurred before adjusting the Council model adapter or treating
it as a model reliability issue. Avoid blindly increasing timeouts or showing
raw provider response bodies. Official model API reference:
https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/apireference

For the next controlled trial, add `--reasoning-budget 512` to the
synthetic probe. This sets the official NVIDIA Lightning `reasoning_budget`
request field **only in the intercepted test gateway**, leaving at least
512 generated tokens for visible output in the smallest 1,024-token router
request and more for the 2,048-token specialist/judge requests. It does not
alter any TARAVYA production provider behavior. Treat support for this field
on the hosted endpoint as **to be verified**; a 400/422 error must be
investigated, not silently ignored. A passing probe does not guarantee
production-level reasoning quality, which requires separate benchmark review.

A subsequent diagnostic commit adds `PROVIDER_META:` **for each real response**
with sanitized, length-only fields: `shape`, `finish`, `content_kind`,
`content_chars`, `reasoning_chars`, and `completion_tokens`.
Never dump actual content, reasoning text, request payload, response JSON,
or headers. The operator may share only the `PROVIDER_META:` line together
with the existing safe gate/timing lines. These changes are diagnostic only;
production code and model settings are unchanged.

## Third live Council observation — ALL 11 GATES PASS (2026-12-13)

The user ran the isolated PR #9 script with `--reasoning-budget 512`.
**Exit code 0. All 11 synthetic full-Council gates passed.**

| Metric | Observed result |
| --- | --- |
| Simulated Gemini 429 failures | 3 |
| Real NVIDIA Lightning requests | 3 total: 2 JSON + 1 text |
| NVIDIA timeouts | 0 |
| Router | HTTP 200 in 4.5 seconds; JSON reply, 53 chars |
| Parashari specialist | HTTP 200 in 7.2 seconds; JSON reply, 1,660 chars |
| Convergence judge | HTTP 200 in 10.3 seconds; text reply, 2,422 chars |
| Total synthetic consultation time | 22.0 seconds |
| Mock RAG searches | 4 |
| Symbolic verification | Passed; 6.5ms |
| Direct chart-fact shortcut | Passed; no LLM provider requests |
| CI on tested code head | GitHub Actions run 49078174506 succeeded |

**The complete mocked-storage, real-LLM graph integration gate is now
validated for this one synthetic test case.** Previously observed timeout and
invalid payload are retained above as diagnostic history, not the current
status. Successful output when reasoning is bounded is consistent with the
reasoning-budget hypothesis, but this single trial does not prove the cause
of the earlier invalid response.

**Do not infer production readiness.** This run had fabricated FactPack
data, empty/mock RAG, no live profile/database/Redis, no measured multi-user
load, no quality ratings for the answer itself, and no real Gemini request.
The 512 reasoning budget was injected only by the probe gateway. Production
provider settings remain unchanged.

**Next gate:** 40–50 representative synthetic questions and automated
FactPack contradiction checks, then staging end-to-end consultations
with a seeded non-production knowledge store, latency p50/p95, concurrency,
provider-degraded cases, permissions/privacy and rollback plans.

## Release gates still outstanding

1. **Passed at tested code head:** PR #9 CI run 49078174506, including offline regression coverage. Reverify after further changes.
2. **Passed (2026-12-13):** one isolated synthetic full-Council run with real NVIDIA and all 11 gates green. Repeated reliability and quality remain to validate.
3. Compare representative natural answers (separate consent-safe evaluation
   harness; **this runner deliberately never prints the response text**).
4. Stage the actual consultation API behind access controls, with a non-production
   database or injected synthetic services. Verify source retrieval, factual
   grounding, error paths, concurrency, p50/p95 latency and controlled spend.
5. Establish a rollback plan, verify backend/worker compatibility and obtain
   explicit release approval **before merging** or changing Render environment.

PR #9 remains **draft**. Do not merge just because this script passes.
