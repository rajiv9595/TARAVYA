"""Multi-script ceremonial Turmeric-Cornered Sumuhurtam Patrika PDF generator (`fpdf2`)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from src.astro_engine.core.types import PlanetBody
from src.astro_engine.muhurta.events import (
    DoorFacingDirection,
    HouseEntryType,
    MuhurtaEventType,
    MuhurtaStrictnessMode,
    MuhurtaVerdict,
    MuhurtaWindow,
)
from src.astro_engine.vedic.constants import Rashi

PatrikaScript = Literal["en", "te", "hi", "sa"]
PatrikaChartStyle = Literal["north", "south"]

_ASSETS_FONTS_DIR: Final[Path] = Path(__file__).resolve().parents[2] / "assets" / "fonts"
_WINDOWS_NIRMALA_TTC: Final[Path] = Path(r"C:\Windows\Fonts\Nirmala.ttc")

# Cotton paper & ceremonial ink palette.
_BG_COTTON: Final[tuple[int, int, int]] = (251, 246, 232)  # #FBF6E8
_CARD_SURFACE: Final[tuple[int, int, int]] = (250, 247, 240)  # #FAF7F0
_INK_PRIMARY: Final[tuple[int, int, int]] = (30, 27, 24)  # #1E1B18
_INK_MUTED: Final[tuple[int, int, int]] = (95, 86, 74)
_GOLD_OUTER: Final[tuple[int, int, int]] = (154, 107, 38)  # #9A6B26
_VERMILION: Final[tuple[int, int, int]] = (124, 36, 29)  # #7C241D
_KUMKUM: Final[tuple[int, int, int]] = (142, 27, 27)  # #8E1B1B
_PASUPU_DEEP: Final[tuple[int, int, int]] = (226, 176, 7)  # #E2B007
_PASUPU_HALO: Final[tuple[int, int, int]] = (244, 208, 63)  # #F4D03F
_RULE_HAIRLINE: Final[tuple[int, int, int]] = (216, 207, 192)  # #D8CFC0

_VERDICT_BADGE_RGB: Final[dict[MuhurtaVerdict, tuple[int, int, int]]] = {
    MuhurtaVerdict.MOST_FAVOURABLE: (27, 94, 58),
    MuhurtaVerdict.FAVOURABLE: (46, 114, 72),
    MuhurtaVerdict.CAUTION: (161, 98, 7),
    MuhurtaVerdict.NOT_CONSIDERABLE: (153, 27, 27),
}

_RASHI_ENGLISH: Final[dict[Rashi, str]] = {
    Rashi.ARIES: "Aries (Mesha)",
    Rashi.TAURUS: "Taurus (Vrishabha)",
    Rashi.GEMINI: "Gemini (Mithuna)",
    Rashi.CANCER: "Cancer (Karka)",
    Rashi.LEO: "Leo (Simha)",
    Rashi.VIRGO: "Virgo (Kanya)",
    Rashi.LIBRA: "Libra (Tula)",
    Rashi.SCORPIO: "Scorpio (Vrischika)",
    Rashi.SAGITTARIUS: "Sagittarius (Dhanu)",
    Rashi.CAPRICORN: "Capricorn (Makara)",
    Rashi.AQUARIUS: "Aquarius (Kumbha)",
    Rashi.PISCES: "Pisces (Meena)",
}

_PLANET_ABBR: Final[dict[PlanetBody, str]] = {
    PlanetBody.SUN: "Su",
    PlanetBody.MOON: "Mo",
    PlanetBody.MARS: "Ma",
    PlanetBody.MERCURY: "Me",
    PlanetBody.JUPITER: "Ju",
    PlanetBody.VENUS: "Ve",
    PlanetBody.SATURN: "Sa",
    PlanetBody.RAHU: "Ra",
    PlanetBody.KETU: "Ke",
}

# Fixed whole-sign box coordinates (col 0..3, row 0..3) on standard South Indian 4x4 grid.
_SOUTH_SIGN_CELLS: Final[dict[Rashi, tuple[int, int]]] = {
    Rashi.PISCES: (0, 0),
    Rashi.ARIES: (1, 0),
    Rashi.TAURUS: (2, 0),
    Rashi.GEMINI: (3, 0),
    Rashi.CANCER: (3, 1),
    Rashi.LEO: (3, 2),
    Rashi.VIRGO: (3, 3),
    Rashi.LIBRA: (2, 3),
    Rashi.SCORPIO: (1, 3),
    Rashi.SAGITTARIUS: (0, 3),
    Rashi.CAPRICORN: (0, 2),
    Rashi.AQUARIUS: (0, 1),
}

# House 1..12 center points (normalized 0..1) on the North Indian diamond Kundli.
_NORTH_HOUSE_CENTERS: Final[dict[int, tuple[float, float]]] = {
    1: (0.50, 0.25),
    2: (0.25, 0.125),
    3: (0.125, 0.25),
    4: (0.25, 0.50),
    5: (0.125, 0.75),
    6: (0.25, 0.875),
    7: (0.50, 0.75),
    8: (0.75, 0.875),
    9: (0.875, 0.75),
    10: (0.75, 0.50),
    11: (0.875, 0.25),
    12: (0.75, 0.125),
}

_SCRIPT_COPY: Final[dict[PatrikaScript, dict[str, str]]] = {
    "en": {
        "invocation": "Śrī Gaṇeśāya Namaḥ",
        "title": "SUMUHURTAM PATRIKA",
        "subtitle": "Classical 6-Layer Vedic Electional Certificate",
        "sankalpam": "Sankalpam & Native Details",
        "timing": "Auspicious Muhurta Window",
        "event": "Ceremony",
        "date": "Date",
        "window": "Local Window",
        "lagna": "Muhurta Lagna",
        "location": "Place",
        "panchanga": "Panchanga Shuddhi",
        "panchaka": "Panchaka Rahita",
        "compat": "Tarabala & Chandrabala",
        "boosters": "Pushkara & Special Siddhis",
        "audit": "6-Layer Verification Ledger",
        "chart_north": "Muhurta Lagna Kundli (North Indian)",
        "chart_south": "Muhurta Lagna Kundli (South Indian)",
        "verdict_most_favourable": "Uttama Sumuhurtam",
        "verdict_favourable": "Shubha Sumuhurtam",
        "verdict_caution": "Shubha Sumuhurtam",
        "verdict_not_considerable": "Varjya (Avoid)",
        "seal_uttama": "Uttama Sumuhurtam",
        "seal_shubha": "Shubha Sumuhurtam",
        "seal_avoid": "Varjya (Avoid)",
    },
    "te": {
        "invocation": "శ్రీ గణేశాయ నమః",
        "title": "శుభ ముహూర్త పత్రిక",
        "subtitle": "షడ్వర్గ శాస్త్రీయ ముహూర్త నిర్ణయ పత్రము",
        "sankalpam": "సంకల్పం మరియు జాతక వివరాలు",
        "timing": "శుభ ముహూర్త సమయం",
        "event": "కార్యక్రమం",
        "date": "తేదీ",
        "window": "ముహూర్త సమయం",
        "lagna": "ముహూర్త లగ్నం",
        "location": "ప్రదేశం",
        "panchanga": "పంచాంగ శుద్ధి",
        "panchaka": "పంచక రహితము",
        "compat": "తారాబలం మరియు చంద్రబలం",
        "boosters": "పుష్కర నవాంశ మరియు విశేష యోగాలు",
        "audit": "ఆరు అంచెల శాస్త్రీయ పరిశీలన",
        "chart_north": "ముహూర్త లగ్న కుండలి (ఉత్తర భారతీయ)",
        "chart_south": "ముహూర్త లగ్న కుండలి (దక్షిణ భారతీయ)",
        "verdict_most_favourable": "ఉత్తమ సుముహూర్తం",
        "verdict_favourable": "శుభ ముహూర్తం",
        "verdict_caution": "శుభ ముహూర్తం",
        "verdict_not_considerable": "వర్జ్య కాలం",
        "seal_uttama": "ఉత్తమ సుముహూర్తం",
        "seal_shubha": "శుభ ముహూర్తం",
        "seal_avoid": "వర్జ్య కాలం",
    },
    "hi": {
        "invocation": "श्री गणेशाय नमः",
        "title": "शुभ मुहूर्त पत्रिका",
        "subtitle": "षड्वर्ग शास्त्रीय मुहूर्त प्रमाण-पत्र",
        "sankalpam": "संकल्प एवं जातक विवरण",
        "timing": "शुभ मुहूर्त समय",
        "event": "संस्कार / कार्य",
        "date": "तिथि / दिनांक",
        "window": "मुहूर्त अवधि",
        "lagna": "मुहूर्त लग्न",
        "location": "स्थान",
        "panchanga": "पंचांग शुद्धि",
        "panchaka": "पंचक रहित विचार",
        "compat": "ताराबल एवं चंद्रबल",
        "boosters": "पुष्कर नवांश एवं विशेष योग",
        "audit": "षड्-स्तरीय शास्त्रीय परीक्षण",
        "chart_north": "मुहूर्त लग्न कुंडली (उत्तर भारतीय)",
        "chart_south": "मुहूर्त लग्न कुंडली (दक्षिण भारतीय)",
        "verdict_most_favourable": "उत्तम सुमुहूर्त",
        "verdict_favourable": "शुभ मुहूर्त",
        "verdict_caution": "शुभ मुहूर्त",
        "verdict_not_considerable": "वर्ज्य काल",
        "seal_uttama": "उत्तम सुमुहूर्त",
        "seal_shubha": "शुभ मुहूर्त",
        "seal_avoid": "वर्ज्य काल",
    },
    "sa": {
        "invocation": "श्री गणेशाय नमः",
        "title": "शुभ मुहूर्त पत्रिका",
        "subtitle": "षड्वर्ग ज्योतिषशास्त्र मुहूर्त निर्णयः",
        "sankalpam": "सङ्कल्पः तथा जातक विवरणम्",
        "timing": "सुमुहूर्त कालः",
        "event": "संस्कारः / कर्म",
        "date": "दिनाङ्कः",
        "window": "मुहूर्त वेला",
        "lagna": "मुहूर्त लग्नम्",
        "location": "स्थानम्",
        "panchanga": "पञ्चाङ्ग शुद्धिः",
        "panchaka": "पञ्चक रहितम्",
        "compat": "ताराबलं चन्द्रबलं च",
        "boosters": "पुष्कर नवांशः सिद्धियोगाः च",
        "audit": "षड्-वर्ग शास्त्रीय प्रमाणम्",
        "chart_north": "मुहूर्त लग्न चक्रम् (उत्तरम्)",
        "chart_south": "मुहूर्त लग्न चक्रम् (दक्षिणम्)",
        "verdict_most_favourable": "उत्तम सुमुहूर्तः",
        "verdict_favourable": "शुभ मुहूर्तः",
        "verdict_caution": "शुभ मुहूर्तः",
        "verdict_not_considerable": "वर्ज्य कालः",
        "seal_uttama": "उत्तम सुमुहूर्तः",
        "seal_shubha": "शुभ मुहूर्तः",
        "seal_avoid": "वर्ज्य कालः",
    },
}

_EVENT_LOCAL_NAMES: Final[dict[PatrikaScript, dict[MuhurtaEventType, str]]] = {
    "en": {
        MuhurtaEventType.NEW_VEHICLE: "Vahana Kraya (Vehicle Purchase)",
        MuhurtaEventType.GRIHA_PRAVESH: "Griha Pravesh (Housewarming)",
        MuhurtaEventType.LAND_PROPERTY: "Bhumi Kraya (Land & Property)",
        MuhurtaEventType.BUSINESS_OPENING: "Vyapara Arambha (Business Opening)",
        MuhurtaEventType.GOLD_JEWELRY: "Suvarna Kraya (Gold & Precious)",
        MuhurtaEventType.MARRIAGE: "Vivaha (Sacred Marriage Union)",
        MuhurtaEventType.GENERAL_AUSPICIOUS: "Shubha Karya (General Auspicious)",
    },
    "te": {
        MuhurtaEventType.NEW_VEHICLE: "వాహన క్రయము (కొత్త వాహనం)",
        MuhurtaEventType.GRIHA_PRAVESH: "గృహ ప్రవేశము",
        MuhurtaEventType.LAND_PROPERTY: "భూమి / ఆస్తి కొనుగోలు",
        MuhurtaEventType.BUSINESS_OPENING: "వ్యాపార ఆరంభము",
        MuhurtaEventType.GOLD_JEWELRY: "సువర్ణ / ఆభరణ క్రయము",
        MuhurtaEventType.MARRIAGE: "వివాహ శుభ ముహూర్తము",
        MuhurtaEventType.GENERAL_AUSPICIOUS: "సర్వ శుభ కార్యము",
    },
    "hi": {
        MuhurtaEventType.NEW_VEHICLE: "वाहन क्रय मुहूर्त",
        MuhurtaEventType.GRIHA_PRAVESH: "गृह प्रवेश मुहूर्त",
        MuhurtaEventType.LAND_PROPERTY: "भूमि / संपत्ति क्रय मुहूर्त",
        MuhurtaEventType.BUSINESS_OPENING: "व्यापार आरम्भ मुहूर्त",
        MuhurtaEventType.GOLD_JEWELRY: "सुवर्ण / आभूषण क्रय",
        MuhurtaEventType.MARRIAGE: "विवाह संस्कार मुहूर्त",
        MuhurtaEventType.GENERAL_AUSPICIOUS: "सामान्य शुभ कार्य",
    },
    "sa": {
        MuhurtaEventType.NEW_VEHICLE: "वाहन क्रय मुहूर्तम्",
        MuhurtaEventType.GRIHA_PRAVESH: "गृहप्रवेश संस्कारः",
        MuhurtaEventType.LAND_PROPERTY: "भूमि क्रय मुहूर्तम्",
        MuhurtaEventType.BUSINESS_OPENING: "व्यापारारम्भ मुहूर्तम्",
        MuhurtaEventType.GOLD_JEWELRY: "सुवर्ण क्रय मुहूर्तम्",
        MuhurtaEventType.MARRIAGE: "विवाह संस्कार मुहूर्तम्",
        MuhurtaEventType.GENERAL_AUSPICIOUS: "शुभ कार्य आरम्भः",
    },
}


@dataclass(frozen=True, slots=True)
class PatrikaNativeInfo:
    """Native identification for Patrika Sankalpam."""

    name: str
    janma_rashi: str
    janma_nakshatra: str


def _resolve_font_paths() -> dict[str, Path]:
    bundled = {
        "serif_reg": _ASSETS_FONTS_DIR / "NotoSerif-Regular.ttf",
        "serif_bold": _ASSETS_FONTS_DIR / "NotoSerif-Bold.ttf",
        "telu_reg": _ASSETS_FONTS_DIR / "NotoSansTelugu-Regular.ttf",
        "telu_bold": _ASSETS_FONTS_DIR / "NotoSansTelugu-Bold.ttf",
        "deva_reg": _ASSETS_FONTS_DIR / "NotoSansDevanagari-Regular.ttf",
        "deva_bold": _ASSETS_FONTS_DIR / "NotoSansDevanagari-Bold.ttf",
    }
    if all(p.is_file() for p in bundled.values()):
        return bundled
    if _WINDOWS_NIRMALA_TTC.is_file():
        return dict.fromkeys(bundled, _WINDOWS_NIRMALA_TTC)
    raise FileNotFoundError(
        f"Patrika Noto fonts missing under {_ASSETS_FONTS_DIR} and no system fallback found"
    )


def _draw_pasupu_turmeric_corners(pdf: FPDF) -> None:
    """Render four subtle multi-layer organic pasupu (turmeric) corner washes & kumkum tilaks."""
    corners: tuple[tuple[float, float, int, int], ...] = (
        (0.0, 0.0, 1, 1),
        (210.0, 0.0, -1, 1),
        (0.0, 297.0, 1, -1),
        (210.0, 297.0, -1, -1),
    )
    halo_layers: tuple[tuple[float, tuple[int, int, int], float], ...] = (
        (36.0, _PASUPU_HALO, 0.14),
        (27.0, _PASUPU_HALO, 0.19),
        (19.0, _PASUPU_DEEP, 0.22),
        (12.0, _PASUPU_DEEP, 0.26),
    )

    for cx, cy, sx, sy in corners:
        for radius, rgb, alpha in halo_layers:
            with pdf.local_context(fill_opacity=alpha, stroke_opacity=0.0):
                pdf.set_fill_color(*rgb)
                offset_x = sx * 4.0
                offset_y = sy * 4.0
                pdf.ellipse(
                    x=cx - radius + offset_x,
                    y=cy - radius + offset_y,
                    w=radius * 2.0,
                    h=radius * 2.0,
                    style="F",
                )

        # Tiny kumkum tilak dot + diamond pip inside inner corner
        kx = cx + sx * 15.5
        ky = cy + sy * 15.5
        with pdf.local_context(fill_opacity=0.88, stroke_opacity=0.0):
            pdf.set_fill_color(*_KUMKUM)
            pdf.ellipse(x=kx - 1.4, y=ky - 1.4, w=2.8, h=2.8, style="F")
            pdf.ellipse(
                x=kx + sx * 3.0 - 0.8,
                y=ky + sy * 3.0 - 0.8,
                w=1.6,
                h=1.6,
                style="F",
            )


def _draw_ceremonial_frame(pdf: FPDF) -> None:
    pdf.set_fill_color(*_BG_COTTON)
    pdf.rect(0.0, 0.0, 210.0, 297.0, style="F")
    _draw_pasupu_turmeric_corners(pdf)

    # Outer antique gold rule + inner vermilion ceremonial rule
    pdf.set_draw_color(*_GOLD_OUTER)
    pdf.set_line_width(0.8)
    pdf.rect(9.0, 9.0, 192.0, 279.0, style="D")

    pdf.set_draw_color(*_VERMILION)
    pdf.set_line_width(0.32)
    pdf.rect(11.5, 11.5, 187.0, 274.0, style="D")


def _draw_south_indian_kundli(
    pdf: FPDF,
    *,
    x: float,
    y: float,
    size: float,
    window: MuhurtaWindow,
    caption: str,
    caption_font: str,
) -> None:
    cell = size / 4.0
    pdf.set_fill_color(*_CARD_SURFACE)
    pdf.set_draw_color(*_VERMILION)
    pdf.set_line_width(0.35)
    pdf.rect(x, y, size, size, style="FD")

    # Group planets by Rashi
    by_sign: dict[Rashi, list[str]] = {r: [] for r in Rashi}
    for snap in window.kundli_snapshot.planets:
        by_sign[snap.rashi].append(_PLANET_ABBR[snap.body])

    for rashi, (col, row) in _SOUTH_SIGN_CELLS.items():
        cx = x + col * cell
        cy = y + row * cell
        is_lagna = rashi == window.lagna_rashi
        if is_lagna:
            with pdf.local_context(fill_opacity=0.14):
                pdf.set_fill_color(*_PASUPU_DEEP)
                pdf.rect(cx, cy, cell, cell, style="F")
        pdf.set_draw_color(*_VERMILION)
        pdf.rect(cx, cy, cell, cell, style="D")

        if is_lagna:
            pdf.set_line_width(0.35)
            pdf.line(cx, cy + 4.5, cx + 4.5, cy)

        pdf.set_font("NotoSerif", "", 6.2)
        pdf.set_text_color(*_INK_MUTED)
        pdf.text(cx + 1.2, cy + 3.8, f"{int(rashi)} {rashi.name[:2].title()}")

        if by_sign[rashi]:
            pdf.set_font("NotoSerif", "B", 7.0)
            pdf.set_text_color(*_INK_PRIMARY)
            line_text = " ".join(by_sign[rashi][:3])
            pdf.text(cx + 1.5, cy + 9.5, line_text)
            if len(by_sign[rashi]) > 3:
                pdf.text(cx + 1.5, cy + 13.5, " ".join(by_sign[rashi][3:6]))

    # Center emblem in empty 2x2 courtyard
    pdf.set_font("NotoSerif", "B", 10.0)
    pdf.set_text_color(*_VERMILION)
    pdf.set_xy(x + cell, y + cell + 11.0)
    pdf.cell(cell * 2.0, 5.0, "D1 Muhurta", align="C")
    pdf.set_font("NotoSerif", "", 7.5)
    pdf.set_text_color(*_INK_PRIMARY)
    pdf.set_xy(x + cell, y + cell + 16.5)
    pdf.cell(cell * 2.0, 4.5, _RASHI_ENGLISH[window.lagna_rashi].split(" ")[0], align="C")

    # Diagram caption below box
    pdf.set_font(caption_font, "B", 8.0)
    pdf.set_text_color(*_INK_MUTED)
    pdf.set_xy(x, y + size + 2.0)
    pdf.cell(size, 4.5, caption, align="C")


def _draw_north_indian_kundli(
    pdf: FPDF,
    *,
    x: float,
    y: float,
    size: float,
    window: MuhurtaWindow,
    caption: str,
    caption_font: str,
) -> None:
    pdf.set_fill_color(*_CARD_SURFACE)
    pdf.set_draw_color(*_VERMILION)
    pdf.set_line_width(0.35)
    pdf.rect(x, y, size, size, style="FD")

    # Diagonals + inner rotated square
    pdf.line(x, y, x + size, y + size)
    pdf.line(x + size, y, x, y + size)
    mid = size / 2.0
    pdf.line(x + mid, y, x + size, y + mid)
    pdf.line(x + size, y + mid, x + mid, y + size)
    pdf.line(x + mid, y + size, x, y + mid)
    pdf.line(x, y + mid, x + mid, y)

    lagna_num = int(window.lagna_rashi)
    by_house: dict[int, list[str]] = {h: [] for h in range(1, 13)}
    for snap in window.kundli_snapshot.planets:
        by_house[snap.whole_sign_house].append(_PLANET_ABBR[snap.body])

    for house in range(1, 13):
        fx, fy = _NORTH_HOUSE_CENTERS[house]
        hx = x + fx * size
        hy = y + fy * size
        sign_num = ((lagna_num - 1 + house - 1) % 12) + 1

        pdf.set_font("NotoSerif", "", 6.2)
        pdf.set_text_color(*_VERMILION if house == 1 else _INK_MUTED)
        sign_lbl = f"{sign_num} Lagna" if house == 1 else str(sign_num)
        pdf.text(hx - 4.0, hy - 2.0, sign_lbl)

        if by_house[house]:
            pdf.set_font("NotoSerif", "B", 6.8)
            pdf.set_text_color(*_INK_PRIMARY)
            pdf.text(hx - 5.5, hy + 2.5, " ".join(by_house[house][:3]))
            if len(by_house[house]) > 3:
                pdf.text(hx - 5.5, hy + 6.0, " ".join(by_house[house][3:6]))

    pdf.set_font(caption_font, "B", 8.0)
    pdf.set_text_color(*_INK_MUTED)
    pdf.set_xy(x, y + size + 2.0)
    pdf.cell(size, 4.5, caption, align="C")


class PatrikaPdfGenerator:
    """Renders an authentic single-page Turmeric-Cornered Sumuhurtam Patrika PDF."""

    def render(
        self,
        *,
        window: MuhurtaWindow,
        score: int = 0,
        event_type: MuhurtaEventType,
        script: PatrikaScript,
        chart_style: PatrikaChartStyle,
        location_name: str,
        iana_timezone: str,
        ayanamsa_label: str,
        engine_version: str,
        calendar_label: str = "Telugu Amanta",
        primary_native: PatrikaNativeInfo | None = None,
        secondary_native: PatrikaNativeInfo | None = None,
        strictness_mode: MuhurtaStrictnessMode = "standard",
        house_entry_type: HouseEntryType = "nutan",
        door_facing: DoorFacingDirection | None = None,
    ) -> bytes:
        """Render a single-page ceremonial A4 PDF returning raw ``%PDF-`` bytes."""
        del score  # M7B serene Patrika surfaces Uttama/Shubha seals instead of /100 scores.
        fonts = _resolve_font_paths()
        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=False)
        pdf.set_margins(left=15.0, top=15.0, right=15.0)
        pdf.add_page()

        pdf.add_font("NotoSerif", "", str(fonts["serif_reg"]))
        pdf.add_font("NotoSerif", "B", str(fonts["serif_bold"]))
        pdf.add_font("NotoTelugu", "", str(fonts["telu_reg"]))
        pdf.add_font("NotoTelugu", "B", str(fonts["telu_bold"]))
        pdf.add_font("NotoDeva", "", str(fonts["deva_reg"]))
        pdf.add_font("NotoDeva", "B", str(fonts["deva_bold"]))

        # HarfBuzz OpenType shaping is essential for Telugu & Devanagari matras/conjuncts.
        pdf.set_text_shaping(use_shaping_engine=True)
        script_font = (
            "NotoTelugu"
            if script == "te"
            else ("NotoDeva" if script in ("hi", "sa") else "NotoSerif")
        )
        pdf.set_fallback_fonts(["NotoSerif", "NotoDeva", "NotoTelugu"])

        _draw_ceremonial_frame(pdf)
        copy = _SCRIPT_COPY[script]
        event_label = _EVENT_LOCAL_NAMES[script][event_type]

        # 1. Centered Sacred Om Emblem & Invocation Header
        pdf.set_font("NotoDeva", "B", 18.0)
        pdf.set_text_color(*_VERMILION)
        pdf.set_xy(15.0, 15.5)
        pdf.cell(180.0, 8.0, "\u0950", align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font(script_font, "B", 10.5)
        pdf.set_text_color(*_GOLD_OUTER)
        pdf.set_xy(15.0, 23.5)
        pdf.cell(180.0, 5.5, copy["invocation"], align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font(script_font, "B", 17.5)
        pdf.set_text_color(*_INK_PRIMARY)
        pdf.set_xy(15.0, 29.5)
        pdf.cell(180.0, 8.5, copy["title"], align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font(script_font, "", 9.0)
        pdf.set_text_color(*_INK_MUTED)
        pdf.set_xy(15.0, 38.0)
        pdf.cell(180.0, 5.0, copy["subtitle"], align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_draw_color(*_GOLD_OUTER)
        pdf.set_line_width(0.28)
        pdf.line(35.0, 44.5, 175.0, 44.5)

        # 2. Sankalpam & Native Identity Box
        pdf.set_fill_color(*_CARD_SURFACE)
        pdf.set_draw_color(*_RULE_HAIRLINE)
        pdf.set_line_width(0.3)
        pdf.rect(16.0, 48.0, 178.0, 31.0, style="FD")

        pdf.set_font(script_font, "B", 9.5)
        pdf.set_text_color(*_VERMILION)
        pdf.text(19.5, 53.5, copy["sankalpam"])

        pdf.set_font("NotoSerif", "", 8.8)
        pdf.set_text_color(*_INK_PRIMARY)
        if primary_native is not None and secondary_native is not None:
            pdf.text(
                19.5,
                59.5,
                f"Bride / Partner 1: {primary_native.name[:34]}  |  Janma Rashi: {primary_native.janma_rashi}  |  Star: {primary_native.janma_nakshatra}",
            )
            pdf.text(
                19.5,
                65.0,
                f"Groom / Partner 2: {secondary_native.name[:34]}  |  Janma Rashi: {secondary_native.janma_rashi}  |  Star: {secondary_native.janma_nakshatra}",
            )
        elif primary_native is not None:
            pdf.text(
                19.5,
                59.5,
                f"Native: {primary_native.name[:42]}  |  Janma Rashi: {primary_native.janma_rashi}",
            )
            pdf.text(
                19.5,
                65.0,
                f"Janma Nakshatra: {primary_native.janma_nakshatra}",
            )
        else:
            pdf.text(19.5, 61.5, "General Muhurta Inquiry (No natal chart anchored)")

        pdf.set_font(script_font, "B", 8.5)
        pdf.set_text_color(*_INK_MUTED)
        pdf.text(19.5, 72.5, f"{copy['location']}:")
        pdf.set_font("NotoSerif", "", 8.5)
        pdf.set_text_color(*_INK_PRIMARY)
        pdf.text(42.0, 72.5, f"{location_name[:52]} ({iana_timezone})")

        # 3. Highlighted Sumuhurtam Timing Banner & Verdict Seal
        pdf.set_draw_color(*_GOLD_OUTER)
        pdf.set_fill_color(250, 243, 224)
        pdf.rect(16.0, 82.0, 178.0, 26.0, style="FD")

        pdf.set_font(script_font, "B", 9.0)
        pdf.set_text_color(*_VERMILION)
        pdf.text(19.5, 87.5, f"{copy['event']}:")
        pdf.set_font(script_font, "", 9.0)
        pdf.set_text_color(*_INK_PRIMARY)
        pdf.text(52.0, 87.5, event_label)

        start_hhmm = window.start_local_iso[11:16]
        end_hhmm = window.end_local_iso[11:16]
        mode_tags: list[str] = []
        if strictness_mode == "strict_purohita":
            mode_tags.append("Conservative Custom")
        if window.is_abhijit_fallback:
            mode_tags.append("Abhijit")
        if event_type == MuhurtaEventType.GRIHA_PRAVESH and house_entry_type:
            mode_tags.append(house_entry_type.title())
        if door_facing is not None and event_type == MuhurtaEventType.GRIHA_PRAVESH:
            mode_tags.append(f"{door_facing.title()} Door")
        mode_str = f"  [{' | '.join(mode_tags)}]" if mode_tags else ""
        pdf.set_font(script_font, "B", 9.5)
        pdf.set_text_color(*_INK_PRIMARY)
        pdf.text(
            19.5,
            95.0,
            f"{copy['date']}: {window.local_date.isoformat()}  |  {copy['window']}: {start_hhmm}-{end_hhmm} ({window.duration_minutes:.0f}m, {window.period.title()}){mode_str}"[
                :82
            ],
        )
        pdf.set_font("NotoSerif", "", 8.8)
        pdf.text(
            19.5,
            102.0,
            f"Muhurta Lagna: {_RASHI_ENGLISH[window.lagna_rashi]} ({window.lagna_start_deg_in_sign:.1f}° - {window.lagna_end_deg_in_sign:.1f}°)   |   D9: {_RASHI_ENGLISH[window.d9_lagna_rashi].split(' ')[0]}",
        )

        if window.verdict == MuhurtaVerdict.NOT_CONSIDERABLE:
            seal_key = "seal_avoid"
            badge_rgb = _VERDICT_BADGE_RGB[MuhurtaVerdict.NOT_CONSIDERABLE]
        elif window.priest_tier == "uttama" or (
            window.priest_tier is None and window.verdict == MuhurtaVerdict.MOST_FAVOURABLE
        ):
            seal_key = "seal_uttama"
            badge_rgb = _VERDICT_BADGE_RGB[MuhurtaVerdict.MOST_FAVOURABLE]
        else:
            seal_key = "seal_shubha"
            badge_rgb = _VERDICT_BADGE_RGB[MuhurtaVerdict.FAVOURABLE]
        pdf.set_fill_color(*badge_rgb)
        pdf.rect(134.0, 84.5, 57.0, 8.5, style="F")
        pdf.set_font(script_font, "B", 8.2)
        pdf.set_text_color(255, 255, 255)
        pdf.set_xy(134.0, 86.2)
        pdf.cell(57.0, 5.0, copy[seal_key], align="C")

        # 4. Left Ledger + Right North/South Kundli Diagram
        left_x = 16.0
        cur_y = 113.0
        panch = window.scorecard.layer_2_panchanga
        panchaka = window.panchaka_rahita

        def _ledger_block(heading: str, line1: str, line2: str | None = None) -> None:
            nonlocal cur_y
            pdf.set_font(script_font, "B", 8.8)
            pdf.set_text_color(*_VERMILION)
            pdf.text(left_x, cur_y, heading)
            cur_y += 4.8
            pdf.set_font("NotoSerif", "", 8.2)
            pdf.set_text_color(*_INK_PRIMARY)
            pdf.text(left_x + 1.5, cur_y, line1[:62])
            cur_y += 4.5
            if line2:
                pdf.text(left_x + 1.5, cur_y, line2[:62])
                cur_y += 4.5
            cur_y += 2.2

        _ledger_block(
            copy["panchanga"],
            f"Vara: {panch.vara_name} | Tithi: {panch.paksha.value.title()} {panch.tithi_name} (#{panch.tithi_number})",
            f"Star: {panch.nakshatra_name} | Yoga: {panch.yoga_name} | Karana: {panch.karana_name}",
        )
        _ledger_block(
            copy["panchaka"],
            f"({panchaka.tithi_number}T + {panchaka.weekday_number}W + {panchaka.nakshatra_number}N + {panchaka.lagna_rashi_number}L) % 9 = {panchaka.remainder} ({panchaka.label})",
            f"Status: {'Clean (Panchaka Rahita)' if panchaka.is_clean else ('Banned Bana' if panchaka.is_banned_for_event else 'Advisory Bana')}",
        )

        compats = window.scorecard.layer_3_compatibility
        if compats:
            c_lines = [
                f"{c.label}: Tara #{c.tara_number} P{c.tarabala_paryaya} {c.tara_name} ({c.tara_status}), H{c.moon_house_from_natal_moon}"
                for c in compats[:2]
            ]
            if len(c_lines) == 1 and window.bala_traya is not None and window.bala_traya.notes:
                c_lines.append(" | ".join(window.bala_traya.notes[:2]))
            _ledger_block(
                copy["compat"],
                c_lines[0],
                c_lines[1] if len(c_lines) > 1 else None,
            )
        else:
            _ledger_block(copy["compat"], "Universal electional check (no personal chart supplied)")

        boost_summary = (
            ", ".join(window.boosters[:4]) if window.boosters else "Clean Shuddha Lagna interval"
        )
        l6 = window.scorecard.layer_6_boosters
        _ledger_block(
            copy["boosters"],
            boost_summary,
            f"Choghadiya: {l6.choghadiya_name} ({l6.choghadiya_quality}) | Hora: {l6.hora_lord.value.title()}",
        )

        # Draw Embedded Vector Lagna Kundli on the Right
        if chart_style == "north":
            _draw_north_indian_kundli(
                pdf,
                x=118.0,
                y=112.0,
                size=75.0,
                window=window,
                caption=copy["chart_north"],
                caption_font=script_font,
            )
        else:
            _draw_south_indian_kundli(
                pdf,
                x=118.0,
                y=112.0,
                size=75.0,
                window=window,
                caption=copy["chart_south"],
                caption_font=script_font,
            )

        # 5. Full-Width 6-Layer Classical Audit Ledger
        audit_y = 200.0
        pdf.set_fill_color(*_CARD_SURFACE)
        pdf.set_draw_color(*_RULE_HAIRLINE)
        pdf.rect(16.0, audit_y, 178.0, 62.0, style="FD")

        pdf.set_font(script_font, "B", 9.2)
        pdf.set_text_color(*_VERMILION)
        pdf.text(19.5, audit_y + 5.5, copy["audit"])

        l1 = window.scorecard.layer_1_macro
        l4 = window.scorecard.layer_4_lagna
        l5 = window.scorecard.layer_5_mahadosha
        bhadra_suffix = (
            f" | Bhadra: {panch.bhadra_vasa.title()}" if panch.bhadra_vasa != "none" else ""
        )
        l2_extras: list[str] = []
        if panch.kalasha_chakra_count is not None and event_type == MuhurtaEventType.GRIHA_PRAVESH:
            l2_extras.append(
                f"Kalasha #{panch.kalasha_chakra_count}({'OK' if panch.kalasha_chakra_ok else 'Ashuddha'})"
            )
        if event_type == MuhurtaEventType.LAND_PROPERTY:
            l2_extras.append("Bhumi:Sleeping" if panch.bhumi_shayana_active else "Bhumi:Awake")
        if panch.latta_planets:
            l2_extras.append(f"Latta:{len(panch.latta_planets)}")
        if panch.abujha_muhurta:
            l2_extras.append(f"Abujha:{panch.abujha_muhurta.split(' / ')[0]}")
        agni_tag = f"Agnivasa:{panch.agnivasa.title()}" + (
            "(Exempt)" if panch.agnivasa_exempted_by_shastra else ""
        )
        l2_extras.append(agni_tag)
        l2_extra_str = f" | {' | '.join(l2_extras)}" if l2_extras else ""

        karaka_note = (
            l1.karaka_health_notes[0]
            if l1.karaka_health_notes
            else ("Karakas OK" if l1.karaka_health_ok else "Karaka Weak")
        )
        l1_parts: list[str] = []
        if l1.active_flags:
            l1_parts.append(", ".join(l1.active_flags))
        else:
            l1_parts.append("Clear")
        if l1.simhastha_guru:
            l1_parts.append("Simhastha Guru")
        l1_parts.append(karaka_note)

        bala_suffix = (
            f" ({'; '.join(window.bala_traya.notes[:2])})"
            if window.bala_traya is not None and window.bala_traya.notes
            else ""
        )
        l3_status = (
            "Verified across all supplied charts"
            if all(not c.fatal_reasons for c in compats)
            else "Incompatible personal Tarabala/Chandrabala/Ashtama Lagna"
        )
        l5_summary = (
            "0 / 20 mathematical Mahadoshas active"
            if not l5.detected_doshas and not l5.mahadosha_flags
            else "; ".join((l5.mahadosha_flags or l5.detected_doshas)[:3])
        )
        ll_tag = (
            f" | LL H{l4.lagna_lord_house}{'(Weak)' if l4.lagna_lord_weak else ''}"
            if l4.lagna_lord_house is not None
            else ""
        )
        door_tag = (
            f" | Door:{l4.door_facing_alignment.title()}"
            if l4.door_facing_alignment != "not_applicable"
            else ""
        )
        ab_tag = " | Abhijit Fallback" if window.is_abhijit_fallback else ""
        layer_rows = (
            (
                "L1 Macro Gate",
                " | ".join(l1_parts),
            ),
            (
                "L2 Panchanga",
                f"{panch.tithi_name} | {panch.nakshatra_name} | {panch.yoga_name}{bhadra_suffix}{l2_extra_str}",
            ),
            (
                "L3 Natal Fit",
                f"{l3_status}{bala_suffix}",
            ),
            (
                "L4 Lagna & House",
                f"H8:{'Clear' if not l4.eighth_house_planets else 'Occ'} | Udayasta:{'OK' if l4.udayasta_shuddhi_ok else 'Weak'}{ll_tag}{door_tag} | {panchaka.label}({panchaka.remainder})",
            ),
            (
                "L5 Mahadoshas",
                l5_summary,
            ),
            (
                "L6 Micro Boost",
                f"{boost_summary}{ab_tag}"[:82],
            ),
        )
        ry = audit_y + 11.2
        for label, summary_text in layer_rows:
            pdf.set_font("NotoSerif", "B", 7.8)
            pdf.set_text_color(*_GOLD_OUTER)
            pdf.text(19.5, ry, label)
            pdf.set_font("NotoSerif", "", 7.8)
            pdf.set_text_color(*_INK_PRIMARY)
            pdf.text(49.0, ry, summary_text[:86])
            ry += 5.9

        note_y = audit_y + 49.0
        if window.disqualifiers:
            pdf.set_font("NotoSerif", "B", 7.5)
            pdf.set_text_color(*_KUMKUM)
            pdf.text(19.5, note_y, f"Excluded: {'; '.join(window.disqualifiers[:2])}"[:104])
        elif window.auspicious_highlights:
            pdf.set_font("NotoSerif", "", 7.5)
            pdf.set_text_color(27, 94, 58)
            pdf.text(
                19.5,
                note_y,
                f"Highlights: {' | '.join(window.auspicious_highlights[:3])}"[:104],
            )
        elif window.cautions:
            pdf.set_font("NotoSerif", "", 7.5)
            pdf.set_text_color(27, 94, 58)
            pdf.text(
                19.5,
                note_y,
                f"Notes: {'; '.join(window.cautions[:2])}"[:104],
            )
        else:
            pdf.set_font("NotoSerif", "", 7.5)
            pdf.set_text_color(27, 94, 58)
            pdf.text(
                19.5,
                note_y,
                "All 6 Muhurta Shastra verification gates passed cleanly.",
            )

        if window.dosha_bhangas:
            db_txt = "; ".join(
                f"{db.rule_name} -> {db.mitigated_issue}" for db in window.dosha_bhangas[:2]
            )
            pdf.set_font("NotoSerif", "B", 7.2)
            pdf.set_text_color(27, 94, 58)
            pdf.text(19.5, audit_y + 55.5, f"Dosha Bhanga: {db_txt}"[:106])

        # 6. Ceremonial Stamp Footer
        pdf.set_draw_color(*_GOLD_OUTER)
        pdf.set_line_width(0.25)
        pdf.line(22.0, 269.0, 188.0, 269.0)
        pdf.set_font("NotoSerif", "", 7.8)
        pdf.set_text_color(*_INK_MUTED)
        pdf.set_xy(15.0, 272.0)
        pdf.cell(
            180.0,
            5.0,
            f"Verified · TARAVYA Engine v{engine_version} · {calendar_label} · Ayanamsa: {ayanamsa_label}",
            align="C",
        )

        return bytes(pdf.output())
