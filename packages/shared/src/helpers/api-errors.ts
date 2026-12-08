import type { ErrorEnvelopePayload, ValidationIssueItem } from "../types/taravya.ts";

export class TaravyaApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly correlationId: string | null;
  readonly fieldErrors: Record<string, string>;
  readonly retryAfterSeconds: number | null;

  constructor(params: {
    status: number;
    code: string;
    message: string;
    details?: Record<string, unknown>;
    correlationId?: string | null;
    fieldErrors?: Record<string, string>;
    retryAfterSeconds?: number | null;
  }) {
    super(params.message);
    this.name = "TaravyaApiError";
    this.status = params.status;
    this.code = params.code;
    this.details = params.details ?? {};
    this.correlationId = params.correlationId ?? null;
    this.fieldErrors = params.fieldErrors ?? {};
    this.retryAfterSeconds = params.retryAfterSeconds ?? null;
  }
}

function extractFieldErrors(items: ValidationIssueItem[] | undefined): Record<string, string> {
  const map: Record<string, string> = {};
  if (!Array.isArray(items)) {
    return map;
  }
  for (const item of items) {
    if (!Array.isArray(item.loc) || typeof item.msg !== "string") {
      continue;
    }
    const meaningfulParts = item.loc.filter((part) => part !== "body" && part !== "query");
    const key =
      meaningfulParts.length > 0 ? String(meaningfulParts[meaningfulParts.length - 1]) : "form";
    if (!map[key]) {
      map[key] = item.msg;
    }
  }
  return map;
}

function isErrorEnvelope(value: unknown): value is ErrorEnvelopePayload {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const maybeError = (value as { error?: unknown }).error;
  if (typeof maybeError !== "object" || maybeError === null) {
    return false;
  }
  const errObj = maybeError as { code?: unknown; message?: unknown };
  return typeof errObj.code === "string" && typeof errObj.message === "string";
}

export function parseTaravyaError(
  status: number,
  body: unknown,
  headers?: Headers,
): TaravyaApiError {
  const retryHeader = headers?.get("Retry-After");
  const retryAfter =
    retryHeader && /^\d+$/.test(retryHeader.trim()) ? Number.parseInt(retryHeader.trim(), 10) : null;

  if (isErrorEnvelope(body)) {
    const details = (body.error.details ?? {}) as Record<string, unknown>;
    const rawItems = Array.isArray(details.errors)
      ? (details.errors as ValidationIssueItem[])
      : undefined;
    return new TaravyaApiError({
      status,
      code: body.error.code,
      message: body.error.message,
      details,
      correlationId: body.error.correlation_id ?? headers?.get("X-Request-ID") ?? null,
      fieldErrors: extractFieldErrors(rawItems),
      retryAfterSeconds: retryAfter,
    });
  }

  return new TaravyaApiError({
    status,
    code: `HTTP_${status}`,
    message:
      status >= 500
        ? "Backend service error. Please try again."
        : `Request failed (HTTP ${status}).`,
    correlationId: headers?.get("X-Request-ID") ?? null,
    retryAfterSeconds: retryAfter,
  });
}

export async function safeParseJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) {
    return null;
  }
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return { raw: text };
  }
}

export function extractApiErrorMessage(
  err: unknown,
  fallback = "Something went wrong. Please try again.",
): string {
  if (err instanceof TaravyaApiError) {
    return err.message || fallback;
  }
  if (err instanceof Error && err.message.trim().length > 0) {
    return err.message.trim();
  }
  return fallback;
}
