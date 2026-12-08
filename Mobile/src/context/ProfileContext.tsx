import AsyncStorage from "@react-native-async-storage/async-storage";
import { extractApiErrorMessage } from "@taravya/shared/helpers/api-errors";
import type { ProfileResponse } from "@taravya/shared/types/taravya";
import type { AyanamsaOption } from "@taravya/shared/types/vedic";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useAuth } from "@/context/AuthContext";
import { mobileApi } from "@/lib/api";
import {
  createPreferencesRepository,
  DEFAULT_MOBILE_PREFERENCES,
  toggleHiddenProfileId,
  type ChartStylePreference,
  type MobileVaultPreferences,
} from "@/lib/preferences";

export interface ProfileContextValue {
  profiles: ProfileResponse[];
  visibleProfiles: ProfileResponse[];
  hiddenProfiles: ProfileResponse[];
  totalCount: number;
  activeProfile: ProfileResponse | null;
  preferences: MobileVaultPreferences;
  loadingProfiles: boolean;
  profilesError: string | null;
  switcherOpen: boolean;
  setSwitcherOpen: (open: boolean) => void;
  refreshProfiles: () => Promise<void>;
  selectProfile: (profileId: string) => Promise<void>;
  prependProfile: (profile: ProfileResponse) => Promise<void>;
  setChartStyle: (chartStyle: ChartStylePreference) => Promise<void>;
  setAyanamsa: (ayanamsa: AyanamsaOption) => Promise<void>;
  toggleHideProfile: (profileId: string, hide: boolean) => Promise<void>;
}

const ProfileContext = createContext<ProfileContextValue | null>(null);
const prefsRepo = createPreferencesRepository(AsyncStorage);

export function ProfileProvider({ children }: { children: ReactNode }) {
  const { status, user } = useAuth();

  const [profiles, setProfiles] = useState<ProfileResponse[]>([]);
  const [totalCount, setTotalCount] = useState<number>(0);
  const [loadedForUserId, setLoadedForUserId] = useState<string | null>(null);
  const [manualRefreshing, setManualRefreshing] = useState<boolean>(false);
  const [preferences, setPreferences] = useState<MobileVaultPreferences>(
    DEFAULT_MOBILE_PREFERENCES,
  );
  const [profilesError, setProfilesError] = useState<string | null>(null);
  const [switcherOpen, setSwitcherOpen] = useState<boolean>(false);

  const prefsRef = useRef<MobileVaultPreferences>(DEFAULT_MOBILE_PREFERENCES);

  const persistPrefs = useCallback(async (next: MobileVaultPreferences) => {
    prefsRef.current = next;
    setPreferences(next);
    try {
      await prefsRepo.save(next);
    } catch {
      // Ignore storage persistence errors cleanly after updating memory state.
    }
  }, []);

  const refreshProfiles = useCallback(async () => {
    if (status !== "authenticated" || !user) {
      return;
    }
    setManualRefreshing(true);
    setProfilesError(null);
    try {
      const page = await mobileApi.fetchProfilesPage({ limit: 100, offset: 0 });
      setProfiles(page.items);
      setTotalCount(page.total);
      setLoadedForUserId(user.id);
    } catch (err) {
      setProfilesError(
        extractApiErrorMessage(err, "Unable to load saved birth profiles right now."),
      );
      setLoadedForUserId(user.id);
    } finally {
      setManualRefreshing(false);
    }
  }, [status, user]);

  useEffect(() => {
    let active = true;
    void (async () => {
      const loaded = await prefsRepo.load();
      if (active) {
        prefsRef.current = loaded;
        setPreferences(loaded);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (status !== "authenticated" || !user) {
      return;
    }
    let active = true;
    const currentUserId = user.id;
    void (async () => {
      try {
        const page = await mobileApi.fetchProfilesPage({ limit: 100, offset: 0 });
        if (active) {
          setProfiles(page.items);
          setTotalCount(page.total);
          setProfilesError(null);
          setLoadedForUserId(currentUserId);
        }
      } catch (err) {
        if (active) {
          setProfilesError(
            extractApiErrorMessage(err, "Unable to load saved birth profiles right now."),
          );
          setLoadedForUserId(currentUserId);
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [status, user]);

  const effectiveProfiles = useMemo(
    () => (status === "authenticated" ? profiles : []),
    [status, profiles],
  );
  const effectiveTotal = status === "authenticated" ? totalCount : 0;
  const effectiveError = status === "authenticated" ? profilesError : null;
  const effectiveSwitcherOpen = status === "authenticated" && switcherOpen;
  const loadingProfiles =
    manualRefreshing ||
    (status === "authenticated" && user !== null && loadedForUserId !== user.id);

  const hiddenSet = useMemo(
    () => new Set(preferences.hiddenProfileIds),
    [preferences.hiddenProfileIds],
  );

  const visibleProfiles = useMemo(
    () => effectiveProfiles.filter((p) => !hiddenSet.has(p.id)),
    [effectiveProfiles, hiddenSet],
  );

  const hiddenProfiles = useMemo(
    () => effectiveProfiles.filter((p) => hiddenSet.has(p.id)),
    [effectiveProfiles, hiddenSet],
  );

  const activeProfile = useMemo(() => {
    if (effectiveProfiles.length === 0) {
      return null;
    }
    if (preferences.activeProfileId) {
      const visibleMatch = visibleProfiles.find(
        (p) => p.id === preferences.activeProfileId,
      );
      if (visibleMatch) {
        return visibleMatch;
      }
      const anyMatch = effectiveProfiles.find(
        (p) => p.id === preferences.activeProfileId,
      );
      if (anyMatch && visibleProfiles.length === 0) {
        return anyMatch;
      }
    }
    return visibleProfiles[0] ?? effectiveProfiles[0] ?? null;
  }, [effectiveProfiles, visibleProfiles, preferences.activeProfileId]);

  const selectProfile = useCallback(
    async (profileId: string) => {
      const next: MobileVaultPreferences = {
        ...prefsRef.current,
        activeProfileId: profileId,
        hiddenProfileIds: toggleHiddenProfileId(
          prefsRef.current.hiddenProfileIds,
          profileId,
          false,
        ),
      };
      await persistPrefs(next);
    },
    [persistPrefs],
  );

  const prependProfile = useCallback(
    async (profile: ProfileResponse) => {
      setProfiles((prev) => {
        const exists = prev.some((item) => item.id === profile.id);
        return exists ? prev : [profile, ...prev];
      });
      setTotalCount((prev) => Math.max(prev + 1, 1));
      await persistPrefs({
        ...prefsRef.current,
        activeProfileId: profile.id,
        hiddenProfileIds: toggleHiddenProfileId(
          prefsRef.current.hiddenProfileIds,
          profile.id,
          false,
        ),
      });
    },
    [persistPrefs],
  );

  const setChartStyle = useCallback(
    async (chartStyle: ChartStylePreference) => {
      await persistPrefs({ ...prefsRef.current, chartStyle });
    },
    [persistPrefs],
  );

  const setAyanamsa = useCallback(
    async (ayanamsa: AyanamsaOption) => {
      await persistPrefs({ ...prefsRef.current, ayanamsa });
    },
    [persistPrefs],
  );

  const toggleHideProfile = useCallback(
    async (profileId: string, hide: boolean) => {
      const nextHidden = toggleHiddenProfileId(
        prefsRef.current.hiddenProfileIds,
        profileId,
        hide,
      );
      const nextActive =
        hide && prefsRef.current.activeProfileId === profileId
          ? effectiveProfiles.find(
              (p) => p.id !== profileId && !nextHidden.includes(p.id),
            )?.id ?? null
          : prefsRef.current.activeProfileId;

      await persistPrefs({
        ...prefsRef.current,
        activeProfileId: nextActive,
        hiddenProfileIds: nextHidden,
      });
    },
    [persistPrefs, effectiveProfiles],
  );

  const value = useMemo<ProfileContextValue>(
    () => ({
      profiles: effectiveProfiles,
      visibleProfiles,
      hiddenProfiles,
      totalCount: effectiveTotal,
      activeProfile,
      preferences,
      loadingProfiles,
      profilesError: effectiveError,
      switcherOpen: effectiveSwitcherOpen,
      setSwitcherOpen,
      refreshProfiles,
      selectProfile,
      prependProfile,
      setChartStyle,
      setAyanamsa,
      toggleHideProfile,
    }),
    [
      effectiveProfiles,
      visibleProfiles,
      hiddenProfiles,
      effectiveTotal,
      activeProfile,
      preferences,
      loadingProfiles,
      effectiveError,
      effectiveSwitcherOpen,
      refreshProfiles,
      selectProfile,
      prependProfile,
      setChartStyle,
      setAyanamsa,
      toggleHideProfile,
    ],
  );

  return <ProfileContext.Provider value={value}>{children}</ProfileContext.Provider>;
}

export function useProfiles(): ProfileContextValue {
  const ctx = useContext(ProfileContext);
  if (!ctx) {
    throw new Error("useProfiles must be used inside <ProfileProvider />");
  }
  return ctx;
}
