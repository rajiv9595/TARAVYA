"""Idempotent CLI seed script populating classical starter astrological rules with vectors."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final

import httpx
from src.core.config import get_settings
from src.core.database import create_async_db_engine, create_session_factory
from src.integrations.gemini_client import build_embedding_provider
from src.repositories.rag_repo import AstrologicalRuleRepository
from src.services.rag_service import format_rule_for_embedding


@dataclass(frozen=True, slots=True)
class SeedRuleSpec:
    """Typed specification for one canonical starter rule."""

    rule_code: str
    system: str
    domain: str
    title: str
    condition_json: dict[str, Any]
    effect_text: str
    source_book: str
    source_reference: str
    confidence: float


STARTER_ASTRO_RULES: Final[tuple[SeedRuleSpec, ...]] = (
    # --- Vedic Parashari & Phaladeepika (18 rules) ---
    SeedRuleSpec(
        rule_code="vedic_gaja_kesari_yoga",
        system="vedic",
        domain="career",
        title="Gaja Kesari Yoga (Jupiter in Kendra from Moon)",
        condition_json={"planets": ["Jupiter", "Moon"], "house_rel_moon": [1, 4, 7, 10]},
        effect_text=(
            "When Jupiter occupies a Kendra (1st, 4th, 7th, or 10th sign) from the natal Moon "
            "free from debilitation, eclipse, or deep combustion, the native develops virtuous intelligence, "
            "enduring reputation, institutional goodwill, and steady advancement during Jupiter or Moon periods."
        ),
        source_book="Brihat Parashara Hora Shastra",
        source_reference="Ch. 36 · Raja/Dhana Yogas",
        confidence=0.92,
    ),
    SeedRuleSpec(
        rule_code="vedic_ruchaka_mahapurusha",
        system="vedic",
        domain="career",
        title="Ruchaka Pancha Mahapurusha Yoga (Mars)",
        condition_json={"planet": "Mars", "dignity": ["own", "exalted"], "kendra_from_lagna": True},
        effect_text=(
            "Mars placed in Aries, Scorpio, or Capricorn in a Kendra (1, 4, 7, 10) from Lagna "
            "confers decisive courage, command over teams, strategic resilience, and success in "
            "engineering, surgery, uniformed leadership, or land/property enterprises."
        ),
        source_book="Phaladeepika",
        source_reference="Ch. 6 · Pancha Mahapurusha",
        confidence=0.93,
    ),
    SeedRuleSpec(
        rule_code="vedic_bhadra_mahapurusha",
        system="vedic",
        domain="career",
        title="Bhadra Pancha Mahapurusha Yoga (Mercury)",
        condition_json={
            "planet": "Mercury",
            "dignity": ["own", "exalted"],
            "kendra_from_lagna": True,
        },
        effect_text=(
            "Mercury occupying Gemini or Virgo in a Kendra from Lagna bestows razor-sharp analytical intellect, "
            "persuasive speech, commercial acuity, mastery of quantitative disciplines, and enduring prosperity."
        ),
        source_book="Phaladeepika",
        source_reference="Ch. 6 · Pancha Mahapurusha",
        confidence=0.93,
    ),
    SeedRuleSpec(
        rule_code="vedic_hamsa_mahapurusha",
        system="vedic",
        domain="spirituality",
        title="Hamsa Pancha Mahapurusha Yoga (Jupiter)",
        condition_json={
            "planet": "Jupiter",
            "dignity": ["own", "exalted"],
            "kendra_from_lagna": True,
        },
        effect_text=(
            "Jupiter placed in Sagittarius, Pisces, or Cancer in a Kendra from Lagna elevates ethical judgment, "
            "scriptural wisdom, advisory respect, and constructive protection across life transitions."
        ),
        source_book="Phaladeepika",
        source_reference="Ch. 6 · Pancha Mahapurusha",
        confidence=0.93,
    ),
    SeedRuleSpec(
        rule_code="vedic_malavya_mahapurusha",
        system="vedic",
        domain="relationships",
        title="Malavya Pancha Mahapurusha Yoga (Venus)",
        condition_json={
            "planet": "Venus",
            "dignity": ["own", "exalted"],
            "kendra_from_lagna": True,
        },
        effect_text=(
            "Venus situated in Taurus, Libra, or Pisces in a Kendra from Lagna grants refined aesthetics, "
            "marital harmony, artistic magnetism, material comfort, and gracious diplomacy."
        ),
        source_book="Phaladeepika",
        source_reference="Ch. 6 · Pancha Mahapurusha",
        confidence=0.93,
    ),
    SeedRuleSpec(
        rule_code="vedic_sasa_mahapurusha",
        system="vedic",
        domain="career",
        title="Sasa Pancha Mahapurusha Yoga (Saturn)",
        condition_json={
            "planet": "Saturn",
            "dignity": ["own", "exalted"],
            "kendra_from_lagna": True,
        },
        effect_text=(
            "Saturn placed in Capricorn, Aquarius, or Libra in a Kendra from Lagna produces long-range stamina, "
            "organizational authority over large operations or labor, and rise through disciplined persistence."
        ),
        source_book="Phaladeepika",
        source_reference="Ch. 6 · Pancha Mahapurusha",
        confidence=0.92,
    ),
    SeedRuleSpec(
        rule_code="vedic_budhaditya_yoga",
        system="vedic",
        domain="career",
        title="Budhaditya Yoga (Sun-Mercury Conjunction)",
        condition_json={
            "planets": ["Sun", "Mercury"],
            "condition": "conjoined_uncombust_favorable_houses",
        },
        effect_text=(
            "Conjunction of Sun and Mercury outside dusthana weakening sharpens intellectual confidence, "
            "technical communication, academic attainment, and administrative acumen; evaluate degree separation "
            "for Mercury combustion moderation."
        ),
        source_book="Saravali",
        source_reference="Ch. 15 · Dvaye-Graha Yogas",
        confidence=0.86,
    ),
    SeedRuleSpec(
        rule_code="vedic_dharma_karmadhipati",
        system="vedic",
        domain="career",
        title="Dharma-Karmadhipati Raja Yoga (9th & 10th Lords)",
        condition_json={
            "lords": [9, 10],
            "connection": ["conjunction", "mutual_aspect", "parivartana"],
        },
        effect_text=(
            "Mutual conjunction, aspect, or sign exchange (Parivartana) between the 9th lord (fortune and dharma) "
            "and 10th lord (vocation and karma) creates a premier Raja Yoga lifting career status and purpose."
        ),
        source_book="Brihat Parashara Hora Shastra",
        source_reference="Ch. 41 · Raja Yoga",
        confidence=0.95,
    ),
    SeedRuleSpec(
        rule_code="vedic_dhana_2_11_lords",
        system="vedic",
        domain="wealth",
        title="Dhana Yoga via 2nd, 5th, 9th & 11th Lord Connections",
        condition_json={
            "lords": [2, 5, 9, 11],
            "connection": ["conjunction", "parivartana", "mutual_aspect"],
        },
        effect_text=(
            "Strong linkage between lords of houses 2 and 11 with Trikona lords (5th or 9th) generates "
            "compounding asset accumulation and recurring income, activated most tangibly in their Dasha periods."
        ),
        source_book="Brihat Parashara Hora Shastra",
        source_reference="Ch. 42 · Dhana Yogas",
        confidence=0.91,
    ),
    SeedRuleSpec(
        rule_code="vedic_viparita_raja_yoga",
        system="vedic",
        domain="wealth",
        title="Viparita Raja Yoga (6th/8th/12th Lords in Dusthanas)",
        condition_json={"lords": [6, 8, 12], "placed_in": [6, 8, 12], "unmixed": True},
        effect_text=(
            "When lords of the 6th (Harsha), 8th (Sarala), or 12th (Vimala) occupy dusthana houses without "
            "dominating benefics conjoining them, adversity or competitors collapse to yield sudden recovery and gain."
        ),
        source_book="Phaladeepika",
        source_reference="Ch. 6 · Viparita Raja Yogas",
        confidence=0.88,
    ),
    SeedRuleSpec(
        rule_code="vedic_neecha_bhanga_raja_yoga",
        system="vedic",
        domain="career",
        title="Neecha Bhanga Raja Yoga (Debilitation Cancellation)",
        condition_json={
            "debilitation": True,
            "cancellations": ["dispositor_kendra", "exaltation_lord_kendra", "vargottama"],
        },
        effect_text=(
            "Debilitation is neutralized and transformed into late-blooming Raja Yoga when the debilitation sign lord "
            "or planet that gets exalted in that sign occupies a Kendra from Lagna or Moon, or via mutual cancellation."
        ),
        source_book="Phaladeepika",
        source_reference="Ch. 7 · Neecha Bhanga",
        confidence=0.94,
    ),
    SeedRuleSpec(
        rule_code="vedic_chandra_mangala_yoga",
        system="vedic",
        domain="wealth",
        title="Chandra-Mangala Yoga (Moon-Mars Enterprise Drive)",
        condition_json={"planets": ["Moon", "Mars"], "relation": ["conjunction", "mutual_aspect"]},
        effect_text=(
            "Moon and Mars conjoined or mutually aspecting stimulate financial resourcefulness, boldness, and active "
            "monetization, though calm judgment must balance emotional impulsiveness if un-aspected by Jupiter."
        ),
        source_book="Brihat Jataka",
        source_reference="Ch. 12 · Nabhasa & Special Yogas",
        confidence=0.84,
    ),
    SeedRuleSpec(
        rule_code="vedic_kalatra_7th_lord_harmony",
        system="vedic",
        domain="relationships",
        title="Kalatra Bhava Strength for Marital Stability",
        condition_json={
            "house": 7,
            "lord_placement": "kendra_or_trikona",
            "benefic_aspect": ["Jupiter", "Venus"],
        },
        effect_text=(
            "A well-dignified 7th lord placed in Kendra/Trikona receiving benefic drishti from Jupiter or unafflicted "
            "Venus supports mutual loyalty, balanced partnership values, and constructive marriage longevity."
        ),
        source_book="Brihat Parashara Hora Shastra",
        source_reference="Ch. 18 · Kalatra Bhava",
        confidence=0.90,
    ),
    SeedRuleSpec(
        rule_code="vedic_navamsha_vargottama",
        system="vedic",
        domain="general",
        title="Vargottama Dignity (Matching D1 & D9 Rashi)",
        condition_json={"varga": ["D1", "D9"], "same_rashi": True},
        effect_text=(
            "A graha occupying the identical sign in Rashi (D1) and Navamsha (D9) acquires immense internal stability "
            "analogous to own-sign strength, consistently delivering its promised significations across time."
        ),
        source_book="Brihat Parashara Hora Shastra",
        source_reference="Ch. 7 · Shodashvarga",
        confidence=0.95,
    ),
    SeedRuleSpec(
        rule_code="vedic_shadbala_digbala_strength",
        system="vedic",
        domain="career",
        title="Digbala (Directional Strength) in Key Kendras",
        condition_json={
            "digbala_houses": {
                "Sun": 10,
                "Mars": 10,
                "Jupiter": 1,
                "Mercury": 1,
                "Moon": 4,
                "Venus": 4,
                "Saturn": 7,
            }
        },
        effect_text=(
            "Planets positioned near their house of directional strength (Sun/Mars in 10th, Jupiter/Mercury in 1st, "
            "Moon/Venus in 4th, Saturn in 7th) display heightened agency, clarity, and visible results."
        ),
        source_book="Brihat Parashara Hora Shastra",
        source_reference="Ch. 27 · Shadbala",
        confidence=0.94,
    ),
    SeedRuleSpec(
        rule_code="vedic_sade_sati_ashtakavarga_modulation",
        system="vedic",
        domain="timing",
        title="Sade Sati & Dhaiya Modulation by Ashtakavarga Bindus",
        condition_json={
            "transit": "Saturn",
            "phases_from_moon": [12, 1, 2, 4, 8],
            "bav_threshold": 4,
        },
        effect_text=(
            "Saturn transiting 12th, 1st, or 2nd from natal Moon (Sade Sati) or 4th/8th (Dhaiya) brings structural "
            "restructuring and patience tests; however, signs holding >= 4 Saturn BAV bindus and >= 30 SAV bindus "
            "convert pressure into durable promotion and maturity."
        ),
        source_book="Phaladeepika",
        source_reference="Ch. 26 · Gochar & Ashtakavarga",
        confidence=0.93,
    ),
    SeedRuleSpec(
        rule_code="vedic_gochar_vedha_obstruction",
        system="vedic",
        domain="timing",
        title="Classical Gochar Vedha Obstruction & Exception Pairs",
        condition_json={"transit_evaluation": "from_moon", "vedha_active": True},
        effect_text=(
            "Even when a transiting planet occupies a classically auspicious house from Janma Rashi, its full gift "
            "is obstructed if another graha transits the paired Vedha sign—except Sun-Saturn and Moon-Mercury pairs "
            "which do not inflict mutual Vedha."
        ),
        source_book="Phaladeepika",
        source_reference="Ch. 26 · Gochar Vedha",
        confidence=0.96,
    ),
    SeedRuleSpec(
        rule_code="vedic_vimshottari_md_ad_relationship",
        system="vedic",
        domain="timing",
        title="Vimshottari Mahadasha-Antardasha Mutual Disposition",
        condition_json={"dasha": "vimshottari", "md_ad_houses": [1, 4, 5, 7, 9, 10, 11]},
        effect_text=(
            "When Mahadasha and Antardasha lords occupy Kendra (1/4/7/10), Trikona (5/9), or 3/11 relative to each "
            "other, their shared sub-period flows constructively; 6/8 (Shadashtaka) or 2/12 positions signal tension."
        ),
        source_book="Brihat Parashara Hora Shastra",
        source_reference="Ch. 47 · Dashaphala",
        confidence=0.91,
    ),
    # --- Dosha & Vulnerability (6 rules) ---
    SeedRuleSpec(
        rule_code="dosha_kaal_sarp_hemming_cancellations",
        system="vedic",
        domain="dosha",
        title="Kaal Sarp Yoga Hemming & Structural Mitigations",
        condition_json={"axis": ["Rahu", "Ketu"], "all_seven_enclosed": True},
        effect_text=(
            "All seven classical planets strictly enclosed on one arc between Rahu and Ketu produce intense focus "
            "and periodic upheavals, significantly mitigated when Lagna/Moon falls outside or powerful Kendra/exalted "
            "benefic yogas anchor the chart."
        ),
        source_book="Classical Compendium",
        source_reference="Dosha Section · Rahu-Ketu Axis",
        confidence=0.87,
    ),
    SeedRuleSpec(
        rule_code="dosha_kemadruma_cancellation",
        system="vedic",
        domain="dosha",
        title="Kemadruma Dosha & Classical Kendra Bhanga",
        condition_json={"moon_adjacent_empty": [2, 12], "cancelled_if_kendra": True},
        effect_text=(
            "An unsupported Moon without planets (excluding Sun/nodes) in 2nd or 12th creates emotional isolation, "
            "yet cancels cleanly whenever planets occupy Kendras from Lagna or Moon or Moon enjoys benefic aspect."
        ),
        source_book="Phaladeepika",
        source_reference="Ch. 6 · Kemadruma Bhanga",
        confidence=0.94,
    ),
    SeedRuleSpec(
        rule_code="dosha_guru_chandal_discernment",
        system="vedic",
        domain="dosha",
        title="Guru Chandal Yoga (Jupiter-Node Conjunction)",
        condition_json={"planets": ["Jupiter", "Rahu|Ketu"], "same_sign": True},
        effect_text=(
            "Jupiter conjoined with Rahu or Ketu challenges orthodoxy and tests mentor/ethical judgment; strong "
            "Jupiterian dignity (Sagittarius, Pisces, Cancer) converts this into unconventional synthesis."
        ),
        source_book="Classical Compendium",
        source_reference="Ch. Planetary Conjunctions",
        confidence=0.86,
    ),
    SeedRuleSpec(
        rule_code="dosha_shrapit_saturn_rahu",
        system="vedic",
        domain="dosha",
        title="Shrapit Yoga (Saturn-Rahu Conjunction)",
        condition_json={"planets": ["Saturn", "Rahu"], "same_sign": True},
        effect_text=(
            "Saturn and Rahu occupying the same sign heighten karmic workload, delays, and perseverance tests "
            "around the occupied house; Jupiter's aspect or strong 9th lord eases long-term manifestation."
        ),
        source_book="Classical Compendium",
        source_reference="Dosha Section · Shrapit",
        confidence=0.85,
    ),
    SeedRuleSpec(
        rule_code="dosha_pitru_sun_node_saturn",
        system="vedic",
        domain="dosha",
        title="Pitru Dosha Signatures (Sun-Node / 9th House Affliction)",
        condition_json={"triggers": ["Sun_conjoined_Rahu_Ketu", "9th_lord_with_Saturn_Rahu"]},
        effect_text=(
            "Sun afflicted by Rahu/Ketu or heavy malefic affliction to the 9th house/lord points to ancestral duty "
            "themes, paternal friction, or bureaucratic delays softened by ethical service and elders' respect."
        ),
        source_book="Classical Compendium",
        source_reference="Dosha Section · Pitru",
        confidence=0.85,
    ),
    SeedRuleSpec(
        rule_code="dosha_khara_64navamsha_22drekkana",
        system="vedic",
        domain="health",
        title="64th Navamsha & 22nd Drekkana Sensitive Lords",
        condition_json={"sensitive_points": ["64th_Navamsha", "22nd_Drekkana"]},
        effect_text=(
            "The lords of the 64th Navamsha from Moon/Lagna and 22nd Drekkana (Khara) flag physiological and "
            "mental stress sensitivity during their Dashas or double-malefic transits, warranting preventive care."
        ),
        source_book="Brihat Parashara Hora Shastra",
        source_reference="Longevity & Vulnerability Chapters",
        confidence=0.91,
    ),
    # --- KP System (4 rules) ---
    SeedRuleSpec(
        rule_code="kp_10th_sublord_vocation",
        system="kp",
        domain="career",
        title="KP 10th Cusp Sublord Significators for Career",
        condition_json={
            "cusp": 10,
            "favorable_significators": [2, 6, 10, 11],
            "adverse": [5, 8, 12],
        },
        effect_text=(
            "In Krishnamurti Paddhati, steady career rise and professional earnings require the 10th cusp sublord "
            "to signify houses 2, 6, 10, or 11 through its Nakshatra starlord and sub-placements."
        ),
        source_book="KP Reader Series",
        source_reference="Reader IV · Profession & Career",
        confidence=0.95,
    ),
    SeedRuleSpec(
        rule_code="kp_7th_sublord_marriage",
        system="kp",
        domain="relationships",
        title="KP 7th Cusp Sublord Promise of Marriage",
        condition_json={"cusp": 7, "favorable_significators": [2, 7, 11], "negating": [1, 6, 10]},
        effect_text=(
            "Marriage materializes reliably in KP when the 7th cusp sublord connects with significators of 2, 7, "
            "and 11; heavy dominance of 1, 6, and 10 delays or creates contractual strain."
        ),
        source_book="KP Reader Series",
        source_reference="Reader III · Marriage",
        confidence=0.95,
    ),
    SeedRuleSpec(
        rule_code="kp_249_horary_ruling_planets",
        system="kp",
        domain="timing",
        title="KP 1-249 Horary Alignment with Ruling Planets",
        condition_json={
            "horary_range": [1, 249],
            "concordance": ["cusp_sublord", "ruling_planets"],
        },
        effect_text=(
            "In KP 249 Horary, the selected seed number sets the Prashna Ascendant; fruition happens when the "
            "matter's primary house sublord echoes active Ruling Planets (Lagna/Moon star-sign lords and day lord)."
        ),
        source_book="KP Reader Series",
        source_reference="Reader VI · Horary Astrology",
        confidence=0.94,
    ),
    SeedRuleSpec(
        rule_code="kp_11th_sublord_fulfillment",
        system="kp",
        domain="wealth",
        title="KP 11th & 6th Cusp Sublords for Gain & Litigation",
        condition_json={"cusps": [6, 11], "significators": [2, 6, 11]},
        effect_text=(
            "Achievement of desires, recovery of dues, or favorable resolution of disputes manifests when both the "
            "11th cusp sublord and active Dasha-Bhukti-Antara lords signify 2, 6, and 11."
        ),
        source_book="KP Reader Series",
        source_reference="Reader II · Fundamental Principles",
        confidence=0.92,
    ),
    # --- Western Astrology (4 rules) ---
    SeedRuleSpec(
        rule_code="western_saturn_return",
        system="western",
        domain="timing",
        title="Western Saturn Return (~29.5 Year Maturity Cycle)",
        condition_json={
            "transit_planet": "Saturn",
            "natal_point": "Saturn",
            "aspect": "Conjunction",
            "orb_deg": 3.0,
        },
        effect_text=(
            "Transiting Saturn conjoining its natal degree realigns career structures, personal boundaries, and "
            "long-term commitments—rewarding authentic accountability while dismantling unsustainable habits."
        ),
        source_book="Hellenistic & Modern Transit Compendium",
        source_reference="Planetary Cycles · Saturn",
        confidence=0.93,
    ),
    SeedRuleSpec(
        rule_code="western_grand_trine",
        system="western",
        domain="general",
        title="Western Grand Trine Elemental Flow",
        condition_json={"pattern": "Grand Trine", "aspect": "Trine", "element_harmony": True},
        effect_text=(
            "Three planets interlocked in mutual 120-degree Trines across a single element confer natural poise "
            "and fluency, reaching maximum productivity when stimulated by squares, oppositions, or active transits."
        ),
        source_book="Western Aspect Patterns",
        source_reference="Major Configurations · Trines",
        confidence=0.88,
    ),
    SeedRuleSpec(
        rule_code="western_t_square_apex",
        system="western",
        domain="career",
        title="Western T-Square Dynamic Tension & Apex Release",
        condition_json={"pattern": "T-Square", "aspects": ["Opposition", "Square"]},
        effect_text=(
            "An opposition squared by a focal apex planet builds concentrated ambition and restlessness; constructive "
            "expression flows through the apex planet's house and conscious cultivation of the opposite release point."
        ),
        source_book="Western Aspect Patterns",
        source_reference="Major Configurations · T-Square",
        confidence=0.89,
    ),
    SeedRuleSpec(
        rule_code="western_jupiter_mc_transit",
        system="western",
        domain="career",
        title="Transiting Jupiter Aspecting Natal Midheaven (MC)",
        condition_json={
            "transit_planet": "Jupiter",
            "natal_point": "MC",
            "aspects": ["Conjunction", "Trine"],
        },
        effect_text=(
            "Jupiter transiting across the Midheaven (10th cusp) expands public recognition, career opportunity, "
            "favorable mentorship, and institutional sponsorship within a tight orb."
        ),
        source_book="Western Transit Synthesis",
        source_reference="Angular Transits · Midheaven",
        confidence=0.90,
    ),
    # --- Tajika Varshaphal (3 rules) ---
    SeedRuleSpec(
        rule_code="varshaphal_muntha_house",
        system="varshaphal",
        domain="timing",
        title="Tajika Muntha House Placement in Annual Solar Return",
        condition_json={
            "chart": "varshaphal",
            "favorable_muntha": [1, 2, 5, 9, 10, 11],
            "sensitive": [6, 8, 12],
        },
        effect_text=(
            "In Tajika Varshaphal, the annual Muntha placed in 1, 2, 5, 9, 10, or 11 favors honor and expansion "
            "in that life arena, whereas 6, 8, or 12 calls for measured defense unless Muntha lord & Varshesh excel."
        ),
        source_book="Tajika Nilakanthi",
        source_reference="Varshatantra · Muntha Phala",
        confidence=0.93,
    ),
    SeedRuleSpec(
        rule_code="varshaphal_ithasala_yoga",
        system="varshaphal",
        domain="timing",
        title="Tajika Ithasala vs. Ishrafa Applying Aspect",
        condition_json={
            "tajika_yoga": "Ithasala",
            "requirement": "faster_planet_applying_within_orb",
        },
        effect_text=(
            "An applying Ithasala aspect (faster planet behind slower planet moving within combined Deeptamsha orb) "
            "between Lagnesh and Karyesha delivers concrete annual accomplishment, whereas separating Ishrafa lapses."
        ),
        source_book="Tajika Nilakanthi",
        source_reference="Shodasha Yogas · Ithasala",
        confidence=0.94,
    ),
    SeedRuleSpec(
        rule_code="varshaphal_varshesh_panchavargiya",
        system="varshaphal",
        domain="career",
        title="Varshesh (Year Lord) Strength via Panchavargiya Bala",
        condition_json={
            "metrics": "panchavargiya_bala",
            "candidates": [
                "muntha_lord",
                "birth_lagna_lord",
                "varsha_lagna_lord",
                "tri_rashi_pati",
                "din_ratri_pati",
            ],
        },
        effect_text=(
            "The Year Lord (Varshesh) selected from the five classical Tajika contenders holding highest "
            "Panchavargiya Bala (especially > 10 points) governs overall health, fortune, and support for the year."
        ),
        source_book="Tajika Nilakanthi",
        source_reference="Varsheshwara Nirnaya",
        confidence=0.92,
    ),
    # --- Prashna (1 rule) ---
    SeedRuleSpec(
        rule_code="prashna_moon_lagna_karya",
        system="prashna",
        domain="timing",
        title="Prashna Moon & Lagna Lord Applying Karyesha Contact",
        condition_json={
            "chart": "prashna",
            "condition": "moon_and_lagna_lord_applying_to_house_lord",
        },
        effect_text=(
            "In Vedic Prashna, an unafflicted waxing Moon or Prashna Lagna lord applying via Ithasala or Muthasila "
            "to the questioned house lord (Karyesha) indicates timely accomplishment of the querent's objective."
        ),
        source_book="Prashna Marga",
        source_reference="Ch. 14 · Yoga Judgement",
        confidence=0.91,
    ),
    # --- Remedies & Lal Kitab (2 rules) ---
    SeedRuleSpec(
        rule_code="remedies_gemstone_strict_safety",
        system="remedies",
        domain="remedies",
        title="Conservative Gemstone (Ratna) Safety Exclusions",
        condition_json={
            "exclude_gemstone_when": [
                "lord_of_6_8_12",
                "sits_in_6_8_12",
                "maraka",
                "badhaka",
                "debilitated",
                "functional_malefic",
            ]
        },
        effect_text=(
            "Never amplify a functional malefic, Maraka (2nd/7th), Badhaka, debilitated, or 6th/8th/12th-connected "
            "planet with physical gemstones (Ratnas); limit gemstone wear strictly to benefic Yogakaraka/Trikona "
            "protectors and rely on Mantra, Seva, and Daan for vulnerable grahas."
        ),
        source_book="TARAVYA Safe Remedy Standard",
        source_reference="Ethical Remedial Governance",
        confidence=0.98,
    ),
    SeedRuleSpec(
        rule_code="lal_kitab_daan_conduct_remedy",
        system="lal_kitab",
        domain="remedies",
        title="Lal Kitab Conduct & Symbolic Daan Balancing",
        condition_json={"remedy_type": ["daan", "conduct"], "target": "afflicted_karaka"},
        effect_text=(
            "When a graha suffers inimical placement or planetary warfare, non-invasive ethical conduct changes "
            "and targeted charity (Daan) of its significations release stagnation safely without altering natal strength."
        ),
        source_book="Lal Kitab Classical Framework",
        source_reference="Upaya Principles",
        confidence=0.88,
    ),
)


async def seed_starter_rules() -> int:
    """Embed and idempotently upsert all curated starter rules into PostgreSQL."""
    settings = get_settings()
    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(settings.gemini_timeout_seconds),
        follow_redirects=False,
    ) as http_client:
        embedding_provider = build_embedding_provider(settings, http_client=http_client)
        docs = [
            format_rule_for_embedding(
                system=spec.system,
                domain=spec.domain,
                title=spec.title,
                condition_json=spec.condition_json,
                effect_text=spec.effect_text,
                source_book=spec.source_book,
                source_reference=spec.source_reference,
            )
            for spec in STARTER_ASTRO_RULES
        ]
        vectors = await embedding_provider.embed_batch(docs, task_type="RETRIEVAL_DOCUMENT")

    now = datetime.now(UTC)
    async with session_factory() as session:
        repo = AstrologicalRuleRepository(session)
        for spec, vec in zip(STARTER_ASTRO_RULES, vectors, strict=True):
            await repo.upsert_by_rule_code(
                rule_code=spec.rule_code,
                system=spec.system,
                domain=spec.domain,
                title=spec.title,
                condition_json=spec.condition_json,
                effect_text=spec.effect_text,
                source_book=spec.source_book,
                source_reference=spec.source_reference,
                confidence=spec.confidence,
                status="approved",
                embedding=vec,
                embedding_model=embedding_provider.model_name,
                approved_at=now,
            )
        await session.commit()

    await engine.dispose()
    print(
        f"Seeded {len(STARTER_ASTRO_RULES)} approved rules using "
        f"embedding_model={embedding_provider.model_name} (dim={embedding_provider.dimension})."
    )
    return len(STARTER_ASTRO_RULES)


if __name__ == "__main__":
    asyncio.run(seed_starter_rules())
