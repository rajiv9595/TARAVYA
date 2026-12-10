"""Calculation-only detailed kundli, rendered from one validated snapshot."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from fpdf.fonts import FontFace

from src.models.birth_profile import BirthProfile

DIVISIONS = (1, 2, 3, 4, 7, 9, 10, 12, 16, 20, 24, 27, 30, 40, 45, 60)
PLANETS = ("sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu")
SIGNS = (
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
REPORT_VERSION = "2.0.0"


def _value(value: Any) -> str:
    if value is None:
        return "Not available / not applicable"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Non-finite report value")
        return f"{value:.6f}".rstrip("0").rstrip(".")
    return str(value).replace("\x00", "")


def _rows(data: Any, prefix: str = "") -> list[list[str]]:
    if isinstance(data, dict):
        result: list[list[str]] = []
        for key, value in data.items():
            label = f"{prefix} / {str(key).replace('_', ' ').title()}".strip(" /")
            result.extend(_rows(value, label))
        return result
    if isinstance(data, list):
        if all(not isinstance(v, dict | list) for v in data):
            return [[prefix, ", ".join(_value(v) for v in data) or "None"]]
        return [row for i, item in enumerate(data) for row in _rows(item, f"{prefix} / {i + 1}")]
    return [[prefix, _value(data)]]


def _date(value: Any) -> datetime:
    result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Dasha timestamps must include timezone")
    return result.astimezone(UTC)


def validate_snapshot(payload: dict[str, Any]) -> None:
    """Refuse partial charts and incomplete/discontinuous MD/AD/PD trees."""
    for key in (
        "config",
        "localized_birth",
        "planets",
        "vargas",
        "vimshottari",
        "panchang",
        "shadbala",
        "ashtakavarga",
        "bhava_boundaries",
        "dignities",
        "panchadha_maitri",
    ):
        if not isinstance(payload.get(key), dict) or not payload[key]:
            raise ValueError(f"Detailed report requires {key}")
    for body in PLANETS:
        p = payload["planets"].get(body, {})
        if not isinstance(p.get("longitude"), int | float) or not 0 <= p["longitude"] < 360:
            raise ValueError(f"Missing/invalid longitude for {body}")
    for division in DIVISIONS:
        chart = payload["vargas"].get(f"D{division}", {})
        for body, position in [
            ("lagna", chart.get("lagna", {})),
            *[(p, chart.get("planets", {}).get(p, {})) for p in PLANETS],
        ]:
            if not isinstance(position.get("rashi"), int) or not 1 <= position["rashi"] <= 12:
                raise ValueError(f"Missing/invalid D{division} {body} sign")
            if (
                not isinstance(position.get("degree_in_sign"), int | float)
                or not 0 <= position["degree_in_sign"] < 30
            ):
                raise ValueError(f"Missing/invalid D{division} {body} degree")
            expected = (position["rashi"] - chart["lagna"]["rashi"]) % 12 + 1
            if position.get("whole_sign_house") != expected:
                raise ValueError(f"Inconsistent D{division} {body} house")

    for body in PLANETS[:7]:
        strength = payload["shadbala"].get("planets", {}).get(body, {})
        components = ("sthana", "dig", "kala", "cheshta", "naisargika", "drik")
        try:
            total = sum(
                strength[k]["total"] if isinstance(strength[k], dict) else strength[k]
                for k in components
            )
            if not math.isclose(total, strength["total_virupas"], abs_tol=1e-6):
                raise ValueError(f"Inconsistent Shadbala total for {body}")
            if not math.isclose(total / 60, strength["total_rupas"], abs_tol=1e-6):
                raise ValueError(f"Inconsistent Shadbala units for {body}")
        except (KeyError, TypeError) as exc:
            raise ValueError(f"Missing Shadbala components for {body}") from exc

    av = payload["ashtakavarga"]
    for body in (*PLANETS[:7], "lagna"):
        data = (
            av.get("lagna_bav", {}) if body == "lagna" else av.get("planet_bavs", {}).get(body, {})
        )
        matrix = data.get("matrix_8x12", {})
        if set(matrix) != {*PLANETS[:7], "lagna"} or any(
            len(row) != 12 or any(v not in (0, 1) for v in row) for row in matrix.values()
        ):
            raise ValueError(f"Incomplete Ashtakavarga matrix for {body}")
        totals = [sum(row[i] for row in matrix.values()) for i in range(12)]
        if totals != data.get("bindus_by_sign") or sum(totals) != data.get("total_bindus"):
            raise ValueError(f"Inconsistent Ashtakavarga totals for {body}")
        for field in ("trikona_reduced", "ekadhipatya_reduced"):
            if len(data.get(field, [])) != 12:
                raise ValueError(f"Incomplete Ashtakavarga reduction for {body}")
    sav = [sum(av["planet_bavs"][p]["bindus_by_sign"][i] for p in PLANETS[:7]) for i in range(12)]
    if av.get("sav_by_sign") != sav:
        raise ValueError("Inconsistent Sarvashtakavarga totals")

    def periods(items: Any, level: int) -> None:
        if not isinstance(items, list) or not items:
            raise ValueError(f"Missing dasha level {level}")
        previous: datetime | None = None
        for item in items:
            start, end = _date(item["start_utc"]), _date(item["end_utc"])
            if start >= end or (
                previous is not None and abs((start - previous).total_seconds()) > 0.01
            ):
                raise ValueError("Dasha gaps, overlaps or reversed interval")
            if item.get("lord") not in PLANETS:
                raise ValueError("Unknown dasha lord")
            if level < 3:
                children = item.get("sub_periods")
                periods(children, level + 1)
                if (
                    abs((_date(children[0]["start_utc"]) - start).total_seconds()) > 0.01
                    or abs((_date(children[-1]["end_utc"]) - end).total_seconds()) > 0.01
                ):
                    raise ValueError("Dasha children do not cover parent")
            previous = end

    mahas = payload["vimshottari"].get("mahadashas")
    periods(mahas, 1)
    if len(mahas) != 9 or {m["lord"] for m in mahas} != set(PLANETS):
        raise ValueError("Detailed report requires the complete nine-lord cycle")
    if (
        abs(
            (
                _date(mahas[0]["start_utc"]) - _date(payload["localized_birth"]["utc_datetime"])
            ).total_seconds()
        )
        > 0.01
    ):
        raise ValueError("Dasha horizon does not start at birth")


class _Report(FPDF):
    def header(self) -> None:
        self.set_font("Noto", "", 8)
        self.set_text_color(66, 91, 101)
        self.cell(0, 7, "TARAVYA  /  CALCULATION RECORD", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(187, 158, 109)
        self.line(16, 25, 194, 25)
        self.set_y(30)

    def footer(self) -> None:
        self.set_y(-13)
        self.set_font("Noto", "", 8)
        self.set_text_color(66, 91, 101)
        self.cell(0, 6, f"Private birth data  |  TARAVYA  |  {self.page_no()}", align="C")


class DetailedKundliPdfGenerator:
    """Full vargas and untruncated MD/AD/PD; no generated predictions."""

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
        payload = json.loads(json.dumps(chart_payload, allow_nan=False))
        validate_snapshot(payload)
        if payload.get("engine_version") != engine_version:
            raise ValueError("Report engine version differs from snapshot")
        for key, value in (
            ("ayanamsa", ayanamsa),
            ("house_system", house_system),
            ("node_type", node_type),
        ):
            if payload["config"].get(key) != value:
                raise ValueError(f"Report {key} differs from snapshot")
        birth = datetime.fromisoformat(payload["localized_birth"]["local_datetime"])
        if birth.date() != profile.birth_date or birth.time() != profile.birth_time:
            raise ValueError("Report birth input differs from snapshot")
        for coordinate in ("latitude", "longitude"):
            if payload.get("location", {}).get(coordinate) != getattr(profile, coordinate):
                raise ValueError(f"Report {coordinate} differs from snapshot")
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        pdf = _Report(format="A4")
        pdf.set_margins(16, 16, 16)
        pdf.set_auto_page_break(True, 19)
        fonts = Path(__file__).resolve().parents[2] / "assets" / "fonts"
        for family, stem in (
            ("Noto", "NotoSerif"),
            ("Telugu", "NotoSansTelugu"),
            ("Deva", "NotoSansDevanagari"),
        ):
            for style, weight in (("", "Regular"), ("B", "Bold")):
                pdf.add_font(family, style, str(fonts / f"{stem}-{weight}.ttf"))
        pdf.set_fallback_fonts(["Telugu", "Deva"])
        pdf.set_text_shaping(True)
        pdf.set_title("TARAVYA - Detailed Vedic Kundli")
        pdf.set_author("TARAVYA")

        def text(value: str) -> None:
            pdf.set_font("Noto", "", 9)
            pdf.set_text_color(35, 51, 67)
            pdf.multi_cell(0, 5, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(3)

        def section(title: str, note: str = "") -> None:
            pdf.add_page()
            pdf.start_section(title)
            pdf.set_font("Noto", "B", 18)
            pdf.set_text_color(20, 65, 78)
            pdf.multi_cell(0, 9, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(4)
            if note:
                text(note)

        def table(
            headers: list[str], rows: list[list[str]], widths: tuple[float, ...] | None = None
        ) -> None:
            pdf.set_font("Noto", "", 8)
            pdf.set_text_color(35, 51, 67)
            with pdf.table(
                col_widths=widths,
                line_height=4.3,
                text_align="LEFT",
                padding=0.6,
                headings_style=FontFace(emphasis="BOLD", fill_color=(232, 239, 240)),
            ) as tbl:
                for cells in [headers, *rows]:
                    row = tbl.row()
                    for value in cells:
                        row.cell(value)

        section(
            "Detailed Vedic Kundli",
            "A personal calculation record - charts, period tables and rule outputs.",
        )
        text(_value(profile.name))
        table(
            ["Birth input", "Value"],
            [
                ["Date / local time", f"{profile.birth_date} / {profile.birth_time}"],
                ["Place", _value(profile.place_name)],
                ["Latitude / longitude", f"{profile.latitude} / {profile.longitude}"],
                ["Timezone", profile.iana_timezone],
                ["Engine / report", f"{engine_version} / {REPORT_VERSION}"],
                ["Generated UTC", datetime.now(UTC).isoformat(timespec="seconds")],
            ],
            (55, 123),
        )
        text(
            "This report contains calculated astronomical positions and traditional derived measures, not guaranteed life predictions. Exact input time is assumed; birth-time uncertainty has not been supplied or independently verified. High divisional charts are particularly sensitive to that input."
        )
        text(
            "Navigation: use the PDF bookmarks for every chart and Mahadasha. All dasha tables use UTC and start-inclusive, end-exclusive intervals. Sookshma periods are outside this edition; MD, AD and PD are included in full within the stated horizon."
        )
        section("Calculation manifest")
        table(
            ["Setting", "Value"],
            [
                ["Ayanamsa", ayanamsa],
                ["House system", house_system],
                ["Nodes", node_type],
                ["Snapshot SHA-256", digest],
                ["Configuration fingerprint", _value(payload.get("config_fingerprint"))],
            ],
            (55, 123),
        )
        table(["Configured method", "Value"], _rows(payload["config"]), (72, 106))
        section("Resolved birth and bhavas")
        table(
            ["Resolved field", "Value"],
            _rows(payload["localized_birth"]) + _rows(payload["bhava_boundaries"], "Bhava"),
            (72, 106),
        )
        section("Birth panchang")
        table(["Panchang field", "Calculated value"], _rows(payload["panchang"]), (72, 106))
        for body in PLANETS:
            section(
                f"{body.title()} - natal calculation",
                "Longitudes are sidereal degrees. Dignity labels are traditional classifications, not probabilities of life outcomes.",
            )
            table(
                ["Field", "Value"],
                _rows(payload["planets"][body])
                + _rows(payload["dignities"].get(body, {}), "Dignity"),
                (95, 83),
            )
        section(
            "Planetary relationships",
            "Seven-planet compound relationships. The engine does not supply Rahu/Ketu entries in this matrix.",
        )
        table(
            ["Planet", *[p[:3].title() for p in PLANETS[:7]]],
            [
                [
                    p.title(),
                    *[_value(payload["panchadha_maitri"].get(p, {}).get(q)) for q in PLANETS[:7]],
                ]
                for p in PLANETS[:7]
            ],
        )

        # South Indian fixed-sign ring: Pisces top left, Aries immediately to its right.
        cells = {
            12: (0, 0),
            1: (1, 0),
            2: (2, 0),
            3: (3, 0),
            4: (3, 1),
            5: (3, 2),
            6: (3, 3),
            7: (2, 3),
            8: (1, 3),
            9: (0, 3),
            10: (0, 2),
            11: (0, 1),
        }
        for division in DIVISIONS:
            key = f"D{division}"
            chart = payload["vargas"][key]
            section(
                f"{key} - divisional chart",
                "South Indian layout: signs stay fixed; houses are counted from Asc. D1 shows natal sidereal positions; higher divisional degrees are mapped coordinates. Same as D1 compares signs; the D9 match is the usual vargottama comparison.",
            )
            top, left, cell = pdf.get_y(), 49.0, 28.0
            positions = [
                ("Asc", chart["lagna"]),
                *[(p[:3].title(), chart["planets"][p]) for p in PLANETS],
            ]
            for sign, (col, row) in cells.items():
                x, y = left + col * cell, top + row * cell
                pdf.rect(x, y, cell, cell)
                pdf.set_font("Noto", "", 7)
                pdf.set_xy(x + 1, y + 1)
                pdf.cell(cell - 2, 5, f"{sign} {SIGNS[sign - 1]}")
                occupants = [name for name, pos in positions if pos["rashi"] == sign]
                pdf.set_font("Noto", "B", 8)
                for offset in range(0, len(occupants), 3):
                    pdf.set_xy(x + 1, y + 8 + (offset // 3) * 5)
                    pdf.cell(cell - 2, 5, " ".join(occupants[offset : offset + 3]))
            pdf.set_xy(left + cell, top + cell + 20)
            pdf.set_font("Noto", "B", 20)
            pdf.cell(cell * 2, 10, key, align="C")
            pdf.set_xy(16, top + cell * 4 + 5)
            table(
                ["Point", "Sign", "House", "Degree", "Same as D1"],
                [
                    [
                        name,
                        SIGNS[pos["rashi"] - 1],
                        str(pos["whole_sign_house"]),
                        _value(pos["degree_in_sign"]),
                        _value(pos.get("is_vargottama")),
                    ]
                    for name, pos in positions
                ],
                (25, 45, 20, 42, 46),
            )

        for body, data in payload["shadbala"].get("planets", {}).items():
            section(
                f"{body.title()} - Shadbala",
                "Bala components and their totals are in virupas; 60 virupas equal 1 rupa. Total Rupas and Required Rupas use rupas. Ishta/Kashta Phala are traditional scores, not success percentages.",
            )
            table(["Component", "Value"], _rows(data), (95, 83))
        av = payload["ashtakavarga"]
        section("Sarvashtakavarga")
        table(
            ["Sign", "Bindus"],
            [[SIGNS[i], str(v)] for i, v in enumerate(av["sav_by_sign"])],
            (100, 78),
        )
        table(
            ["Measure", "Value"],
            _rows(
                {
                    k: v
                    for k, v in av.items()
                    if k not in {"planet_bavs", "lagna_bav", "sav_by_sign"}
                }
            ),
            (72, 106),
        )
        for body, data in {**av["planet_bavs"], "lagna": av["lagna_bav"]}.items():
            section(
                f"{body.title()} - Ashtakavarga",
                "Columns run from Aries (1) to Pisces (12). Contributor rows and reductions are supplied by the calculation snapshot.",
            )
            table(
                ["Contributor", *[str(i) for i in range(1, 13)]],
                [
                    [name.title(), *[str(v) for v in values]]
                    for name, values in data["matrix_8x12"].items()
                ],
                (34, *([12] * 12)),
            )
            table(
                ["Sign", "Original", "Trikona", "Ekadhipatya"],
                [
                    [
                        SIGNS[i],
                        str(data["bindus_by_sign"][i]),
                        str(data["trikona_reduced"][i]),
                        str(data["ekadhipatya_reduced"][i]),
                    ]
                    for i in range(12)
                ],
            )
            table(
                ["Measure", "Value"],
                [
                    [k.replace("_", " ").title(), _value(data[k])]
                    for k in ("total_bindus", "rashi_pinda", "graha_pinda", "shodhya_pinda")
                ],
                (95, 83),
            )
        section(
            "Detected traditional conditions",
            "The following are engine rule outputs. Presence of a condition does not establish a future event or medical fact. No additional predictions have been generated.",
        )
        table(
            ["Condition field", "Value"],
            _rows(payload.get("yogas", []), "Yoga") + _rows(payload.get("manglik", {}), "Manglik"),
            (72, 106),
        )

        vim = payload["vimshottari"]
        mahas = vim["mahadashas"]

        def timing(period: dict[str, Any]) -> list[str]:
            return [
                _date(period["start_utc"]).strftime("%Y-%m-%d %H:%M:%S"),
                _date(period["end_utc"]).strftime("%Y-%m-%d %H:%M:%S"),
            ]

        section(
            "Vimshottari - master timeline",
            "The first Mahadasha is clipped at birth. This is the birth balance followed by the remaining cycle, not necessarily 120 years after birth. Times are UTC; precision is computational, not predictive.",
        )
        table(
            ["Basis", "Value"],
            _rows({k: v for k, v in vim.items() if k != "mahadashas"}),
            (72, 106),
        )
        table(
            ["Mahadasha", "Start UTC", "End UTC"],
            [[m["lord"].title(), *timing(m)] for m in mahas],
            (38, 70, 70),
        )
        for maha in mahas:
            lord = maha["lord"].title()
            section(
                f"{lord} Mahadasha - Antardashas",
                "Every Antardasha in this computed Mahadasha is listed. The initial period may be birth-clipped.",
            )
            table(["Mahadasha", "Start UTC", "End UTC"], [[lord, *timing(maha)]], (38, 70, 70))
            table(
                ["Antardasha", "Start UTC", "End UTC"],
                [[a["lord"].title(), *timing(a)] for a in maha["sub_periods"]],
                (38, 70, 70),
            )
            section(
                f"{lord} Mahadasha - Pratyantardashas",
                "Complete third-level periods for this Mahadasha. Parent names repeat on each row; table headers repeat on continuation pages.",
            )
            table(
                ["MD / AD / PD", "Start UTC", "End UTC"],
                [
                    [f"{lord[:3]}/{a['lord'][:3].title()}/{p['lord'][:3].title()}", *timing(p)]
                    for a in maha["sub_periods"]
                    for p in a["sub_periods"]
                ],
                (38, 70, 70),
            )
        section("Report completeness and limitations")
        table(
            ["Included data", "Count / identifier"],
            [
                ["Divisional charts", "16"],
                ["Mahadashas", str(len(mahas))],
                ["Antardashas", str(sum(len(m["sub_periods"]) for m in mahas))],
                [
                    "Pratyantardashas",
                    str(sum(len(a["sub_periods"]) for m in mahas for a in m["sub_periods"])),
                ],
                ["Snapshot SHA-256", digest],
            ],
            (72, 106),
        )
        text(
            "No narrative predictions, medical advice, lucky-number promises or fabricated references are included. Birth-time sensitivity has not been computed in this edition. Verify uncertain birth inputs before relying on fine divisional placements. Report content is computed under the disclosed methods; independent reference validation is a separate release process."
        )
        if pdf.page_no() < 50:
            raise ValueError("Insufficient calculated content for the 50-page detailed edition")
        return bytes(pdf.output())
