"use client";

import { useState } from "react";
import { GocharSnapshotTab } from "@/components/workspace/transits/GocharSnapshotTab";
import { TransitEventsTab } from "@/components/workspace/transits/TransitEventsTab";
import type { ProfileResponse } from "@/types/taravya";

interface TransitsWorkspaceProps {
  activeProfile: ProfileResponse | null;
  onSelectProfilesTab: () => void;
  onOpenNewProfileDrawer: () => void;
}

type TransitsSubTabId = "snapshot" | "events";

const TRANSITS_SUB_TABS: readonly { id: TransitsSubTabId; label: string }[] = [
  { id: "snapshot", label: "Gochar Snapshot" },
  { id: "events", label: "Ingresses & Stations" },
];

export function TransitsWorkspace({
  activeProfile,
  onSelectProfilesTab,
  onOpenNewProfileDrawer,
}: TransitsWorkspaceProps) {
  const [activeSubTab, setActiveSubTab] = useState<TransitsSubTabId>("snapshot");

  return (
    <div className="space-y-5">
      {/* Section Header */}
      <div className="border-b border-[#D8CFC0] pb-3 flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#9A6B26]">
            Gochar &amp; Planetary Motion
          </span>
          <h1 className="mt-1 font-serif text-[22px] font-semibold text-[#1E1B18]">
            Transits (Gochar) Workspace
          </h1>
          <p className="text-[12px] text-[#5C5449]">
            Evaluate real-time planetary transits against a natal chart with Vedha,
            Kakshya BAV bindus, Sade Sati, and exact ingress schedules.
          </p>
        </div>
      </div>

      {/* Archival Sub-Tabs */}
      <div
        role="tablist"
        aria-label="Transits Workspace Sections"
        className="flex flex-wrap gap-1 border-b border-[#D8CFC0]"
      >
        {TRANSITS_SUB_TABS.map((tab) => {
          const selected = activeSubTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={selected}
              onClick={() => setActiveSubTab(tab.id)}
              className={`px-4 py-2 text-[13px] font-medium border border-b-0 rounded-t-[2px] cursor-pointer transition-colors ${
                selected
                  ? "border-[#D8CFC0] bg-[#FAF7F0] text-[#7C241D] -mb-[1px] pb-[9px]"
                  : "border-transparent text-[#5C5449] hover:text-[#1E1B18] hover:bg-[#FAF7F0]/60"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {activeSubTab === "snapshot" ? (
        <GocharSnapshotTab
          activeProfile={activeProfile}
          onSelectProfilesTab={onSelectProfilesTab}
          onOpenNewProfileDrawer={onOpenNewProfileDrawer}
          onSwitchToEventsTab={() => setActiveSubTab("events")}
        />
      ) : (
        <TransitEventsTab activeProfile={activeProfile} />
      )}
    </div>
  );
}
