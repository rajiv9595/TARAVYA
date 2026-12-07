"""Golden Test calibration CLI for Jagannatha Hora (JHora) reference fixtures.

Subcommands:
  template  Generate a schema-valid empty fixture skeleton (zero fabricated numbers).
  add       Interactively construct a verified golden fixture with JHora DMS parsing.
  compare   Verify one or all fixtures against TARAVYA's live astro_engine.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from collections.abc import Callable
from datetime import date, time
from pathlib import Path
from typing import Any, Final, TextIO

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from src.astro_engine.core.ephemeris import EphemerisEngine  # noqa: E402
from src.astro_engine.core.types import Ayanamsa, HouseSystem, NodeType, PlanetBody  # noqa: E402
from src.astro_engine.vedic.constants import Rashi  # noqa: E402
from src.astro_engine.vedic.panchang import Vara  # noqa: E402
from src.astro_engine.vedic.vargas import VargaDivision  # noqa: E402
from tests.golden.harness import GoldenComparisonReport, evaluate_golden_fixture  # noqa: E402
from tests.golden.schema import (  # noqa: E402
    GoldenBirthInput,
    GoldenCalculationConfig,
    GoldenChartFixture,
    GoldenExpectedOutputs,
    GoldenJaiminiExpected,
    GoldenKPExpected,
    GoldenPanchangExpected,
    GoldenVedicExpected,
    GoldenWesternExpected,
)

DEFAULT_FIXTURES_DIR: Final[Path] = BACKEND_ROOT / "tests" / "golden" / "fixtures"
DEFAULT_EPHE_DIR: Final[Path] = Path(os.environ.get("TARAVYA_EPHE_DIR", str(BACKEND_ROOT / "ephe")))

_SIGN_ALIASES: Final[dict[str, int]] = {
    "ar": 0,
    "ari": 0,
    "aries": 0,
    "mesha": 0,
    "ta": 1,
    "tau": 1,
    "taurus": 1,
    "vrishabha": 1,
    "ge": 2,
    "gem": 2,
    "gemini": 2,
    "mithuna": 2,
    "cn": 3,
    "can": 3,
    "cancer": 3,
    "karka": 3,
    "karkata": 3,
    "le": 4,
    "leo": 4,
    "simha": 4,
    "vi": 5,
    "vir": 5,
    "virgo": 5,
    "kanya": 5,
    "li": 6,
    "lib": 6,
    "libra": 6,
    "tula": 6,
    "sc": 7,
    "sco": 7,
    "scorpio": 7,
    "vrishchika": 7,
    "sg": 8,
    "sag": 8,
    "sagittarius": 8,
    "dhanu": 8,
    "cp": 9,
    "cap": 9,
    "capricorn": 9,
    "makara": 9,
    "aq": 10,
    "aqu": 10,
    "aquarius": 10,
    "kumbha": 10,
    "pi": 11,
    "pis": 11,
    "pisces": 11,
    "meena": 11,
}

_COLON_DMS_RE = re.compile(r"^\s*(\d{1,3}):(\d{1,2})(?::(\d{1,2}(?:\.\d+)?))?\s*$")
_SYMBOL_DMS_RE = re.compile(
    r"^\s*(\d{1,3})\s*[°d]\s*(\d{1,2})\s*['m"
    "\u2032"
    r"]\s*(?:(\d{1,2}(?:\.\d+)?)\s*(?:[\"s"
    "\u2033"
    r"]|sec)?)?\s*$",
    re.IGNORECASE,
)
_JHORA_INLINE_SIGN_RE = re.compile(
    r"^\s*(\d{1,2})\s+([A-Za-z]{2,12})\s+(\d{1,2})\s*['"
    "\u2032"
    r"]\s*(\d{1,2}(?:\.\d+)?)\s*[\""
    "\u2033"
    r"]?\s*$"
)
_SIGN_AFTER_RE = re.compile(r"^\s*(.+?)\s+([A-Za-z]{2,12})\s*$")
_SIGN_BEFORE_RE = re.compile(r"^\s*([A-Za-z]{2,12})\s+(.+?)\s*$")


def _dms_to_float(deg: int, minutes: int, seconds: float, *, max_deg: int) -> float:
    if not (0 <= deg < max_deg):
        raise ValueError(f"Degrees {deg} out of [0, {max_deg})")
    if not (0 <= minutes < 60):
        raise ValueError(f"Minutes {minutes} out of [0, 60)")
    if not (0.0 <= seconds < 60.0):
        raise ValueError(f"Seconds {seconds} out of [0, 60)")
    return deg + (minutes / 60.0) + (seconds / 3600.0)


def _parse_within_sign_value(expr: str) -> float:
    text = expr.strip()
    if match := _COLON_DMS_RE.match(text):
        return _dms_to_float(
            int(match.group(1)),
            int(match.group(2)),
            float(match.group(3) or 0.0),
            max_deg=30,
        )
    if match := _SYMBOL_DMS_RE.match(text):
        return _dms_to_float(
            int(match.group(1)),
            int(match.group(2)),
            float(match.group(3) or 0.0),
            max_deg=30,
        )
    val = float(text)
    if not math.isfinite(val) or not (0.0 <= val < 30.0):
        raise ValueError(f"Within-sign degree must be in [0, 30), got {val!r}")
    return val


def parse_jhora_longitude(raw: str) -> float:
    """Parse decimal, colon DMS, symbol DMS, or JHora Sign+DMS longitude into ``[0, 360)``."""
    text = raw.strip()
    if not text:
        raise ValueError("Longitude string must not be empty")

    # 1. JHora table native format: e.g. "16 Sg 30' 56.50\""
    if match := _JHORA_INLINE_SIGN_RE.match(text):
        deg = int(match.group(1))
        sign_tok = match.group(2).lower()
        if sign_tok not in _SIGN_ALIASES:
            raise ValueError(f"Unknown zodiac sign abbreviation: {match.group(2)!r}")
        within = _dms_to_float(deg, int(match.group(3)), float(match.group(4)), max_deg=30)
        return _SIGN_ALIASES[sign_tok] * 30.0 + within

    # 2. Sign after DMS: e.g. "16°30'56.5\" Sag" or "16:30:56.5 Sag"
    if match := _SIGN_AFTER_RE.match(text):
        sign_tok = match.group(2).lower()
        if sign_tok in _SIGN_ALIASES:
            within = _parse_within_sign_value(match.group(1))
            return _SIGN_ALIASES[sign_tok] * 30.0 + within

    # 3. Sign before DMS: e.g. "Sag 16:30:56.5" or "Sagittarius 16.5"
    if match := _SIGN_BEFORE_RE.match(text):
        sign_tok = match.group(1).lower()
        if sign_tok in _SIGN_ALIASES:
            within = _parse_within_sign_value(match.group(2))
            return _SIGN_ALIASES[sign_tok] * 30.0 + within

    # 4. Absolute colon DMS: e.g. "256:30:56.5"
    if match := _COLON_DMS_RE.match(text):
        return _dms_to_float(
            int(match.group(1)),
            int(match.group(2)),
            float(match.group(3) or 0.0),
            max_deg=360,
        )

    # 5. Absolute symbol DMS: e.g. "256°30'56.5\""
    if match := _SYMBOL_DMS_RE.match(text):
        return _dms_to_float(
            int(match.group(1)),
            int(match.group(2)),
            float(match.group(3) or 0.0),
            max_deg=360,
        )

    # 6. Plain decimal degrees
    val = float(text)
    if not math.isfinite(val) or not (0.0 <= val < 360.0):
        raise ValueError(f"Decimal longitude must be in [0, 360), got {val!r}")
    return val


def _atomic_write_json(target_path: Path, payload: dict[str, Any]) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, target_path)


def build_template_fixture(
    *,
    fixture_id: str,
    birth_date: date,
    birth_time: time,
    latitude: float,
    longitude: float,
    iana_timezone: str | None,
    ayanamsa: Ayanamsa,
    house_system: HouseSystem,
    node_type: NodeType,
) -> GoldenChartFixture:
    """Construct a schema-valid empty skeleton fixture with zero fabricated numbers."""
    return GoldenChartFixture(
        schema_version="1.0",
        status="template",
        fixture_id=fixture_id,
        description="Unverified template awaiting Jagannatha Hora reference outputs",
        source_reference="Jagannatha Hora (TEMPLATE - FILL BEFORE VERIFYING)",
        birth=GoldenBirthInput(
            local_date=birth_date,
            local_time=birth_time,
            latitude=latitude,
            longitude=longitude,
            iana_timezone=iana_timezone,
        ),
        config=GoldenCalculationConfig(
            ayanamsa=ayanamsa,
            house_system=house_system,
            node_type=node_type,
        ),
        expected=GoldenExpectedOutputs(
            planets_deg={},
            vedic=GoldenVedicExpected(panchang=GoldenPanchangExpected()),
            kp=GoldenKPExpected(),
            jaimini=GoldenJaiminiExpected(),
            western=GoldenWesternExpected(),
        ),
    )


def _prompt(
    label: str,
    *,
    input_fn: Callable[[str], str],
    default: str | None = None,
    required: bool = True,
) -> str:
    suffix = (
        f" [{default}]"
        if default is not None
        else (" (optional, blank to skip)" if not required else "")
    )
    while True:
        raw = input_fn(f"{label}{suffix}: ").strip()
        if not raw:
            if default is not None:
                return default
            if not required:
                return ""
            continue
        return raw


def run_interactive_add(
    *,
    out_path: Path | None = None,
    input_fn: Callable[[str], str] = input,
    out_stream: TextIO | None = None,
) -> Path:
    """Interactively collect JHora reference fixture inputs, validate strictly, and save JSON."""
    stream = out_stream if out_stream is not None else sys.stdout
    stream.write("=== TARAVYA Golden Fixture Builder (JHora Reference) ===\n")
    fixture_id = _prompt("Fixture ID (lowercase a-z, 0-9, _, -)", input_fn=input_fn)
    description = _prompt(
        "Description", input_fn=input_fn, default=f"JHora reference chart: {fixture_id}"
    )
    source_ref = _prompt(
        "Source software reference", input_fn=input_fn, default="Jagannatha Hora v8.0"
    )

    b_date = date.fromisoformat(_prompt("Birth date (YYYY-MM-DD)", input_fn=input_fn))
    b_time = time.fromisoformat(_prompt("Birth time (HH:MM:SS)", input_fn=input_fn))
    lat = float(_prompt("Latitude (-90..90, N positive)", input_fn=input_fn))
    lon = float(_prompt("Longitude (-180..180, E positive)", input_fn=input_fn))
    tz_raw = _prompt(
        "IANA timezone (e.g. Asia/Kolkata; blank to auto-resolve)",
        input_fn=input_fn,
        required=False,
    )

    ayanamsa = Ayanamsa(
        _prompt("Ayanamsa", input_fn=input_fn, default=Ayanamsa.LAHIRI.value).lower()
    )
    house_system = HouseSystem(
        _prompt("House system", input_fn=input_fn, default=HouseSystem.WHOLE_SIGN.value).lower()
    )
    node_type = NodeType(
        _prompt("Node type (mean/true)", input_fn=input_fn, default=NodeType.MEAN.value).lower()
    )

    asc_raw = _prompt(
        "JHora Ascendant longitude (DMS or decimal)", input_fn=input_fn, required=False
    )
    asc_deg = parse_jhora_longitude(asc_raw) if asc_raw else None

    mc_raw = _prompt(
        "JHora Midheaven longitude (DMS or decimal)", input_fn=input_fn, required=False
    )
    mc_deg = parse_jhora_longitude(mc_raw) if mc_raw else None

    stream.write("Enter JHora planet longitudes (decimal, 256:30:56.5, or '16°30'56.5\" Sag'):\n")
    planets_deg: dict[PlanetBody, float] = {}
    for body in (
        PlanetBody.SUN,
        PlanetBody.MOON,
        PlanetBody.MARS,
        PlanetBody.MERCURY,
        PlanetBody.JUPITER,
        PlanetBody.VENUS,
        PlanetBody.SATURN,
        PlanetBody.RAHU,
        PlanetBody.KETU,
    ):
        raw_val = _prompt(f"  {body.value.title()}", input_fn=input_fn, required=False)
        if raw_val:
            planets_deg[body] = parse_jhora_longitude(raw_val)

    # Optional Vedic / KP additions
    vedic_block: GoldenVedicExpected | None = None
    d9_lagna_raw = _prompt(
        "Optional D9 Navamsa Lagna sign (1..12 or Aries..Pisces)", input_fn=input_fn, required=False
    )
    tithi_raw = _prompt("Optional Panchang Tithi number (1..30)", input_fn=input_fn, required=False)
    vara_raw = _prompt("Optional Panchang Vara (e.g. somavara)", input_fn=input_fn, required=False)
    dasha_lord_raw = _prompt(
        "Optional Vimshottari birth Mahadasha lord", input_fn=input_fn, required=False
    )

    if any((d9_lagna_raw, tithi_raw, vara_raw, dasha_lord_raw)):
        varga_signs = None
        if d9_lagna_raw:
            sign_num = (
                int(d9_lagna_raw)
                if d9_lagna_raw.isdigit()
                else (_SIGN_ALIASES[d9_lagna_raw.lower()] + 1)
            )
            varga_signs = {VargaDivision.D9: {"lagna": Rashi(sign_num)}}
        panchang = None
        if tithi_raw or vara_raw:
            panchang = GoldenPanchangExpected(
                tithi_number=int(tithi_raw) if tithi_raw else None,
                vara=Vara(vara_raw.lower()) if vara_raw else None,
            )
        vedic_block = GoldenVedicExpected(
            varga_signs=varga_signs,
            panchang=panchang,
            vimshottari_birth_lord=PlanetBody(dasha_lord_raw.lower()) if dasha_lord_raw else None,
        )

    kp_block: GoldenKPExpected | None = None
    kp_c1_sub = _prompt(
        "Optional KP Cusp 1 Sub-lord (e.g. venus)", input_fn=input_fn, required=False
    )
    if kp_c1_sub:
        kp_block = GoldenKPExpected(cusp_sub_lords={1: PlanetBody(kp_c1_sub.lower())})

    fixture = GoldenChartFixture(
        schema_version="1.0",
        status="verified",
        fixture_id=fixture_id,
        description=description,
        source_reference=source_ref,
        birth=GoldenBirthInput(
            local_date=b_date,
            local_time=b_time,
            latitude=lat,
            longitude=lon,
            iana_timezone=tz_raw or None,
        ),
        config=GoldenCalculationConfig(
            ayanamsa=ayanamsa,
            house_system=house_system,
            node_type=node_type,
        ),
        expected=GoldenExpectedOutputs(
            ascendant_deg=asc_deg,
            midheaven_deg=mc_deg,
            planets_deg=planets_deg,
            vedic=vedic_block,
            kp=kp_block,
        ),
    )

    destination = out_path or (DEFAULT_FIXTURES_DIR / f"{fixture.fixture_id}.json")
    _atomic_write_json(destination, fixture.model_dump(mode="json", exclude_none=True))
    stream.write(f"[SAVED] Verified golden fixture written to {destination}\n")
    return destination


def format_comparison_report(report: GoldenComparisonReport) -> str:
    """Format a clean tabular arc-second verification report for console display."""
    if report.skipped:
        return (
            f"[{report.fixture_id}] SKIPPED (status=template; "
            "populate JHora values and set status='verified')"
        )

    lines = [
        f"\n=== Golden Fixture: {report.fixture_id} ===",
        f"{'Field':<28} | {'JHora Reference':<22} | {'TARAVYA Computed':<22} | {'Delta (arcsec)':<14} | {'Tolerance':<10} | Status",
        "-" * 116,
    ]
    for row in report.rows:
        delta_str = f'{row.delta_arcsec:.4f}"' if row.delta_arcsec is not None else "-"
        status_str = "PASS" if row.passed else "FAIL"
        lines.append(
            f"{row.field:<28} | {row.reference:<22} | {row.computed:<22} | {delta_str:<14} | {row.tolerance:<10} | {status_str}"
        )
    lines.append("-" * 116)
    lines.append(
        f"Summary [{report.fixture_id}]: total={report.total_checks}, "
        f"passed={report.passed_checks}, failed={report.failed_checks}, "
        f'max_delta={report.max_delta_arcsec:.4f}"'
    )
    return "\n".join(lines)


def run_compare(
    *,
    fixture_path: Path | None,
    fixtures_dir: Path,
    ephe_dir: Path,
    json_out: Path | None,
    out_stream: TextIO | None = None,
) -> int:
    """Compare one or all golden fixtures against live ``astro_engine`` and return exit code."""
    stream = out_stream if out_stream is not None else sys.stdout
    paths = [fixture_path] if fixture_path is not None else sorted(fixtures_dir.glob("*.json"))
    if not paths:
        stream.write(f"No golden fixture JSON files found in {fixtures_dir}\n")
        return 0

    engine = EphemerisEngine(ephe_dir)
    reports: list[GoldenComparisonReport] = []
    any_failed = False

    for path in paths:
        raw_payload = json.loads(path.read_text(encoding="utf-8"))
        fixture = GoldenChartFixture.model_validate(raw_payload)
        report = evaluate_golden_fixture(fixture, engine)
        reports.append(report)
        stream.write(format_comparison_report(report) + "\n")
        if report.failed_checks > 0:
            any_failed = True
        if fixture_path is not None and report.skipped:
            any_failed = True

    total_checks = sum(r.total_checks for r in reports)
    total_passed = sum(r.passed_checks for r in reports)
    total_failed = sum(r.failed_checks for r in reports)
    max_delta = max((r.max_delta_arcsec for r in reports if not r.skipped), default=0.0)
    stream.write(
        f"\nOVERALL: fixtures={len(reports)}, checks={total_checks}, "
        f'passed={total_passed}, failed={total_failed}, max_delta={max_delta:.4f}"\n'
    )

    if json_out is not None:
        _atomic_write_json(
            json_out,
            {
                "fixtures_evaluated": len(reports),
                "total_checks": total_checks,
                "passed_checks": total_passed,
                "failed_checks": total_failed,
                "max_delta_arcsec": max_delta,
                "reports": [r.to_dict() for r in reports],
            },
        )

    return 1 if any_failed else 0


def build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser for ``template``, ``add``, and ``compare``."""
    parser = argparse.ArgumentParser(
        description="TARAVYA Jagannatha Hora golden fixture calibration CLI."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_tpl = sub.add_parser("template", help="Generate a schema-valid empty fixture skeleton.")
    p_tpl.add_argument("--id", required=True, help="Fixture ID (lowercase alphanumeric, _, -).")
    p_tpl.add_argument("--out", type=Path, default=None, help="Output JSON file path.")
    p_tpl.add_argument("--date", default="1990-01-01", help="Placeholder local date YYYY-MM-DD.")
    p_tpl.add_argument("--time", default="12:00:00", help="Placeholder local time HH:MM:SS.")
    p_tpl.add_argument("--lat", type=float, default=28.6139, help="Latitude (-90..90).")
    p_tpl.add_argument("--lon", type=float, default=77.2090, help="Longitude (-180..180).")
    p_tpl.add_argument("--tz", default="Asia/Kolkata", help="IANA timezone identifier.")
    p_tpl.add_argument(
        "--ayanamsa", default=Ayanamsa.LAHIRI.value, choices=[a.value for a in Ayanamsa]
    )
    p_tpl.add_argument(
        "--house-system",
        default=HouseSystem.WHOLE_SIGN.value,
        choices=[h.value for h in HouseSystem],
    )
    p_tpl.add_argument(
        "--node-type", default=NodeType.MEAN.value, choices=[n.value for n in NodeType]
    )

    p_add = sub.add_parser("add", help="Interactively build and validate a verified fixture.")
    p_add.add_argument("--out", type=Path, default=None, help="Optional output JSON path.")

    p_cmp = sub.add_parser("compare", help="Compare fixtures against TARAVYA's astro_engine.")
    p_cmp.add_argument("--fixture", type=Path, default=None, help="Path to a single fixture JSON.")
    p_cmp.add_argument("--fixtures-dir", type=Path, default=DEFAULT_FIXTURES_DIR)
    p_cmp.add_argument("--ephe-dir", type=Path, default=DEFAULT_EPHE_DIR)
    p_cmp.add_argument("--json-out", type=Path, default=None, help="Optional JSON report path.")

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "template":
        fixture = build_template_fixture(
            fixture_id=args.id,
            birth_date=date.fromisoformat(args.date),
            birth_time=time.fromisoformat(args.time),
            latitude=args.lat,
            longitude=args.lon,
            iana_timezone=args.tz,
            ayanamsa=Ayanamsa(args.ayanamsa),
            house_system=HouseSystem(args.house_system),
            node_type=NodeType(args.node_type),
        )
        out_path = args.out or (DEFAULT_FIXTURES_DIR / f"{args.id}.json")
        _atomic_write_json(out_path, fixture.model_dump(mode="json", exclude_none=False))
        print(f"[TEMPLATE] Written schema-valid skeleton to {out_path}")
        return 0

    if args.command == "add":
        run_interactive_add(out_path=args.out)
        return 0

    return run_compare(
        fixture_path=args.fixture,
        fixtures_dir=args.fixtures_dir,
        ephe_dir=args.ephe_dir,
        json_out=args.json_out,
    )


if __name__ == "__main__":
    raise SystemExit(main())
