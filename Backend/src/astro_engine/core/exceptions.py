"""Explicit exception hierarchy for TARAVYA's pure astrological engine.

No silent fallbacks are permitted; every invalid configuration, missing `.se1`
file, out-of-range date, Moshier fallback, or ambiguous DST time raises a
specific domain exception.
"""


class AstroEngineError(Exception):
    """Base exception for all astronomical computation errors."""


class EphemerisFileError(AstroEngineError):
    """Raised when required Swiss Ephemeris (.se1) files are missing or unreadable."""


class EphemerisRangeError(AstroEngineError):
    """Raised when a timestamp lies outside the loaded V1 ephemeris date range."""


class EphemerisFallbackError(AstroEngineError):
    """Raised if Swiss Ephemeris attempts to fall back to Moshier mode."""


class EphemerisCalculationError(AstroEngineError):
    """Raised when Swiss Ephemeris raises an internal calculation failure."""


class HouseCalculationError(EphemerisCalculationError):
    """Raised when house cusps cannot be computed (e.g., Placidus at polar latitudes)."""


class CircumpolarSunError(AstroEngineError):
    """Raised when sunrise or sunset does not occur (circumpolar latitude/season)."""


class TimezoneResolutionError(AstroEngineError):
    """Raised when coordinates or an IANA timezone name cannot be resolved."""


class AmbiguousLocalTimeError(AstroEngineError):
    """Raised when a local timestamp occurs twice (DST fall-back fold) without disambiguation."""


class NonExistentLocalTimeError(AstroEngineError):
    """Raised when a local timestamp does not exist (DST spring-forward gap)."""


class InvalidAstroConfigError(AstroEngineError):
    """Raised when astrological parameters or coordinates are invalid."""
