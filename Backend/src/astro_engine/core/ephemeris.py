"""Thread-safe, zero-fallback Swiss Ephemeris wrapper.

Enforces:
1. Required V1 ``.se1`` files (``sepl_18.se1``, ``semo_18.se1``, ``seas_18.se1``) exist.
2. Input Julian Day lies inside the verified 1800-2399 AD ephemeris range.
3. All C-level global state mutations (``swe_set_ephe_path``, ``swe_set_sid_mode``)
   run inside a process-wide re-entrant lock.
4. Post-calculation flags strictly contain ``FLG_SWIEPH`` and NEVER ``FLG_MOSEPH``.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final, Literal

import swisseph as swe

from src.astro_engine.core.exceptions import (
    CircumpolarSunError,
    EphemerisCalculationError,
    EphemerisFallbackError,
    EphemerisFileError,
    EphemerisRangeError,
    HouseCalculationError,
    InvalidAstroConfigError,
)
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.types import (
    Ayanamsa,
    EquatorialPosition,
    GeoLocation,
    HouseCuspsResult,
    HouseSystem,
    JulianDayInfo,
    NodeType,
    PlanetBody,
    PlanetPosition,
    RiseSetEvent,
    SunriseConvention,
    normalize_degrees,
)

REQUIRED_EPHE_FILES: Final[tuple[str, ...]] = (
    "sepl_18.se1",
    "semo_18.se1",
    "seas_18.se1",
)

# Verified overlap of sepl_18.se1, semo_18.se1, and seas_18.se1 with FLG_SWIEPH:
# 1800-01-01 12:00:00 UTC (JD 2378497.0) through 2399-12-31 12:00:00 UTC (JD 2597641.0).
V1_MIN_JD_UT: Final[float] = 2378497.0
V1_MAX_JD_UT: Final[float] = 2597641.0

_SWISSEPH_LOCK = threading.RLock()
_THREAD_SWE_STATE = threading.local()
_SWE_GEN_BOX: list[int] = [0]


def _reset_swe_state_locked() -> None:
    """Close C ephemeris state and invalidate per-thread tracking under lock."""
    _SWE_GEN_BOX[0] += 1
    _THREAD_SWE_STATE.ephe_path = None
    _THREAD_SWE_STATE.sidm = None
    _THREAD_SWE_STATE.gen = _SWE_GEN_BOX[0]
    swe.close()


AYANAMSA_SIDM_MAP: Final[dict[Ayanamsa, int]] = {
    Ayanamsa.LAHIRI: swe.SIDM_LAHIRI,
    Ayanamsa.LAHIRI_ICRC: swe.SIDM_LAHIRI_ICRC,
    Ayanamsa.LAHIRI_1940: swe.SIDM_LAHIRI_1940,
    Ayanamsa.LAHIRI_VP285: swe.SIDM_LAHIRI_VP285,
    Ayanamsa.KRISHNAMURTI: swe.SIDM_KRISHNAMURTI,
    Ayanamsa.KRISHNAMURTI_VP291: swe.SIDM_KRISHNAMURTI_VP291,
    Ayanamsa.RAMAN: swe.SIDM_RAMAN,
    Ayanamsa.FAGAN_BRADLEY: swe.SIDM_FAGAN_BRADLEY,
    Ayanamsa.YUKTESHWAR: swe.SIDM_YUKTESHWAR,
    Ayanamsa.TRUE_CITRA: swe.SIDM_TRUE_CITRA,
    Ayanamsa.TRUE_REVATI: swe.SIDM_TRUE_REVATI,
}

_PLANET_BODY_MAP: Final[dict[PlanetBody, int]] = {
    PlanetBody.SUN: swe.SUN,
    PlanetBody.MOON: swe.MOON,
    PlanetBody.MARS: swe.MARS,
    PlanetBody.MERCURY: swe.MERCURY,
    PlanetBody.JUPITER: swe.JUPITER,
    PlanetBody.VENUS: swe.VENUS,
    PlanetBody.SATURN: swe.SATURN,
    PlanetBody.URANUS: swe.URANUS,
    PlanetBody.NEPTUNE: swe.NEPTUNE,
    PlanetBody.PLUTO: swe.PLUTO,
    PlanetBody.CHIRON: swe.CHIRON,
}


def get_swisseph_sidm(ayanamsa: Ayanamsa) -> int:
    """Return the Swiss Ephemeris ``SIDM_*`` constant for a sidereal ayanamsa."""
    if not ayanamsa.is_sidereal:
        raise InvalidAstroConfigError("Tropical zodiac does not map to a Swiss Ephemeris SIDM.")
    sidm = AYANAMSA_SIDM_MAP.get(ayanamsa)
    if sidm is None:
        raise InvalidAstroConfigError(f"Unsupported ayanamsa mode: {ayanamsa!r}")
    return sidm


@dataclass(frozen=True, slots=True)
class EclipseInstant:
    """Single Solar or Lunar eclipse maximum instant in UT Julian Days."""

    kind: Literal["solar", "lunar"]
    max_jd_ut: float
    eclipse_type_flags: int


class EphemerisEngine:
    """Stateless, thread-safe Swiss Ephemeris wrapper bound to a verified ``ephe_dir``."""

    def __init__(self, ephe_dir: Path | str) -> None:
        self._ephe_dir = Path(ephe_dir).resolve()
        self.verify_ephemeris_files()

    @property
    def ephe_dir(self) -> Path:
        """Resolved directory containing verified ``.se1`` files."""
        return self._ephe_dir

    def verify_ephemeris_files(self) -> Path:
        """Verify that ``ephe_dir`` exists and contains non-empty V1 ``.se1`` files."""
        if not self._ephe_dir.is_dir():
            raise EphemerisFileError(f"Swiss Ephemeris directory does not exist: {self._ephe_dir}")
        missing: list[str] = []
        empty: list[str] = []
        for filename in REQUIRED_EPHE_FILES:
            candidate = self._ephe_dir / filename
            if not candidate.is_file():
                missing.append(filename)
            elif candidate.stat().st_size == 0:
                empty.append(filename)

        if missing or empty:
            details: list[str] = []
            if missing:
                details.append(f"missing={missing}")
            if empty:
                details.append(f"empty={empty}")
            raise EphemerisFileError(
                f"Swiss Ephemeris verification failed in {self._ephe_dir} ({', '.join(details)}). "
                "Moshier fallback is disabled."
            )
        return self._ephe_dir

    @staticmethod
    def validate_jd_range(jd_ut: float) -> None:
        """Ensure ``jd_ut`` falls strictly within the V1 1800-2399 AD ephemeris span."""
        if not math.isfinite(jd_ut):
            raise EphemerisRangeError(f"Julian Day must be finite, got {jd_ut!r}")
        if not (V1_MIN_JD_UT <= jd_ut <= V1_MAX_JD_UT):
            raise EphemerisRangeError(
                f"Julian Day {jd_ut:.6f} is outside V1 Swiss Ephemeris range "
                f"[{V1_MIN_JD_UT:.1f}, {V1_MAX_JD_UT:.1f}] (1800-2399 AD)."
            )

    def _prepare_locked(self, ayanamsa: Ayanamsa | None = None) -> None:
        """Verify files and configure Swiss Ephemeris state for current thread under lock."""
        ephe_path = str(self._ephe_dir)
        cur_gen = _SWE_GEN_BOX[0]
        if (
            getattr(_THREAD_SWE_STATE, "gen", -1) != cur_gen
            or getattr(_THREAD_SWE_STATE, "ephe_path", None) != ephe_path
        ):
            self.verify_ephemeris_files()
            swe.set_ephe_path(ephe_path)
            _THREAD_SWE_STATE.gen = cur_gen
            _THREAD_SWE_STATE.ephe_path = ephe_path
            _THREAD_SWE_STATE.sidm = None
        if ayanamsa is not None and ayanamsa.is_sidereal:
            sidm = get_swisseph_sidm(ayanamsa)
            if getattr(_THREAD_SWE_STATE, "sidm", None) != sidm:
                swe.set_sid_mode(sidm, 0.0, 0.0)
                _THREAD_SWE_STATE.sidm = sidm

    @staticmethod
    def _assert_swieph_flags(retflags: int, *, require_sidereal: bool) -> None:
        """Reject any Moshier fallback or missing Swiss Ephemeris calculation flag."""
        if (retflags & swe.FLG_MOSEPH) != 0 or (retflags & swe.FLG_SWIEPH) == 0:
            _reset_swe_state_locked()
            raise EphemerisFallbackError(
                f"Swiss Ephemeris degraded to non-.se1 calculation (retflags={retflags}); "
                "silent Moshier fallback is prohibited."
            )
        if require_sidereal and (retflags & swe.FLG_SIDEREAL) == 0:
            _reset_swe_state_locked()
            raise EphemerisCalculationError(
                f"Expected FLG_SIDEREAL in calculation flags, got retflags={retflags}."
            )

    def compute_julian_day_info(self, utc_dt: datetime) -> JulianDayInfo:
        """Compute ``JulianDayInfo`` (UT, TT, and Delta-T) for a UTC datetime."""
        jd_ut = datetime_utc_to_jd_ut(utc_dt)
        self.validate_jd_range(jd_ut)
        with _SWISSEPH_LOCK:
            self._prepare_locked(None)
            try:
                delta_t = float(swe.deltat_ex(jd_ut, swe.FLG_SWIEPH))
            except swe.Error as exc:
                _reset_swe_state_locked()
                raise EphemerisCalculationError(f"Delta-T calculation failed: {exc}") from exc
        return JulianDayInfo(jd_ut=jd_ut, jd_tt=jd_ut + delta_t, delta_t_days=delta_t)

    def calculate_planet_position(
        self,
        jd_ut: float,
        body: PlanetBody,
        *,
        ayanamsa: Ayanamsa,
        node_type: NodeType,
    ) -> PlanetPosition:
        """Compute exact ecliptic position and speed for ``body`` without fallback."""
        self.validate_jd_range(jd_ut)

        if body == PlanetBody.KETU:
            rahu = self.calculate_planet_position(
                jd_ut,
                PlanetBody.RAHU,
                ayanamsa=ayanamsa,
                node_type=node_type,
            )
            return PlanetPosition(
                body=PlanetBody.KETU,
                longitude=normalize_degrees(rahu.longitude + 180.0),
                latitude=-rahu.latitude,
                distance_au=rahu.distance_au,
                speed_longitude=rahu.speed_longitude,
                speed_latitude=-rahu.speed_latitude,
                speed_distance=rahu.speed_distance,
                is_retrograde=rahu.is_retrograde,
                ayanamsa=ayanamsa,
            )

        if body == PlanetBody.RAHU:
            swe_body = swe.TRUE_NODE if node_type == NodeType.TRUE else swe.MEAN_NODE
        else:
            swe_body = _PLANET_BODY_MAP[body]

        flags = swe.FLG_SWIEPH | swe.FLG_SPEED | (swe.FLG_SIDEREAL if ayanamsa.is_sidereal else 0)

        with _SWISSEPH_LOCK:
            self._prepare_locked(ayanamsa)
            try:
                xx, retflags = swe.calc_ut(jd_ut, swe_body, flags)
            except swe.Error as exc:
                _reset_swe_state_locked()
                raise EphemerisCalculationError(
                    f"Swiss Ephemeris calc_ut failed for {body.value} at JD {jd_ut}: {exc}"
                ) from exc
            self._assert_swieph_flags(retflags, require_sidereal=ayanamsa.is_sidereal)

        lon, lat, dist_au, speed_lon, speed_lat, speed_dist = (float(v) for v in xx)
        return PlanetPosition(
            body=body,
            longitude=normalize_degrees(lon),
            latitude=lat,
            distance_au=dist_au,
            speed_longitude=speed_lon,
            speed_latitude=speed_lat,
            speed_distance=speed_dist,
            is_retrograde=speed_lon < 0.0,
            ayanamsa=ayanamsa,
        )

    def calculate_ayanamsa_ut(self, jd_ut: float, ayanamsa: Ayanamsa) -> float:
        """Calculate the sidereal ayanamsa offset in degrees at ``jd_ut``."""
        if not ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("Cannot compute ayanamsa offset for Tropical zodiac.")
        self.validate_jd_range(jd_ut)

        with _SWISSEPH_LOCK:
            self._prepare_locked(ayanamsa)
            try:
                retflags, aya_deg = swe.get_ayanamsa_ex_ut(jd_ut, swe.FLG_SWIEPH)
            except swe.Error as exc:
                _reset_swe_state_locked()
                raise EphemerisCalculationError(
                    f"Swiss Ephemeris get_ayanamsa_ex_ut failed at JD {jd_ut}: {exc}"
                ) from exc
            self._assert_swieph_flags(retflags, require_sidereal=False)

        return normalize_degrees(float(aya_deg))

    def calculate_houses_ut(
        self,
        jd_ut: float,
        location: GeoLocation,
        *,
        house_system: HouseSystem,
        ayanamsa: Ayanamsa,
    ) -> HouseCuspsResult:
        """Calculate house cusps and cardinal angles at ``jd_ut`` and ``location``."""
        self.validate_jd_range(jd_ut)
        flags = swe.FLG_SWIEPH | (swe.FLG_SIDEREAL if ayanamsa.is_sidereal else 0)

        with _SWISSEPH_LOCK:
            self._prepare_locked(ayanamsa)
            try:
                cusps_raw, ascmc_raw = swe.houses_ex(
                    jd_ut,
                    location.latitude,
                    location.longitude,
                    house_system.swe_code,
                    flags,
                )
            except swe.Error as exc:
                _reset_swe_state_locked()
                raise HouseCalculationError(
                    f"Swiss Ephemeris houses_ex failed ({house_system.value}) at "
                    f"lat={location.latitude}, JD={jd_ut}: {exc}"
                ) from exc

        if not all(math.isfinite(float(c)) for c in cusps_raw) or not math.isfinite(
            float(ascmc_raw[0])
        ):
            raise HouseCalculationError(
                f"Non-finite house cusps returned for {house_system.value} at lat={location.latitude}"
            )

        cusps = tuple(normalize_degrees(float(c)) for c in cusps_raw)
        return HouseCuspsResult(
            house_system=house_system,
            ayanamsa=ayanamsa,
            cusps=cusps,
            ascendant=normalize_degrees(float(ascmc_raw[0])),
            midheaven=normalize_degrees(float(ascmc_raw[1])),
            armc=normalize_degrees(float(ascmc_raw[2])),
            vertex=normalize_degrees(float(ascmc_raw[3])),
            equatorial_ascendant=normalize_degrees(float(ascmc_raw[4])),
        )

    def calculate_houses_for_ascendant_ut(
        self,
        jd_ut: float,
        location: GeoLocation,
        *,
        target_ascendant_deg: float,
        house_system: HouseSystem,
        ayanamsa: Ayanamsa,
    ) -> HouseCuspsResult:
        """Derive full house cusps for an explicit Ascendant degree at ``jd_ut`` & ``location``.

        Used by KP 1-249 Horary: converts the target Ascendant via true obliquity into the
        exact rising ARMC and evaluates ``swe.houses_armc`` under ``_SWISSEPH_LOCK``.
        """
        self.validate_jd_range(jd_ut)
        norm_target = normalize_degrees(target_ascendant_deg)

        with _SWISSEPH_LOCK:
            self._prepare_locked(ayanamsa if ayanamsa.is_sidereal else None)
            try:
                if ayanamsa.is_sidereal:
                    ret_aya, aya_val = swe.get_ayanamsa_ex_ut(jd_ut, swe.FLG_SWIEPH)
                    self._assert_swieph_flags(ret_aya, require_sidereal=False)
                    aya_deg = float(aya_val)
                else:
                    aya_deg = 0.0

                ecl_nut, ret_nut = swe.calc_ut(jd_ut, swe.ECL_NUT, swe.FLG_SWIEPH)
                self._assert_swieph_flags(ret_nut, require_sidereal=False)
                true_eps = float(ecl_nut[0])
            except swe.Error as exc:
                _reset_swe_state_locked()
                raise EphemerisCalculationError(
                    f"Swiss Ephemeris obliquity/ayanamsa failed at JD {jd_ut}: {exc}"
                ) from exc

            lam_trop = normalize_degrees(norm_target + aya_deg)
            lam_rad = math.radians(lam_trop)
            eps_rad = math.radians(true_eps)
            phi_rad = math.radians(location.latitude)

            sin_dec = math.sin(eps_rad) * math.sin(lam_rad)
            cos_dec = math.sqrt(max(0.0, 1.0 - sin_dec * sin_dec))
            x_ad = math.tan(phi_rad) * (sin_dec / cos_dec) if cos_dec > 1e-12 else 2.0
            if not (-1.0 <= x_ad <= 1.0):
                raise HouseCalculationError(
                    f"Target Ascendant {norm_target:.4f} deg does not rise/culminate for "
                    f"{house_system.value} at latitude {location.latitude}"
                )

            ra_deg = math.degrees(
                math.atan2(math.sin(lam_rad) * math.cos(eps_rad), math.cos(lam_rad))
            )
            ad_deg = math.degrees(math.asin(x_ad))
            armc = normalize_degrees(ra_deg - ad_deg - 90.0)

            try:
                cusps_trop, ascmc_raw = swe.houses_armc(
                    armc,
                    location.latitude,
                    true_eps,
                    house_system.swe_code,
                )
            except swe.Error as exc:
                _reset_swe_state_locked()
                raise HouseCalculationError(
                    f"Swiss Ephemeris houses_armc failed ({house_system.value}) at "
                    f"lat={location.latitude}, ARMC={armc}: {exc}"
                ) from exc

        if not all(math.isfinite(float(c)) for c in cusps_trop) or not math.isfinite(
            float(ascmc_raw[0])
        ):
            raise HouseCalculationError(
                f"Non-finite house cusps returned from houses_armc at lat={location.latitude}"
            )

        cusps = tuple(normalize_degrees(float(c) - aya_deg) for c in cusps_trop)
        # Preserve exact target_ascendant_deg as Cusp 1 against sub-ulps rounding.
        cusps = (norm_target, *cusps[1:])
        return HouseCuspsResult(
            house_system=house_system,
            ayanamsa=ayanamsa,
            cusps=cusps,
            ascendant=norm_target,
            midheaven=normalize_degrees(float(ascmc_raw[1]) - aya_deg),
            armc=normalize_degrees(float(ascmc_raw[2])),
            vertex=normalize_degrees(float(ascmc_raw[3]) - aya_deg),
            equatorial_ascendant=normalize_degrees(float(ascmc_raw[4]) - aya_deg),
        )

    def calculate_equatorial_position(
        self,
        jd_ut: float,
        body: PlanetBody,
        *,
        node_type: NodeType,
    ) -> EquatorialPosition:
        """Compute exact geocentric equatorial coordinates (RA, Declination) via .se1 files."""
        self.validate_jd_range(jd_ut)

        if body == PlanetBody.KETU:
            rahu = self.calculate_equatorial_position(jd_ut, PlanetBody.RAHU, node_type=node_type)
            return EquatorialPosition(
                body=PlanetBody.KETU,
                right_ascension_deg=normalize_degrees(rahu.right_ascension_deg + 180.0),
                declination_deg=-rahu.declination_deg,
                distance_au=rahu.distance_au,
            )

        if body == PlanetBody.RAHU:
            swe_body = swe.TRUE_NODE if node_type == NodeType.TRUE else swe.MEAN_NODE
        else:
            swe_body = _PLANET_BODY_MAP[body]

        flags = swe.FLG_SWIEPH | swe.FLG_EQUATORIAL | swe.FLG_SPEED

        with _SWISSEPH_LOCK:
            self._prepare_locked(None)
            try:
                xx, retflags = swe.calc_ut(jd_ut, swe_body, flags)
            except swe.Error as exc:
                _reset_swe_state_locked()
                raise EphemerisCalculationError(
                    f"Swiss Ephemeris equatorial calc_ut failed for {body.value}: {exc}"
                ) from exc
            self._assert_swieph_flags(retflags, require_sidereal=False)

        return EquatorialPosition(
            body=body,
            right_ascension_deg=normalize_degrees(float(xx[0])),
            declination_deg=float(xx[1]),
            distance_au=float(xx[2]),
        )

    def _compute_rise_trans_raw(
        self,
        start_jd_ut: float,
        body: PlanetBody,
        location: GeoLocation,
        *,
        event: RiseSetEvent,
        sunrise_convention: SunriseConvention,
        atpress_hpa: float,
        attemp_c: float,
    ) -> tuple[int, float | None]:
        self.validate_jd_range(start_jd_ut)
        if body in (PlanetBody.RAHU, PlanetBody.KETU):
            raise InvalidAstroConfigError(f"Rise/set transit not applicable for {body.value}")

        swe_body = _PLANET_BODY_MAP[body]
        rsmi = swe.CALC_RISE if event == RiseSetEvent.RISE else swe.CALC_SET

        if sunrise_convention == SunriseConvention.HINDU_GEOMETRIC:
            rsmi |= swe.BIT_HINDU_RISING
            pressure, temp = 0.0, 0.0
        elif sunrise_convention == SunriseConvention.CENTER_NO_REFRACTION:
            rsmi |= swe.BIT_DISC_CENTER | swe.BIT_NO_REFRACTION
            pressure, temp = 0.0, 0.0
        elif sunrise_convention == SunriseConvention.CENTER_WITH_REFRACTION:
            rsmi |= swe.BIT_DISC_CENTER
            pressure, temp = atpress_hpa, attemp_c
        else:
            pressure, temp = atpress_hpa, attemp_c

        geopos = (location.longitude, location.latitude, location.elevation_m)

        with _SWISSEPH_LOCK:
            self._prepare_locked(None)
            try:
                res, tret = swe.rise_trans(
                    start_jd_ut,
                    swe_body,
                    rsmi,
                    geopos,
                    pressure,
                    temp,
                    swe.FLG_SWIEPH,
                )
            except swe.Error as exc:
                _reset_swe_state_locked()
                raise EphemerisCalculationError(
                    f"Swiss Ephemeris rise_trans failed ({event.value}): {exc}"
                ) from exc

        if res == -2:
            return res, None
        if res < 0:
            raise EphemerisCalculationError(
                f"Swiss Ephemeris rise_trans returned error status {res}"
            )

        event_jd = float(tret[0])
        self.validate_jd_range(event_jd)
        return res, event_jd

    def calculate_rise_trans_ut(
        self,
        start_jd_ut: float,
        body: PlanetBody,
        location: GeoLocation,
        *,
        event: RiseSetEvent,
        sunrise_convention: SunriseConvention,
        atpress_hpa: float = 1013.25,
        attemp_c: float = 15.0,
    ) -> float:
        """Compute next rising or setting Julian Day (UT) after ``start_jd_ut``."""
        res, event_jd = self._compute_rise_trans_raw(
            start_jd_ut,
            body,
            location,
            event=event,
            sunrise_convention=sunrise_convention,
            atpress_hpa=atpress_hpa,
            attemp_c=attemp_c,
        )
        if res == -2 or event_jd is None:
            raise CircumpolarSunError(
                f"{body.value.title()} is circumpolar (never {event.value}s) at "
                f"lat={location.latitude}, lon={location.longitude}, JD={start_jd_ut:.4f}"
            )
        return event_jd

    def calculate_optional_rise_trans_ut(
        self,
        start_jd_ut: float,
        end_jd_ut: float,
        body: PlanetBody,
        location: GeoLocation,
        *,
        event: RiseSetEvent,
        sunrise_convention: SunriseConvention = SunriseConvention.APPARENT_UPPER_LIMB,
        atpress_hpa: float = 1013.25,
        attemp_c: float = 15.0,
    ) -> float | None:
        """Compute first rise/set inside ``[start_jd_ut, end_jd_ut)``, or ``None`` if absent."""
        if end_jd_ut <= start_jd_ut:
            return None
        _res, event_jd = self._compute_rise_trans_raw(
            start_jd_ut,
            body,
            location,
            event=event,
            sunrise_convention=sunrise_convention,
            atpress_hpa=atpress_hpa,
            attemp_c=attemp_c,
        )
        if event_jd is None or event_jd >= end_jd_ut:
            return None
        return event_jd

    def find_eclipses_between(
        self,
        start_jd_ut: float,
        end_jd_ut: float,
    ) -> tuple[EclipseInstant, ...]:
        """Discover all global Solar and Lunar eclipses inside ``[start_jd_ut, end_jd_ut]``."""
        if end_jd_ut < start_jd_ut:
            raise InvalidAstroConfigError(
                f"Eclipse scan end_jd_ut ({end_jd_ut}) must be >= start_jd_ut ({start_jd_ut})"
            )
        clamped_start = max(V1_MIN_JD_UT, start_jd_ut)
        clamped_end = min(V1_MAX_JD_UT, end_jd_ut)
        if clamped_start > clamped_end:
            return ()

        discovered: list[EclipseInstant] = []
        with _SWISSEPH_LOCK:
            self._prepare_locked(None)

            for kind in ("solar", "lunar"):
                cur = clamped_start
                while cur <= clamped_end:
                    try:
                        if kind == "solar":
                            retflag, tret = swe.sol_eclipse_when_glob(
                                cur,
                                swe.FLG_SWIEPH,
                                0,
                                False,
                            )
                        else:
                            retflag, tret = swe.lun_eclipse_when(
                                cur,
                                swe.FLG_SWIEPH,
                                0,
                                False,
                            )
                    except swe.Error as exc:
                        _reset_swe_state_locked()
                        raise EphemerisCalculationError(
                            f"Swiss Ephemeris {kind} eclipse scan failed at JD {cur}: {exc}"
                        ) from exc

                    if retflag < 0:
                        break
                    max_jd = float(tret[0])
                    if max_jd > clamped_end:
                        break
                    if max_jd >= clamped_start:
                        discovered.append(
                            EclipseInstant(
                                kind=kind,
                                max_jd_ut=max_jd,
                                eclipse_type_flags=int(retflag),
                            )
                        )
                    cur = max_jd + 10.0

        discovered.sort(key=lambda item: item.max_jd_ut)
        return tuple(discovered)
