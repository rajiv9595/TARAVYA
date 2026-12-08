"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { BirthProfileFormModal } from "@/components/workspace/BirthProfileFormModal";
import { BirthProfilesLedger } from "@/components/workspace/BirthProfilesLedger";
import { AiAstrologerWorkspace } from "@/components/workspace/ai/AiAstrologerWorkspace";
import { DoshasRemediesWorkspace } from "@/components/workspace/doshas/DoshasRemediesWorkspace";
import { JaiminiWorkspace } from "@/components/workspace/jaimini/JaiminiWorkspace";
import { KPWorkspace } from "@/components/workspace/kp/KPWorkspace";
import { MatchmakingWorkspace } from "@/components/workspace/matchmaking/MatchmakingWorkspace";
import { MuhurtaWorkspace } from "@/components/workspace/muhurta/MuhurtaWorkspace";
import { NumerologyWorkspace } from "@/components/workspace/numerology/NumerologyWorkspace";
import { PanchangWorkspace } from "@/components/workspace/panchang/PanchangWorkspace";
import { PrashnaWorkspace } from "@/components/workspace/prashna/PrashnaWorkspace";
import { KundliPdfWorkspace } from "@/components/workspace/reports/KundliPdfWorkspace";
import { TransitsWorkspace } from "@/components/workspace/transits/TransitsWorkspace";
import { VarshaphalWorkspace } from "@/components/workspace/varshaphal/VarshaphalWorkspace";
import { VedicChartWorkspace } from "@/components/workspace/vedic/VedicChartWorkspace";
import { WesternWorkspace } from "@/components/workspace/western/WesternWorkspace";
import { validateKpHoraryInput } from "@/lib/ai-helpers";
import { fetchProfilesPage } from "@/lib/api-client";
import { TaravyaApiError } from "@/lib/api-errors";
import type { ProfileResponse } from "@/types/taravya";

type NavSectionId =
  | "profiles"
  | "vedic"
  | "kp"
  | "jaimini"
  | "western"
  | "numerology"
  | "matchmaking"
  | "panchang"
  | "transits"
  | "varshaphal"
  | "prashna"
  | "doshas-remedies"
  | "muhurta"
  | "ai-astrologer"
  | "kundli_pdf";

interface NavItem {
  id: NavSectionId;
  label: string;
  badge?: string;
}

const NAV_ITEMS: readonly NavItem[] = [
  { id: "profiles", label: "Birth Profiles" },
  { id: "vedic", label: "Vedic Chart (D1–D60)" },
  { id: "kp", label: "KP System (249)" },
  { id: "jaimini", label: "Jaimini Sutras" },
  { id: "western", label: "Western Tropical" },
  { id: "numerology", label: "Numerology" },
  { id: "matchmaking", label: "Matchmaking" },
  { id: "panchang", label: "Panchang" },
  { id: "transits", label: "Transits (Gochar)" },
  { id: "varshaphal", label: "Varshaphal (Annual)" },
  { id: "prashna", label: "Prashna & KP-249" },
  { id: "doshas-remedies", label: "Doshas & Remedies" },
  { id: "muhurta", label: "Sumuhurtam (Muhurta)" },
  { id: "ai-astrologer", label: "AI Astrologer" },
  { id: "kundli_pdf", label: "PDF Kundli" },
];

const PAGE_LIMIT = 20;

interface WorkspaceClientProps {
  initialSection?: NavSectionId;
}

export function WorkspaceClient({ initialSection }: WorkspaceClientProps = {}) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { status, user, apiAuth, logout } = useAuth();

  const [profiles, setProfiles] = useState<ProfileResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loadingProfiles, setLoadingProfiles] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [noticeBanner, setNoticeBanner] = useState<string | null>(null);

  const urlProfileId = searchParams.get("profileId");
  const urlSection = searchParams.get("section");
  const urlKpRaw = searchParams.get("kpHorary") ?? "";
  const urlPromptParam = searchParams.get("prompt");
  const urlKpCheck = validateKpHoraryInput(urlKpRaw);
  const urlKpHorary = urlKpCheck.ok ? urlKpCheck.value : null;

  const activeNav: NavSectionId =
    urlSection === "vedic" ||
    urlSection === "kp" ||
    urlSection === "jaimini" ||
    urlSection === "western" ||
    urlSection === "numerology" ||
    urlSection === "matchmaking" ||
    urlSection === "panchang" ||
    urlSection === "transits" ||
    urlSection === "varshaphal" ||
    urlSection === "prashna" ||
    urlSection === "doshas-remedies" ||
    urlSection === "muhurta" ||
    urlSection === "ai-astrologer" ||
    urlSection === "kundli_pdf"
      ? urlSection
      : (initialSection ?? "profiles");
  const [selectedProfileId, setSelectedProfileId] = useState<string | null>(null);

  useEffect(() => {
    if (status === "unauthenticated") {
      router.replace("/login");
    }
  }, [router, status]);

  const applyFetchedPage = useCallback(
    (page: { items: ProfileResponse[]; total: number; offset: number }) => {
      setProfiles(page.items);
      setTotal(page.total);
      setOffset(page.offset);
      setLoadError(null);
      setSelectedProfileId((prev) => {
        if (urlProfileId && page.items.some((item) => item.id === urlProfileId)) {
          return urlProfileId;
        }
        if (prev && page.items.some((item) => item.id === prev)) {
          return prev;
        }
        return page.items[0]?.id ?? null;
      });
    },
    [urlProfileId],
  );

  const loadProfiles = useCallback(
    async (nextOffset: number) => {
      if (status !== "authenticated") {
        return;
      }
      setLoadingProfiles(true);
      setLoadError(null);
      try {
        const page = await fetchProfilesPage(apiAuth, {
          limit: PAGE_LIMIT,
          offset: nextOffset,
        });
        applyFetchedPage(page);
      } catch (err) {
        if (err instanceof TaravyaApiError) {
          if (err.status === 401) {
            router.replace("/login");
            return;
          }
          setLoadError(`${err.message} (${err.code})`);
        } else {
          setLoadError("Unable to load birth profiles from backend.");
        }
      } finally {
        setLoadingProfiles(false);
      }
    },
    [apiAuth, applyFetchedPage, router, status],
  );

  useEffect(() => {
    if (status !== "authenticated") {
      return;
    }
    let active = true;
    void (async () => {
      try {
        const page = await fetchProfilesPage(apiAuth, {
          limit: PAGE_LIMIT,
          offset: 0,
        });
        if (!active) {
          return;
        }
        applyFetchedPage(page);
      } catch (err) {
        if (!active) {
          return;
        }
        if (err instanceof TaravyaApiError) {
          if (err.status === 401) {
            router.replace("/login");
            return;
          }
          setLoadError(`${err.message} (${err.code})`);
        } else {
          setLoadError("Unable to load birth profiles from backend.");
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [apiAuth, applyFetchedPage, router, status]);

  const selectActiveProfile = useCallback(
    (profileId: string) => {
      setSelectedProfileId(profileId);
      const nextParams = new URLSearchParams(searchParams.toString());
      nextParams.set("profileId", profileId);
      const basePath = pathname === "/muhurta" && !urlSection ? "/muhurta" : "/workspace";
      router.replace(`${basePath}?${nextParams.toString()}`);
    },
    [pathname, router, searchParams, urlSection],
  );

  const setSection = useCallback(
    (nextSection: NavSectionId) => {
      const nextParams = new URLSearchParams(searchParams.toString());
      nextParams.delete("kpHorary");
      nextParams.delete("prompt");
      if (nextSection === "profiles") {
        nextParams.delete("section");
      } else {
        nextParams.set("section", nextSection);
      }
      const pid = urlProfileId ?? selectedProfileId;
      if (pid) {
        nextParams.set("profileId", pid);
      }
      const qs = nextParams.toString();
      router.replace(qs ? `/workspace?${qs}` : "/workspace");
    },
    [router, searchParams, selectedProfileId, urlProfileId],
  );

  const navigateFromPrashnaToAi = useCallback(
    (kpSeed: number | null, question: string) => {
      const nextParams = new URLSearchParams(searchParams.toString());
      nextParams.set("section", "ai-astrologer");
      const pid = urlProfileId ?? selectedProfileId;
      if (pid) {
        nextParams.set("profileId", pid);
      }
      if (kpSeed !== null) {
        nextParams.set("kpHorary", String(kpSeed));
      } else {
        nextParams.delete("kpHorary");
      }
      const cleanedQ = question.trim();
      if (cleanedQ) {
        nextParams.set("prompt", cleanedQ);
      } else {
        nextParams.delete("prompt");
      }
      router.replace(`/workspace?${nextParams.toString()}`);
    },
    [router, searchParams, selectedProfileId, urlProfileId],
  );

  const handleProfileCreated = useCallback(
    (profile: ProfileResponse, replayed: boolean) => {
      setNoticeBanner(
        replayed
          ? `Idempotent replay confirmed for "${profile.name}".`
          : `Saved immutable birth profile "${profile.name}".`,
      );
      setSelectedProfileId(profile.id);
      const nextParams = new URLSearchParams(searchParams.toString());
      nextParams.set("profileId", profile.id);
      const basePath = pathname === "/muhurta" && !urlSection ? "/muhurta" : "/workspace";
      router.replace(`${basePath}?${nextParams.toString()}`);
      void loadProfiles(0);
    },
    [loadProfiles, pathname, router, searchParams, urlSection],
  );

  if (status === "loading" || status === "unauthenticated") {
    return (
      <div className="min-h-screen bg-[#F5F0E6] text-[#1E1B18] flex items-center justify-center px-4">
        <div className="border border-[#D8CFC0] bg-[#FAF7F0] px-6 py-4 rounded-[2px] font-mono text-[13px] text-[#5C5449]">
          Verifying archival session...
        </div>
      </div>
    );
  }

  const activeProfile =
    profiles.find((item) => item.id === (urlProfileId ?? selectedProfileId)) ??
    profiles[0] ??
    null;

  return (
    <div className="min-h-screen bg-[#F5F0E6] text-[#1E1B18] flex flex-col">
      {/* Top Archival Ledger Header Bar */}
      <header className="border-b border-[#D8CFC0] bg-[#FAF7F0] px-5 py-3 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="flex items-baseline gap-2.5">
            <span className="font-serif text-[22px] font-semibold tracking-tight text-[#1E1B18]">
              TARAVYA
            </span>
          </div>
          <span className="hidden md:inline-block h-4 w-[1px] bg-[#D8CFC0]" />
          <span className="hidden md:inline text-[12px] text-[#5C5449]">
            Classical Jyotish &amp; Astrology
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Active Profile Selector */}
          <div className="flex items-center gap-2">
            <label
              htmlFor="active-profile-select"
              className="hidden lg:inline text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
            >
              Profile
            </label>
            <select
              id="active-profile-select"
              value={activeProfile?.id ?? ""}
              disabled={profiles.length === 0}
              onChange={(e) => {
                if (e.target.value) {
                  selectActiveProfile(e.target.value);
                }
              }}
              className="border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1.5 font-mono text-[12px] text-[#1E1B18] rounded-[2px] focus:border-[#7C241D] focus:outline-none max-w-[230px]"
            >
              {profiles.length === 0 ? (
                <option value="">No profiles recorded</option>
              ) : (
                profiles.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} ({item.birth_date})
                  </option>
                ))
              )}
            </select>
          </div>

          <button
            type="button"
            onClick={() => {
              setDrawerOpen(true);
            }}
            className="border border-[#7C241D] bg-[#7C241D] px-3 py-1.5 text-[12px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
          >
            + New Birth Profile
          </button>

          {/* Authenticated User Email */}
          {user && (
            <div className="flex items-center border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 rounded-[2px]">
              <span className="text-[12px] text-[#1E1B18]">{user.email}</span>
            </div>
          )}

          <button
            type="button"
            onClick={() => void logout()}
            className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-1.5 text-[12px] font-medium text-[#5C5449] rounded-[2px] hover:border-[#7C241D] hover:text-[#7C241D] cursor-pointer"
          >
            Sign Out
          </button>
        </div>
      </header>

      {/* Main Split Ledger Workspace */}
      <div className="flex-1 flex flex-col md:flex-row">
        {/* Left Navigation Rail */}
        <aside className="w-full md:w-64 shrink-0 border-b md:border-b-0 md:border-r border-[#D8CFC0] bg-[#FAF7F0] flex flex-col justify-between">
          <nav aria-label="Workspace Sections" className="p-3 space-y-1">
            <div className="px-2.5 pb-2 pt-1 font-mono text-[10px] uppercase tracking-[0.12em] text-[#5C5449]">
              Sections
            </div>
            {NAV_ITEMS.map((item) => {
              const isActive = activeNav === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setSection(item.id)}
                  className={`w-full text-left px-3 py-2 text-[13px] rounded-[2px] flex items-center justify-between gap-2 cursor-pointer transition-colors ${
                    isActive
                      ? "bg-[#F5F0E6] border border-[#D8CFC0] border-l-4 border-l-[#7C241D] font-semibold text-[#1E1B18]"
                      : "border border-transparent text-[#5C5449] hover:bg-[#F5F0E6]/60 hover:text-[#1E1B18]"
                  }`}
                >
                  <span>{item.label}</span>
                  {item.badge && (
                    <span className="font-mono text-[10px] text-[#9A6B26] border border-[#D8CFC0] bg-[#FAF7F0] px-1.5 py-0.5 rounded-[2px]">
                      {item.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Compact Active Profile Summary in Rail */}
          <div className="border-t border-[#D8CFC0] p-4 space-y-2 text-[12px]">
            <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
              Active Profile
            </div>
            {activeProfile ? (
              <div className="space-y-1">
                <div className="font-serif font-medium text-[#1E1B18] truncate">
                  {activeProfile.name}
                </div>
                <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                  {activeProfile.birth_date} · {activeProfile.birth_time}
                </div>
                <div className="font-mono text-[11px] text-[#5C5449] truncate">
                  {activeProfile.iana_timezone}
                </div>
              </div>
            ) : (
              <p className="text-[12px] text-[#5C5449]">No active native selected.</p>
            )}
          </div>
        </aside>

        {/* Primary Workspace Pane */}
        <main className="flex-1 min-w-0 p-6 md:p-8 max-w-7xl">
          {noticeBanner && (
            <div className="mb-5 border border-[#9A6B26] bg-[#FAF7F0] px-4 py-2.5 rounded-[2px] flex items-center justify-between gap-4 text-[13px] text-[#1E1B18]">
              <span>{noticeBanner}</span>
              <button
                type="button"
                onClick={() => setNoticeBanner(null)}
                className="font-mono text-[11px] text-[#5C5449] hover:text-[#1E1B18] cursor-pointer"
              >
                Dismiss
              </button>
            </div>
          )}

          {activeNav === "profiles" ? (
            <BirthProfilesLedger
              profiles={profiles}
              total={total}
              limit={PAGE_LIMIT}
              offset={offset}
              loading={loadingProfiles}
              errorMsg={loadError}
              activeProfileId={activeProfile?.id ?? null}
              onSelectProfile={(prof) => selectActiveProfile(prof.id)}
              onPageChange={(nextOffset) => void loadProfiles(nextOffset)}
              onOpenNewDrawer={() => setDrawerOpen(true)}
            />
          ) : activeNav === "vedic" ? (
            <VedicChartWorkspace
              key={activeProfile?.id ?? "no-profile"}
              activeProfile={activeProfile}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
            />
          ) : activeNav === "kp" ? (
            <KPWorkspace
              key={activeProfile?.id ?? "no-profile"}
              activeProfile={activeProfile}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
            />
          ) : activeNav === "jaimini" ? (
            <JaiminiWorkspace
              key={activeProfile?.id ?? "no-profile"}
              activeProfile={activeProfile}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
            />
          ) : activeNav === "western" ? (
            <WesternWorkspace
              key={activeProfile?.id ?? "no-profile"}
              activeProfile={activeProfile}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
            />
          ) : activeNav === "numerology" ? (
            <NumerologyWorkspace
              key={activeProfile?.id ?? "no-profile"}
              activeProfile={activeProfile}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
            />
          ) : activeNav === "matchmaking" ? (
            <MatchmakingWorkspace
              key={`${activeProfile?.id ?? "no-profile"}:${profiles.length}`}
              profiles={profiles}
              activeProfile={activeProfile}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
            />
          ) : activeNav === "panchang" ? (
            <PanchangWorkspace
              key={activeProfile?.id ?? "adhoc-panchang"}
              profiles={profiles}
              activeProfile={activeProfile}
            />
          ) : activeNav === "transits" ? (
            <TransitsWorkspace
              key={activeProfile?.id ?? "no-profile-transits"}
              activeProfile={activeProfile}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
            />
          ) : activeNav === "varshaphal" ? (
            <VarshaphalWorkspace
              key={activeProfile?.id ?? "no-profile-varshaphal"}
              activeProfile={activeProfile}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
            />
          ) : activeNav === "prashna" ? (
            <PrashnaWorkspace
              key={activeProfile?.id ?? "no-profile-prashna"}
              activeProfile={activeProfile}
              onInterpretInAi={navigateFromPrashnaToAi}
            />
          ) : activeNav === "doshas-remedies" ? (
            <DoshasRemediesWorkspace
              key={activeProfile?.id ?? "no-profile-doshas"}
              activeProfile={activeProfile}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
              onNavigateToMatchmaking={() => setSection("matchmaking")}
            />
          ) : activeNav === "muhurta" ? (
            <MuhurtaWorkspace
              key={activeProfile?.id ?? "adhoc-muhurta"}
              profiles={profiles}
              activeProfile={activeProfile}
            />
          ) : activeNav === "ai-astrologer" ? (
            <AiAstrologerWorkspace
              key={`${activeProfile?.id ?? "no-profile-ai"}:${urlKpHorary ?? "none"}`}
              activeProfile={activeProfile}
              initialKpHorary={urlKpHorary}
              initialPrompt={urlPromptParam}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
            />
          ) : (
            <KundliPdfWorkspace
              key={activeProfile?.id ?? "no-profile"}
              activeProfile={activeProfile}
              onSelectProfilesTab={() => setSection("profiles")}
              onOpenNewProfileDrawer={() => setDrawerOpen(true)}
            />
          )}
        </main>
      </div>

      {/* Birth Profile Drawer Modal */}
      {drawerOpen && (
        <BirthProfileFormModal
          onClose={() => setDrawerOpen(false)}
          onCreated={handleProfileCreated}
        />
      )}
    </div>
  );
}
