"use client";

import type { ProfileResponse } from "@/types/taravya";

interface BirthProfilesLedgerProps {
  profiles: ProfileResponse[];
  total: number;
  limit: number;
  offset: number;
  loading: boolean;
  errorMsg: string | null;
  activeProfileId: string | null;
  onSelectProfile: (profile: ProfileResponse) => void;
  onPageChange: (nextOffset: number) => void;
  onOpenNewDrawer: () => void;
}

export function BirthProfilesLedger({
  profiles,
  total,
  limit,
  offset,
  loading,
  errorMsg,
  activeProfileId,
  onSelectProfile,
  onPageChange,
  onOpenNewDrawer,
}: BirthProfilesLedgerProps) {
  const activeProfile = profiles.find((p) => p.id === activeProfileId) ?? profiles[0] ?? null;
  const startRow = total === 0 ? 0 : offset + 1;
  const endRow = Math.min(offset + profiles.length, total);
  const canPrev = offset > 0;
  const canNext = offset + limit < total;

  return (
    <div className="space-y-6">
      {/* Page Title & Active Summary */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#D8CFC0] pb-4">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-[#9A6B26]">
            Archival Ledger · Section I
          </p>
          <h1 className="mt-1 font-serif text-[24px] font-semibold text-[#1E1B18]">
            Birth Profiles Registry
          </h1>
          <p className="mt-1 text-[13px] text-[#5C5449]">
            Immutable native birth events anchored to WGS84 coordinates and historical IANA tzdata.
          </p>
        </div>

        <button
          type="button"
          onClick={onOpenNewDrawer}
          className="border border-[#7C241D] bg-[#7C241D] px-4 py-2 text-[13px] font-medium text-[#FAF7F0] rounded-[2px] hover:bg-[#661D17] cursor-pointer"
        >
          + New Birth Profile
        </button>
      </div>

      {/* Selected Profile Specification Card */}
      {activeProfile && (
        <section
          aria-label="Active Birth Profile Record"
          className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5"
        >
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#D8CFC0] pb-3">
            <div>
              <span className="font-mono text-[11px] uppercase tracking-[0.1em] text-[#7C241D] border border-[#7C241D]/40 bg-[#F5F0E6] px-2 py-0.5 rounded-[2px]">
                Active Native
              </span>
              <h2 className="mt-2 font-serif text-[19px] font-semibold text-[#1E1B18]">
                {activeProfile.name}
              </h2>
              {activeProfile.place_name && (
                <p className="mt-0.5 text-[13px] text-[#5C5449]">{activeProfile.place_name}</p>
              )}
            </div>
            <div className="text-right font-mono text-[11px] text-[#5C5449] tabular-nums space-y-0.5">
              <div>UUID: {activeProfile.id}</div>
              <div>DST Policy: {activeProfile.dst_ambiguity_policy.toUpperCase()}</div>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="border-l-2 border-[#9A6B26] pl-3">
              <div className="text-[11px] uppercase tracking-[0.06em] text-[#5C5449]">
                Local Date
              </div>
              <div className="mt-0.5 font-mono text-[14px] font-medium text-[#1E1B18] tabular-nums">
                {activeProfile.birth_date}
              </div>
            </div>
            <div className="border-l-2 border-[#9A6B26] pl-3">
              <div className="text-[11px] uppercase tracking-[0.06em] text-[#5C5449]">
                Local Time
              </div>
              <div className="mt-0.5 font-mono text-[14px] font-medium text-[#1E1B18] tabular-nums">
                {activeProfile.birth_time}
              </div>
            </div>
            <div className="border-l-2 border-[#9A6B26] pl-3">
              <div className="text-[11px] uppercase tracking-[0.06em] text-[#5C5449]">
                IANA Timezone
              </div>
              <div className="mt-0.5 font-mono text-[13px] font-medium text-[#1E1B18]">
                {activeProfile.iana_timezone}
              </div>
            </div>
            <div className="border-l-2 border-[#9A6B26] pl-3">
              <div className="text-[11px] uppercase tracking-[0.06em] text-[#5C5449]">
                Latitude / Longitude
              </div>
              <div className="mt-0.5 font-mono text-[13px] font-medium text-[#1E1B18] tabular-nums">
                {activeProfile.latitude.toFixed(4)}°, {activeProfile.longitude.toFixed(4)}°
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Error banner */}
      {errorMsg && (
        <div
          role="alert"
          className="border border-[#7C241D] bg-[#FAF7F0] px-4 py-3 rounded-[2px] text-[13px] text-[#7C241D]"
        >
          {errorMsg}
        </div>
      )}

      {/* Paginated Birth Profiles Ledger Table */}
      <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6] text-[11px] font-semibold uppercase tracking-[0.07em] text-[#5C5449]">
                <th className="px-4 py-3">Name &amp; Place</th>
                <th className="px-4 py-3">Birth Date</th>
                <th className="px-4 py-3">Local Time</th>
                <th className="px-4 py-3">Timezone</th>
                <th className="px-4 py-3">Coordinates</th>
                <th className="px-4 py-3">DST</th>
                <th className="px-4 py-3 text-right">Ledger Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#D8CFC0] text-[13px]">
              {loading && profiles.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-[#5C5449]">
                    Loading immutable birth records...
                  </td>
                </tr>
              ) : profiles.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-[#5C5449]">
                    No birth profiles recorded for this account yet. Select{" "}
                    <button
                      type="button"
                      onClick={onOpenNewDrawer}
                      className="font-medium text-[#7C241D] underline underline-offset-4 cursor-pointer"
                    >
                      + New Birth Profile
                    </button>{" "}
                    to add your first record.
                  </td>
                </tr>
              ) : (
                profiles.map((prof) => {
                  const isSelected = activeProfile?.id === prof.id;
                  return (
                    <tr
                      key={prof.id}
                      onClick={() => onSelectProfile(prof)}
                      className={`cursor-pointer transition-colors ${
                        isSelected
                          ? "bg-[#F5F0E6] border-l-4 border-l-[#7C241D]"
                          : "hover:bg-[#F5F0E6]/70"
                      }`}
                    >
                      <td className="px-4 py-3">
                        <div className="font-serif font-medium text-[#1E1B18]">{prof.name}</div>
                        <div className="text-[12px] text-[#5C5449]">
                          {prof.place_name || "Unspecified place"}
                        </div>
                      </td>
                      <td className="px-4 py-3 font-mono tabular-nums text-[#1E1B18]">
                        {prof.birth_date}
                      </td>
                      <td className="px-4 py-3 font-mono tabular-nums text-[#1E1B18]">
                        {prof.birth_time}
                      </td>
                      <td className="px-4 py-3 font-mono text-[12px] text-[#5C5449]">
                        {prof.iana_timezone}
                      </td>
                      <td className="px-4 py-3 font-mono tabular-nums text-[12px] text-[#1E1B18]">
                        {prof.latitude.toFixed(4)}, {prof.longitude.toFixed(4)}
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] uppercase text-[#5C5449]">
                        {prof.dst_ambiguity_policy}
                      </td>
                      <td className="px-4 py-3 text-right">
                        {isSelected ? (
                          <span className="inline-block border border-[#7C241D] bg-[#7C241D] px-2 py-0.5 font-mono text-[11px] text-[#FAF7F0] rounded-[2px]">
                            Active
                          </span>
                        ) : (
                          <span className="inline-block border border-[#D8CFC0] bg-[#FAF7F0] px-2 py-0.5 font-mono text-[11px] text-[#5C5449] rounded-[2px]">
                            Select
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        <div className="border-t border-[#D8CFC0] bg-[#F5F0E6] px-4 py-3 flex items-center justify-between text-[12px] text-[#5C5449]">
          <span className="font-mono tabular-nums">
            Showing {startRow}–{endRow} of {total} immutable record{total === 1 ? "" : "s"}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={!canPrev || loading}
              onClick={() => onPageChange(Math.max(0, offset - limit))}
              className="border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-1 font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] disabled:opacity-45 cursor-pointer disabled:cursor-not-allowed"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={!canNext || loading}
              onClick={() => onPageChange(offset + limit)}
              className="border border-[#D8CFC0] bg-[#FAF7F0] px-3 py-1 font-medium text-[#1E1B18] rounded-[2px] hover:border-[#7C241D] disabled:opacity-45 cursor-pointer disabled:cursor-not-allowed"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
