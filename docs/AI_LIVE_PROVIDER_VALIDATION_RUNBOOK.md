# TARAVYA — isolated live provider-chain verification

**Purpose:** Confirm the real provider-builder code handles a *simulated* Gemini 429 quota error and recovers through the real NVIDIA Lightning endpoint for both structured JSON and normal text. No production service, user profile, private prompt, database, Redis or actual Gemini API is involved.

**Status:** Development-only validation. Do not merge PR #9 or change production Render settings on the basis of this smoke test alone. Staging consultations, response-quality review, latency budgets and rollback remain release gates.

## What this test does

- Builds TARAVYA's actual Gemini-first + NVIDIA-fallback council provider using synthetic settings.
- Intercepts requests addressed to Google and returns an in-process synthetic HTTP 429; **no real Gemini request or API key is sent**.
- Allows only `https://integrate.api.nvidia.com/v1/chat/completions` to leave the machine.
- Makes two small NVIDIA Lightning model requests: one requesting JSON `{"status":"ok"}` and one requesting the word `READY`.
- Fails if output is unusable, a different model is selected, or either provider route is missing. Outputs only model IDs, safe error codes, counts and timings, never secret values or prompts.

## Operator: Windows PowerShell 7

From any PowerShell terminal, run the following **single block**. The script is fetched read-only from the PR branch and fed directly to Python in the Backend project; no `git checkout` or modification of your local repo is required.

```powershell
Set-Location "C:\Users\RAJIV MEDAPATI\Documents\TARAVYA\Backend"
$secret = Read-Host "Enter NVIDIA API Key" -AsSecureString
$env:TARAVYA_FALLBACK_LLM_API_KEY = [System.Net.NetworkCredential]::new("", $secret).Password
try {
    $url = "https://raw.githubusercontent.com/rajiv9595/TARAVYA/feat/ai-intelligence-sprint1-adaptive-planning/Backend/scripts/smoke_live_provider_chain.py"
    $script = (Invoke-WebRequest -Uri $url -ErrorAction Stop).Content
    $script | uv run python -
}
finally {
    Remove-Item Env:TARAVYA_FALLBACK_LLM_API_KEY -ErrorAction SilentlyContinue
    Remove-Variable secret,script,url -ErrorAction SilentlyContinue
}
```

A successful run prints something similar to:

```text
PASS: mode=json model=nvidia/nemotron-3.5-lightning-30b-a3b duration_s=...
PASS: mode=text model=nvidia/nemotron-3.5-lightning-30b-a3b duration_s=...
ROUTING: simulated_gemini_429=2 real_nvidia_requests=2
PASS: Gemini 429 -> NVIDIA Lightning failover using real NVIDIA API
```

More than two NVIDIA requests may occur if NVIDIA rejects JSON response-format constraints and the client retries without them; this is not silently hidden.

If this test fails, report only the `FAIL:` line and optionally `ROUTING:` line. Do not share API keys, full HTTP responses, screenshots showing credentials or private user consultations.

## Release gate still outstanding

1. Live synthetic provider-chain smoke succeeds for JSON + text.
2. Stage the draft code on a **separate, access-controlled environment** with an isolated test account and non-production database or mock data. Render currently has backend and worker services, not a dedicated TARAVYA staging service. **Do not create additional paid infrastructure without a cost review.**
3. Test real consultation API with synthetic birth details and verified FactPack; measure p50 and p95 stage timings and confirm the `model_name` output is the winning model after failover.
4. Inject Gemini quota errors in staging and confirm NVIDIA route, no partial unverified output, redacted logs, and bounded failures when both providers are unavailable.
5. Prepare a rollback to the previous main commit, check deployed backend/worker compatibility, and obtain explicit release approval before merging.
6. Only after approval, change the existing explicit Render `TARAVYA_FALLBACK_LLM_MODELS` order to Lightning first. Code defaults do **not** override a service's env setting.

## Evidence interpretation

- HTTP 200 or passing tiny synthetic smoke tests prove a particular integration path works at test time, **not** production availability, predictable latency, or answer quality.
- NVIDIA Lightning can still fail with quotas, upstream outages, short/invalid responses or incompatible JSON requests.
- The historical `400 DEGRADED function cannot be invoked` came from NVIDIA Bolt. It does not prove a permanent outage, account invalidity or failure of every NVIDIA model.
