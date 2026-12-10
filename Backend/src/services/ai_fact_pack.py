"""Deterministic Verified Chart Fact-Pack builder for Neuro-Symbolic Council grounding."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.timezone import DstAmbiguityPolicy
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION, canonical_rule_fingerprint
from src.astro_engine.jaimini.chart import compute_jaimini_chart
from src.astro_engine.jaimini.config import JaiminiConfig
from src.astro_engine.jaimini.karakas import CharaKarakaRole
from src.astro_engine.kp.chart import compute_kp_chart
from src.astro_engine.kp.config import KPConfig
from src.astro_engine.transits import compute_transit_snapshot
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.astro_engine.vedic.config import VedicConfig
from src.astro_engine.vedic.constants import SIGN_LORDS, Rashi, planet_aspects_rashi
from src.astro_engine.vedic.dashas import active_vimshottari_chain
from src.astro_engine.vedic.doshas import detect_neecha_bhanga_reasons, evaluate_doshas_for_chart
from src.astro_engine.vedic.prashna import compute_prashna_chart_from_utc
from src.astro_engine.vedic.remedies import evaluate_remedies_for_chart
from src.astro_engine.vedic.vargas import VargaDivision
from src.astro_engine.vedic.varshaphal import compute_varshaphal
from src.core.config import Settings
from src.core.exceptions import NotFoundError
from src.repositories.profile_repo import BirthProfileRepository

logger = logging.getLogger("taravya.ai.factpack")


def _rashi_title(rashi: Rashi) -> str:
    return rashi.name.title()


def _body_title(body: PlanetBody) -> str:
    return body.value.title()


def _build_fact_pack_sync(
    *,
    profile_id: UUID,
    profile_name: str,
    birth_date: Any,
    birth_time: Any,
    latitude: float,
    longitude: float,
    iana_timezone: str,
    dst_ambiguity_policy: str,
    target_utc: datetime,
    kp_horary_number: int | None,
    ephemeris: EphemerisEngine,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
) -> dict[str, Any]:
    """Assemble compact multi-system Verified Chart Fact-Pack purely from deterministic engines."""
    location = GeoLocation(latitude=latitude, longitude=longitude)
    dst_policy = DstAmbiguityPolicy(dst_ambiguity_policy)
    now_jd_ut = ephemeris.compute_julian_day_info(target_utc).jd_ut

    # 1. Single authoritative Parashari computation reused across Doshas, Remedies, Transits & Varshaphal.
    vedic_cfg = VedicConfig.parashari_reference(ayanamsa=ayanamsa, node_type=node_type)
    natal_vedic = compute_vedic_chart(
        local_date=birth_date,
        local_time=birth_time,
        location=location,
        config=vedic_cfg,
        engine=ephemeris,
        iana_timezone=iana_timezone,
        dst_ambiguity_policy=dst_policy,
        vimshottari_max_level=3,
    )
    d9 = natal_vedic.vargas[VargaDivision.D9]
    d10 = natal_vedic.vargas[VargaDivision.D10]
    chain = active_vimshottari_chain(natal_vedic.vimshottari, now_jd_ut)
    next_ad_block: dict[str, Any] | None = None
    if len(chain) >= 2:
        active_md = chain[0]
        active_ad = chain[1]
        md_subs = active_md.sub_periods
        for idx, sub in enumerate(md_subs):
            if sub is active_ad or (
                sub.lord == active_ad.lord and sub.start_utc == active_ad.start_utc
            ):
                if idx + 1 < len(md_subs):
                    nxt = md_subs[idx + 1]
                    next_ad_block = {
                        "lord": _body_title(nxt.lord),
                        "start_utc": nxt.start_utc.isoformat(),
                        "end_utc": nxt.end_utc.isoformat(),
                    }
                else:
                    for md_idx, md_item in enumerate(natal_vedic.vimshottari.mahadashas):
                        if md_item.lord == active_md.lord and md_idx + 1 < len(
                            natal_vedic.vimshottari.mahadashas
                        ):
                            next_md = natal_vedic.vimshottari.mahadashas[md_idx + 1]
                            if next_md.sub_periods:
                                nxt = next_md.sub_periods[0]
                                next_ad_block = {
                                    "lord": _body_title(nxt.lord),
                                    "start_utc": nxt.start_utc.isoformat(),
                                    "end_utc": nxt.end_utc.isoformat(),
                                }
                            break
                break

    active_dasha: dict[str, Any] = {
        "mahadasha": _body_title(chain[0].lord) if len(chain) >= 1 else "Unknown",
        "mahadasha_start_utc": chain[0].start_utc.isoformat() if len(chain) >= 1 else None,
        "mahadasha_end_utc": chain[0].end_utc.isoformat() if len(chain) >= 1 else None,
        "antardasha": _body_title(chain[1].lord) if len(chain) >= 2 else "Unknown",
        "antardasha_start_utc": chain[1].start_utc.isoformat() if len(chain) >= 2 else None,
        "antardasha_end_utc": chain[1].end_utc.isoformat() if len(chain) >= 2 else None,
        "pratyantardasha": _body_title(chain[2].lord) if len(chain) >= 3 else "Unknown",
        "pratyantardasha_start_utc": chain[2].start_utc.isoformat() if len(chain) >= 3 else None,
        "pratyantardasha_end_utc": chain[2].end_utc.isoformat() if len(chain) >= 3 else None,
        "next_antardasha": next_ad_block,
    }

    parashari_planets: dict[str, Any] = {}
    parashari_aspects: dict[str, Any] = {}
    for body, state in natal_vedic.planets.items():
        d9_pos = d9.planets.get(body)
        d10_pos = d10.planets.get(body)
        nb_reasons = detect_neecha_bhanga_reasons(
            body,
            lagna_rashi=natal_vedic.lagna_rashi,
            planet_states=natal_vedic.planets,
            dignities=natal_vedic.dignities,
        )
        sb = natal_vedic.shadbala.planets.get(body)
        planet_entry: dict[str, Any] = {
            "sign": _rashi_title(state.rashi),
            "whole_sign_house": state.whole_sign_house,
            "bhava_chalit_house": state.bhava_chalit_house,
            "degree_in_sign": round(state.degree_in_sign, 2),
            "nakshatra": state.nakshatra.name,
            "pada": state.pada,
            "is_retrograde": state.is_retrograde,
            "is_combust": state.is_combust,
            "dignity": natal_vedic.dignities[body].dignity.value,
            "d9_sign": _rashi_title(d9_pos.rashi) if d9_pos is not None else None,
            "d9_house": d9_pos.whole_sign_house if d9_pos is not None else None,
            "d10_sign": _rashi_title(d10_pos.rashi) if d10_pos is not None else None,
            "d10_house": d10_pos.whole_sign_house if d10_pos is not None else None,
            "is_vargottama": bool(d9_pos.is_vargottama) if d9_pos is not None else False,
            "neecha_bhanga": {
                "is_cancelled": bool(nb_reasons),
                "reasons": list(nb_reasons),
            },
        }
        if sb is not None:
            planet_entry["shadbala"] = {
                "total_rupas": round(sb.total_rupas, 2),
                "is_strong": bool(sb.meets_minimum),
            }
        parashari_planets[body.value] = planet_entry

        aspected_houses: list[int] = []
        for h_num in range(1, 13):
            h_rashi = Rashi(((natal_vedic.lagna_rashi.value - 1 + h_num - 1) % 12) + 1)
            if planet_aspects_rashi(body, state.rashi, h_rashi):
                aspected_houses.append(h_num)
        aspected_planets = [
            _body_title(target_body)
            for target_body, target_state in natal_vedic.planets.items()
            if target_body != body and planet_aspects_rashi(body, state.rashi, target_state.rashi)
        ]
        parashari_aspects[body.value] = {
            "houses": aspected_houses,
            "planets": aspected_planets,
        }

    houses_map: dict[str, list[str]] = {str(h): [] for h in range(1, 13)}
    for body, state in natal_vedic.planets.items():
        houses_map.setdefault(str(state.whole_sign_house), []).append(_body_title(body))
    parashari_houses: dict[str, Any] = {}
    for house_num in range(1, 13):
        house_rashi = Rashi(((natal_vedic.lagna_rashi.value - 1 + house_num - 1) % 12) + 1)
        parashari_houses[str(house_num)] = {
            "sign": _rashi_title(house_rashi),
            "lord": _body_title(SIGN_LORDS[house_rashi]),
            "occupants": houses_map[str(house_num)],
        }

    parashari_block: dict[str, Any] = {
        "lagna_rashi": _rashi_title(natal_vedic.lagna_rashi),
        "moon_rashi": _rashi_title(natal_vedic.planets[PlanetBody.MOON].rashi),
        "d9_lagna_rashi": _rashi_title(d9.lagna.rashi),
        "d10_lagna_rashi": _rashi_title(d10.lagna.rashi),
        "birth_panchang": {
            "vara": natal_vedic.panchang.vara.value.title(),
            "tithi": (
                f"{natal_vedic.panchang.tithi.paksha.value.title()} "
                f"{natal_vedic.panchang.tithi.name}"
            ),
            "nakshatra": (
                f"{natal_vedic.panchang.nakshatra.name} P{natal_vedic.panchang.nakshatra_pada}"
            ),
            "yoga": natal_vedic.panchang.yoga.name,
        },
        "houses": parashari_houses,
        "planets": parashari_planets,
        "aspects": parashari_aspects,
        "active_dasha": active_dasha,
        "key_yogas": [
            {
                "code": yoga.code,
                "name": yoga.name,
                "category": yoga.category,
                "is_benefic": yoga.is_benefic,
                "description": yoga.description,
            }
            for yoga in natal_vedic.yogas[:12]
        ],
        "ashtakavarga": {
            "sav_total": natal_vedic.ashtakavarga.sav_total,
            "sav_by_sign": {
                _rashi_title(Rashi(idx + 1)): val
                for idx, val in enumerate(natal_vedic.ashtakavarga.sav_by_sign)
            },
            "bav_totals": {
                body.value: bav.total_bindus
                for body, bav in natal_vedic.ashtakavarga.planet_bavs.items()
            },
        },
    }

    # 2. KP (Krishnamurti Paddhati) Chart + optional KP-249 Horary
    kp_cfg = KPConfig.kp_reference(ayanamsa=Ayanamsa.KRISHNAMURTI, node_type=node_type)
    kp_chart = compute_kp_chart(
        local_date=birth_date,
        local_time=birth_time,
        location=location,
        config=kp_cfg,
        engine=ephemeris,
        iana_timezone=iana_timezone,
        dst_ambiguity_policy=dst_policy,
    )
    kp_block: dict[str, Any] = {
        "ayanamsa": kp_cfg.ayanamsa.value,
        "cusp_sub_lords": {
            str(c.house_number): {
                "sign_lord": _body_title(c.lords.sign_lord),
                "star_lord": _body_title(c.lords.star_lord),
                "sub_lord": _body_title(c.lords.sub_lord),
            }
            for c in kp_chart.cusps
        },
        "planet_sub_lords": {
            body.value: {
                "house": pl.house,
                "star_lord": _body_title(pl.lords.star_lord),
                "sub_lord": _body_title(pl.lords.sub_lord),
            }
            for body, pl in kp_chart.planets.items()
        },
        "house_significators": {
            str(h): [_body_title(b) for b in hs.all_significators]
            for h, hs in kp_chart.significators.by_house.items()
        },
        "house_significator_tiers": {
            str(h): {
                "cusp_lord": _body_title(hs.cusp_lord),
                "occupants": [_body_title(b) for b in hs.occupants],
                "level_a": [_body_title(b) for b in hs.level_a],
                "level_b": [_body_title(b) for b in hs.level_b],
                "level_c": [_body_title(b) for b in hs.level_c],
                "level_d": [_body_title(b) for b in hs.level_d],
            }
            for h, hs in kp_chart.significators.by_house.items()
        },
    }

    prashna_block: dict[str, Any] | None = None
    if kp_horary_number is not None:
        now_local = target_utc.astimezone(natal_vedic.localized_birth.utc_datetime.tzinfo or UTC)
        prashna_res = compute_prashna_chart_from_utc(
            utc_dt=target_utc,
            localized_query=natal_vedic.localized_birth,
            location=location,
            engine=ephemeris,
            ayanamsa=ayanamsa,
            node_type=node_type,
            kp_horary_number=kp_horary_number,
        )
        _ = now_local
        horary_ctx = prashna_res.kp_horary
        prashna_block = {
            "kp_horary_number": kp_horary_number,
            "vedic_prashna_lagna": _rashi_title(prashna_res.vedic_lagna_rashi),
            "horary_asc_sub_lord": (
                _body_title(horary_ctx.horary_entry.sub_lord) if horary_ctx is not None else None
            ),
            "horary_cusp_sub_lords": (
                {
                    str(c.house_number): {
                        "star_lord": _body_title(c.lords.star_lord),
                        "sub_lord": _body_title(c.lords.sub_lord),
                    }
                    for c in horary_ctx.cusps
                }
                if horary_ctx is not None
                else {}
            ),
            "ruling_planets": (
                {
                    "day_lord": _body_title(horary_ctx.ruling_planets.day_lord),
                    "moon_star_lord": _body_title(horary_ctx.ruling_planets.moon_lords.star_lord),
                    "moon_sign_lord": _body_title(horary_ctx.ruling_planets.moon_lords.sign_lord),
                    "lagna_star_lord": _body_title(horary_ctx.ruling_planets.lagna_lords.star_lord),
                    "lagna_sign_lord": _body_title(horary_ctx.ruling_planets.lagna_lords.sign_lord),
                }
                if horary_ctx is not None
                else {}
            ),
        }

    # 3. Jaimini Sutras Chart
    jaimini_cfg = JaiminiConfig.kn_rao_reference(ayanamsa=ayanamsa, node_type=node_type)
    jaimini_chart = compute_jaimini_chart(
        local_date=birth_date,
        local_time=birth_time,
        location=location,
        config=jaimini_cfg,
        engine=ephemeris,
        iana_timezone=iana_timezone,
        dst_ambiguity_policy=dst_policy,
        include_antardasha=True,
    )
    active_chara_md = next(
        (
            p
            for p in jaimini_chart.chara_dasha.mahadashas
            if p.start_jd_ut <= now_jd_ut < p.end_jd_ut
        ),
        jaimini_chart.chara_dasha.mahadashas[0] if jaimini_chart.chara_dasha.mahadashas else None,
    )
    active_chara_ad = (
        next(
            (p for p in active_chara_md.sub_periods if p.start_jd_ut <= now_jd_ut < p.end_jd_ut),
            None,
        )
        if active_chara_md is not None
        else None
    )
    by_role = jaimini_chart.chara_karakas.by_role
    ak_body = jaimini_chart.chara_karakas.atmakaraka
    amk_body = by_role[CharaKarakaRole.AMK].body if CharaKarakaRole.AMK in by_role else None
    dk_body = by_role[CharaKarakaRole.DK].body if CharaKarakaRole.DK in by_role else None
    key_jaimini_rashis: list[Rashi] = []
    for candidate_rashi in (
        jaimini_chart.planet_rashis.get(ak_body),
        jaimini_chart.planet_rashis.get(amk_body) if amk_body is not None else None,
        jaimini_chart.planet_rashis.get(dk_body) if dk_body is not None else None,
        jaimini_chart.chara_karakas.karakamsha_rashi,
        jaimini_chart.arudha_padas.arudha_lagna.pada_rashi,
        jaimini_chart.arudha_padas.upapada_lagna.pada_rashi,
    ):
        if candidate_rashi is not None and candidate_rashi not in key_jaimini_rashis:
            key_jaimini_rashis.append(candidate_rashi)

    jaimini_block: dict[str, Any] = {
        "atmakaraka": _body_title(ak_body),
        "amatyakaraka": _body_title(amk_body) if amk_body is not None else None,
        "darakaraka": _body_title(dk_body) if dk_body is not None else None,
        "karakamsha_rashi": _rashi_title(jaimini_chart.chara_karakas.karakamsha_rashi),
        "arudha_lagna_rashi": _rashi_title(jaimini_chart.arudha_padas.arudha_lagna.pada_rashi),
        "upapada_lagna_rashi": _rashi_title(jaimini_chart.arudha_padas.upapada_lagna.pada_rashi),
        "rashi_aspects": {
            _rashi_title(r_src): [
                _rashi_title(r_tgt) for r_tgt in jaimini_chart.rashi_drishti.get(r_src, ())
            ]
            for r_src in key_jaimini_rashis
        },
        "active_chara_dasha": {
            "mahadasha_rashi": (
                _rashi_title(active_chara_md.rashi) if active_chara_md is not None else None
            ),
            "mahadasha_end_utc": (
                active_chara_md.end_utc.isoformat() if active_chara_md is not None else None
            ),
            "antardasha_rashi": (
                _rashi_title(active_chara_ad.rashi) if active_chara_ad is not None else None
            ),
            "antardasha_end_utc": (
                active_chara_ad.end_utc.isoformat() if active_chara_ad is not None else None
            ),
        },
    }

    # 4. Live Gochar Transits
    transit = compute_transit_snapshot(
        natal_chart=natal_vedic,
        transit_utc=target_utc,
        transit_location=location,
        ayanamsa=ayanamsa,
        node_type=node_type,
        engine=ephemeris,
        include_western_aspects=False,
    )
    gochar_block: dict[str, Any] = {
        "transit_utc": transit.transit_utc.isoformat(),
        "sade_sati": {
            "is_active": transit.sade_sati.is_active,
            "phase": transit.sade_sati.phase,
            "saturn_house_from_moon": transit.sade_sati.saturn_house_from_moon,
        },
        "dhaiya": {
            "is_active": transit.dhaiya.is_active,
            "dhaiya_type": transit.dhaiya.dhaiya_type,
            "saturn_house_from_moon": transit.dhaiya.saturn_house_from_moon,
        },
        "tarabala": {
            "tara_name": transit.tarabala.tara_name,
            "is_favorable": transit.tarabala.is_favorable,
        },
        "chandrabala": {
            "house_from_natal_moon": transit.chandrabala.house_from_natal_moon,
            "is_favorable": transit.chandrabala.is_favorable,
        },
        "transiting_planets": {
            body.value: {
                "sign": _rashi_title(pt.rashi),
                "house_from_moon": pt.house_from_natal_moon,
                "house_from_lagna": pt.house_from_natal_lagna,
                "net_favorable": pt.net_favorable_from_moon,
                "is_vedha_obstructed": pt.is_vedha_obstructed,
                "is_vipareeta_vedha": pt.is_vipareeta_vedha,
                "natal_bav_bindus": pt.natal_bav_bindus,
                "kakshya_lord": pt.kakshya_lord,
                "kakshya_bindu": pt.kakshya_bindu,
            }
            for body, pt in transit.planets.items()
        },
    }

    # 5. Active Tajika Varshaphal Year
    birth_year = natal_vedic.localized_birth.utc_datetime.year
    candidate_year = max(birth_year, target_utc.year)
    varsha = compute_varshaphal(
        natal_chart=natal_vedic,
        varsha_year=candidate_year,
        engine=ephemeris,
        varsha_location=location,
        varsha_iana_timezone=iana_timezone,
        ayanamsa=ayanamsa,
        node_type=node_type,
    )
    if target_utc < varsha.solar_return_utc and candidate_year > birth_year:
        varsha = compute_varshaphal(
            natal_chart=natal_vedic,
            varsha_year=candidate_year - 1,
            engine=ephemeris,
            varsha_location=location,
            varsha_iana_timezone=iana_timezone,
            ayanamsa=ayanamsa,
            node_type=node_type,
        )

    active_mudda = next(
        (m for m in varsha.mudda_dasha if m.start_jd_ut <= now_jd_ut < m.end_jd_ut),
        varsha.mudda_dasha[0] if varsha.mudda_dasha else None,
    )
    varshaphal_block: dict[str, Any] = {
        "varsha_year": varsha.varsha_year,
        "varsha_lagna_rashi": _rashi_title(varsha.varsha_lagna_rashi),
        "muntha_rashi": _rashi_title(varsha.muntha_rashi),
        "muntha_house": varsha.muntha_house_from_varsha_lagna,
        "varsheshwar": _body_title(varsha.panchadhikari.varsheshwar),
        "varsheshwar_biswas": round(varsha.panchadhikari.varsheshwar_biswas, 2),
        "selection_reason": varsha.panchadhikari.selection_reason,
        "active_mudda_dasha": {
            "lord": _body_title(active_mudda.lord) if active_mudda is not None else None,
            "end_utc": active_mudda.end_utc.isoformat() if active_mudda is not None else None,
        },
    }

    # 6. Doshas, Vulnerabilities & Strict Safe Remedy Matrix
    doshas = evaluate_doshas_for_chart(natal_vedic)
    remedies = evaluate_remedies_for_chart(natal_vedic)
    dosha_list = [
        doshas.kaal_sarp,
        doshas.pitru,
        doshas.shrapit,
        doshas.guru_chandal,
        doshas.kemadruma,
    ]
    manglik = natal_vedic.manglik
    manglik_triggers: list[str] = []
    if manglik.is_manglik_from_lagna:
        manglik_triggers.append(f"Mars in H{manglik.mars_house_from_lagna} from Lagna")
    if manglik.is_manglik_from_moon and manglik.mars_house_from_moon is not None:
        manglik_triggers.append(f"Mars in H{manglik.mars_house_from_moon} from Moon")
    if manglik.is_manglik_from_venus and manglik.mars_house_from_venus is not None:
        manglik_triggers.append(f"Mars in H{manglik.mars_house_from_venus} from Venus")

    doshas_remedies_block: dict[str, Any] = {
        "doshas": [
            *[
                {
                    "code": d.code,
                    "name": d.name,
                    "is_present": d.is_present,
                    "is_effective": d.is_effective,
                    "severity": d.severity,
                    "triggers": list(d.triggers),
                    "cancellation_reasons": list(d.cancellation_reasons),
                }
                for d in dosha_list
            ],
            {
                "code": "manglik",
                "name": "Manglik Dosha",
                "is_present": manglik.is_manglik_raw,
                "is_effective": manglik.is_manglik_effective,
                "severity": (
                    "none"
                    if not manglik.is_manglik_raw
                    else ("full" if manglik.is_manglik_effective else "partial")
                ),
                "triggers": manglik_triggers,
                "cancellation_reasons": list(manglik.cancellation_reasons),
            },
        ],
        "vulnerabilities": {
            "64th_navamsha_lagna": {
                "rashi": _rashi_title(doshas.vulnerability_64th_navamsha_lagna.rashi),
                "lord": _body_title(doshas.vulnerability_64th_navamsha_lagna.lord),
            },
            "64th_navamsha_moon": {
                "rashi": _rashi_title(doshas.vulnerability_64th_navamsha_moon.rashi),
                "lord": _body_title(doshas.vulnerability_64th_navamsha_moon.lord),
            },
            "22nd_drekkana_lagna": {
                "rashi": _rashi_title(doshas.vulnerability_22nd_drekkana_lagna.rashi),
                "lord": _body_title(doshas.vulnerability_22nd_drekkana_lagna.lord),
            },
            "22nd_drekkana_moon": {
                "rashi": _rashi_title(doshas.vulnerability_22nd_drekkana_moon.rashi),
                "lord": _body_title(doshas.vulnerability_22nd_drekkana_moon.lord),
            },
        },
        "remedies": {
            "badhaka_house": remedies.badhaka_house,
            "badhaka_lord": _body_title(remedies.badhaka_lord),
            "trikona_gemstones": [
                {
                    "slot": g.slot,
                    "house_ruled": g.house_ruled,
                    "planet": _body_title(g.planet),
                    "gemstone_name": g.gemstone_name,
                    "is_safe_to_recommend": g.is_safe_to_recommend,
                    "exclusion_reasons": list(g.exclusion_reasons),
                    "recommended_alternative": g.recommended_alternative,
                }
                for g in remedies.trikona_gemstones
            ],
            "planet_remedies": {
                body.value: {
                    "planet": _body_title(body),
                    "functional_role": rem.functional_role,
                    "gemstone_name": rem.gemstone_name,
                    "is_gemstone_safe": rem.is_gemstone_safe,
                    "exclusion_reasons": list(rem.exclusion_reasons),
                    "remedy_mode": rem.remedy_mode,
                    "mantra": rem.mantra,
                    "daan_item": rem.daan_item,
                    "prescribed_day": rem.prescribed_day,
                }
                for body, rem in remedies.planet_remedies.items()
            },
        },
    }

    pack: dict[str, Any] = {
        "engine_version": ENGINE_VERSION,
        "profile_id": str(profile_id),
        "profile_name": profile_name,
        "ayanamsa": ayanamsa.value,
        "generated_utc": target_utc.isoformat(),
        "parashari": parashari_block,
        "kp": kp_block,
        "jaimini": jaimini_block,
        "gochar": gochar_block,
        "varshaphal": varshaphal_block,
        "doshas_and_remedies": doshas_remedies_block,
    }
    if prashna_block is not None:
        pack["prashna"] = prashna_block
    return pack


def attach_muhurta_context(
    fact_pack: dict[str, Any],
    muhurta_context: dict[str, Any] | None,
) -> dict[str, Any]:
    """Attach a bounded, sanitized Sumuhurtam payload post-cache without mutating natal cache."""
    if not muhurta_context or not isinstance(muhurta_context, dict):
        return fact_pack
    sanitized: dict[str, Any] = {
        "event_type": str(muhurta_context.get("event_type") or "general_auspicious").strip()[:64],
        "auspicious_highlights": [
            str(item).strip()[:160]
            for item in (muhurta_context.get("auspicious_highlights") or [])[:8]
            if str(item).strip()
        ],
        "avoid_reasons_plain": [
            str(item).strip()[:240]
            for item in (muhurta_context.get("avoid_reasons_plain") or [])[:6]
            if str(item).strip()
        ],
    }
    for str_key, limit in (
        ("window_start_local", 64),
        ("window_end_local", 64),
        ("priest_tier", 16),
        ("date_verdict", 16),
        ("muhurta_lagna", 64),
        ("location_name", 120),
        ("methodology_stamp", 160),
    ):
        raw_val = muhurta_context.get(str_key)
        if raw_val is not None and str(raw_val).strip():
            sanitized[str_key] = str(raw_val).strip()[:limit]
    return {**fact_pack, "muhurta": sanitized}


class AiFactPackBuilder:
    """Builds and caches owner-scoped Verified Chart Fact-Packs for AI Council execution."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        redis: Redis | None,
        ephemeris: EphemerisEngine,
        settings: Settings,
        compute_semaphore: asyncio.Semaphore | None = None,
    ) -> None:
        self._session = session
        self._redis = redis
        self._ephemeris = ephemeris
        self._settings = settings
        self._profile_repo = BirthProfileRepository(session)
        self._semaphore = compute_semaphore or asyncio.Semaphore(
            settings.astro_compute_max_concurrency
        )

    async def _safe_redis_get(self, key: str) -> dict[str, Any] | None:
        if self._redis is None:
            return None
        try:
            raw = await self._redis.get(key)
        except RedisError as exc:
            logger.warning("Redis fact-pack GET failed cleanly: %s", exc)
            return None
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None

    async def _safe_redis_set(self, key: str, value: dict[str, Any]) -> None:
        if self._redis is None:
            return
        try:
            await self._redis.set(
                key,
                json.dumps(value, separators=(",", ":")),
                ex=min(self._settings.chart_cache_ttl_seconds, 900),
            )
        except RedisError as exc:
            logger.warning("Redis fact-pack SET failed cleanly: %s", exc)

    async def build(
        self,
        *,
        profile_id: UUID,
        owner_user_id: UUID,
        target_utc: datetime | None = None,
        kp_horary_number: int | None = None,
        ayanamsa: Ayanamsa = Ayanamsa.LAHIRI,
        node_type: NodeType = NodeType.MEAN,
        muhurta_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Verify profile ownership (404 IDOR check) and assemble deterministic Fact-Pack."""
        profile = await self._profile_repo.get_by_id(
            profile_id,
            owner_user_id=owner_user_id,
        )
        if profile is None:
            raise NotFoundError(
                f"Birth profile {profile_id} was not found",
                code="PROFILE_NOT_FOUND",
                details={"profile_id": str(profile_id)},
            )

        eff_utc = (target_utc or datetime.now(UTC)).replace(second=0, microsecond=0)
        if eff_utc.tzinfo is None:
            eff_utc = eff_utc.replace(tzinfo=UTC)

        fp = canonical_rule_fingerprint(
            "ai_fact_pack",
            {
                "profile_id": str(profile.id),
                "bucket_utc": eff_utc.isoformat(),
                "kp_num": kp_horary_number or 0,
                "aya": ayanamsa.value,
                "node": node_type.value,
            },
        )
        digest = hashlib.sha256(fp.encode()).hexdigest()[:24]
        cache_key = f"taravya:ai:factpack:v2:{ENGINE_VERSION}:{digest}"
        cached = await self._safe_redis_get(cache_key)
        if cached is not None:
            return attach_muhurta_context(cached, muhurta_context)

        async with self._semaphore:
            pack = await asyncio.to_thread(
                _build_fact_pack_sync,
                profile_id=profile.id,
                profile_name=profile.name,
                birth_date=profile.birth_date,
                birth_time=profile.birth_time,
                latitude=profile.latitude,
                longitude=profile.longitude,
                iana_timezone=profile.iana_timezone,
                dst_ambiguity_policy=profile.dst_ambiguity_policy,
                target_utc=eff_utc,
                kp_horary_number=kp_horary_number,
                ephemeris=self._ephemeris,
                ayanamsa=ayanamsa,
                node_type=node_type,
            )

        await self._safe_redis_set(cache_key, pack)
        return attach_muhurta_context(pack, muhurta_context)
