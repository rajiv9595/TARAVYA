import { Suspense } from "react";
import { AuthFormCard } from "@/components/auth/AuthFormCard";

export default function RegisterPage() {
  return (
    <Suspense
      fallback={
        <main className="min-h-screen bg-[#F5F0E6] text-[#5C5449] flex items-center justify-center text-[13px]">
          Preparing registration ledger...
        </main>
      }
    >
      <AuthFormCard mode="register" />
    </Suspense>
  );
}
