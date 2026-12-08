import { Suspense } from "react";
import { DevGatewayClient } from "@/components/dev/DevGatewayClient";

export default function DevGatewayPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-[#F5F0E6] text-[#5C5449] flex items-center justify-center font-mono text-[13px]">
          Opening Developer Knowledge Gateway...
        </div>
      }
    >
      <DevGatewayClient />
    </Suspense>
  );
}
