"""Minimal, privacy-safe NVIDIA fallback connectivity smoke test.

Run from Backend:
    uv run python -m scripts.smoke_nvidia_fallback
    uv run python -m scripts.smoke_nvidia_fallback --json

Requires TARAVYA_FALLBACK_LLM_API_KEY in process environment.
Does not use Gemini, any customer data, or the production database.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from time import perf_counter

from src.core.exceptions import ExternalServiceError
from src.integrations.openai_compat_client import (
    OpenAICompatibleLLMProvider,
    sanitize_error_text,
)

DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
# Lightning was verified with a real HTTP 200 request; Bolt was DEGRADED.
DEFAULT_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"


async def _smoke(*, json_mode: bool, model_override: str | None = None) -> int:
    api_key = os.getenv("TARAVYA_FALLBACK_LLM_API_KEY", "").strip()
    if not api_key:
        print("FAIL: TARAVYA_FALLBACK_LLM_API_KEY is not set in this process.")
        return 2

    base_url = os.getenv("TARAVYA_FALLBACK_LLM_BASE_URL", DEFAULT_BASE_URL)
    configured_models = os.getenv("TARAVYA_FALLBACK_LLM_MODELS", DEFAULT_MODEL)
    model = model_override or next(
        (model.strip() for model in configured_models.split(",") if model.strip()),
        DEFAULT_MODEL,
    )

    provider = OpenAICompatibleLLMProvider(
        base_url=base_url,
        api_key=api_key,
        models=[model],
        timeout_seconds=25.0,
    )
    started = perf_counter()
    try:
        if json_mode:
            result = await provider.generate_json(
                system_prompt="Return JSON only. No commentary.",
                user_prompt='Return exactly {"status":"ok"} as a JSON object.',
                temperature=0,
                max_output_tokens=512,
            )
            success = result.get("status") == "ok"
        else:
            response = await provider.generate_text(
                system_prompt="You are a connectivity test. Respond briefly.",
                user_prompt="Reply with the word READY.",
                temperature=0,
                max_output_tokens=512,
            )
            success = bool(response.strip())
    except ExternalServiceError as exc:
        # The upstream HTTP status is safe to show and distinguishes authentication,
        # model access, quota and service errors without leaking upstream response
        # bodies, credentials, prompts, or headers.
        upstream_status = exc.details.get("upstream_status")
        safe_status = upstream_status if isinstance(upstream_status, int) else "unknown"
        # The request uses synthetic prompts only. The library already scrubs
        # provider credentials; sanitize once more before displaying details.
        reason = sanitize_error_text(exc.message, api_key=api_key, max_len=240)
        print(
            f"FAIL: model={model} code={exc.code} "
            f"upstream_http={safe_status} duration_s={perf_counter() - started:.1f}"
        )
        if safe_status in (400, 404, 422):
            print(f"UPSTREAM_REASON: {reason}")
        return 1
    except Exception as exc:
        # Deliberately avoid exception messages: upstream errors can contain credentials.
        print(f"FAIL: model={model} error_type={type(exc).__name__}")
        return 1

    elapsed = perf_counter() - started
    if not success:
        print(f"FAIL: model={model} returned unusable {('JSON' if json_mode else 'text')} output")
        return 1
    print(
        f"PASS: NVIDIA model={model} mode={('json' if json_mode else 'text')} duration_s={elapsed:.1f}"
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Test one NVIDIA backup-model request without PII."
    )
    parser.add_argument("--json", action="store_true", help="Check structured JSON generation")
    parser.add_argument(
        "--model",
        default=None,
        help="Override only the tested model slug (does not change production settings)",
    )
    args = parser.parse_args()
    sys.exit(asyncio.run(_smoke(json_mode=args.json, model_override=args.model)))


if __name__ == "__main__":
    main()
