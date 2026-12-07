"use client";

import { type FormEvent, useRef, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { createBirthProfile } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import type { DstAmbiguityPolicy, ProfileCreateRequest, ProfileResponse } from "@/types/taravya";

interface BirthProfileFormModalProps {
  onClose: () => void;
  onCreated: (profile: ProfileResponse, replayed: boolean) => void;
}

const TIMEZONE_PRESETS = [
  "Asia/Kolkata",
  "America/New_York",
  "Europe/London",
  "Asia/Tokyo",
  "UTC",
] as const;

interface FormValues {
  name: string;
  birth_date: string;
  birth_time: string;
  latitude: string;
  longitude: string;
  iana_timezone: string;
  dst_ambiguity_policy: DstAmbiguityPolicy;
  place_name: string;
}

const INITIAL_VALUES: FormValues = {
  name: "",
  birth_date: "",
  birth_time: "",
  latitude: "",
  longitude: "",
  iana_timezone: "Asia/Kolkata",
  dst_ambiguity_policy: "raise",
  place_name: "",
};

export function BirthProfileFormModal({ onClose, onCreated }: BirthProfileFormModalProps) {
  const { apiAuth } = useAuth();

  const [values, setValues] = useState<FormValues>(INITIAL_VALUES);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [activeIdemKey, setActiveIdemKey] = useState<string | null>(null);

  const idemKeyRef = useRef<string | null>(null);
  const payloadSigRef = useRef<string>("");

  const updateField = <K extends keyof FormValues>(key: K, val: FormValues[K]) => {
    setValues((prev) => ({ ...prev, [key]: val }));
    setFieldErrors((prev) => ({ ...prev, [key]: "" }));
    setErrorMsg(null);
    setErrorCode(null);
    // Invalidate Idempotency-Key whenever payload is edited after an error.
    idemKeyRef.current = null;
    setActiveIdemKey(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorMsg(null);
    setErrorCode(null);
    setCorrelationId(null);

    const nextFieldErrors: Record<string, string> = {};
    if (!values.name.trim()) {
      nextFieldErrors.name = "Native name is required.";
    }
    if (!values.birth_date) {
      nextFieldErrors.birth_date = "Birth date is required (YYYY-MM-DD).";
    }
    if (!values.birth_time.trim()) {
      nextFieldErrors.birth_time = "Local birth time is required (HH:MM:SS).";
    }
    const latNum = Number(values.latitude);
    if (!values.latitude.trim() || Number.isNaN(latNum) || latNum < -90 || latNum > 90) {
      nextFieldErrors.latitude = "Latitude must be between -90.0 and 90.0.";
    }
    const lonNum = Number(values.longitude);
    if (!values.longitude.trim() || Number.isNaN(lonNum) || lonNum < -180 || lonNum > 180) {
      nextFieldErrors.longitude = "Longitude must be between -180.0 and 180.0.";
    }

    if (Object.keys(nextFieldErrors).length > 0) {
      setFieldErrors(nextFieldErrors);
      return;
    }

    // Pad HH:MM -> HH:MM:00 while preserving unexpected values so backend validation can report cleanly.
    const rawTime = values.birth_time.trim();
    const normalizedTime = /^\d{2}:\d{2}$/.test(rawTime) ? `${rawTime}:00` : rawTime;

    const payload: ProfileCreateRequest = {
      name: values.name.trim(),
      birth_date: values.birth_date,
      birth_time: normalizedTime,
      latitude: latNum,
      longitude: lonNum,
      iana_timezone: values.iana_timezone.trim() ? values.iana_timezone.trim() : null,
      dst_ambiguity_policy: values.dst_ambiguity_policy,
      place_name: values.place_name.trim() ? values.place_name.trim() : null,
      user_id: null,
    };

    const sig = JSON.stringify(payload);
    if (!idemKeyRef.current || payloadSigRef.current !== sig) {
      idemKeyRef.current = crypto.randomUUID();
      payloadSigRef.current = sig;
    }
    const idempotencyKey = idemKeyRef.current;
    setActiveIdemKey(idempotencyKey);

    setSubmitting(true);
    try {
      const { profile, replayed } = await createBirthProfile(apiAuth, payload, idempotencyKey);
      onCreated(profile, replayed);
      onClose();
    } catch (err) {
      if (err instanceof TaravyaApiError) {
        setErrorMsg(err.message);
        setErrorCode(err.code);
        setCorrelationId(err.correlationId);
        if (Object.keys(err.fieldErrors).length > 0) {
          setFieldErrors(err.fieldErrors);
        }
      } else {
        setErrorMsg("Unable to save birth profile. Verify connection to API server.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-profile-title"
      className="fixed inset-0 z-50 flex justify-end bg-[#1E1B18]/40"
    >
      <div className="h-full w-full max-w-[540px] overflow-y-auto border-l border-[#D8CFC0] bg-[#FAF7F0] flex flex-col">
        {/* Drawer Header */}
        <div className="border-b border-[#D8CFC0] px-6 py-5 flex items-start justify-between gap-4 bg-[#FAF7F0]">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-[#9A6B26]">
              Immutable Ephemeris Input
            </p>
            <h2 id="create-profile-title" className="mt-1 font-serif text-[20px] font-semibold text-[#1E1B18]">
              New Birth Profile
            </h2>
            <p className="mt-1 text-[12px] text-[#5C5449]">
              Birth coordinates and local timestamps become write-once ledger entries.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 text-[12px] font-medium text-[#5C5449] rounded-[2px] hover:border-[#7C241D] hover:text-[#1E1B18] cursor-pointer"
          >
            Close
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} noValidate className="flex-1 px-6 py-5 space-y-4">
          {errorMsg && (
            <div
              role="alert"
              className="border border-[#7C241D] bg-[#F5F0E6] px-3.5 py-3 rounded-[2px] text-[13px]"
            >
              <div className="flex items-start justify-between gap-2">
                <span className="font-medium text-[#7C241D]">{errorMsg}</span>
                {errorCode && (
                  <span className="shrink-0 font-mono text-[11px] text-[#7C241D] border border-[#D8CFC0] bg-[#FAF7F0] px-1.5 py-0.5 rounded-[2px]">
                    {errorCode}
                  </span>
                )}
              </div>
              {correlationId && (
                <p className="mt-1.5 font-mono text-[11px] text-[#5C5449] tabular-nums">
                  Correlation ID: {correlationId}
                </p>
              )}
            </div>
          )}

          <div>
            <label
              htmlFor="bp-name"
              className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
            >
              Native / Profile Name *
            </label>
            <input
              id="bp-name"
              name="name"
              type="text"
              required
              maxLength={160}
              value={values.name}
              onChange={(e) => updateField("name", e.target.value)}
              placeholder="e.g. Rajiv Test"
              className="mt-1 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[14px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            />
            {fieldErrors.name && (
              <p className="mt-1 text-[12px] text-[#7C241D]">{fieldErrors.name}</p>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label
                htmlFor="bp-date"
                className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
              >
                Birth Date (YYYY-MM-DD) *
              </label>
              <input
                id="bp-date"
                name="birth_date"
                type="date"
                required
                value={values.birth_date}
                onChange={(e) => updateField("birth_date", e.target.value)}
                className="mt-1 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 font-mono tabular-nums text-[14px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              />
              {fieldErrors.birth_date && (
                <p className="mt-1 text-[12px] text-[#7C241D]">{fieldErrors.birth_date}</p>
              )}
            </div>

            <div>
              <label
                htmlFor="bp-time"
                className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
              >
                Local Time (HH:MM:SS) *
              </label>
              <input
                id="bp-time"
                name="birth_time"
                type="text"
                required
                value={values.birth_time}
                onChange={(e) => updateField("birth_time", e.target.value)}
                placeholder="00:02:00"
                className="mt-1 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 font-mono tabular-nums text-[14px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              />
              <p className="mt-1 text-[11px] text-[#5C5449]">
                Naive 24h wall-clock time (no timezone offset).
              </p>
              {fieldErrors.birth_time && (
                <p className="mt-1 text-[12px] text-[#7C241D]">{fieldErrors.birth_time}</p>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label
                htmlFor="bp-lat"
                className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
              >
                Latitude (deg N/S) *
              </label>
              <input
                id="bp-lat"
                name="latitude"
                type="number"
                step="any"
                required
                value={values.latitude}
                onChange={(e) => updateField("latitude", e.target.value)}
                placeholder="16.9341"
                className="mt-1 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 font-mono tabular-nums text-[14px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              />
              {fieldErrors.latitude && (
                <p className="mt-1 text-[12px] text-[#7C241D]">{fieldErrors.latitude}</p>
              )}
            </div>

            <div>
              <label
                htmlFor="bp-lon"
                className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
              >
                Longitude (deg E/W) *
              </label>
              <input
                id="bp-lon"
                name="longitude"
                type="number"
                step="any"
                required
                value={values.longitude}
                onChange={(e) => updateField("longitude", e.target.value)}
                placeholder="81.9552"
                className="mt-1 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 font-mono tabular-nums text-[14px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              />
              {fieldErrors.longitude && (
                <p className="mt-1 text-[12px] text-[#7C241D]">{fieldErrors.longitude}</p>
              )}
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between gap-2">
              <label
                htmlFor="bp-tz"
                className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
              >
                IANA Timezone
              </label>
              <button
                type="button"
                onClick={() => updateField("iana_timezone", "")}
                className="font-mono text-[11px] text-[#7C241D] underline underline-offset-2 cursor-pointer"
              >
                Auto-resolve from coordinates
              </button>
            </div>
            <input
              id="bp-tz"
              name="iana_timezone"
              type="text"
              maxLength={64}
              value={values.iana_timezone}
              onChange={(e) => updateField("iana_timezone", e.target.value)}
              placeholder="Asia/Kolkata (leave blank to auto-resolve)"
              className="mt-1 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 font-mono text-[13px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            />
            <div className="mt-2 flex flex-wrap gap-1.5">
              {TIMEZONE_PRESETS.map((tz) => (
                <button
                  key={tz}
                  type="button"
                  onClick={() => updateField("iana_timezone", tz)}
                  className={`border px-2 py-0.5 font-mono text-[11px] rounded-[2px] cursor-pointer ${
                    values.iana_timezone === tz
                      ? "border-[#7C241D] bg-[#7C241D] text-[#FAF7F0]"
                      : "border-[#D8CFC0] bg-[#F5F0E6] text-[#5C5449] hover:border-[#9A6B26] hover:text-[#1E1B18]"
                  }`}
                >
                  {tz}
                </button>
              ))}
            </div>
            {fieldErrors.iana_timezone && (
              <p className="mt-1 text-[12px] text-[#7C241D]">{fieldErrors.iana_timezone}</p>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label
                htmlFor="bp-dst"
                className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
              >
                DST Ambiguity Policy
              </label>
              <select
                id="bp-dst"
                name="dst_ambiguity_policy"
                value={values.dst_ambiguity_policy}
                onChange={(e) =>
                  updateField("dst_ambiguity_policy", e.target.value as DstAmbiguityPolicy)
                }
                className="mt-1 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[13px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              >
                <option value="raise">raise — Reject DST fold cleanly (422)</option>
                <option value="earlier">earlier — First standard occurrence</option>
                <option value="later">later — Second standard occurrence</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="bp-place"
                className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
              >
                Place Name (Optional)
              </label>
              <input
                id="bp-place"
                name="place_name"
                type="text"
                maxLength={255}
                value={values.place_name}
                onChange={(e) => updateField("place_name", e.target.value)}
                placeholder="Anaparthy, Andhra Pradesh, India"
                className="mt-1 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[14px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              />
            </div>
          </div>

          <div className="border-t border-[#D8CFC0] pt-4 space-y-3">
            {activeIdemKey && (
              <p className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                Idempotency-Key: {activeIdemKey}
              </p>
            )}
            <div className="flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={onClose}
                className="border border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2 text-[13px] font-medium text-[#5C5449] rounded-[2px] hover:border-[#1E1B18] hover:text-[#1E1B18] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="border border-[#7C241D] bg-[#7C241D] px-5 py-2 text-[13px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-60 cursor-pointer disabled:cursor-not-allowed"
              >
                {submitting ? "Validating & Saving..." : "Save Immutable Profile"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
