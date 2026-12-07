"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { TaravyaApiError } from "@/lib/api-errors";

interface AuthFormCardProps {
  mode: "login" | "register";
}

function sanitizeNextPath(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) {
    return "/workspace";
  }
  return raw;
}

export function AuthFormCard({ mode }: AuthFormCardProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { status, login, register } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const nextPath = sanitizeNextPath(searchParams.get("next"));

  useEffect(() => {
    if (status === "authenticated") {
      router.replace(nextPath);
    }
  }, [nextPath, router, status]);

  const validateClient = (): boolean => {
    const nextFieldErrors: Record<string, string> = {};
    const trimmedEmail = email.trim();
    if (!trimmedEmail || !/^[^@\s]+@[^@\s.]+\.[^@\s]+$/.test(trimmedEmail)) {
      nextFieldErrors.email = "Enter a valid email address.";
    }
    if (mode === "register") {
      if (password.length < 8 || password.length > 128) {
        nextFieldErrors.password = "Password must be between 8 and 128 characters.";
      } else if (!/[a-zA-Z]/.test(password) || !/\d/.test(password)) {
        nextFieldErrors.password = "Password must include at least one letter and one digit.";
      }
      if (confirmPassword !== password) {
        nextFieldErrors.confirmPassword = "Password confirmation does not match.";
      }
    } else if (!password) {
      nextFieldErrors.password = "Enter your account password.";
    }

    setFieldErrors(nextFieldErrors);
    return Object.keys(nextFieldErrors).length === 0;
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorMsg(null);
    setErrorCode(null);
    setCorrelationId(null);

    if (!validateClient()) {
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "register") {
        await register(email, password);
      } else {
        await login(email, password);
      }
      router.replace(nextPath);
    } catch (err) {
      if (err instanceof TaravyaApiError) {
        setErrorMsg(err.message);
        setErrorCode(err.code);
        setCorrelationId(err.correlationId);
        if (Object.keys(err.fieldErrors).length > 0) {
          setFieldErrors(err.fieldErrors);
        }
      } else {
        setErrorMsg("Unexpected authentication error. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const isRegister = mode === "register";

  return (
    <main className="min-h-screen bg-[#F5F0E6] text-[#1E1B18] flex flex-col justify-between px-4 py-10">
      <div className="mx-auto w-full max-w-[460px] border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px]">
        {/* Classical archival header */}
        <div className="border-b border-[#D8CFC0] px-7 py-6">
          <div className="flex items-baseline justify-between gap-4">
            <span className="font-serif text-[26px] font-semibold tracking-tight text-[#1E1B18]">
              TARAVYA
            </span>
            <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-[#9A6B26] border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px]">
              Ledger Access
            </span>
          </div>
          <div className="mt-3 h-[2px] w-14 bg-[#7C241D]" />
          <h1 className="mt-4 font-serif text-[20px] font-medium text-[#1E1B18]">
            {isRegister ? "Register Practitioner Account" : "Sign In to Reference Ledger"}
          </h1>
          <p className="mt-1 text-[13px] leading-relaxed text-[#5C5449]">
            {isRegister
              ? "Create an isolated account for immutable birth profiles and Swiss Ephemeris charts."
              : "Authenticate to access your private birth profiles and astronomical calculations."}
          </p>
        </div>

        {/* Form body */}
        <form onSubmit={handleSubmit} noValidate className="px-7 py-6 space-y-5">
          {errorMsg && (
            <div
              role="alert"
              className="border border-[#7C241D] bg-[#F5F0E6] px-3.5 py-2.5 rounded-[2px] text-[13px]"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-[#7C241D]">{errorMsg}</span>
                {errorCode && (
                  <span className="font-mono text-[11px] text-[#5C5449]">{errorCode}</span>
                )}
              </div>
              {correlationId && (
                <p className="mt-1 font-mono text-[11px] text-[#5C5449] tabular-nums">
                  Ref ID: {correlationId}
                </p>
              )}
            </div>
          )}

          <div>
            <label
              htmlFor="auth-email"
              className="block text-[12px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
            >
              Email Address
            </label>
            <input
              id="auth-email"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                setFieldErrors((prev) => ({ ...prev, email: "" }));
              }}
              placeholder="astrologer@taravya.org"
              className="mt-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[14px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            />
            {fieldErrors.email && (
              <p className="mt-1 text-[12px] text-[#7C241D]">{fieldErrors.email}</p>
            )}
          </div>

          <div>
            <label
              htmlFor="auth-password"
              className="block text-[12px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
            >
              Password
            </label>
            <input
              id="auth-password"
              name="password"
              type="password"
              autoComplete={isRegister ? "new-password" : "current-password"}
              required
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                setFieldErrors((prev) => ({ ...prev, password: "" }));
              }}
              placeholder={isRegister ? "Min. 8 chars, letter + digit" : "Enter password"}
              className="mt-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[14px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none"
            />
            {fieldErrors.password && (
              <p className="mt-1 text-[12px] text-[#7C241D]">{fieldErrors.password}</p>
            )}
          </div>

          {isRegister && (
            <div>
              <label
                htmlFor="auth-confirm-password"
                className="block text-[12px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
              >
                Confirm Password
              </label>
              <input
                id="auth-confirm-password"
                name="confirmPassword"
                type="password"
                autoComplete="new-password"
                required
                value={confirmPassword}
                onChange={(e) => {
                  setConfirmPassword(e.target.value);
                  setFieldErrors((prev) => ({ ...prev, confirmPassword: "" }));
                }}
                placeholder="Re-enter password"
                className="mt-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 text-[14px] text-[#1E1B18] placeholder:text-[#5C5449]/60 rounded-[2px] focus:border-[#7C241D] focus:outline-none"
              />
              {fieldErrors.confirmPassword && (
                <p className="mt-1 text-[12px] text-[#7C241D]">{fieldErrors.confirmPassword}</p>
              )}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full border border-[#7C241D] bg-[#7C241D] px-4 py-2.5 text-[14px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] disabled:opacity-60 cursor-pointer disabled:cursor-not-allowed transition-colors"
          >
            {submitting
              ? isRegister
                ? "Creating Account..."
                : "Signing In..."
              : isRegister
                ? "Register Account"
                : "Sign In"}
          </button>

          <div className="border-t border-[#D8CFC0] pt-4 flex items-center justify-between text-[13px] text-[#5C5449]">
            <span>{isRegister ? "Already have an account?" : "Need a practitioner account?"}</span>
            <Link
              href={
                isRegister
                  ? `/login?next=${encodeURIComponent(nextPath)}`
                  : `/register?next=${encodeURIComponent(nextPath)}`
              }
              className="font-medium text-[#7C241D] underline underline-offset-4 hover:text-[#1E1B18]"
            >
              {isRegister ? "Sign In" : "Create Account"}
            </Link>
          </div>
        </form>
      </div>

      <footer className="mx-auto mt-8 max-w-[460px] text-center font-mono text-[11px] text-[#5C5449]">
        TARAVYA · Swiss Ephemeris Engine v1.2.0 · Archival Session Security (HttpOnly Cookie + In-Memory JWT)
      </footer>
    </main>
  );
}
