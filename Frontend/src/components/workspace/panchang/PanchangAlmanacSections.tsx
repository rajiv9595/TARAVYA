"use client";

import {
  formatDurationSeconds,
  formatLimbTransitionRange,
  formatTimeWindowInTimezone,
  isMomentInsideWindow,
} from "@/lib/transits-helpers";
import {
  PLANET_DISPLAY,
  formatLabelToken,
  formatUtcWithWeekdayInTimezone,
  formatVaraDisplay,
  getRashiMeta,
  julianDayUtToIsoUtc,
} from "@/lib/vedic-helpers";
import type {
  ChoghadiyaWindowPayload,
  HoraWindowPayload,
  PanchangAlmanacPayload,
  PanchangLimbSpanPayload,
  PanchangPayload,
} from "@/types/vedic";

interface PanchangSectionProps {
  payload: PanchangPayload;
  almanac: PanchangAlmanacPayload | null;
  tzDisplay: string;
  ayanamsa: string;
  evaluatedUtcMs: number | null;
}

function NextLimbRow({
  label,
  span,
  tzDisplay,
}: {
  label: string;
  span: PanchangLimbSpanPayload | null;
  tzDisplay: string;
}) {
  if (!span) {
    return null;
  }
  const subtitle = span.subtitle ? ` (${formatLabelToken(span.subtitle)})` : "";
  return (
    <div className="text-[11px] font-mono text-[#5C5449] flex flex-wrap items-baseline justify-between gap-2 pt-0.5">
      <span>
        Next {label}:{" "}
        <strong className="text-[#1E1B18]">
          {span.name}
          {subtitle}
        </strong>{" "}
        <span className="text-[#9A6B26]">#{span.index_number}</span>
      </span>
      <span className="tabular-nums">
        {formatLimbTransitionRange(span.start_utc, span.end_utc, tzDisplay)}
      </span>
    </div>
  );
}

export function PanchangCoreAndCalendarTab({
  payload,
  almanac,
  tzDisplay,
  ayanamsa,
}: PanchangSectionProps) {
  const lunar = almanac?.lunar_calendar ?? null;
  const sunMeta = lunar ? getRashiMeta(lunar.sun_rashi) : null;
  const moonMeta = lunar ? getRashiMeta(lunar.moon_rashi) : null;

  return (
    <div className="space-y-4">
      {/* Compact Lunar Calendar & Samvat Strip */}
      {lunar && (
        <section
          aria-label="Lunar Calendar and Samvatsara"
          className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-4 space-y-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8CFC0] pb-2">
            <h2 className="font-serif text-[17px] font-semibold text-[#1E1B18]">
              Lunar Calendar &amp; Samvat Metadata
            </h2>
            <div className="flex flex-wrap items-center gap-2">
              {lunar.is_adhika_masa && (
                <span className="border border-[#7C241D] bg-[#7C241D] px-2 py-0.5 rounded-[2px] font-mono text-[10px] uppercase tracking-[0.06em] text-[#FAF7F0]">
                  Adhika Masa
                </span>
              )}
              <span className="border border-[#D8CFC0] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px] font-mono text-[11px] text-[#9A6B26]">
                {lunar.samvatsara} Samvatsara
              </span>
            </div>
          </div>

          <dl className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2.5 text-[12px]">
            <div className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 rounded-[2px]">
              <dt className="font-mono text-[10px] uppercase text-[#5C5449]">Amanta Masa</dt>
              <dd className="mt-0.5 font-serif text-[14px] font-semibold text-[#1E1B18]">
                {lunar.amanta_masa}
              </dd>
            </div>
            <div className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 rounded-[2px]">
              <dt className="font-mono text-[10px] uppercase text-[#5C5449]">
                Purnimanta Masa
              </dt>
              <dd className="mt-0.5 font-serif text-[14px] font-semibold text-[#1E1B18]">
                {lunar.purnimanta_masa}
              </dd>
            </div>
            <div className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 rounded-[2px]">
              <dt className="font-mono text-[10px] uppercase text-[#5C5449]">Ayana</dt>
              <dd className="mt-0.5 font-serif text-[14px] font-semibold text-[#1E1B18]">
                {lunar.ayana}
              </dd>
            </div>
            <div className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 rounded-[2px]">
              <dt className="font-mono text-[10px] uppercase text-[#5C5449]">Ritu (Season)</dt>
              <dd className="mt-0.5 font-serif text-[14px] font-semibold text-[#1E1B18]">
                {lunar.ritu}
              </dd>
            </div>
            <div className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 rounded-[2px]">
              <dt className="font-mono text-[10px] uppercase text-[#5C5449]">Shaka Samvat</dt>
              <dd className="mt-0.5 font-mono text-[14px] font-semibold text-[#1E1B18] tabular-nums">
                {lunar.shaka_samvat}
              </dd>
            </div>
            <div className="border border-[#D8CFC0] bg-[#F5F0E6] px-3 py-2 rounded-[2px]">
              <dt className="font-mono text-[10px] uppercase text-[#5C5449]">Vikram Samvat</dt>
              <dd className="mt-0.5 font-mono text-[14px] font-semibold text-[#1E1B18] tabular-nums">
                {lunar.vikram_samvat}
              </dd>
            </div>
          </dl>

          {sunMeta && moonMeta && (
            <div className="flex flex-wrap items-center gap-4 text-[11px] font-mono text-[#5C5449] pt-0.5">
              <span>
                Solar Sign (Surya Rashi):{" "}
                <strong className="text-[#1E1B18]">
                  {sunMeta.english} ({sunMeta.sanskrit})
                </strong>
              </span>
              <span>
                Lunar Sign (Chandra Rashi):{" "}
                <strong className="text-[#1E1B18]">
                  {moonMeta.english} ({moonMeta.sanskrit})
                </strong>
              </span>
            </div>
          )}
        </section>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Five Limbs (Panchanga) with Exact Start/End Transitions */}
        <section
          aria-label="Five Panchang Limbs"
          className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 space-y-4"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
            <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
              Panchanga — Five Limbs &amp; Transitions
            </h2>
            <span className="font-mono text-[11px] text-[#9A6B26] uppercase">{ayanamsa}</span>
          </div>

          <div className="divide-y divide-[#D8CFC0]/70 text-[13px]">
            {/* 1. Vara */}
            <div className="py-3 flex flex-wrap items-baseline justify-between gap-2">
              <div>
                <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                  1 · Vara (Vedic Solar Weekday)
                </div>
                <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                  {formatVaraDisplay(payload.vara)}
                </div>
              </div>
              <div className="text-right font-mono text-[12px] text-[#5C5449]">
                Lord:{" "}
                <strong className="text-[#1E1B18]">
                  {PLANET_DISPLAY[payload.vara_lord].name}
                </strong>
              </div>
            </div>

            {/* 2. Tithi */}
            <div className="py-3 space-y-1.5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                    2 · Tithi (Lunar Day)
                  </div>
                  <div className="font-serif text-[16px] font-semibold text-[#1E1B18] capitalize">
                    {formatLabelToken(payload.tithi.paksha)} · {payload.tithi.name}{" "}
                    <span className="font-mono text-[12px] text-[#9A6B26]">
                      (#{payload.tithi.number})
                    </span>
                  </div>
                </div>
                <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                  Elapsed {payload.tithi.elapsed_percent.toFixed(1)}% · Rem.{" "}
                  {payload.tithi.remaining_percent.toFixed(1)}%
                </div>
              </div>
              <div className="h-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] overflow-hidden">
                <div
                  className="h-full bg-[#9A6B26]"
                  style={{
                    width: `${Math.min(100, Math.max(0, payload.tithi.elapsed_percent))}%`,
                  }}
                />
              </div>
              {almanac && (
                <div className="space-y-0.5 pt-0.5">
                  <div className="font-mono text-[11px] text-[#1E1B18] tabular-nums">
                    Active Span ({tzDisplay}):{" "}
                    {formatLimbTransitionRange(
                      almanac.tithi_window.start_utc,
                      almanac.tithi_window.end_utc,
                      tzDisplay,
                    )}
                  </div>
                  <NextLimbRow
                    label="Tithi"
                    span={almanac.next_tithi_window}
                    tzDisplay={tzDisplay}
                  />
                </div>
              )}
            </div>

            {/* 3. Nakshatra */}
            <div className="py-3 space-y-1.5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                    3 · Nakshatra (Lunar Mansion)
                  </div>
                  <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                    {payload.nakshatra.name} · Pada {payload.nakshatra_pada}{" "}
                    <span className="font-mono text-[12px] text-[#5C5449]">
                      (Lord: {PLANET_DISPLAY[payload.nakshatra.lord].name})
                    </span>
                  </div>
                </div>
                <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                  Elapsed {payload.nakshatra_elapsed_percent.toFixed(1)}%
                </div>
              </div>
              <div className="h-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] overflow-hidden">
                <div
                  className="h-full bg-[#7C241D]"
                  style={{
                    width: `${Math.min(100, Math.max(0, payload.nakshatra_elapsed_percent))}%`,
                  }}
                />
              </div>
              {almanac && (
                <div className="space-y-0.5 pt-0.5">
                  <div className="font-mono text-[11px] text-[#1E1B18] tabular-nums">
                    Active Span ({tzDisplay}):{" "}
                    {formatLimbTransitionRange(
                      almanac.nakshatra_window.start_utc,
                      almanac.nakshatra_window.end_utc,
                      tzDisplay,
                    )}
                  </div>
                  <NextLimbRow
                    label="Nakshatra"
                    span={almanac.next_nakshatra_window}
                    tzDisplay={tzDisplay}
                  />
                </div>
              )}
            </div>

            {/* 4. Yoga */}
            <div className="py-3 space-y-1.5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                    4 · Nitya Yoga
                  </div>
                  <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                    {payload.yoga.name}{" "}
                    <span className="font-mono text-[12px] text-[#9A6B26]">
                      (#{payload.yoga.number})
                    </span>
                  </div>
                </div>
                <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                  Elapsed {payload.yoga.elapsed_percent.toFixed(1)}% · Rem.{" "}
                  {payload.yoga.remaining_percent.toFixed(1)}%
                </div>
              </div>
              <div className="h-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] overflow-hidden">
                <div
                  className="h-full bg-[#9A6B26]"
                  style={{
                    width: `${Math.min(100, Math.max(0, payload.yoga.elapsed_percent))}%`,
                  }}
                />
              </div>
              {almanac && (
                <div className="space-y-0.5 pt-0.5">
                  <div className="font-mono text-[11px] text-[#1E1B18] tabular-nums">
                    Active Span ({tzDisplay}):{" "}
                    {formatLimbTransitionRange(
                      almanac.yoga_window.start_utc,
                      almanac.yoga_window.end_utc,
                      tzDisplay,
                    )}
                  </div>
                  <NextLimbRow
                    label="Yoga"
                    span={almanac.next_yoga_window}
                    tzDisplay={tzDisplay}
                  />
                </div>
              )}
            </div>

            {/* 5. Karana */}
            <div className="pt-3 space-y-1.5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                    5 · Karana (Half-Tithi)
                  </div>
                  <div className="font-serif text-[16px] font-semibold text-[#1E1B18]">
                    {payload.karana.name}{" "}
                    <span className="font-mono text-[11px] text-[#5C5449]">
                      ({payload.karana.is_fixed ? "Fixed" : "Movable"} · #
                      {payload.karana.half_tithi_number})
                    </span>
                  </div>
                </div>
                <div className="font-mono text-[11px] text-[#5C5449] tabular-nums">
                  Elapsed {payload.karana.elapsed_percent.toFixed(1)}%
                </div>
              </div>
              <div className="h-1.5 w-full border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] overflow-hidden">
                <div
                  className="h-full bg-[#9A6B26]"
                  style={{
                    width: `${Math.min(100, Math.max(0, payload.karana.elapsed_percent))}%`,
                  }}
                />
              </div>
              {almanac && (
                <div className="space-y-0.5 pt-0.5">
                  <div className="font-mono text-[11px] text-[#1E1B18] tabular-nums">
                    Active Span ({tzDisplay}):{" "}
                    {formatLimbTransitionRange(
                      almanac.karana_window.start_utc,
                      almanac.karana_window.end_utc,
                      tzDisplay,
                    )}
                  </div>
                  <NextLimbRow
                    label="Karana"
                    span={almanac.next_karana_window}
                    tzDisplay={tzDisplay}
                  />
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Astronomical Rise/Set, Day/Night Lengths & Hora */}
        <section
          aria-label="Solar and Lunar Rise Set and Attributes"
          className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] p-5 space-y-4"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
            <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
              Solar &amp; Lunar Rise/Set &amp; Diurnal Lengths
            </h2>
            <span className="font-mono text-[11px] text-[#5C5449]">{tzDisplay}</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[12px]">
            <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
              <div className="font-mono text-[10px] uppercase text-[#9A6B26]">
                Sunrise ({tzDisplay})
              </div>
              <div className="mt-1 font-mono text-[13px] font-semibold text-[#1E1B18] tabular-nums">
                {formatUtcWithWeekdayInTimezone(payload.sunrise_utc, tzDisplay)}
              </div>
              <div className="mt-0.5 font-mono text-[10px] text-[#5C5449] tabular-nums">
                JD {payload.sunrise_jd_ut.toFixed(5)}
              </div>
            </div>

            <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
              <div className="font-mono text-[10px] uppercase text-[#9A6B26]">
                Sunset ({tzDisplay})
              </div>
              <div className="mt-1 font-mono text-[13px] font-semibold text-[#1E1B18] tabular-nums">
                {formatUtcWithWeekdayInTimezone(payload.sunset_utc, tzDisplay)}
              </div>
              <div className="mt-0.5 font-mono text-[10px] text-[#5C5449] tabular-nums">
                JD {payload.sunset_jd_ut.toFixed(5)}
              </div>
            </div>

            <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
              <div className="font-mono text-[10px] uppercase text-[#9A6B26]">
                Moonrise ({tzDisplay})
              </div>
              <div className="mt-1 font-mono text-[13px] font-semibold text-[#1E1B18] tabular-nums">
                {almanac?.moonrise_utc
                  ? formatUtcWithWeekdayInTimezone(almanac.moonrise_utc, tzDisplay)
                  : "No Moonrise"}
              </div>
              <div className="mt-0.5 font-mono text-[10px] text-[#5C5449]">
                Within Vedic solar day
              </div>
            </div>

            <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
              <div className="font-mono text-[10px] uppercase text-[#9A6B26]">
                Moonset ({tzDisplay})
              </div>
              <div className="mt-1 font-mono text-[13px] font-semibold text-[#1E1B18] tabular-nums">
                {almanac?.moonset_utc
                  ? formatUtcWithWeekdayInTimezone(almanac.moonset_utc, tzDisplay)
                  : "No Moonset"}
              </div>
              <div className="mt-0.5 font-mono text-[10px] text-[#5C5449]">
                Within Vedic solar day
              </div>
            </div>

            {almanac && (
              <>
                <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
                  <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                    Dinamana (Day Length)
                  </div>
                  <div className="mt-1 font-mono text-[14px] font-semibold text-[#1E1B18] tabular-nums">
                    {formatDurationSeconds(almanac.dinamana_seconds)}
                  </div>
                  <div className="mt-0.5 font-mono text-[10px] text-[#5C5449]">
                    Sunrise → Sunset
                  </div>
                </div>

                <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
                  <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                    Ratrimana (Night Length)
                  </div>
                  <div className="mt-1 font-mono text-[14px] font-semibold text-[#1E1B18] tabular-nums">
                    {formatDurationSeconds(almanac.ratrimana_seconds)}
                  </div>
                  <div className="mt-0.5 font-mono text-[10px] text-[#5C5449]">
                    Sunset → Next Sunrise
                  </div>
                </div>
              </>
            )}

            <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
              <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                Diurnal Cycle &amp; Active Hora
              </div>
              <div className="mt-1 font-serif text-[15px] font-semibold text-[#1E1B18]">
                Hora #{payload.hora_index} · {PLANET_DISPLAY[payload.hora_lord].name}
              </div>
              <div className="mt-0.5 font-mono text-[11px] text-[#7C241D]">
                {payload.is_daytime ? "Daytime (Dinamana)" : "Nighttime (Ratrimana)"}
              </div>
            </div>

            <div className="border border-[#D8CFC0] bg-[#F5F0E6] p-3 rounded-[2px]">
              <div className="font-mono text-[10px] uppercase text-[#5C5449]">
                Next Sunrise ({tzDisplay})
              </div>
              <div className="mt-1 font-mono text-[13px] font-semibold text-[#1E1B18] tabular-nums">
                {formatUtcWithWeekdayInTimezone(
                  almanac?.next_sunrise_utc ?? julianDayUtToIsoUtc(payload.next_sunrise_jd_ut),
                  tzDisplay,
                )}
              </div>
              <div className="mt-0.5 font-mono text-[10px] text-[#5C5449] tabular-nums">
                JD {payload.next_sunrise_jd_ut.toFixed(5)}
              </div>
            </div>
          </div>

          <div className="border-t border-[#D8CFC0] pt-3 space-y-2">
            <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#5C5449]">
              Nakshatra Qualities
            </div>
            <div className="grid grid-cols-3 gap-2 font-mono text-[12px]">
              <div className="border border-[#D8CFC0] bg-[#FAF7F0] p-2.5 rounded-[2px]">
                <span className="block text-[10px] text-[#5C5449] uppercase">Gana</span>
                <span className="font-semibold text-[#1E1B18] capitalize">
                  {payload.nakshatra.gana}
                </span>
              </div>
              <div className="border border-[#D8CFC0] bg-[#FAF7F0] p-2.5 rounded-[2px]">
                <span className="block text-[10px] text-[#5C5449] uppercase">Nadi</span>
                <span className="font-semibold text-[#1E1B18] capitalize">
                  {payload.nakshatra.nadi}
                </span>
              </div>
              <div className="border border-[#D8CFC0] bg-[#FAF7F0] p-2.5 rounded-[2px]">
                <span className="block text-[10px] text-[#5C5449] uppercase">Yoni</span>
                <span className="font-semibold text-[#1E1B18]">
                  {payload.nakshatra.yoni_animal} ({payload.nakshatra.yoni_gender})
                </span>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}

export function PanchangMuhurtasTab({
  almanac,
  tzDisplay,
  evaluatedUtcMs,
}: {
  almanac: PanchangAlmanacPayload;
  tzDisplay: string;
  evaluatedUtcMs: number | null;
}) {
  const isActive = (startUtc: string, endUtc: string) =>
    evaluatedUtcMs !== null && isMomentInsideWindow(evaluatedUtcMs, startUtc, endUtc);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      {/* Inauspicious Windows (#7C241D accents) */}
      <section
        aria-label="Inauspicious Windows"
        className="border border-[#D8CFC0] border-l-4 border-l-[#7C241D] bg-[#FAF7F0] rounded-[3px] p-5 space-y-3"
      >
        <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
          <div>
            <h2 className="font-serif text-[18px] font-semibold text-[#7C241D]">
              Inauspicious Kalams &amp; Avoidable Windows
            </h2>
            <p className="text-[11px] text-[#5C5449]">
              Local times in {tzDisplay} anchored to Dinamana &amp; Ratrimana.
            </p>
          </div>
        </div>

        <div className="divide-y divide-[#D8CFC0]/70 text-[13px]">
          {[
            { label: "Rahu Kalam", note: "1/8 daytime segment", win: almanac.rahu_kalam },
            { label: "Yamagandam", note: "1/8 daytime segment", win: almanac.yamagandam },
            { label: "Gulika Kalam", note: "1/8 daytime segment", win: almanac.gulika_kalam },
          ].map((item) => {
            const active = isActive(item.win.start_utc, item.win.end_utc);
            return (
              <div
                key={item.label}
                className={`py-3 flex flex-wrap items-center justify-between gap-2 ${
                  active ? "bg-[#F5F0E6] px-2 -mx-2 rounded-[2px]" : ""
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-serif font-semibold text-[#1E1B18]">{item.label}</span>
                    {active && (
                      <span className="border border-[#7C241D] bg-[#7C241D] px-1.5 py-0.5 rounded-[2px] font-mono text-[9px] uppercase text-[#FAF7F0]">
                        Active
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-[#5C5449]">{item.note}</div>
                </div>
                <div className="font-mono text-[13px] font-semibold text-[#7C241D] tabular-nums">
                  {formatTimeWindowInTimezone(item.win.start_utc, item.win.end_utc, tzDisplay)}
                </div>
              </div>
            );
          })}

          {/* Durmuhurtam (Day + Tuesday Night slot) */}
          <div className="py-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <div>
                <div className="font-serif font-semibold text-[#1E1B18]">Durmuhurtam</div>
                <div className="text-[11px] text-[#5C5449]">
                  1/15 weekday Muhurta slots (including Tuesday night Muhurta 7)
                </div>
              </div>
            </div>
            <div className="space-y-1.5">
              {almanac.durmuhurtam.map((slot) => {
                const active = isActive(slot.start_utc, slot.end_utc);
                return (
                  <div
                    key={`${slot.period}-${slot.muhurta_index}`}
                    className={`border border-[#D8CFC0] px-3 py-2 rounded-[2px] flex flex-wrap items-center justify-between gap-2 ${
                      active ? "bg-[#F5F0E6] border-[#7C241D]" : "bg-[#F5F0E6]/60"
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      <span className="border border-[#7C241D]/40 bg-[#FAF7F0] px-1.5 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#7C241D]">
                        {slot.period === "night" ? "Night" : "Day"} · M{slot.muhurta_index}
                      </span>
                      {active && (
                        <span className="border border-[#7C241D] bg-[#7C241D] px-1.5 py-0.5 rounded-[2px] font-mono text-[9px] uppercase text-[#FAF7F0]">
                          Active
                        </span>
                      )}
                    </div>
                    <span className="font-mono text-[13px] font-semibold text-[#7C241D] tabular-nums">
                      {formatTimeWindowInTimezone(slot.start_utc, slot.end_utc, tzDisplay)}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Varjyam (Thyajya) */}
          <div className="pt-3 space-y-2">
            <div>
              <div className="font-serif font-semibold text-[#1E1B18]">
                Varjyam (Nakshatra Thyajya)
              </div>
              <div className="text-[11px] text-[#5C5449]">
                4-Ghatika avoidable spans within the Vedic solar day
              </div>
            </div>
            {almanac.varjyam.length === 0 ? (
              <p className="font-mono text-[12px] text-[#5C5449]">
                No Varjyam window within this solar day.
              </p>
            ) : (
              <div className="space-y-1.5">
                {almanac.varjyam.map((v) => {
                  const active = isActive(v.start_utc, v.end_utc);
                  return (
                    <div
                      key={`${v.nakshatra_number}-${v.ghatika_start}`}
                      className={`border border-[#D8CFC0] px-3 py-2 rounded-[2px] flex flex-wrap items-center justify-between gap-2 ${
                        active ? "bg-[#F5F0E6] border-[#7C241D]" : "bg-[#F5F0E6]/60"
                      }`}
                    >
                      <div className="font-mono text-[11px] text-[#1E1B18]">
                        {v.nakshatra_name} · Gh {v.ghatika_start}–{v.ghatika_end}
                      </div>
                      <span className="font-mono text-[13px] font-semibold text-[#7C241D] tabular-nums">
                        {formatTimeWindowInTimezone(v.start_utc, v.end_utc, tzDisplay)}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Auspicious Windows (#9A6B26 accents) */}
      <section
        aria-label="Auspicious Muhurtas"
        className="border border-[#D8CFC0] border-l-4 border-l-[#9A6B26] bg-[#FAF7F0] rounded-[3px] p-5 space-y-3"
      >
        <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#D8CFC0] pb-2">
          <div>
            <h2 className="font-serif text-[18px] font-semibold text-[#9A6B26]">
              Auspicious Muhurtas &amp; Sacred Periods
            </h2>
            <p className="text-[11px] text-[#5C5449]">
              Local times in {tzDisplay} anchored to true solar/lunar horizons.
            </p>
          </div>
        </div>

        <div className="divide-y divide-[#D8CFC0]/70 text-[13px]">
          {/* Abhijit Muhurta with Wednesday Advisory */}
          <div
            className={`py-3 space-y-1.5 ${
              isActive(almanac.abhijit_muhurta.start_utc, almanac.abhijit_muhurta.end_utc)
                ? "bg-[#F5F0E6] px-2 -mx-2 rounded-[2px]"
                : ""
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-serif font-semibold text-[#1E1B18]">Abhijit Muhurta</span>
                {almanac.abhijit_muhurta.is_avoided_on_wednesday && (
                  <span className="border border-[#7C241D] bg-[#F5F0E6] px-2 py-0.5 rounded-[2px] font-mono text-[10px] font-semibold text-[#7C241D]">
                    Avoided on Wednesday
                  </span>
                )}
                {isActive(
                  almanac.abhijit_muhurta.start_utc,
                  almanac.abhijit_muhurta.end_utc,
                ) && (
                  <span className="border border-[#9A6B26] bg-[#9A6B26] px-1.5 py-0.5 rounded-[2px] font-mono text-[9px] uppercase text-[#FAF7F0]">
                    Active
                  </span>
                )}
              </div>
              <span
                className={`font-mono text-[13px] font-semibold tabular-nums ${
                  almanac.abhijit_muhurta.is_avoided_on_wednesday
                    ? "text-[#5C5449] line-through"
                    : "text-[#9A6B26]"
                }`}
              >
                {formatTimeWindowInTimezone(
                  almanac.abhijit_muhurta.start_utc,
                  almanac.abhijit_muhurta.end_utc,
                  tzDisplay,
                )}
              </span>
            </div>
            <p className="text-[11px] text-[#5C5449]">
              {almanac.abhijit_muhurta.is_avoided_on_wednesday
                ? "8th daytime Muhurta overlaps Wednesday Durmuhurtam and is classically avoided."
                : "Midday solar zenith Muhurta (8th of 15 daytime Muhurtas)."}
            </p>
          </div>

          {[
            {
              label: "Brahma Muhurta",
              note: "14th Muhurta before active sunrise (previous night Ratrimana)",
              win: almanac.brahma_muhurta,
            },
            {
              label: "Pradosh Kalam",
              note: "3 nighttime Muhurtas following local sunset",
              win: almanac.pradosh_kalam,
            },
            {
              label: "Nishita Muhurta",
              note: "8th nighttime Muhurta centered on true midnight",
              win: almanac.nishita_muhurta,
            },
            {
              label: "Godhuli Muhurta",
              note: "Twilight span centered on sunset (±1/60 Dinamana)",
              win: almanac.godhuli_muhurta,
            },
          ].map((item) => {
            const active = isActive(item.win.start_utc, item.win.end_utc);
            return (
              <div
                key={item.label}
                className={`py-3 flex flex-wrap items-center justify-between gap-2 ${
                  active ? "bg-[#F5F0E6] px-2 -mx-2 rounded-[2px]" : ""
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-serif font-semibold text-[#1E1B18]">{item.label}</span>
                    {active && (
                      <span className="border border-[#9A6B26] bg-[#9A6B26] px-1.5 py-0.5 rounded-[2px] font-mono text-[9px] uppercase text-[#FAF7F0]">
                        Active
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-[#5C5449]">{item.note}</div>
                </div>
                <div className="font-mono text-[13px] font-semibold text-[#9A6B26] tabular-nums">
                  {formatTimeWindowInTimezone(item.win.start_utc, item.win.end_utc, tzDisplay)}
                </div>
              </div>
            );
          })}

          {/* Amrit Kalam */}
          <div className="pt-3 space-y-2">
            <div>
              <div className="font-serif font-semibold text-[#1E1B18]">Amrit Kalam</div>
              <div className="text-[11px] text-[#5C5449]">
                4-Ghatika auspicious nectar intervals within the Vedic solar day
              </div>
            </div>
            {almanac.amrit_kalam.length === 0 ? (
              <p className="font-mono text-[12px] text-[#5C5449]">
                No Amrit Kalam window within this solar day.
              </p>
            ) : (
              <div className="space-y-1.5">
                {almanac.amrit_kalam.map((ak) => {
                  const active = isActive(ak.start_utc, ak.end_utc);
                  return (
                    <div
                      key={`${ak.nakshatra_number}-${ak.ghatika_start}`}
                      className={`border border-[#D8CFC0] px-3 py-2 rounded-[2px] flex flex-wrap items-center justify-between gap-2 ${
                        active ? "bg-[#F5F0E6] border-[#9A6B26]" : "bg-[#F5F0E6]/60"
                      }`}
                    >
                      <div className="font-mono text-[11px] text-[#1E1B18]">
                        {ak.nakshatra_name} · Gh {ak.ghatika_start}–{ak.ghatika_end}
                      </div>
                      <span className="font-mono text-[13px] font-semibold text-[#9A6B26] tabular-nums">
                        {formatTimeWindowInTimezone(ak.start_utc, ak.end_utc, tzDisplay)}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}

function ChoghadiyaQualityBadge({
  quality,
}: {
  quality: ChoghadiyaWindowPayload["quality"];
}) {
  if (quality === "auspicious") {
    return (
      <span className="border border-[#9A6B26] bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#9A6B26]">
        Auspicious
      </span>
    );
  }
  if (quality === "inauspicious") {
    return (
      <span className="border border-[#7C241D]/50 bg-[#F5F0E6] px-1.5 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#7C241D]">
        Inauspicious
      </span>
    );
  }
  return (
    <span className="border border-[#D8CFC0] bg-[#FAF7F0] px-1.5 py-0.5 rounded-[2px] font-mono text-[10px] uppercase text-[#5C5449]">
      Neutral
    </span>
  );
}

export function PanchangChoghadiyaAndHorasTab({
  almanac,
  activeHoraIndex,
  tzDisplay,
  evaluatedUtcMs,
}: {
  almanac: PanchangAlmanacPayload;
  activeHoraIndex: number;
  tzDisplay: string;
  evaluatedUtcMs: number | null;
}) {
  const dayChoghadiyas = almanac.choghadiyas.filter((c) => c.period === "day");
  const nightChoghadiyas = almanac.choghadiyas.filter((c) => c.period === "night");
  const dayHoras = almanac.horas.filter((h) => h.period === "day");
  const nightHoras = almanac.horas.filter((h) => h.period === "night");

  const renderChoghadiyaTable = (
    title: string,
    subtitle: string,
    rows: readonly ChoghadiyaWindowPayload[],
  ) => (
    <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden">
      <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2.5 flex items-baseline justify-between gap-2">
        <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">{title}</h3>
        <span className="font-mono text-[11px] text-[#5C5449]">{subtitle}</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse text-[12px]">
          <thead>
            <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6]/60 font-mono text-[10px] uppercase text-[#5C5449]">
              <th className="px-3 py-2">#</th>
              <th className="px-3 py-2">Choghadiya</th>
              <th className="px-3 py-2">Quality</th>
              <th className="px-3 py-2 text-right">Window ({tzDisplay})</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#D8CFC0]/70">
            {rows.map((slot) => {
              const active =
                evaluatedUtcMs !== null &&
                isMomentInsideWindow(evaluatedUtcMs, slot.start_utc, slot.end_utc);
              return (
                <tr
                  key={`${slot.period}-${slot.index}`}
                  className={active ? "bg-[#F5F0E6] border-l-4 border-l-[#9A6B26]" : ""}
                >
                  <td className="px-3 py-2 font-mono text-[#5C5449] tabular-nums">
                    {slot.index}
                  </td>
                  <td className="px-3 py-2 font-serif font-semibold text-[#1E1B18]">
                    {slot.name}
                    {active && (
                      <span className="ml-2 font-mono text-[9px] uppercase text-[#9A6B26] border border-[#9A6B26] px-1 py-0.5 rounded-[2px]">
                        Active
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <ChoghadiyaQualityBadge quality={slot.quality} />
                  </td>
                  <td className="px-3 py-2 text-right font-mono tabular-nums text-[#1E1B18]">
                    {formatTimeWindowInTimezone(slot.start_utc, slot.end_utc, tzDisplay)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );

  const renderHorasTable = (
    title: string,
    subtitle: string,
    rows: readonly HoraWindowPayload[],
  ) => (
    <div className="border border-[#D8CFC0] bg-[#FAF7F0] rounded-[3px] overflow-hidden">
      <div className="border-b border-[#D8CFC0] bg-[#F5F0E6] px-4 py-2.5 flex items-baseline justify-between gap-2">
        <h3 className="font-serif text-[16px] font-semibold text-[#1E1B18]">{title}</h3>
        <span className="font-mono text-[11px] text-[#5C5449]">{subtitle}</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse text-[12px]">
          <thead>
            <tr className="border-b border-[#D8CFC0] bg-[#F5F0E6]/60 font-mono text-[10px] uppercase text-[#5C5449]">
              <th className="px-3 py-2">Hora</th>
              <th className="px-3 py-2">Planetary Lord</th>
              <th className="px-3 py-2 text-right">Window ({tzDisplay})</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#D8CFC0]/70">
            {rows.map((hora) => {
              const active = hora.hora_index === activeHoraIndex;
              const lordInfo = PLANET_DISPLAY[hora.lord];
              return (
                <tr
                  key={hora.hora_index}
                  className={active ? "bg-[#F5F0E6] border-l-4 border-l-[#9A6B26]" : ""}
                >
                  <td className="px-3 py-2 font-mono text-[#5C5449] tabular-nums">
                    #{hora.hora_index}
                  </td>
                  <td className="px-3 py-2">
                    <span className="font-serif font-semibold text-[#1E1B18]">
                      {lordInfo?.name ?? formatLabelToken(hora.lord)}
                    </span>
                    {lordInfo && (
                      <span className="ml-1.5 font-mono text-[11px] text-[#5C5449]">
                        ({lordInfo.sanskrit})
                      </span>
                    )}
                    {active && (
                      <span className="ml-2 font-mono text-[9px] uppercase text-[#9A6B26] border border-[#9A6B26] px-1 py-0.5 rounded-[2px]">
                        Active
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-right font-mono tabular-nums text-[#1E1B18]">
                    {formatTimeWindowInTimezone(hora.start_utc, hora.end_utc, tzDisplay)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );

  return (
    <div className="space-y-6">
      <section aria-label="16 Choghadiya Windows" className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
            Choghadiya Ledger (16 Day &amp; Night Divisions)
          </h2>
          <span className="font-mono text-[11px] text-[#5C5449]">
            8 Daytime (1/8 Dinamana) · 8 Nighttime (1/8 Ratrimana)
          </span>
        </div>
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
          {renderChoghadiyaTable("Daytime Choghadiya (8)", "Sunrise → Sunset", dayChoghadiyas)}
          {renderChoghadiyaTable(
            "Nighttime Choghadiya (8)",
            "Sunset → Next Sunrise",
            nightChoghadiyas,
          )}
        </div>
      </section>

      <section aria-label="24 Planetary Horas" className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-serif text-[18px] font-semibold text-[#1E1B18]">
            Planetary Horas (24 Chaldean Sequences)
          </h2>
          <span className="font-mono text-[11px] text-[#5C5449]">
            12 Daytime Horas · 12 Nighttime Horas
          </span>
        </div>
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
          {renderHorasTable("Daytime Horas (1–12)", "1/12 Dinamana each", dayHoras)}
          {renderHorasTable("Nighttime Horas (13–24)", "1/12 Ratrimana each", nightHoras)}
        </div>
      </section>
    </div>
  );
}
