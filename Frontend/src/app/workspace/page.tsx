import { Suspense } from "react";
import { WorkspaceClient } from "@/components/workspace/WorkspaceClient";

export default function WorkspacePage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-[#F5F0E6] text-[#5C5449] flex items-center justify-center font-mono text-[13px]">
          Opening archival workspace...
        </div>
      }
    >
      <WorkspaceClient />
    </Suspense>
  );
}
