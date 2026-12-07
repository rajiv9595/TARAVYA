"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/providers/AuthProvider";
import { BirthProfileFormModal } from "@/components/workspace/BirthProfileFormModal";
import { BirthProfilesLedger } from "@/components/workspace/BirthProfilesLedger";
import { JaiminiWorkspace } from "@/components/workspace/jaimini/JaiminiWorkspace";
import { KPWorkspace } from "@/components/workspace/kp/KPWorkspace";
import { NumerologyWorkspace } from "@/components/workspace/numerology/NumerologyWorkspace";
import { VedicChartWorkspace } from "@/components/workspace/vedic/VedicChartWorkspace";
import { WesternWorkspace } from "@/components/workspace/western/WesternWorkspace";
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
  { id: "matchmaking", label: "Matchmaking & Panchang", badge: "M4" },
  { id: "kundli_pdf", label: "PDF Kundli", badge: "M4" },
];

const UPCOMING_DETAILS: Record<
  Exclude<
    NavSectionId,
    "profiles" | "vedic" | "kp" | "jaimini" | "western" | "numerology"
  >,
  { title: string; milestone: string; endpoint: string; description: string }
> = {
  matchmaking: {
    title: "Ashtakoota Guna Milan & Sunrise Panchang",
    milestone: "Frontend Milestone 4",
    endpoint: "POST /api/v1/matchmaking · /panchang",
    description:
      "36-point bilateral compatibility with Nadi/Bhakoot cancellation rules, Manglik evaluation, and sunrise-anchored Panchang.",
  },
  kundli_pdf: {
    title: "Asynchronous Kundli PDF Dossier & Job Queue",
    milestone: "Frontend Milestone 4",
    endpoint: "POST /api/v1/reports/kundli · GET /api/v1/jobs/{id}",
    description:
      "Enqueue background ARQ PDF report generation with real-time job status polling and direct PDF artifact download.",
  },
};

const PAGE_LIMIT = 20;

export function WorkspaceClient() {
  const router = useRouter();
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
  const activeNav: NavSectionId =
    urlSection === "vedic" ||
    urlSection === "kp" ||
    urlSection === "jaimini" ||
    urlSection === "western" ||
    urlSection === "numerology" ||
    urlSection === "matchmaking" ||
    urlSection === "kundli_pdf"
      ? urlSection
      : "profiles";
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
      router.replace(`/workspace?${nextParams.toString()}`);
    },
    [router, searchParams],
  );

  const setSection = useCallback(
    (nextSection: NavSectionId) => {
      const nextParams = new URLSearchParams(searchParams.toString());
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
      router.replace(`/workspace?${nextParams.toString()}`);
      void loadProfiles(0);
    },
    [loadProfiles, router, searchParams],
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
            <span className="hidden sm:inline font-mono text-[11px] uppercase tracking-[0.1em] text-[#9A6B26] border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px]">
              Engine v1.2.0
            </span>
          </div>
          <span className="hidden md:inline-block h-4 w-[1px] bg-[#D8CFC0]" />
          <span className="hidden md:inline text-[12px] text-[#5C5449]">
            Classical Jyotish &amp; Ephemeris Ledger
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Active Profile Selector */}
          <div className="flex items-center gap-2">
            <label
              htmlFor="active-profile-select"
              className="hidden lg:inline text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]"
            >
              Native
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

          {/* Authenticated Principal Badge */}
          {user && (
            <div className="flex items-center gap-2 border border-[#D8CFC0] bg-[#F5F0E6] px-2.5 py-1 rounded-[2px]">
              <span className="text-[12px] text-[#1E1B18]">{user.email}</span>
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#9A6B26] border border-[#D8CFC0] bg-[#FAF7F0] px-1.5 py-0.5 rounded-[2px]">
                {user.role}
              </span>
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
              Reference Sections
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

          {/* Compact Archival Metadata Footer in Rail */}
          <div className="border-t border-[#D8CFC0] p-4 space-y-2 text-[12px]">
            <div className="font-mono text-[10px] uppercase tracking-[0.1em] text-[#9A6B26]">
              Session Ledger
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
          ) : (
            <section className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-6 space-y-4">
              <div className="flex items-center justify-between gap-3 border-b border-[#D8CFC0] pb-3">
                <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-[#9A6B26]">
                  {UPCOMING_DETAILS[activeNav].milestone}
                </span>
                <span className="font-mono text-[11px] text-[#5C5449] border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px]">
                  {UPCOMING_DETAILS[activeNav].endpoint}
                </span>
              </div>
              <h1 className="font-serif text-[22px] font-semibold text-[#1E1B18]">
                {UPCOMING_DETAILS[activeNav].title}
              </h1>
              <p className="text-[14px] leading-relaxed text-[#5C5449]">
                {UPCOMING_DETAILS[activeNav].description}
              </p>
              <div className="pt-2">
                <button
                  type="button"
                  onClick={() => setSection("profiles")}
                  className="border border-[#7C241D] bg-[#7C241D] px-4 py-2 text-[13px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
                >
                  Return to Birth Profiles Registry
                </button>
              </div>
            </section>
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
