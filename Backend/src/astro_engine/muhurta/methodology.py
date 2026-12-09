"""Versioned Muhurta Methodology Registry, Provenance Audit & Dosha Bhanga Specs (M7A).

Strict provenance honesty rule:
    Zero chapter numbers, verse numbers, or edition citations are fabricated here.
    Rules without verified primary edition/shloka verification in the repository carry
    ``passage_ref=None`` and ``citation_status="pending_purohita_text_verification"`` or
    ``citation_status="regional_convention"`` with explicit classical disagreement notes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

from src.astro_engine.core.types import Ayanamsa
from src.astro_engine.muhurta.events import (
    MUHURTA_EVENT_RULES,
    MethodologyId,
    MuhurtaEventRule,
    MuhurtaEventType,
    MuhurtaStrictnessMode,
)
from src.astro_engine.vedic.panchang import Vara

CitationStatus = Literal[
    "verified_primary_text",
    "verified_vedic_definition",
    "swiss_ephemeris_astronomy",
    "regional_convention",
    "pending_purohita_text_verification",
]

RuleStage = Literal[
    "stage_3_eligibility",
    "stage_4_ranking",
    "dosha_bhanga_cancellation",
]

KalashaStageMode = Literal["stage_3_reject", "stage_4_rank"]
TarabalaParyayaMode = Literal["graded_3cycle", "all_strict"]
JanmaTaraPolicy = Literal["good", "caution", "rejected"]
FifthLimbPanchakaPolicy = Literal["stage_3_ban", "stage_4_rank"]


@dataclass(frozen=True, slots=True)
class RuleProvenance:
    """Auditable source, epistemic citation status, and school-conflict record for one rule."""

    rule_id: str
    stage: RuleStage
    source_text: str
    source_edition: str
    passage_ref: str | None
    citation_status: CitationStatus
    interpretation_summary: str
    regional_applicability: str
    disagreement_note: str | None = None


@dataclass(frozen=True, slots=True)
class DoshaBhangaRule:
    """First-class pre-Stage-3 Dosha Bhanga cancellation contract & ceiling boundary."""

    code: str
    rule_name: str
    preconditions: tuple[str, ...]
    applicable_events: tuple[MuhurtaEventType, ...]
    cancels_rule_ids: tuple[str, ...]
    cannot_cancel_rule_ids: tuple[str, ...]
    provenance_rule_id: str


@dataclass(frozen=True, slots=True)
class OccasionPolicy:
    """Self-contained event applicability, exception & conflict-resolution policy."""

    event_type: MuhurtaEventType
    block_pitru_paksha: bool
    block_adhika_masa: bool
    exclude_purnima_tithi: bool
    allow_janma_tara_mode: JanmaTaraPolicy
    chandrashtama_allow_bhanga: bool
    tarabala_paryaya_mode: TarabalaParyayaMode
    kalasha_chakra_stage: KalashaStageMode
    blocked_varas: frozenset[Vara]
    hard_exclude_gulika_kalam: bool
    require_empty_8th_house: bool
    allow_h8_benefic_caution: bool
    audit_h8_malefic_aspect: bool
    require_shuddha_saptama: bool
    require_pure_7th_moon: bool
    panchaka_stage_3_banned: frozenset[int]
    panchaka_stage_4_rank: bool
    allow_krishna_ashtami_caution: bool
    strict_purohita_escalations: bool
    conflict_resolution_order: tuple[str, ...]
    demote_secondary_to_stage4: bool = False


@dataclass(frozen=True, slots=True)
class MethodologyProfile:
    """Complete versioned Muhurta electional methodology specification."""

    methodology_id: MethodologyId
    methodology_version: str
    display_name: str
    calendar_system: Literal["amanta", "mixed_legacy_purnimanta_bridge"]
    strict_amanta_festivals: bool
    default_strictness_mode: MuhurtaStrictnessMode
    escalate_3_cautions_to_rejected: bool
    allow_pre_eligibility_dosha_bhanga: bool
    conflict_resolution_order: tuple[str, ...]
    occasion_policies: dict[MuhurtaEventType, OccasionPolicy]


@dataclass(frozen=True, slots=True)
class MethodologyStamp:
    """Reproducibility stamp attached to every M7A calculation response."""

    methodology_id: MethodologyId
    methodology_version: str
    calendar_system: str
    ayanamsa: str
    observer_latitude: float
    observer_longitude: float
    observer_timezone: str
    engine_version: str


_UNIVERSAL_CEILING_RULES: Final[tuple[str, ...]] = (
    "M7A_ECLIPSE_BLACKOUT",
    "M7A_RAHU_DURMUHURTAM_VARJYAM",
    "M7A_ASHTAMA_MALEFIC_H8",
    "M7A_SHUDDHA_SAPTAMA_MARRIAGE",
    "M7A_JAMITRA_MOON_7TH_MARRIAGE",
    "M7A_TARABALA_1ST_PARYAYA_ADVERSE",
    "M7A_CHANDRASHTAMA_MARRIAGE_GRIHA",
    "M7A_ASHTAMA_LAGNA",
    "M7A_MRITYULOKA_BHADRA",
    "M7A_SURYA_SANKRAMANA_16_GHATI",
    "M7A_GANDANTA_JUNCTIONS",
    "M7A_RASI_VISHA_GHATIKA",
    "M7A_SAGRHA_CHANDRA",
)

RULE_PROVENANCE_REGISTRY: Final[dict[str, RuleProvenance]] = {
    "M7A_ASTRONOMY_SWISS_EPHEMERIS": RuleProvenance(
        rule_id="M7A_ASTRONOMY_SWISS_EPHEMERIS",
        stage="stage_3_eligibility",
        source_text="Swiss Ephemeris (JPL DE ephemeris) & Drik Ganita",
        source_edition="pyswisseph Moshier / SE ephemeris with Lahiri ayanamsa",
        passage_ref=None,
        citation_status="swiss_ephemeris_astronomy",
        interpretation_summary=(
            "Computes observer topocentric sunrise/sunset, sidereal longitudes, "
            "equatorial declinations, Tithi/Nakshatra/Yoga/Karana boundaries, and local Lagna spans."
        ),
        regional_applicability="pan_indian_classical",
        disagreement_note=None,
    ),
    "M7A_AMANTA_CALENDAR_AND_ABUJHA": RuleProvenance(
        rule_id="M7A_AMANTA_CALENDAR_AND_ABUJHA",
        stage="stage_4_ranking",
        source_text="Telugu Amanta Panchangam Tradition (Sade Teen Abujha + Dhanteras)",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="regional_convention",
        interpretation_summary=(
            "Uses strict New Moon-to-New Moon (Amanta) naming for Ugadi (Chaitra S1), "
            "Akshaya Tritiya (Vaishakha S3), Vijayadashami (Ashwin S10), Dhanteras (Ashwin K13, tithi 28), "
            "and Bali Pratipada (Kartika S1 morning solar half)."
        ),
        regional_applicability="telugu_south_indian_amanta",
        disagreement_note=(
            "North Indian Purnimanta calendars designate Dhanteras as Kartika Krishna Trayodashi; "
            "astronomically both refer to the exact same Ashwin/Kartika Krishna 13th Tithi (tithi_number=28)."
        ),
    ),
    "M7A_ECLIPSE_BLACKOUT": RuleProvenance(
        rule_id="M7A_ECLIPSE_BLACKOUT",
        stage="stage_3_eligibility",
        source_text="Muhurta Chintamani / Dharmasindhu (Grahanotpata & Eclipse Span)",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Blocks +-3 days around Swiss Ephemeris solar/lunar eclipse maxima across all events "
            "and excludes the eclipsed Nakshatra for 6 months on Marriage."
        ),
        regional_applicability="pan_indian_classical",
        disagreement_note=(
            "Exact blackout buffer ranges from Sutaka/same-day to +-3 or +-7 days depending on tradition."
        ),
    ),
    "M7A_RAHU_DURMUHURTAM_VARJYAM": RuleProvenance(
        rule_id="M7A_RAHU_DURMUHURTAM_VARJYAM",
        stage="stage_3_eligibility",
        source_text="Telugu & South Indian Drik Panchangam Tradition",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="regional_convention",
        interpretation_summary=(
            "Carves out local sunrise-to-sunset Rahu Kalam, Yamagandam, Durmuhurtam, "
            "and Nakshatra Thyajya (Varjyam) intervals from candidate windows."
        ),
        regional_applicability="telugu_south_indian_amanta",
        disagreement_note=(
            "Yamagandam & Gulika Kalam strictness differs across regions; Abhijit/emergency exemptions exist in some schools."
        ),
    ),
    "M7A_GULIKA_KALAM_POLICY": RuleProvenance(
        rule_id="M7A_GULIKA_KALAM_POLICY",
        stage="stage_4_ranking",
        source_text="South Indian Panchangam Gulika Kalam Tradition",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="regional_convention",
        interpretation_summary=(
            "Hard-excluded on Marriage, Griha Pravesh, and conservative profile; sliced cleanly "
            "as a documented Stage-4 advisory on non-ceremonial events under telugu_amanta_purohita_v1."
        ),
        regional_applicability="conditional_by_event",
        disagreement_note=(
            "Some South Indian schools treat Gulika Kalam as auspicious for worldly acquisitions/property, "
            "whereas conservative Panchangams reject Gulika uniformly."
        ),
    ),
    "M7A_MACRO_MOUDHYA_CHATURMAS_KHARMAS": RuleProvenance(
        rule_id="M7A_MACRO_MOUDHYA_CHATURMAS_KHARMAS",
        stage="stage_3_eligibility",
        source_text="Dharmasindhu / Nirnayasindhu / Muhurtha (B. V. Raman)",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Blocks Guru/Shukra Moudhya (+-3d Balatva/Vriddhatva), Chaturmas (Ashadha S11-Kartika S11), "
            "and Kharmas (Dhanu/Meena Sun) for Marriage and Nutan Griha Pravesh."
        ),
        regional_applicability="conditional_by_event",
        disagreement_note=(
            "Commercial/minor acts (Vehicle, Gold, Business) frequently remain permitted outside Marriage/Griha Pravesh during Chaturmas/Kharmas."
        ),
    ),
    "M7A_PITRU_PAKSHA_AND_ADHIKA_MASA": RuleProvenance(
        rule_id="M7A_PITRU_PAKSHA_AND_ADHIKA_MASA",
        stage="stage_3_eligibility",
        source_text="Telugu Amanta Purohita Practice (Pitru Paksha & Adhika Masa)",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="regional_convention",
        interpretation_summary=(
            "Blocks Marriage, Griha Pravesh, and Land Purchase in Pitru Paksha (Bhadrapada Krishna) "
            "and Adhika Masa while leaving Vehicle, Gold, Business, and General open under purohita_v1 (all blocked in conservative_v1)."
        ),
        regional_applicability="telugu_south_indian_amanta",
        disagreement_note=(
            "Conservative family traditions extend Pitru Paksha and Adhika Masa restrictions to all auspicious purchases."
        ),
    ),
    "M7A_PURNIMA_MARRIAGE_EXCLUSION": RuleProvenance(
        rule_id="M7A_PURNIMA_MARRIAGE_EXCLUSION",
        stage="stage_3_eligibility",
        source_text="Telugu Amanta Vivaha Panchangam Custom",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="regional_convention",
        interpretation_summary=(
            "Excludes Shukla Purnima (tithi_number=15) specifically for Marriage under Telugu Amanta "
            "Vivaha profiles while permitting Purnima for the other 6 occasions."
        ),
        regional_applicability="telugu_south_indian_amanta",
        disagreement_note=(
            "Classical texts like Muhurta Chintamani frequently include Purnima among general Purna Tithis; "
            "this block applies strictly under declared Telugu Vivaha policy."
        ),
    ),
    "M7A_VARA_EVENT_POLICY": RuleProvenance(
        rule_id="M7A_VARA_EVENT_POLICY",
        stage="stage_3_eligibility",
        source_text="Muhurta Chintamani / Muhurtha (B. V. Raman) Weekday Rules",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Evaluates event-specific weekdays; allows Saturday on Griha Pravesh & Business in "
            "purohita_v1 (blocking Saturday in conservative_v1) and allows Tuesday on Land Purchase."
        ),
        regional_applicability="conditional_by_event",
        disagreement_note=(
            "Conservative Telugu households frequently exclude Saturday for Griha Pravesh & Business Opening."
        ),
    ),
    "M7A_CHANDRASHTAMA_MARRIAGE_GRIHA": RuleProvenance(
        rule_id="M7A_CHANDRASHTAMA_MARRIAGE_GRIHA",
        stage="stage_3_eligibility",
        source_text="Muhurta Chintamani / South Indian Panchangam Chandrabala",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Blocks 8th transit Moon from natal Moon unconditionally on Marriage and Griha Pravesh, "
            "and across all 7 events in conservative_v1."
        ),
        regional_applicability="telugu_south_indian_amanta",
        disagreement_note=(
            "Non-sacramental events permit Shukla-Moon / own-exalted / benefic D9 mitigation under purohita_v1."
        ),
    ),
    "M7A_TARABALA_1ST_PARYAYA_ADVERSE": RuleProvenance(
        rule_id="M7A_TARABALA_1ST_PARYAYA_ADVERSE",
        stage="stage_3_eligibility",
        source_text="Muhurta Chintamani (Tarabala 3-Cycle Paryaya & Janma Tara)",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Blocks Vipat (3), Pratyak (5), Naidhana (7) in 1st Paryaya (stars 1-9), weights cycles 2-3 "
            "as Stage-4 Caution/Advisory in purohita_v1, and rejects Janma Tara (1) on Marriage & Griha Pravesh."
        ),
        regional_applicability="telugu_south_indian_amanta",
        disagreement_note=(
            "Classical texts also cite pada-specific exclusions (Vipat 1st pada, Pratyak 4th pada, Naidhana 3rd pada); "
            "conservative Telugu custom rejects {3,5,7} across all 27 stars."
        ),
    ),
    "M7A_ASHTAMA_LAGNA": RuleProvenance(
        rule_id="M7A_ASHTAMA_LAGNA",
        stage="stage_3_eligibility",
        source_text="Muhurtha (B. V. Raman) / Traditional Ashtama Lagna",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Blocks rising Muhurta Lagna falling in the 8th Rashi from native's natal Lagna or natal Moon."
        ),
        regional_applicability="pan_indian_classical",
        disagreement_note=None,
    ),
    "M7A_ASHTAMA_MALEFIC_H8": RuleProvenance(
        rule_id="M7A_ASHTAMA_MALEFIC_H8",
        stage="stage_3_eligibility",
        source_text="Muhurtha (B. V. Raman) / Traditional Ashtama Shuddhi",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Blocks malefics in 8th house across all events and requires empty 8th for Marriage, "
            "Griha Pravesh, New Vehicle & Land; permits unafflicted strong Jupiter/Venus/Mercury in 8th "
            "as Stage-4 Caution on Business, Gold & General under purohita_v1 and audits Mars/Saturn aspects on empty 8th."
        ),
        regional_applicability="conditional_by_event",
        disagreement_note=(
            "Conservative Purohita manuals insist on an empty 8th house for every event regardless of benefic nature."
        ),
    ),
    "M7A_SHUDDHA_SAPTAMA_MARRIAGE": RuleProvenance(
        rule_id="M7A_SHUDDHA_SAPTAMA_MARRIAGE",
        stage="stage_3_eligibility",
        source_text="Muhurta Chintamani / B. V. Raman (Vivaha Shuddha Saptama)",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Requires empty 7th house from Muhurta Lagna for Marriage without exception."
        ),
        regional_applicability="telugu_south_indian_amanta",
        disagreement_note=(
            "Some Jyotisha commentaries distinguish malefics in 7th from unafflicted natural benefics or own-sign 7th lord."
        ),
    ),
    "M7A_JAMITRA_MOON_7TH_MARRIAGE": RuleProvenance(
        rule_id="M7A_JAMITRA_MOON_7TH_MARRIAGE",
        stage="stage_3_eligibility",
        source_text="Classical Vivaha Jamitra Dosha",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Blocks natural malefics occupying the 7th house from the Muhurta Moon during Marriage."
        ),
        regional_applicability="pan_indian_classical",
        disagreement_note=None,
    ),
    "M7A_PANCHAKA_RAHITA": RuleProvenance(
        rule_id="M7A_PANCHAKA_RAHITA",
        stage="stage_3_eligibility",
        source_text="Muhurtha / Panchaka Rahita (T + V + N + L) mod 9",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="regional_convention",
        interpretation_summary=(
            "Uses (tithi_1_30 + weekday_1_7 + nakshatra_1_27 + lagna_1_12) % 9 with dhruva_constant=0; "
            "Stage-3 enforced on Marriage, Griha Pravesh, Land & New Vehicle ({1,6}); Stage-4 ranker on Gold, Business & General in purohita_v1."
        ),
        regional_applicability="conditional_by_event",
        disagreement_note=(
            "Other Panchaka traditions apply additive Dhruva constants or confine Panchaka strictly to Vedic samskaras."
        ),
    ),
    "M7A_KALASHA_CHAKRA_GRIHA": RuleProvenance(
        rule_id="M7A_KALASHA_CHAKRA_GRIHA",
        stage="stage_4_ranking",
        source_text="Griha Pravesh Kalasha / Kumbha Chakra Tradition",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Computes inclusive Sun-to-Moon star distance (6..13 and 22..27 auspicious) as a Stage-4 "
            "promotion factor on Griha Pravesh (promoting Uttama when clean; never rejecting Stage 3)."
        ),
        regional_applicability="telugu_south_indian_amanta",
        disagreement_note=(
            "Some Vaastu manuals treat 1..5 / 14..21 Kalasha counts as disqualifying for Nutan Griha Pravesh."
        ),
    ),
    "M7A_MRITYULOKA_BHADRA": RuleProvenance(
        rule_id="M7A_MRITYULOKA_BHADRA",
        stage="stage_3_eligibility",
        source_text="Muhurta Chintamani Bhadra Vasa",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Blocks Vishti (Bhadra) Karana when Moon transits Cancer, Leo, Aquarius, or Pisces (Mrityuloka)."
        ),
        regional_applicability="pan_indian_classical",
        disagreement_note=(
            "Swarga and Patala Bhadra Rashis act as Caution outside Marriage/conservative profiles."
        ),
    ),
    "M7A_SURYA_SANKRAMANA_16_GHATI": RuleProvenance(
        rule_id="M7A_SURYA_SANKRAMANA_16_GHATI",
        stage="stage_3_eligibility",
        source_text="16-Ghati Surya Sankramana Blackout (+-6h24m)",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Excludes +-16 Ghatis (6h 24m) before and after exact sidereal Solar Rashi ingress."
        ),
        regional_applicability="pan_indian_classical",
        disagreement_note=None,
    ),
    "M7A_GANDANTA_JUNCTIONS": RuleProvenance(
        rule_id="M7A_GANDANTA_JUNCTIONS",
        stage="stage_3_eligibility",
        source_text="Jyotisha Lagna, Moon & Tithi Gandanta Boundaries",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Excludes 3°20' water-fire Moon/Lagna Gandanta junctions and 48m Purna-to-Nanda Tithi Gandanta cuts."
        ),
        regional_applicability="pan_indian_classical",
        disagreement_note=None,
    ),
    "M7A_RASI_VISHA_GHATIKA": RuleProvenance(
        rule_id="M7A_RASI_VISHA_GHATIKA",
        stage="stage_3_eligibility",
        source_text="Telugu Panchangam Lagna Tyajya (Rasi Visha Ghatika)",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="regional_convention",
        interpretation_summary=(
            "Carves 3° poisoned bands per rising Lagna sign before Stage-4 ranking."
        ),
        regional_applicability="telugu_south_indian_amanta",
        disagreement_note=(
            "Exact degree boundaries inside Dual signs vary slightly between South Indian Panchangam authors."
        ),
    ),
    "M7A_SAGRHA_CHANDRA": RuleProvenance(
        rule_id="M7A_SAGRHA_CHANDRA",
        stage="stage_3_eligibility",
        source_text="Ekavimshati Mahadosha (#14 Sagraha Chandra)",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Excludes transiting Moon conjoining Sun, Mars, Saturn, Rahu, or Ketu in the same Rashi."
        ),
        regional_applicability="pan_indian_classical",
        disagreement_note=None,
    ),
    "M7A_DOSHA_BHANGA_CHANDRASHTAMA": RuleProvenance(
        rule_id="M7A_DOSHA_BHANGA_CHANDRASHTAMA",
        stage="dosha_bhanga_cancellation",
        source_text="Shukla + Strong Moon + Clean Tarabala Chandrashtama Parihara",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Softens Chandrashtama on commercial/routine events under purohita_v1 when Shukla Paksha, "
            "Moon in benefic D9 or own/exalted D1 sign, and good Tarabala all hold."
        ),
        regional_applicability="conditional_by_event",
        disagreement_note=(
            "Never permitted on Marriage, Griha Pravesh, or under telugu_amanta_conservative_v1."
        ),
    ),
    "M7A_DOSHA_BHANGA_GENERAL": RuleProvenance(
        rule_id="M7A_DOSHA_BHANGA_GENERAL",
        stage="dosha_bhanga_cancellation",
        source_text="Muhurta Chintamani / Classical Dosha Bhanga Principles",
        source_edition="standard_classical_edition_unverified",
        passage_ref=None,
        citation_status="pending_purohita_text_verification",
        interpretation_summary=(
            "Audits Benefic-in-Lagna, 11th-Luminary, Kendra-Upachaya Shield, and Post-Midday relaxation "
            "preconditions without ever overriding declared hard-ceiling blackouts."
        ),
        regional_applicability="pan_indian_classical",
        disagreement_note=None,
    ),
}

DOSHA_BHANGA_RULE_REGISTRY: Final[tuple[DoshaBhangaRule, ...]] = (
    DoshaBhangaRule(
        code="DB_WAXING_BENEFIC_D9_CHANDRASHTAMA",
        rule_name="Waxing Strong-Moon Chandrashtama Parihara",
        preconditions=(
            "Event is non-Marriage and non-Griha-Pravesh under telugu_amanta_purohita_v1",
            "Shukla Paksha waxing Moon",
            "Moon occupies a benefic D9 sign OR Moon is exalted (Taurus) / own sign (Cancer) in D1",
            "Tarabala is good across all evaluated partners",
        ),
        applicable_events=(
            MuhurtaEventType.NEW_VEHICLE,
            MuhurtaEventType.LAND_PROPERTY,
            MuhurtaEventType.BUSINESS_OPENING,
            MuhurtaEventType.GOLD_JEWELRY,
            MuhurtaEventType.GENERAL_AUSPICIOUS,
        ),
        cancels_rule_ids=("M7A_CHANDRASHTAMA_ROUTINE",),
        cannot_cancel_rule_ids=_UNIVERSAL_CEILING_RULES,
        provenance_rule_id="M7A_DOSHA_BHANGA_CHANDRASHTAMA",
    ),
    DoshaBhangaRule(
        code="DB_KENDRA_UPACHAYA_SHIELD",
        rule_name="Kendra-Upachaya Shield",
        preconditions=(
            "Event is non-Marriage",
            "Natural benefic occupies Kendra (1/4/7/10) paired with Upachaya strength (11th or malefic in 3/6/10/11)",
        ),
        applicable_events=(
            MuhurtaEventType.NEW_VEHICLE,
            MuhurtaEventType.GRIHA_PRAVESH,
            MuhurtaEventType.LAND_PROPERTY,
            MuhurtaEventType.BUSINESS_OPENING,
            MuhurtaEventType.GOLD_JEWELRY,
            MuhurtaEventType.GENERAL_AUSPICIOUS,
        ),
        cancels_rule_ids=("M7A_PAPASHADVARGA_4_6", "M7A_STAGE4_MODERATE_CAUTION"),
        cannot_cancel_rule_ids=_UNIVERSAL_CEILING_RULES,
        provenance_rule_id="M7A_DOSHA_BHANGA_GENERAL",
    ),
    DoshaBhangaRule(
        code="DB_BENEFIC_LAGNA_LORD_MITIGATION",
        rule_name="Jupiter/Venus in Lagna Mitigation",
        preconditions=(
            "Jupiter or Venus occupies rising Muhurta Lagna (1st house)",
            "Standard or telugu_amanta_purohita_v1 profile (not strict_purohita / conservative_v1)",
        ),
        applicable_events=(
            MuhurtaEventType.NEW_VEHICLE,
            MuhurtaEventType.LAND_PROPERTY,
            MuhurtaEventType.BUSINESS_OPENING,
            MuhurtaEventType.GOLD_JEWELRY,
            MuhurtaEventType.GENERAL_AUSPICIOUS,
        ),
        cancels_rule_ids=("M7A_LAGNA_LORD_WEAKNESS",),
        cannot_cancel_rule_ids=_UNIVERSAL_CEILING_RULES,
        provenance_rule_id="M7A_DOSHA_BHANGA_GENERAL",
    ),
    DoshaBhangaRule(
        code="DB_BENEFIC_LAGNA",
        rule_name="Benefic in Lagna (Shubha-Lagna Dosha Bhanga)",
        preconditions=(
            "Jupiter, Venus, or Mercury occupies rising Muhurta Lagna (1st house)",
            "Minor non-fatal timing/calendar caution is present",
        ),
        applicable_events=tuple(MuhurtaEventType),
        cancels_rule_ids=("M7A_STAGE4_MINOR_BLEMISH",),
        cannot_cancel_rule_ids=_UNIVERSAL_CEILING_RULES,
        provenance_rule_id="M7A_DOSHA_BHANGA_GENERAL",
    ),
    DoshaBhangaRule(
        code="DB_POST_MIDDAY_RELAXATION",
        rule_name="Post-Midday Relaxation (Madhyahnottara Parihara)",
        preconditions=("Window midpoint occurs at or after local solar midday",),
        applicable_events=tuple(MuhurtaEventType),
        cancels_rule_ids=("M7A_STAGE4_PARYAYA_BHADRA_UDAYASTA",),
        cannot_cancel_rule_ids=_UNIVERSAL_CEILING_RULES,
        provenance_rule_id="M7A_DOSHA_BHANGA_GENERAL",
    ),
    DoshaBhangaRule(
        code="DB_11TH_LUMINARY",
        rule_name="11th-House Luminary (Ekadasha Bhaskara/Chandra)",
        preconditions=("Sun or Moon occupies the 11th house (Labha Bhava) from Muhurta Lagna",),
        applicable_events=tuple(MuhurtaEventType),
        cancels_rule_ids=("M7A_STAGE4_TIMING_DAGDHA",),
        cannot_cancel_rule_ids=_UNIVERSAL_CEILING_RULES,
        provenance_rule_id="M7A_DOSHA_BHANGA_GENERAL",
    ),
)

_DEFAULT_CONFLICT_ORDER: Final[tuple[str, ...]] = (
    "1. Observer Swiss Ephemeris local astronomy & Amanta lunar calendar",
    "2. Universal astronomical & Panchanga blackouts (Eclipses, Rahu/Yamagandam/Durmuhurtam/Varjyam, Gandanta, 16-Ghati Sankramana, Rasi Visha Ghatika)",
    "3. Event-specific Stage-3 Macro, Masa, Vara, Tithi & Nakshatra gates (plus Telugu Purnima Marriage exclusion)",
    "4. Pre-eligibility Dosha Bhanga cancellation evaluation respecting hard-ceiling blacklist",
    "5. Stage-3 Personal Compatibility (1st-Paryaya Tarabala, Chandrashtama, Ashtama Lagna, Marriage Bala Traya) & Lagna/8th/7th purity",
    "6. Stage-4 Shastra ranking & promotions (Kalasha Chakra, 2nd/3rd Paryaya, non-Earth Bhadra, H8 benefics/aspects, Pushkara, Siddhi Yogas, Abujha festivals)",
)


def _legacy_policy_for(rule: MuhurtaEventRule) -> OccasionPolicy:
    return OccasionPolicy(
        event_type=rule.event_type,
        block_pitru_paksha=rule.block_pitru_paksha,
        block_adhika_masa=rule.block_adhika_masa,
        exclude_purnima_tithi=False,
        allow_janma_tara_mode=(
            "rejected"
            if rule.reject_janma_tara
            else ("good" if rule.allow_janma_tara else "caution")
        ),
        chandrashtama_allow_bhanga=(rule.event_type != MuhurtaEventType.MARRIAGE),
        tarabala_paryaya_mode="graded_3cycle",
        kalasha_chakra_stage=(
            "stage_3_reject"
            if rule.event_type == MuhurtaEventType.GRIHA_PRAVESH
            else "stage_4_rank"
        ),
        blocked_varas=rule.blocked_varas,
        hard_exclude_gulika_kalam=True,
        require_empty_8th_house=True,
        allow_h8_benefic_caution=False,
        audit_h8_malefic_aspect=False,
        require_shuddha_saptama=rule.require_shuddha_saptama,
        require_pure_7th_moon=rule.require_pure_7th_moon,
        panchaka_stage_3_banned=rule.banned_panchakas,
        panchaka_stage_4_rank=True,
        allow_krishna_ashtami_caution=rule.allow_krishna_ashtami_caution,
        strict_purohita_escalations=False,
        conflict_resolution_order=_DEFAULT_CONFLICT_ORDER,
        demote_secondary_to_stage4=False,
    )


def _purohita_v1_policy_for(rule: MuhurtaEventRule) -> OccasionPolicy:
    ev = rule.event_type
    sacramental = ev in (
        MuhurtaEventType.MARRIAGE,
        MuhurtaEventType.GRIHA_PRAVESH,
        MuhurtaEventType.LAND_PROPERTY,
    )
    ceremonial_strict_h8 = ev in (
        MuhurtaEventType.MARRIAGE,
        MuhurtaEventType.GRIHA_PRAVESH,
        MuhurtaEventType.NEW_VEHICLE,
        MuhurtaEventType.LAND_PROPERTY,
    )
    if ev == MuhurtaEventType.NEW_VEHICLE:
        panchaka_s3 = frozenset({1, 6})  # Mrityu & Chora per Ruling #7
    elif ev in (
        MuhurtaEventType.MARRIAGE,
        MuhurtaEventType.GRIHA_PRAVESH,
        MuhurtaEventType.LAND_PROPERTY,
    ):
        panchaka_s3 = rule.banned_panchakas
    else:
        panchaka_s3 = frozenset()  # Demoted to Stage-4 ranker for Gold, Business & General

    janma_policy: JanmaTaraPolicy = (
        "rejected" if ev in (MuhurtaEventType.MARRIAGE, MuhurtaEventType.GRIHA_PRAVESH) else "good"
    )
    return OccasionPolicy(
        event_type=ev,
        block_pitru_paksha=sacramental,
        block_adhika_masa=sacramental,
        exclude_purnima_tithi=(ev == MuhurtaEventType.MARRIAGE),
        allow_janma_tara_mode=janma_policy,
        chandrashtama_allow_bhanga=(
            ev not in (MuhurtaEventType.MARRIAGE, MuhurtaEventType.GRIHA_PRAVESH)
        ),
        tarabala_paryaya_mode="graded_3cycle",
        kalasha_chakra_stage="stage_4_rank",
        blocked_varas=rule.blocked_varas,
        hard_exclude_gulika_kalam=(
            ev in (MuhurtaEventType.MARRIAGE, MuhurtaEventType.GRIHA_PRAVESH)
        ),
        require_empty_8th_house=ceremonial_strict_h8,
        allow_h8_benefic_caution=(not ceremonial_strict_h8),
        audit_h8_malefic_aspect=True,
        require_shuddha_saptama=rule.require_shuddha_saptama,
        require_pure_7th_moon=rule.require_pure_7th_moon,
        panchaka_stage_3_banned=panchaka_s3,
        panchaka_stage_4_rank=True,
        allow_krishna_ashtami_caution=rule.allow_krishna_ashtami_caution,
        strict_purohita_escalations=False,
        conflict_resolution_order=_DEFAULT_CONFLICT_ORDER,
        demote_secondary_to_stage4=True,
    )


def _conservative_v1_policy_for(rule: MuhurtaEventRule) -> OccasionPolicy:
    ev = rule.event_type
    varas = set(rule.blocked_varas)
    if ev in (MuhurtaEventType.GRIHA_PRAVESH, MuhurtaEventType.BUSINESS_OPENING):
        varas.add(Vara.SHANIVARA)  # Ruling #5: Saturday blocked on Griha Pravesh & Business Opening
    return OccasionPolicy(
        event_type=ev,
        block_pitru_paksha=True,
        block_adhika_masa=True,
        exclude_purnima_tithi=(ev == MuhurtaEventType.MARRIAGE),
        allow_janma_tara_mode=(
            "rejected"
            if ev in (MuhurtaEventType.MARRIAGE, MuhurtaEventType.GRIHA_PRAVESH)
            else ("good" if ev == MuhurtaEventType.NEW_VEHICLE else "caution")
        ),
        chandrashtama_allow_bhanga=False,
        tarabala_paryaya_mode="all_strict",
        kalasha_chakra_stage="stage_4_rank",
        blocked_varas=frozenset(varas),
        hard_exclude_gulika_kalam=True,
        require_empty_8th_house=True,
        allow_h8_benefic_caution=False,
        audit_h8_malefic_aspect=True,
        require_shuddha_saptama=rule.require_shuddha_saptama,
        require_pure_7th_moon=rule.require_pure_7th_moon,
        panchaka_stage_3_banned=rule.banned_panchakas,
        panchaka_stage_4_rank=True,
        allow_krishna_ashtami_caution=rule.allow_krishna_ashtami_caution,
        strict_purohita_escalations=True,
        conflict_resolution_order=_DEFAULT_CONFLICT_ORDER,
    )


METHODOLOGY_PROFILES: Final[dict[MethodologyId, MethodologyProfile]] = {
    "legacy_v1_7": MethodologyProfile(
        methodology_id="legacy_v1_7",
        methodology_version="1.7.0-legacy",
        display_name="TARAVYA v1.7.0 Compatibility Profile",
        calendar_system="mixed_legacy_purnimanta_bridge",
        strict_amanta_festivals=False,
        default_strictness_mode="standard",
        escalate_3_cautions_to_rejected=True,
        allow_pre_eligibility_dosha_bhanga=True,
        conflict_resolution_order=_DEFAULT_CONFLICT_ORDER,
        occasion_policies={
            ev: _legacy_policy_for(rule) for ev, rule in MUHURTA_EVENT_RULES.items()
        },
    ),
    "telugu_amanta_purohita_v1": MethodologyProfile(
        methodology_id="telugu_amanta_purohita_v1",
        methodology_version="1.0.0",
        display_name="Telugu Amanta Purohita Standard (M7A Certified)",
        calendar_system="amanta",
        strict_amanta_festivals=True,
        default_strictness_mode="standard",
        escalate_3_cautions_to_rejected=False,
        allow_pre_eligibility_dosha_bhanga=True,
        conflict_resolution_order=_DEFAULT_CONFLICT_ORDER,
        occasion_policies={
            ev: _purohita_v1_policy_for(rule) for ev, rule in MUHURTA_EVENT_RULES.items()
        },
    ),
    "telugu_amanta_conservative_v1": MethodologyProfile(
        methodology_id="telugu_amanta_conservative_v1",
        methodology_version="1.0.0",
        display_name="Telugu Amanta Conservative Family Custom (M7A Certified)",
        calendar_system="amanta",
        strict_amanta_festivals=True,
        default_strictness_mode="strict_purohita",
        escalate_3_cautions_to_rejected=False,
        allow_pre_eligibility_dosha_bhanga=True,
        conflict_resolution_order=_DEFAULT_CONFLICT_ORDER,
        occasion_policies={
            ev: _conservative_v1_policy_for(rule) for ev, rule in MUHURTA_EVENT_RULES.items()
        },
    ),
}


def get_methodology_profile(
    methodology_id: MethodologyId = "telugu_amanta_purohita_v1",
) -> MethodologyProfile:
    """Return declared immutable ``MethodologyProfile`` for ``methodology_id``."""
    return METHODOLOGY_PROFILES[methodology_id]


def resolve_occasion_policy(
    event_type: MuhurtaEventType,
    *,
    methodology_id: MethodologyId = "telugu_amanta_purohita_v1",
    strictness_mode: MuhurtaStrictnessMode | None = None,
) -> OccasionPolicy:
    """Resolve effective ``OccasionPolicy`` for event and methodology profile."""
    profile = METHODOLOGY_PROFILES[methodology_id]
    base = profile.occasion_policies[event_type]
    if (
        methodology_id == "legacy_v1_7"
        and strictness_mode == "strict_purohita"
        and not base.strict_purohita_escalations
    ):
        return OccasionPolicy(
            event_type=base.event_type,
            block_pitru_paksha=base.block_pitru_paksha,
            block_adhika_masa=base.block_adhika_masa,
            exclude_purnima_tithi=base.exclude_purnima_tithi,
            allow_janma_tara_mode=base.allow_janma_tara_mode,
            chandrashtama_allow_bhanga=False,
            tarabala_paryaya_mode="all_strict",
            kalasha_chakra_stage=base.kalasha_chakra_stage,
            blocked_varas=base.blocked_varas,
            hard_exclude_gulika_kalam=True,
            require_empty_8th_house=base.require_empty_8th_house,
            allow_h8_benefic_caution=base.allow_h8_benefic_caution,
            audit_h8_malefic_aspect=base.audit_h8_malefic_aspect,
            require_shuddha_saptama=base.require_shuddha_saptama,
            require_pure_7th_moon=base.require_pure_7th_moon,
            panchaka_stage_3_banned=base.panchaka_stage_3_banned,
            panchaka_stage_4_rank=base.panchaka_stage_4_rank,
            allow_krishna_ashtami_caution=base.allow_krishna_ashtami_caution,
            strict_purohita_escalations=True,
            conflict_resolution_order=base.conflict_resolution_order,
        )
    if (
        methodology_id == "telugu_amanta_purohita_v1"
        and strictness_mode == "strict_purohita"
        and not base.strict_purohita_escalations
    ):
        return METHODOLOGY_PROFILES["telugu_amanta_conservative_v1"].occasion_policies[event_type]
    return base


def build_methodology_stamp(
    *,
    methodology_id: MethodologyId,
    ayanamsa: Ayanamsa,
    latitude: float,
    longitude: float,
    iana_timezone: str,
    engine_version: str,
) -> MethodologyStamp:
    """Build deterministic reproducibility stamp for a search or Patrika response."""
    profile = METHODOLOGY_PROFILES[methodology_id]
    return MethodologyStamp(
        methodology_id=profile.methodology_id,
        methodology_version=profile.methodology_version,
        calendar_system=profile.calendar_system,
        ayanamsa=ayanamsa.value,
        observer_latitude=round(latitude, 6),
        observer_longitude=round(longitude, 6),
        observer_timezone=iana_timezone,
        engine_version=engine_version,
    )


def list_rule_provenance() -> tuple[RuleProvenance, ...]:
    """Return all declared M7A provenance records."""
    return tuple(RULE_PROVENANCE_REGISTRY.values())


def list_dosha_bhanga_rules() -> tuple[DoshaBhangaRule, ...]:
    """Return all first-class declared Dosha Bhanga cancellation specs."""
    return DOSHA_BHANGA_RULE_REGISTRY


def collect_applied_provenance_and_conflicts(
    *,
    policy: OccasionPolicy,
    has_partners: bool,
    pitru_or_adhika_active: bool,
    gulika_kalam_overlap: bool,
    h8_benefic_caution_applied: bool,
    h8_malefic_aspect_unprotected: bool,
    dosha_bhanga_codes: tuple[str, ...],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return deterministic rule provenance IDs and explicit conflict-resolution notes."""
    ids: list[str] = [
        "M7A_ASTRONOMY_SWISS_EPHEMERIS",
        "M7A_AMANTA_CALENDAR_AND_ABUJHA",
        "M7A_ECLIPSE_BLACKOUT",
        "M7A_RAHU_DURMUHURTAM_VARJYAM",
        "M7A_MACRO_MOUDHYA_CHATURMAS_KHARMAS",
        "M7A_VARA_EVENT_POLICY",
        "M7A_ASHTAMA_MALEFIC_H8",
        "M7A_PANCHAKA_RAHITA",
        "M7A_MRITYULOKA_BHADRA",
        "M7A_SURYA_SANKRAMANA_16_GHATI",
        "M7A_GANDANTA_JUNCTIONS",
        "M7A_RASI_VISHA_GHATIKA",
        "M7A_SAGRHA_CHANDRA",
    ]
    conflicts: list[str] = []

    if pitru_or_adhika_active:
        ids.append("M7A_PITRU_PAKSHA_AND_ADHIKA_MASA")
        if not policy.block_pitru_paksha or not policy.block_adhika_masa:
            conflicts.append(
                "Pitru Paksha / Adhika Masa allowed for commercial/routine act under telugu_amanta_purohita_v1 policy"
            )
    if not policy.hard_exclude_gulika_kalam or gulika_kalam_overlap:
        ids.append("M7A_GULIKA_KALAM_POLICY")
        if gulika_kalam_overlap and not policy.hard_exclude_gulika_kalam:
            conflicts.append(
                "Gulika Kalam downgraded to Stage-4 advisory for non-ceremonial act per purohita_v1"
            )
    if policy.event_type == MuhurtaEventType.MARRIAGE:
        ids.extend(
            (
                "M7A_PURNIMA_MARRIAGE_EXCLUSION",
                "M7A_SHUDDHA_SAPTAMA_MARRIAGE",
                "M7A_JAMITRA_MOON_7TH_MARRIAGE",
            )
        )
    if policy.event_type == MuhurtaEventType.GRIHA_PRAVESH:
        ids.append("M7A_KALASHA_CHAKRA_GRIHA")
        if policy.kalasha_chakra_stage == "stage_4_rank":
            conflicts.append("Kalasha Chakra evaluated strictly as Stage-4 ranker on Griha Pravesh")
    if has_partners:
        ids.extend(
            (
                "M7A_CHANDRASHTAMA_MARRIAGE_GRIHA",
                "M7A_TARABALA_1ST_PARYAYA_ADVERSE",
                "M7A_ASHTAMA_LAGNA",
            )
        )
    if h8_benefic_caution_applied:
        conflicts.append(
            "Strong unafflicted natural benefic in H8 accepted as Stage-4 caution (non-ceremonial purohita_v1)"
        )
    if h8_malefic_aspect_unprotected:
        conflicts.append("Mars/Saturn Parashari aspect on empty H8 recorded as Stage-4 deduction")
    if dosha_bhanga_codes:
        if "DB_WAXING_BENEFIC_D9_CHANDRASHTAMA" in dosha_bhanga_codes:
            ids.append("M7A_DOSHA_BHANGA_CHANDRASHTAMA")
            conflicts.append(
                "Chandrashtama mitigated to Caution by Shukla + Strong Moon + Clean Tarabala Dosha Bhanga"
            )
        if any(c != "DB_WAXING_BENEFIC_D9_CHANDRASHTAMA" for c in dosha_bhanga_codes):
            ids.append("M7A_DOSHA_BHANGA_GENERAL")

    return tuple(dict.fromkeys(ids)), tuple(dict.fromkeys(conflicts))
