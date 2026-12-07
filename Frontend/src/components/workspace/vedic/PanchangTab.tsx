"use client";

import {
  formatDms,
  formatLabelToken,
  formatUtcWithWeekdayInTimezone,
  formatVaraDisplay,
  getRashiMeta,
  julianDayUtToIsoUtc,
  PLANET_DISPLAY,
} from "@/lib/vedic-helpers";
import type { PanchangPayload } from "@/types/vedic";

interface PanchangTabProps {
  panchang: PanchangPayload;
  ayanamsaDeg: number;
  ayanamsaName: string;
  lagnaLongitude: number;
  lagnaRashi: number;
  ianaTimezone: string;
}

export function PanchangTab({
  panchang,
  ayanamsaDeg,
  ayanamsaName,
  lagnaLongitude,
  lagnaRashi,
  ianaTimezone,
}: PanchangTabProps) {
  const lagnaMeta = getRashiMeta(lagnaRashi);
  const rows: { label: string; value: string; sub?: string; mono?: boolean }[] = [
    {
      label: "Tithi (Lunar Day)",
      value: `${formatLabelToken(panchang.tithi.paksha)} · ${panchang.tithi.name} (#${panchang.tithi.number})`,
      sub: `${panchang.tithi.elapsed_percent.toFixed(1)}% elapsed · ${panchang.tithi.remaining_percent.toFixed(1)}% remaining`,
    },
    {
      label: "Vara (Weekday)",
      value: `${formatVaraDisplay(panchang.vara)} (Lord: ${PLANET_DISPLAY[panchang.vara_lord]?.name ?? panchang.vara_lord})`,
      sub: panchang.is_daytime ? "Diurnal (Between Sunrise & Sunset)" : "Nocturnal (After Sunset)",
    },
    {
      label: "Birth Nakshatra",
      value: `${panchang.nakshatra.name} (#${panchang.nakshatra.number}) · Pada ${panchang.nakshatra_pada}`,
      sub: `Lord: ${PLANET_DISPLAY[panchang.nakshatra.lord]?.name ?? panchang.nakshatra.lord} · ${panchang.nakshatra_elapsed_percent.toFixed(1)}% elapsed`,
    },
    {
      label: "Nitya Yoga",
      value: `${panchang.yoga.name} (#${panchang.yoga.number})`,
      sub: `${panchang.yoga.elapsed_percent.toFixed(1)}% elapsed`,
    },
    {
      label: "Karana (Half-Tithi)",
      value: `${panchang.karana.name} (#${panchang.karana.half_tithi_number})`,
      sub: `${panchang.karana.is_fixed ? "Fixed (Sthira)" : "Movable (Chara)"} · ${panchang.karana.elapsed_percent.toFixed(1)}% elapsed`,
    },
    {
      label: "Local Sunrise",
      value: formatUtcWithWeekdayInTimezone(panchang.sunrise_utc, ianaTimezone),
      sub: `${ianaTimezone} · Next Sunrise: ${formatUtcWithWeekdayInTimezone(julianDayUtToIsoUtc(panchang.next_sunrise_jd_ut), ianaTimezone)}`,
      mono: true,
    },
    {
      label: "Local Sunset",
      value: formatUtcWithWeekdayInTimezone(panchang.sunset_utc, ianaTimezone),
      sub: `${ianaTimezone} · UTC ${panchang.sunset_utc}`,
      mono: true,
    },
    {
      label: "Planetary Hora",
      value: `Hora #${panchang.hora_index} · Lord: ${PLANET_DISPLAY[panchang.hora_lord]?.name ?? panchang.hora_lord}`,
      sub: "Anchored cleanly to sunrise-to-sunrise Vedic day",
    },
    {
      label: `Ayanamsa (${formatLabelToken(ayanamsaName)})`,
      value: `${formatDms(ayanamsaDeg)} (${ayanamsaDeg.toFixed(6)}°)`,
      sub: `Ascendant: ${lagnaMeta.english} (${lagnaMeta.sanskrit}) · Sidereal ${formatDms(lagnaLongitude)}`,
      mono: true,
    },
    {
      label: "Nakshatra Taxonomy",
      value: `${formatLabelToken(panchang.nakshatra.gana)} Gana · ${formatLabelToken(panchang.nakshatra.nadi)} Nadi`,
      sub: `Yoni: ${panchang.nakshatra.yoni_animal} (${panchang.nakshatra.yoni_gender})`,
    },
  ];

  return (
    <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden">
      <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2.5 flex items-center justify-between gap-2">
        <h3 className="font-serif text-[15px] font-semibold text-[#1E1B18]">
          Sunrise-Anchored Vedic Panchang Ledger
        </h3>
        <span className="font-mono text-[11px] text-[#9A6B26]">
          Swiss Ephemeris Rise/Set Engine
        </span>
      </div>

      <dl className="grid grid-cols-1 md:grid-cols-2 divide-y divide-[#D8CFC0] md:divide-y-0">
        {rows.map((item, idx) => (
          <div
            key={item.label}
            className={`px-4 py-3.5 border-[#D8CFC0] ${
              idx < rows.length - 2 ? "md:border-b" : ""
            } ${idx % 2 === 0 ? "md:border-r" : ""}`}
          >
            <dt className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#5C5449]">
              {item.label}
            </dt>
            <dd
              className={`mt-1 text-[14px] font-medium text-[#1E1B18] ${
                item.mono ? "font-mono tabular-nums text-[13px]" : ""
              }`}
            >
              {item.value}
            </dd>
            {item.sub && (
              <dd className="mt-0.5 text-[12px] text-[#5C5449] font-mono tabular-nums break-all">
                {item.sub}
              </dd>
            )}
          </div>
        ))}
      </dl>
    </div>
  );
}
