"""Pure 6-layer classical Muhurta Shastra evaluators and canonical lookup tables."""

from __future__ import annotations

from datetime import datetime
from typing import Final, Literal

from src.astro_engine.core.types import PlanetBody, normalize_degrees
from src.astro_engine.muhurta.events import (
    MUHURTA_EVENT_RULES,
    NAKSHATRA_NATURE_MAP,
    NATURAL_BENEFICS,
    NATURAL_MALEFICS,
    PANCHAKA_BANA_NAMES,
    VARA_DISPLAY_NAMES,
    VARA_TO_PANCHAKA_NUMBER,
    LagnaShuddhiAudit,
    MacroCalendarAudit,
    MahadoshaAudit,
    MicroTimingBoosters,
    MuhurtaEventRule,
    MuhurtaEventType,
    MuhurtaVerdict,
    NatalCompatibilityInput,
    PanchakaRahitaAudit,
    PanchangaShuddhiAudit,
    PartnerCompatibilityAudit,
    PushkaraBhagaInfo,
    PushkaraNavamshaInfo,
    TithiClass,
)
from src.astro_engine.transits.constants import TARA_METADATA
from src.astro_engine.vedic.almanac import (
    AbhijitMuhurtaWindow,
    ChoghadiyaWindow,
    HoraWindow,
    LunarCalendarInfo,
)
from src.astro_engine.vedic.config import CombustionOrbs, HoraRule
from src.astro_engine.vedic.constants import (
    VEDIC_NINE_PLANETS,
    NakshatraMeta,
    Rashi,
    circular_distance_deg,
    degree_in_sign,
    nakshatra_and_pada_from_longitude,
    rashi_from_longitude,
    rashi_modality,
    whole_sign_house,
)
from src.astro_engine.vedic.panchang import Paksha, Vara
from src.astro_engine.vedic.vargas import VargaDivision, calculate_varga_sign_and_degree

# Canonical Sarvartha Siddhi Yoga (weekday -> set of 1..27 Nakshatra numbers).
SARVARTHA_SIDDHI_TABLE: Final[dict[Vara, frozenset[int]]] = {
    Vara.RAVIVARA: frozenset({1, 8, 12, 13, 19, 21, 26}),
    Vara.SOMAVARA: frozenset({4, 5, 8, 17, 22}),
    Vara.MANGALAVARA: frozenset({1, 3, 9, 26}),
    Vara.BUDHAVARA: frozenset({3, 4, 5, 13, 17}),
    Vara.GURUVARA: frozenset({1, 7, 8, 17, 27}),
    Vara.SHUKRAVARA: frozenset({1, 7, 17, 22, 27}),
    Vara.SHANIVARA: frozenset({4, 15, 22}),
}

# Canonical Amrita Siddhi Yoga (weekday, nakshatra_number).
AMRITA_SIDDHI_PAIRS: Final[frozenset[tuple[Vara, int]]] = frozenset(
    {
        (Vara.RAVIVARA, 13),  # Hasta
        (Vara.SOMAVARA, 5),  # Mrigashira
        (Vara.MANGALAVARA, 1),  # Ashwini
        (Vara.BUDHAVARA, 17),  # Anuradha
        (Vara.GURUVARA, 8),  # Pushya
        (Vara.SHUKRAVARA, 27),  # Revati
        (Vara.SHANIVARA, 4),  # Rohini
    }
)

# Canonical 24 Pushkara Navamsha arcs: (deg_start, deg_end, resulting D9 sign).
_FIRE_PUSHKARA: Final[tuple[tuple[float, float, Rashi], ...]] = (
    (20.0, 23.0 + 1.0 / 3.0, Rashi.LIBRA),
    (26.0 + 2.0 / 3.0, 30.0, Rashi.SAGITTARIUS),
)
_EARTH_PUSHKARA: Final[tuple[tuple[float, float, Rashi], ...]] = (
    (6.0 + 2.0 / 3.0, 10.0, Rashi.PISCES),
    (13.0 + 1.0 / 3.0, 16.0 + 2.0 / 3.0, Rashi.TAURUS),
)
_AIR_PUSHKARA: Final[tuple[tuple[float, float, Rashi], ...]] = (
    (16.0 + 2.0 / 3.0, 20.0, Rashi.PISCES),
    (23.0 + 1.0 / 3.0, 26.0 + 2.0 / 3.0, Rashi.TAURUS),
)
_WATER_PUSHKARA: Final[tuple[tuple[float, float, Rashi], ...]] = (
    (0.0, 3.0 + 1.0 / 3.0, Rashi.CANCER),
    (6.0 + 2.0 / 3.0, 10.0, Rashi.VIRGO),
)

PUSHKARA_NAVAMSHA_ARCS: Final[dict[Rashi, tuple[tuple[float, float, Rashi], ...]]] = {
    Rashi.ARIES: _FIRE_PUSHKARA,
    Rashi.TAURUS: _EARTH_PUSHKARA,
    Rashi.GEMINI: _AIR_PUSHKARA,
    Rashi.CANCER: _WATER_PUSHKARA,
    Rashi.LEO: _FIRE_PUSHKARA,
    Rashi.VIRGO: _EARTH_PUSHKARA,
    Rashi.LIBRA: _AIR_PUSHKARA,
    Rashi.SCORPIO: _WATER_PUSHKARA,
    Rashi.SAGITTARIUS: _FIRE_PUSHKARA,
    Rashi.CAPRICORN: _EARTH_PUSHKARA,
    Rashi.AQUARIUS: _AIR_PUSHKARA,
    Rashi.PISCES: _WATER_PUSHKARA,
}

# Canonical 12 Pushkara Bhaga degrees (+/- 40 arcmin orb) per sign (Aries .. Pisces).
PUSHKARA_BHAGA_DEGREES: Final[dict[Rashi, float]] = {
    Rashi.ARIES: 21.0,
    Rashi.TAURUS: 14.0,
    Rashi.GEMINI: 18.0,
    Rashi.CANCER: 8.0,
    Rashi.LEO: 19.0,
    Rashi.VIRGO: 9.0,
    Rashi.LIBRA: 24.0,
    Rashi.SCORPIO: 11.0,
    Rashi.SAGITTARIUS: 23.0,
    Rashi.CAPRICORN: 14.0,
    Rashi.AQUARIUS: 19.0,
    Rashi.PISCES: 9.0,
}
PUSHKARA_BHAGA_ORB_DEG: Final[float] = 40.0 / 60.0

GANDANTA_ARC_DEG: Final[float] = 3.0 + 1.0 / 3.0  # 3°20' on either side of 0/120/240 deg
_SANKRANTI_ORB_DEG: Final[float] = 0.25  # ~6h before/after exact 30-degree solar ingress

_BANNED_YOGAS: Final[frozenset[str]] = frozenset({"Vyatipata", "Vaidhriti"})
_HARSH_FIXED_KARANAS: Final[frozenset[str]] = frozenset({"Shakuni", "Chatushpada", "Naga"})
_DEFAULT_COMBUSTION_ORBS: Final[CombustionOrbs] = CombustionOrbs()

_TARABALA_GOOD: Final[frozenset[int]] = frozenset({2, 4, 6, 8, 9})
_TARABALA_REJECTED: Final[frozenset[int]] = frozenset({3, 5, 7})
_CHANDRABALA_GOOD: Final[frozenset[int]] = frozenset({1, 3, 6, 7, 10, 11})
_CHANDRABALA_CAUTION: Final[frozenset[int]] = frozenset({4, 12})


def tithi_class_from_number(tithi_number: int) -> TithiClass:
    """Classify Tithi (1..30) into Nanda/Bhadra/Jaya/Rikta/Purna/Amavasya."""
    if tithi_number == 30:
        return TithiClass.AMAVASYA
    rem = ((tithi_number - 1) % 15) % 5
    if rem == 0:
        return TithiClass.NANDA
    if rem == 1:
        return TithiClass.BHADRA
    if rem == 2:
        return TithiClass.JAYA
    if rem == 3:
        return TithiClass.RIKTA
    return TithiClass.PURNA


def is_gandanta_longitude(longitude: float) -> bool:
    """Return True if ``longitude`` falls within 3°20' of a Water-Fire Rashi junction."""
    norm = normalize_degrees(longitude)
    for junction in (0.0, 120.0, 240.0):
        if circular_distance_deg(norm, junction) <= GANDANTA_ARC_DEG + 1e-9:
            return True
    return False


def is_kharmas_sun(sun_rashi: Rashi) -> bool:
    """Return True during Dhanu or Meena Sankranti (Sun in Sagittarius or Pisces)."""
    return sun_rashi in (Rashi.SAGITTARIUS, Rashi.PISCES)


def is_chaturmas_period(amanta_masa: str, tithi_number: int) -> bool:
    """Return True from Ashadha Shukla 11 through Kartika Shukla 11 (Amanta lunar calendar)."""
    if amanta_masa == "Ashadha":
        return 11 <= tithi_number <= 30
    if amanta_masa in ("Shravana", "Bhadrapada", "Ashwin"):
        return True
    if amanta_masa == "Kartika":
        return 1 <= tithi_number <= 11
    return False


def is_pitru_paksha_period(amanta_masa: str, tithi_number: int) -> bool:
    """Return True during Bhadrapada Krishna Paksha (Tithis 16..30 under Amanta naming)."""
    return amanta_masa == "Bhadrapada" and 16 <= tithi_number <= 30


def evaluate_macro_calendar_layer(
    *,
    rule: MuhurtaEventRule,
    lunar_info: LunarCalendarInfo,
    tithi_number: int,
    sun_longitude: float,
    jupiter_longitude: float,
    venus_longitude: float,
    venus_is_retrograde: bool,
) -> MacroCalendarAudit:
    """Evaluate Layer 1: Adhika Masa, Kharmas, Chaturmas, Pitru Paksha & Guru/Shukra Moudhya."""
    kharmas = is_kharmas_sun(lunar_info.sun_rashi)
    chaturmas = is_chaturmas_period(lunar_info.amanta_masa, tithi_number)
    pitru = is_pitru_paksha_period(lunar_info.amanta_masa, tithi_number)

    guru_orb = _DEFAULT_COMBUSTION_ORBS.orb_for(PlanetBody.JUPITER, is_retrograde=False) or 11.0
    shukra_orb = (
        _DEFAULT_COMBUSTION_ORBS.orb_for(PlanetBody.VENUS, is_retrograde=venus_is_retrograde)
        or 10.0
    )
    guru_dist = circular_distance_deg(jupiter_longitude, sun_longitude)
    shukra_dist = circular_distance_deg(venus_longitude, sun_longitude)
    guru_moudhya = guru_dist <= guru_orb
    shukra_moudhya = shukra_dist <= shukra_orb

    active_flags: list[str] = []
    fatal: list[str] = []
    caution: list[str] = []

    if lunar_info.is_adhika_masa:
        active_flags.append("Adhika Masa")
        if rule.block_adhika_masa:
            fatal.append("Adhika Masa (intercalary lunar month)")
    if kharmas:
        active_flags.append("Kharmas")
        if rule.block_kharmas:
            fatal.append("Kharmas (Sun transiting Sagittarius/Pisces)")
    if chaturmas:
        active_flags.append("Chaturmas")
        if rule.block_chaturmas:
            fatal.append("Chaturmas (Ashadha Shukla 11 to Kartika Shukla 11)")
    if pitru:
        active_flags.append("Pitru Paksha")
        if rule.block_pitru_paksha:
            fatal.append("Pitru Paksha (Bhadrapada Krishna Paksha)")
    if guru_moudhya:
        active_flags.append("Guru Moudhya")
        msg = f"Guru Moudhya (Jupiter combust {guru_dist:.2f}° from Sun, orb {guru_orb:.0f}°)"
        if rule.block_moudhya:
            fatal.append(msg)
        elif PlanetBody.JUPITER in rule.karaka_planets:
            caution.append(msg)
    if shukra_moudhya:
        active_flags.append("Shukra Moudhya")
        msg = f"Shukra Moudhya (Venus combust {shukra_dist:.2f}° from Sun, orb {shukra_orb:.0f}°)"
        if rule.block_moudhya:
            fatal.append(msg)
        elif PlanetBody.VENUS in rule.karaka_planets:
            caution.append(msg)

    return MacroCalendarAudit(
        amanta_masa=lunar_info.amanta_masa,
        purnimanta_masa=lunar_info.purnimanta_masa,
        sun_rashi=lunar_info.sun_rashi,
        is_adhika_masa=lunar_info.is_adhika_masa,
        is_kharmas=kharmas,
        is_chaturmas=chaturmas,
        is_pitru_paksha=pitru,
        guru_moudhya=guru_moudhya,
        shukra_moudhya=shukra_moudhya,
        guru_sun_distance_deg=round(guru_dist, 4),
        shukra_sun_distance_deg=round(shukra_dist, 4),
        active_flags=tuple(active_flags),
        fatal_reasons=tuple(fatal),
        caution_reasons=tuple(caution),
    )


def detect_special_panchang_yogas(
    *,
    vara: Vara,
    nakshatra_number: int,
    rule: MuhurtaEventRule,
) -> tuple[str, ...]:
    """Detect Sarvartha Siddhi, Amrita Siddhi, Guru Pushya, and Ravi Pushya yogas."""
    yogas: list[str] = []
    if vara == Vara.GURUVARA and nakshatra_number == 8:
        if rule.event_type != MuhurtaEventType.MARRIAGE:
            yogas.append("Guru Pushya Amrita Siddhi Yoga")
    elif vara == Vara.RAVIVARA and nakshatra_number == 8 and vara not in rule.blocked_varas:
        yogas.append("Ravi Pushya Yoga")

    if nakshatra_number in SARVARTHA_SIDDHI_TABLE[vara]:
        yogas.append("Sarvartha Siddhi Yoga")
    if (vara, nakshatra_number) in AMRITA_SIDDHI_PAIRS and (
        rule.event_type != MuhurtaEventType.MARRIAGE or nakshatra_number != 8
    ):
        yogas.append("Amrita Siddhi Yoga")
    if nakshatra_number in rule.boost_nakshatras and vara in rule.preferred_varas:
        yogas.append("Vara-Nakshatra Alignment")
    return tuple(dict.fromkeys(yogas))


def evaluate_panchanga_shuddhi_layer(
    *,
    rule: MuhurtaEventRule,
    vara: Vara,
    tithi_number: int,
    tithi_name: str,
    paksha: Paksha,
    nakshatra: NakshatraMeta,
    yoga_number: int,
    yoga_name: str,
    karana_name: str,
) -> PanchangaShuddhiAudit:
    """Evaluate Layer 2: 5-limb Panchanga Shuddhi + Siddhi/Pushya Yoga detections."""
    t_class = tithi_class_from_number(tithi_number)
    nak_nature = NAKSHATRA_NATURE_MAP[nakshatra.number]
    vara_num = VARA_TO_PANCHAKA_NUMBER[vara]
    vara_name = VARA_DISPLAY_NAMES[vara]

    fatal: list[str] = []
    caution: list[str] = []

    if vara in rule.blocked_varas:
        fatal.append(f"Inauspicious weekday ({vara_name}) blocked for {rule.sanskrit_name}")
    if t_class in rule.blocked_tithi_classes or tithi_number in rule.blocked_tithis:
        fatal.append(f"Blocked Tithi: {paksha.value.title()} {tithi_name} ({t_class.value})")
    if nakshatra.number not in rule.allowed_nakshatras:
        fatal.append(
            f"Nakshatra {nakshatra.name} ({nak_nature.value}) unsuitable for {rule.sanskrit_name}"
        )
    if yoga_name in _BANNED_YOGAS:
        fatal.append(f"Excluded Nitya Yoga: {yoga_name}")
    if karana_name == "Vishti":
        fatal.append("Vishti (Bhadra) Karana")
    elif karana_name in _HARSH_FIXED_KARANAS:
        fatal.append(f"Inauspicious fixed Karana: {karana_name}")
    elif karana_name == "Kimstughna" and rule.event_type in (
        MuhurtaEventType.MARRIAGE,
        MuhurtaEventType.GRIHA_PRAVESH,
    ):
        caution.append("Kimstughna fixed Karana (Shukla Pratipada initial half)")

    special_yogas = detect_special_panchang_yogas(
        vara=vara,
        nakshatra_number=nakshatra.number,
        rule=rule,
    )

    return PanchangaShuddhiAudit(
        vara=vara,
        vara_name=vara_name,
        vara_number=vara_num,
        tithi_number=tithi_number,
        tithi_name=tithi_name,
        paksha=paksha,
        tithi_class=t_class,
        nakshatra_number=nakshatra.number,
        nakshatra_name=nakshatra.name,
        nakshatra_nature=nak_nature,
        yoga_number=yoga_number,
        yoga_name=yoga_name,
        karana_name=karana_name,
        special_yogas=special_yogas,
        fatal_reasons=tuple(fatal),
        caution_reasons=tuple(caution),
    )


def evaluate_partner_compatibility(
    *,
    natal: NatalCompatibilityInput,
    muhurta_moon_longitude: float,
    muhurta_lagna_rashi: Rashi | None = None,
) -> PartnerCompatibilityAudit:
    """Evaluate Layer 3: Tarabala (1..9), Chandrabala, and Ashtama Lagna for a native."""
    natal_nak, _, _ = nakshatra_and_pada_from_longitude(natal.natal_moon_longitude)
    natal_moon_rashi = rashi_from_longitude(natal.natal_moon_longitude)

    muhurta_nak, _, _ = nakshatra_and_pada_from_longitude(muhurta_moon_longitude)
    muhurta_moon_rashi = rashi_from_longitude(muhurta_moon_longitude)

    tara_num = (((muhurta_nak.number - natal_nak.number) % 27) + 1) % 9 or 9
    tara_name, _ = TARA_METADATA[tara_num]

    fatal: list[str] = []
    caution: list[str] = []

    tara_status: Literal["good", "caution", "rejected"]
    if tara_num in _TARABALA_REJECTED:
        tara_status = "rejected"
        fatal.append(f"Adverse Tarabala for {natal.label}: {tara_name} ({tara_num})")
    elif tara_num == 1:
        tara_status = "caution"
        caution.append(f"Janma Tara (1) caution for {natal.label}")
    else:
        tara_status = "good"

    moon_house = whole_sign_house(muhurta_moon_rashi, natal_moon_rashi)
    chandra_status: Literal["good", "neutral", "caution", "rejected"]
    if moon_house == 8:
        chandra_status = "rejected"
        fatal.append(f"Chandrashtama (Moon in 8th from natal Moon) for {natal.label}")
    elif moon_house in _CHANDRABALA_GOOD:
        chandra_status = "good"
    elif moon_house in _CHANDRABALA_CAUTION:
        chandra_status = "caution"
        caution.append(f"Chandrabala caution (Moon in {moon_house}th house) for {natal.label}")
    else:
        chandra_status = "neutral"

    ashtama_from_lagna = False
    ashtama_from_moon = False
    if muhurta_lagna_rashi is not None:
        ashtama_from_lagna = whole_sign_house(muhurta_lagna_rashi, natal.natal_lagna_rashi) == 8
        ashtama_from_moon = whole_sign_house(muhurta_lagna_rashi, natal_moon_rashi) == 8
        if ashtama_from_lagna:
            fatal.append(f"Ashtama Lagna Dosha (rising in 8th from {natal.label} natal Lagna)")
        if ashtama_from_moon:
            fatal.append(f"Ashtama Lagna Dosha (rising in 8th from {natal.label} natal Moon)")

    return PartnerCompatibilityAudit(
        label=natal.label,
        natal_moon_nakshatra_number=natal_nak.number,
        natal_moon_rashi=natal_moon_rashi,
        natal_lagna_rashi=natal.natal_lagna_rashi,
        tara_number=tara_num,
        tara_name=tara_name,
        tara_status=tara_status,
        moon_house_from_natal_moon=moon_house,
        chandrabala_status=chandra_status,
        is_ashtama_lagna_from_natal_lagna=ashtama_from_lagna,
        is_ashtama_lagna_from_natal_moon=ashtama_from_moon,
        fatal_reasons=tuple(fatal),
        caution_reasons=tuple(caution),
    )


def compute_panchaka_rahita(
    *,
    tithi_number: int,
    vara: Vara,
    nakshatra_number: int,
    lagna_rashi: Rashi,
    rule: MuhurtaEventRule,
) -> PanchakaRahitaAudit:
    """Compute Panchaka Rahita: ``(tithi_1_30 + weekday_1_7 + nakshatra_1_27 + lagna_1_12) % 9``."""
    weekday_num = VARA_TO_PANCHAKA_NUMBER[vara]
    lagna_num = int(lagna_rashi)
    total = tithi_number + weekday_num + nakshatra_number + lagna_num
    rem = total % 9
    label = PANCHAKA_BANA_NAMES[rem]
    is_clean = rem in (0, 3, 5, 7)
    is_banned = rem in rule.banned_panchakas
    return PanchakaRahitaAudit(
        tithi_number=tithi_number,
        weekday_number=weekday_num,
        nakshatra_number=nakshatra_number,
        lagna_rashi_number=lagna_num,
        total=total,
        remainder=rem,
        label=label,
        is_clean=is_clean,
        is_banned_for_event=is_banned,
    )


def evaluate_lagna_shuddhi_layer(
    *,
    rule: MuhurtaEventRule,
    lagna_longitude: float,
    planet_longitudes: dict[PlanetBody, float],
    vara: Vara,
    tithi_number: int,
    nakshatra_number: int,
) -> LagnaShuddhiAudit:
    """Evaluate Layer 4: Ashtama Shuddhi, Shuddha Saptama, Benefic Kendras, & Panchaka Rahita."""
    lagna_rashi = rashi_from_longitude(lagna_longitude)
    lagna_modality = rashi_modality(lagna_rashi)
    d9_lagna_rashi, _, _, _ = calculate_varga_sign_and_degree(
        lagna_longitude,
        VargaDivision.D9,
        hora_rule=HoraRule.PARASHARI,
    )

    houses: dict[int, list[PlanetBody]] = {h: [] for h in range(1, 13)}
    for body in VEDIC_NINE_PLANETS:
        p_sign = rashi_from_longitude(planet_longitudes[body])
        h_num = whole_sign_house(p_sign, lagna_rashi)
        houses[h_num].append(body)

    eighth_planets = tuple(houses[8])
    seventh_planets = tuple(houses[7])
    kendra_benefics = tuple(
        body
        for h in (1, 4, 7, 10)
        for body in houses[h]
        if body in NATURAL_BENEFICS and body != PlanetBody.MOON
    )
    trikona_benefics = tuple(
        body
        for h in (1, 5, 9)
        for body in houses[h]
        if body in NATURAL_BENEFICS and body != PlanetBody.MOON
    )
    h11_count = len(houses[11])
    h12_count = len(houses[12])
    h12_malefics = [b for b in houses[12] if b in NATURAL_MALEFICS]

    panchaka = compute_panchaka_rahita(
        tithi_number=tithi_number,
        vara=vara,
        nakshatra_number=nakshatra_number,
        lagna_rashi=lagna_rashi,
        rule=rule,
    )

    fatal: list[str] = []
    caution: list[str] = []
    strength_notes: list[str] = []

    if eighth_planets:
        names = ", ".join(b.value.title() for b in eighth_planets)
        fatal.append(f"Ashtama Shuddhi failed: 8th house occupied by {names}")
    if rule.require_shuddha_saptama and seventh_planets:
        names = ", ".join(b.value.title() for b in seventh_planets)
        fatal.append(f"Shuddha Saptama failed (Marriage): 7th house occupied by {names}")

    if rule.require_11th_over_12th:
        if len(h12_malefics) > h11_count and h12_count > h11_count:
            fatal.append(
                f"Business rule: 12th house expenditure pressure ({h12_count}) exceeds 11th gains ({h11_count})"
            )
        elif h12_count > h11_count:
            caution.append(
                f"12th house planet count ({h12_count}) exceeds 11th house ({h11_count})"
            )

    if panchaka.is_banned_for_event:
        fatal.append(
            f"{panchaka.label} Panchaka (remainder {panchaka.remainder}) banned for {rule.sanskrit_name}"
        )
    elif not panchaka.is_clean:
        caution.append(
            f"Non-fatal {panchaka.label} Panchaka (remainder {panchaka.remainder}) advisory"
        )

    if kendra_benefics:
        strength_notes.append(
            f"Benefic Kendra support ({', '.join(b.value.title() for b in kendra_benefics)})"
        )
    if trikona_benefics:
        strength_notes.append(
            f"Benefic Trikona support ({', '.join(b.value.title() for b in trikona_benefics)})"
        )
    if lagna_modality in rule.preferred_lagna_modalities:
        strength_notes.append(f"{lagna_modality.value.title()} Lagna aligns with event rule")

    return LagnaShuddhiAudit(
        lagna_rashi=lagna_rashi,
        lagna_modality=lagna_modality,
        d9_lagna_rashi=d9_lagna_rashi,
        eighth_house_planets=eighth_planets,
        seventh_house_planets=seventh_planets,
        kendra_benefics=kendra_benefics,
        trikona_benefics=trikona_benefics,
        house_11_count=h11_count,
        house_12_count=h12_count,
        panchaka_rahita=panchaka,
        fatal_reasons=tuple(fatal),
        caution_reasons=tuple(caution),
        strength_notes=tuple(strength_notes),
    )


def evaluate_mahadosha_layer(
    *,
    lagna_longitude: float,
    planet_longitudes: dict[PlanetBody, float],
) -> MahadoshaAudit:
    """Evaluate Layer 5: Ekavimshati Mahadosha audit on a candidate Lagna slice."""
    d1_lagna_rashi = rashi_from_longitude(lagna_longitude)
    d9_lagna_rashi, _, _, _ = calculate_varga_sign_and_degree(
        lagna_longitude,
        VargaDivision.D9,
        hora_rule=HoraRule.PARASHARI,
    )

    d1_rashis = {body: rashi_from_longitude(planet_longitudes[body]) for body in VEDIC_NINE_PLANETS}
    d1_houses = {
        body: whole_sign_house(d1_rashis[body], d1_lagna_rashi) for body in VEDIC_NINE_PLANETS
    }

    malefics_2nd = [b for b in NATURAL_MALEFICS if d1_houses[b] == 2]
    malefics_12th = [b for b in NATURAL_MALEFICS if d1_houses[b] == 12]
    kartari = bool(malefics_2nd and malefics_12th)
    kuja_ashtama = d1_houses[PlanetBody.MARS] == 8
    bhrigu_shatka = d1_houses[PlanetBody.VENUS] == 6
    shad_ashta_chandra = d1_houses[PlanetBody.MOON] in (6, 8, 12)

    moon_rashi = d1_rashis[PlanetBody.MOON]
    sagraha_malefics = [b for b in NATURAL_MALEFICS if d1_rashis[b] == moon_rashi]
    sagraha_chandra = bool(sagraha_malefics)

    moon_gandanta = is_gandanta_longitude(planet_longitudes[PlanetBody.MOON])
    lagna_gandanta = is_gandanta_longitude(lagna_longitude)

    sun_deg = degree_in_sign(planet_longitudes[PlanetBody.SUN])
    sankranti_overlap = sun_deg < _SANKRANTI_ORB_DEG or sun_deg >= (30.0 - _SANKRANTI_ORB_DEG)

    d9_malefics_in_lagna: list[PlanetBody] = []
    for body in (PlanetBody.MARS, PlanetBody.SATURN, PlanetBody.RAHU, PlanetBody.KETU):
        p_d9_sign, _, _, _ = calculate_varga_sign_and_degree(
            planet_longitudes[body],
            VargaDivision.D9,
            hora_rule=HoraRule.PARASHARI,
        )
        if p_d9_sign == d9_lagna_rashi:
            d9_malefics_in_lagna.append(body)
    kunavamsha = (whole_sign_house(d9_lagna_rashi, d1_lagna_rashi) == 8) or bool(
        d9_malefics_in_lagna
    )

    doshas: list[str] = []
    if kartari:
        doshas.append("Kartari Dosha (malefics hemming 2nd & 12th houses from Lagna)")
    if kuja_ashtama:
        doshas.append("Kuja Ashtama (Mars placed in 8th house)")
    if bhrigu_shatka:
        doshas.append("Bhrigu Shatka (Venus placed in 6th house)")
    if shad_ashta_chandra:
        doshas.append(f"Shad-Ashta Chandra (Moon in {d1_houses[PlanetBody.MOON]}th house)")
    if sagraha_chandra:
        joined = ", ".join(b.value.title() for b in sagraha_malefics)
        doshas.append(f"Sagraha Chandra (Moon conjoined with {joined})")
    if moon_gandanta:
        doshas.append("Moon Gandanta (water-fire junction within 3°20')")
    if lagna_gandanta:
        doshas.append("Lagna Gandanta (water-fire junction within 3°20')")
    if sankranti_overlap:
        doshas.append("Sankranti Dosha (Sun within 15' of sign ingress boundary)")
    if kunavamsha:
        doshas.append("Kunavamsha Dosha (8th D9 Lagna or malefic occupying D9 Lagna)")

    return MahadoshaAudit(
        kartari_dosha=kartari,
        kuja_ashtama=kuja_ashtama,
        bhrigu_shatka=bhrigu_shatka,
        shad_ashta_chandra=shad_ashta_chandra,
        sagraha_chandra=sagraha_chandra,
        moon_gandanta=moon_gandanta,
        lagna_gandanta=lagna_gandanta,
        sankranti_overlap=sankranti_overlap,
        kunavamsha=kunavamsha,
        detected_doshas=tuple(doshas),
    )


def evaluate_pushkara_navamsha(lagna_longitude: float) -> PushkaraNavamshaInfo:
    """Check whether ``lagna_longitude`` falls inside one of the 24 Pushkara Navamshas."""
    d1_sign = rashi_from_longitude(lagna_longitude)
    deg = degree_in_sign(lagna_longitude)
    for start_deg, end_deg, d9_sign in PUSHKARA_NAVAMSHA_ARCS[d1_sign]:
        if start_deg - 1e-6 <= deg < end_deg + 1e-6:
            return PushkaraNavamshaInfo(
                is_active=True,
                d1_sign=d1_sign,
                d9_sign=d9_sign,
                arc_start_deg=round(start_deg, 4),
                arc_end_deg=round(end_deg, 4),
            )
    return PushkaraNavamshaInfo(
        is_active=False,
        d1_sign=d1_sign,
        d9_sign=None,
        arc_start_deg=None,
        arc_end_deg=None,
    )


def evaluate_pushkara_bhaga(
    lagna_longitude: float,
    *,
    peak_start_utc: datetime | None = None,
    peak_end_utc: datetime | None = None,
) -> PushkaraBhagaInfo:
    """Check proximity to the sign's canonical Pushkara Bhaga degree (+/- 40')."""
    d1_sign = rashi_from_longitude(lagna_longitude)
    target = PUSHKARA_BHAGA_DEGREES[d1_sign]
    deg = degree_in_sign(lagna_longitude)
    if abs(deg - target) <= PUSHKARA_BHAGA_ORB_DEG + 1e-6:
        return PushkaraBhagaInfo(
            is_active=True,
            exact_deg=target,
            start_utc=peak_start_utc,
            end_utc=peak_end_utc,
        )
    return PushkaraBhagaInfo(is_active=False, exact_deg=None)


def _select_covering_choghadiya(
    midpoint_jd: float,
    choghadiyas: tuple[ChoghadiyaWindow, ...],
) -> ChoghadiyaWindow:
    for item in choghadiyas:
        if item.start_jd_ut <= midpoint_jd < item.end_jd_ut:
            return item
    return choghadiyas[-1]


def _select_covering_hora(
    midpoint_jd: float,
    horas: tuple[HoraWindow, ...],
) -> HoraWindow:
    for item in horas:
        if item.start_jd_ut <= midpoint_jd < item.end_jd_ut:
            return item
    return horas[-1]


def evaluate_micro_boosters_layer(
    *,
    rule: MuhurtaEventRule,
    start_jd: float,
    end_jd: float,
    midpoint_jd: float,
    lagna_longitude: float,
    abhijit_muhurta: AbhijitMuhurtaWindow,
    choghadiyas: tuple[ChoghadiyaWindow, ...],
    horas: tuple[HoraWindow, ...],
    pushkara_bhaga_window: tuple[datetime, datetime] | None = None,
) -> MicroTimingBoosters:
    """Evaluate Layer 6: Pushkara Navamsha/Bhaga, Abhijit, Choghadiya, and Planetary Hora."""
    pushkara_nav = evaluate_pushkara_navamsha(lagna_longitude)
    bhaga_start, bhaga_end = pushkara_bhaga_window if pushkara_bhaga_window else (None, None)
    pushkara_bhaga = (
        evaluate_pushkara_bhaga(
            lagna_longitude,
            peak_start_utc=bhaga_start,
            peak_end_utc=bhaga_end,
        )
        if pushkara_bhaga_window is not None
        else evaluate_pushkara_bhaga(lagna_longitude)
    )
    if pushkara_bhaga_window is not None and not pushkara_bhaga.is_active:
        d1_sign = rashi_from_longitude(lagna_longitude)
        pushkara_bhaga = PushkaraBhagaInfo(
            is_active=True,
            exact_deg=PUSHKARA_BHAGA_DEGREES[d1_sign],
            start_utc=bhaga_start,
            end_utc=bhaga_end,
        )

    overlap_sec = (
        min(end_jd, abhijit_muhurta.end_jd_ut) - max(start_jd, abhijit_muhurta.start_jd_ut)
    ) * 86400.0
    abhijit_overlap = overlap_sec >= 60.0 and (
        not (rule.reject_abhijit_wednesday_only and abhijit_muhurta.is_avoided_on_wednesday)
    )

    chogh = _select_covering_choghadiya(midpoint_jd, choghadiyas)
    hora = _select_covering_hora(midpoint_jd, horas)
    hora_aligned = hora.lord in rule.aligned_hora_lords

    boosters: list[str] = []
    if pushkara_nav.is_active and pushkara_nav.d9_sign is not None:
        boosters.append(
            f"Pushkara Navamsha ({pushkara_nav.d1_sign.name.title()} -> {pushkara_nav.d9_sign.name.title()} D9)"
        )
    if pushkara_bhaga.is_active and pushkara_bhaga.exact_deg is not None:
        boosters.append(f"Pushkara Bhaga ({pushkara_bhaga.exact_deg:.0f}° peak)")
    if abhijit_overlap:
        boosters.append("Abhijit Muhurta")
    if chogh.quality == "auspicious":
        boosters.append(f"{chogh.name} Choghadiya")
    if hora_aligned:
        boosters.append(f"{hora.lord.value.title()} Hora")

    return MicroTimingBoosters(
        pushkara_navamsha=pushkara_nav,
        pushkara_bhaga=pushkara_bhaga,
        abhijit_overlap=abhijit_overlap,
        abhijit_avoided_wednesday=abhijit_muhurta.is_avoided_on_wednesday,
        choghadiya_name=chogh.name,
        choghadiya_quality=chogh.quality,
        hora_lord=hora.lord,
        hora_aligned=hora_aligned,
        booster_labels=tuple(boosters),
    )


def classify_window_verdict(
    *,
    macro: MacroCalendarAudit,
    panchanga: PanchangaShuddhiAudit,
    compatibilities: tuple[PartnerCompatibilityAudit, ...],
    lagna: LagnaShuddhiAudit,
    mahadosha: MahadoshaAudit,
    boosters: MicroTimingBoosters,
    timing_blockers: tuple[str, ...] = (),
) -> tuple[MuhurtaVerdict, tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Classify a candidate window cleanly into the strict 4-tier Sumuhurtam verdict."""
    disqualifiers: list[str] = [
        *timing_blockers,
        *macro.fatal_reasons,
        *panchanga.fatal_reasons,
        *(reason for item in compatibilities for reason in item.fatal_reasons),
        *lagna.fatal_reasons,
        *mahadosha.detected_doshas,
    ]
    cautions: list[str] = [
        *macro.caution_reasons,
        *panchanga.caution_reasons,
        *(reason for item in compatibilities for reason in item.caution_reasons),
        *lagna.caution_reasons,
    ]

    if (
        boosters.choghadiya_quality == "inauspicious"
        and not boosters.hora_aligned
        and boosters.hora_lord in (PlanetBody.SATURN, PlanetBody.MARS)
    ):
        cautions.append(
            f"Minor timing friction ({boosters.choghadiya_name} Choghadiya in {boosters.hora_lord.value.title()} Hora)"
        )

    dedup_disqualifiers = tuple(dict.fromkeys(disqualifiers))
    dedup_cautions = tuple(dict.fromkeys(cautions))
    all_boosters = tuple(dict.fromkeys((*panchanga.special_yogas, *boosters.booster_labels)))

    if dedup_disqualifiers:
        return (
            MuhurtaVerdict.NOT_CONSIDERABLE,
            dedup_cautions,
            dedup_disqualifiers,
            all_boosters,
        )

    if len(dedup_cautions) >= 3:
        stacked_disq = (
            *dedup_disqualifiers,
            f"Compounding classical cautions ({len(dedup_cautions)})",
        )
        return (
            MuhurtaVerdict.NOT_CONSIDERABLE,
            dedup_cautions,
            stacked_disq,
            all_boosters,
        )

    if dedup_cautions:
        return (
            MuhurtaVerdict.CAUTION,
            dedup_cautions,
            dedup_disqualifiers,
            all_boosters,
        )

    has_strong_l6_booster = (
        boosters.pushkara_navamsha.is_active
        or boosters.pushkara_bhaga.is_active
        or boosters.abhijit_overlap
        or any(
            yoga in panchanga.special_yogas
            for yoga in (
                "Sarvartha Siddhi Yoga",
                "Amrita Siddhi Yoga",
                "Guru Pushya Amrita Siddhi Yoga",
                "Ravi Pushya Yoga",
            )
        )
        or (boosters.choghadiya_quality == "auspicious" and boosters.hora_aligned)
    )
    if has_strong_l6_booster:
        return (
            MuhurtaVerdict.MOST_FAVOURABLE,
            dedup_cautions,
            dedup_disqualifiers,
            all_boosters,
        )

    return (
        MuhurtaVerdict.FAVOURABLE,
        dedup_cautions,
        dedup_disqualifiers,
        all_boosters,
    )


def build_event_rule_summary(event_type: MuhurtaEventType) -> MuhurtaEventRule:
    """Convenience accessor mirroring ``get_event_rule``."""
    return MUHURTA_EVENT_RULES[event_type]
