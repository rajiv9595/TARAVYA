"""Pure-Python Vedic Kundli PDF report generator using ``fpdf2``."""

from __future__ import annotations

import unicodedata
from datetime import UTC, datetime
from typing import Any, Final

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from src.models.birth_profile import BirthProfile
from src.services.detailed_kundli_pdf import (
    DetailedKundliPdfGenerator as VedicKundliPdfGenerator,
)

__all__ = ["VedicKundliPdfGenerator"]

_RASHI_NAMES: Final[tuple[str, ...]] = (
    "Aries",
    "Taurus",
    "Gemini",
    "Cancer",
    "Leo",
    "Virgo",
    "Libra",
    "Scorpio",
    "Sagittarius",
    "Capricorn",
    "Aquarius",
    "Pisces",
)

_PLANET_ORDER: Final[tuple[str, ...]] = (
    "sun",
    "moon",
    "mars",
    "mercury",
    "jupiter",
    "venus",
    "saturn",
    "rahu",
    "ketu",
)


def _pdf_text(value: Any, *, max_len: int = 120) -> str:
    """Sanitize arbitrary UTF-8 strings safely for PDF Type-1 Latin-1 core fonts."""
    raw = str(value) if value is not None else "-"
    normalized = unicodedata.normalize("NFKD", raw)
    # Replace common Unicode punctuation cleanly before Latin-1 projection.
    cleaned = (
        normalized.replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2032", "'")
        .replace("\u2033", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
    )
    latin1 = cleaned.encode("latin-1", errors="replace").decode("latin-1")
    return latin1[:max_len]


def _rashi_label(num: Any) -> str:
    if isinstance(num, int) and 1 <= num <= 12:
        return f"{num} ({_RASHI_NAMES[num - 1]})"
    return "-"


def _format_deg(deg: Any) -> str:
    if isinstance(deg, int | float):
        return f"{float(deg):.2f} deg"
    return "-"


class CompactVedicKundliPdfGenerator:
    """Renders structured Vedic Parashari Kundli reports cleanly across Windows and Linux."""

    def render(
        self,
        *,
        profile: BirthProfile,
        chart_payload: dict[str, Any],
        ayanamsa: str,
        house_system: str,
        node_type: str,
        engine_version: str,
    ) -> bytes:
        """Render a complete Vedic Kundli PDF document and return raw ``%PDF-`` bytes."""
        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        # Header
        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(
            0,
            10,
            _pdf_text("TARAVYA - Vedic Kundli Report"),
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        pdf.set_font("Helvetica", "", 9)
        meta_line = (
            f"Engine: {engine_version} | Ayanamsa: {ayanamsa.upper()} | "
            f"Houses: {house_system} | Nodes: {node_type} | "
            f"Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}"
        )
        pdf.cell(0, 6, _pdf_text(meta_line), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(3)

        # 1. Birth Details
        self._section_title(pdf, "1. Birth & Ascendant Summary")
        localized = chart_payload.get("localized_birth", {})
        lagna_rashi = chart_payload.get("lagna_rashi")
        lagna_lon = chart_payload.get("lagna_longitude")

        birth_rows = [
            ("Name", _pdf_text(profile.name), "Birth Date", str(profile.birth_date)),
            ("Place", _pdf_text(profile.place_name or "-"), "Local Time", str(profile.birth_time)),
            (
                "Coordinates",
                f"{profile.latitude:.4f}, {profile.longitude:.4f}",
                "Timezone",
                _pdf_text(profile.iana_timezone),
            ),
            (
                "UTC Time",
                _pdf_text(str(localized.get("utc_datetime", "-"))[:19]),
                "Lagna (Ascendant)",
                f"{_rashi_label(lagna_rashi)} ({_format_deg(lagna_lon)})",
            ),
        ]
        self._render_kv_grid(pdf, birth_rows)
        pdf.ln(3)

        # 2. Planetary Positions + D1 / D9 Divisional Summary
        self._section_title(pdf, "2. Graha Positions & Divisional Signs (D1 / D9)")
        planets = chart_payload.get("planets", {})
        vargas = chart_payload.get("vargas", {})
        d9_planets = vargas.get("D9", {}).get("planets", {})
        d9_lagna = vargas.get("D9", {}).get("lagna", {}).get("rashi")

        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(
            0,
            5,
            _pdf_text(
                f"D1 Lagna: {_rashi_label(lagna_rashi)} | D9 (Navamsa) Lagna: {_rashi_label(d9_lagna)}"
            ),
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        pdf.ln(1)

        with pdf.table(
            col_widths=(22, 32, 22, 38, 16, 30, 20),
            text_align=("LEFT", "LEFT", "RIGHT", "LEFT", "CENTER", "LEFT", "CENTER"),
        ) as table:
            hdr = table.row()
            for col in (
                "Planet",
                "D1 Sign",
                "Deg",
                "Nakshatra (Pada)",
                "House",
                "D9 Sign",
                "Flags",
            ):
                hdr.cell(col)

            for body in _PLANET_ORDER:
                p_data = planets.get(body)
                if not isinstance(p_data, dict):
                    continue
                d9_data = d9_planets.get(body, {})
                nak = p_data.get("nakshatra", {})
                nak_str = f"{nak.get('name', '-')} ({p_data.get('pada', '-')})"
                flags: list[str] = []
                if p_data.get("is_retrograde"):
                    flags.append("R")
                if p_data.get("is_combust"):
                    flags.append("C")
                if d9_data.get("is_vargottama"):
                    flags.append("V")
                flag_str = ",".join(flags) if flags else "-"

                row = table.row()
                row.cell(_pdf_text(body.title()))
                row.cell(_pdf_text(_rashi_label(p_data.get("rashi"))))
                row.cell(_pdf_text(f"{float(p_data.get('degree_in_sign', 0.0)):.2f}"))
                row.cell(_pdf_text(nak_str))
                row.cell(_pdf_text(str(p_data.get("whole_sign_house", "-"))))
                row.cell(_pdf_text(_rashi_label(d9_data.get("rashi"))))
                row.cell(_pdf_text(flag_str))

        pdf.ln(3)

        # 3. Panchang Summary
        self._section_title(pdf, "3. Birth Panchang Summary")
        panchang = chart_payload.get("panchang", {})
        tithi = panchang.get("tithi", {})
        nak_p = panchang.get("nakshatra", {})
        yoga = panchang.get("yoga", {})
        karana = panchang.get("karana", {})

        panchang_rows = [
            (
                "Vara",
                _pdf_text(str(panchang.get("vara", "-")).title()),
                "Tithi",
                _pdf_text(f"{tithi.get('name', '-')} ({tithi.get('paksha', '-')})"),
            ),
            (
                "Nakshatra",
                _pdf_text(f"{nak_p.get('name', '-')} P{panchang.get('nakshatra_pada', '-')}"),
                "Yoga / Karana",
                _pdf_text(f"{yoga.get('name', '-')} / {karana.get('name', '-')}"),
            ),
            (
                "Sunrise UTC",
                _pdf_text(str(panchang.get("sunrise_utc", "-"))[:19]),
                "Sunset UTC",
                _pdf_text(str(panchang.get("sunset_utc", "-"))[:19]),
            ),
        ]
        self._render_kv_grid(pdf, panchang_rows)
        pdf.ln(3)

        # 4. Vimshottari Dasha Summary
        self._section_title(pdf, "4. Vimshottari Mahadasha & Active Antardasha")
        vim = chart_payload.get("vimshottari", {})
        pdf.set_font("Helvetica", "", 8.5)
        birth_lord = str(vim.get("birth_dasha_lord", "-")).title()
        balance = vim.get("balance_at_birth_years")
        bal_str = f"{float(balance):.2f} yrs" if isinstance(balance, int | float) else "-"
        pdf.cell(
            0,
            5,
            _pdf_text(f"Birth Dasha Balance: {birth_lord} ({bal_str})"),
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        pdf.ln(1)

        mahas = vim.get("mahadashas", [])
        with pdf.table(
            col_widths=(36, 40, 40, 64), text_align=("LEFT", "LEFT", "LEFT", "LEFT")
        ) as d_tbl:
            dh = d_tbl.row()
            for col in ("Mahadasha Lord", "Start (UTC)", "End (UTC)", "Sample Antardashas"):
                dh.cell(col)
            for md in mahas[:9]:
                if not isinstance(md, dict):
                    continue
                subs = md.get("sub_periods", [])
                sub_preview = ", ".join(
                    f"{str(s.get('lord', '-')).title()}({str(s.get('start_utc', ''))[:7]})"
                    for s in subs[:3]
                    if isinstance(s, dict)
                )
                drow = d_tbl.row()
                drow.cell(_pdf_text(str(md.get("lord", "-")).title()))
                drow.cell(_pdf_text(str(md.get("start_utc", "-"))[:10]))
                drow.cell(_pdf_text(str(md.get("end_utc", "-"))[:10]))
                drow.cell(_pdf_text(sub_preview or "-"))

        pdf.ln(3)

        # 5. Sarvashtakavarga (SAV) Summary
        self._section_title(pdf, "5. Sarvashtakavarga (SAV) Bindu Distribution")
        av = chart_payload.get("ashtakavarga", {})
        sav = av.get("sav_by_sign", [])
        sav_total = av.get("sav_total", "-")
        if isinstance(sav, list) and len(sav) == 12:
            with pdf.table(col_widths=tuple([15] * 12), text_align=("CENTER",) * 12) as sav_tbl:
                r1 = sav_tbl.row()
                for sign_name in _RASHI_NAMES:
                    r1.cell(sign_name[:3])
                r2 = sav_tbl.row()
                for val in sav:
                    r2.cell(str(val))
            pdf.ln(1)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(
            0, 6, _pdf_text(f"Total SAV Bindus: {sav_total}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT
        )

        return bytes(pdf.output())

    @staticmethod
    def _section_title(pdf: FPDF, title: str) -> None:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, _pdf_text(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    @staticmethod
    def _render_kv_grid(pdf: FPDF, rows: list[tuple[str, str, str, str]]) -> None:
        pdf.set_font("Helvetica", "", 8.5)
        with pdf.table(
            col_widths=(30, 60, 32, 58),
            text_align=("LEFT", "LEFT", "LEFT", "LEFT"),
        ) as tbl:
            for k1, v1, k2, v2 in rows:
                r = tbl.row()
                r.cell(_pdf_text(k1))
                r.cell(_pdf_text(v1))
                r.cell(_pdf_text(k2))
                r.cell(_pdf_text(v2))
