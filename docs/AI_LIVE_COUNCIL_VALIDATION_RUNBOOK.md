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
- Up to **eight** real NVIDIA HTTP requests, with a cap of 4,096 output tokens
  per request. The test can therefore consume NVIDIA quota. A short-output
  retry or invalid-output retry can increase request count.
- Consultation has a 100-second overall graph timeout; individual NVIDIA
  requests use a 30-second HTTP timeout (the configured provider time budget
  may be shorter).
- Outputs contain **only pass/fail gate names**, stage durations, request
  counts, final response character count and winning model. They never contain
  a prompt, model-generated answer, API key, birth details or response body.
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
    uv run python -m scripts.smoke_live_council --confirm-live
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
METRICS: consultation_duration_s=... response_chars=... model=nvidia/nemotron-3.5-lightning-30b-a3b
STAGE: name=node_emotion_intent_router calls=2 total_ms=...
ROUTING: simulated_gemini_429=... real_nvidia_requests=... json_requests=... text_requests=... mock_rag_searches=...
~~~

A FAIL code or FAIL error_type means the run did not pass. A per-gate FAIL
means real model behavior did not meet that acceptance gate. Do **not** weaken
a failing gate without examining the cause. Share only the sanitized PASS,
FAIL, METRICS, STAGE and ROUTING lines.

## Release gates still outstanding

1. Confirm latest PR #9 CI, including the new offline smoke-runner regression tests.
2. Run this script with an authorized real NVIDIA key and inspect all gate results.
3. Compare representative natural answers (separate consent-safe evaluation
   harness; **this runner deliberately never prints the response text**).
4. Stage the actual consultation API behind access controls, with a non-production
   database or injected synthetic services. Verify source retrieval, factual
   grounding, error paths, concurrency, p50/p95 latency and controlled spend.
5. Establish a rollback plan, verify backend/worker compatibility and obtain
   explicit release approval **before merging** or changing Render environment.

PR #9 remains **draft**. Do not merge just because this script passes.
