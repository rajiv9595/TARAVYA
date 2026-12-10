"""Structured Jyotisha Rule-Card schema, provenance guard, and FactPack RAG signal helpers."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.models.ai_knowledge import ASTRO_DOMAINS, ASTRO_SYSTEMS

RuleSystemLiteral = Literal[
    "vedic",
    "kp",
    "western",
    "lal_kitab",
    "varshaphal",
    "prashna",
    "remedies",
    "general",
]

RuleSubSystemLiteral = Literal[
    "parashari",
    "jaimini",
    "gochar",
    "varshaphal",
    "kp",
    "muhurta",
    "dosha",
    "remedies",
    "western",
    "prashna",
    "lal_kitab",
]

RuleDomainLiteral = Literal[
    "career",
    "relationships",
    "health",
    "wealth",
    "spirituality",
    "timing",
    "remedies",
    "dosha",
    "general",
]

ProvenanceStatusLiteral = Literal[
    "verified_text",
    "classical_principle",
    "regional_convention",
]

VALID_SUB_SYSTEMS: Final[tuple[str, ...]] = (
    "parashari",
    "jaimini",
    "gochar",
    "varshaphal",
    "kp",
    "muhurta",
    "dosha",
    "remedies",
    "western",
    "prashna",
    "lal_kitab",
)

LEGACY_STARTER_RULE_CODES: Final[tuple[str, ...]] = (
    "vedic_gaja_kesari_yoga",
    "vedic_ruchaka_mahapurusha",
    "vedic_bhadra_mahapurusha",
    "vedic_hamsa_mahapurusha",
    "vedic_malavya_mahapurusha",
    "vedic_sasa_mahapurusha",
    "vedic_budhaditya_yoga",
    "vedic_dharma_karmadhipati",
    "vedic_dhana_2_11_lords",
    "vedic_viparita_raja_yoga",
    "vedic_neecha_bhanga_raja_yoga",
    "vedic_chandra_mangala_yoga",
    "vedic_kalatra_7th_lord_harmony",
    "vedic_navamsha_vargottama",
    "vedic_shadbala_digbala_strength",
    "vedic_sade_sati_ashtakavarga_modulation",
    "vedic_gochar_vedha_obstruction",
    "vedic_vimshottari_md_ad_relationship",
    "dosha_kaal_sarp_hemming_cancellations",
    "dosha_kemadruma_cancellation",
    "dosha_guru_chandal_discernment",
    "dosha_shrapit_saturn_rahu",
    "dosha_pitru_sun_node_saturn",
    "dosha_khara_64navamsha_22drekkana",
    "kp_10th_sublord_vocation",
    "kp_7th_sublord_marriage",
    "kp_249_horary_ruling_planets",
    "kp_11th_sublord_fulfillment",
    "western_saturn_return",
    "western_grand_trine",
    "western_t_square_apex",
    "western_jupiter_mc_transit",
    "varshaphal_muntha_house",
    "varshaphal_ithasala_yoga",
    "varshaphal_varshesh_panchavargiya",
    "prashna_moon_lagna_karya",
    "remedies_gemstone_strict_safety",
    "lal_kitab_daan_conduct_remedy",
)

# Catches unverified chapter/verse/reader strings whenever provenance != verified_text.
_UNVERIFIED_CITATION_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:\bCh\.|\bChapter\b|\bVerse\b|\bShloka\b|\bReader\b|\bKanda\s+\d+)",
    re.IGNORECASE,
)

_ALARMIST_PHRASE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:inevitable\s+disaster|doomed|cursed\s+forever|guaranteed\s+divorce|fatal\s+destiny)\b",
    re.IGNORECASE,
)

_STOPWORDS: Final[frozenset[str]] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "into",
        "that",
        "this",
        "when",
        "true",
        "false",
        "none",
        "both",
        "more",
        "also",
        "over",
        "only",
    }
)


class RuleProvenance(BaseModel):
    """Honest textual provenance metadata prohibiting fabricated chapter/verse claims."""

    model_config = ConfigDict(extra="forbid")

    status: ProvenanceStatusLiteral = "classical_principle"
    tradition: str = Field(min_length=3, max_length=140)
    source_book: str = Field(min_length=2, max_length=180)
    source_reference: str = Field(min_length=2, max_length=180)

    @model_validator(mode="after")
    def _enforce_honest_citation(self) -> RuleProvenance:
        if self.status != "verified_text" and _UNVERIFIED_CITATION_RE.search(self.source_reference):
            raise ValueError(
                f"Unverified source_reference {self.source_reference!r} must not contain "
                "Ch./Chapter/Verse/Shloka/Reader numbers unless provenance.status == 'verified_text'."
            )
        return self


class RemedyOrGuidance(BaseModel):
    """Non-alarmist classical guidance and gemstone safety guardrails."""

    model_config = ConfigDict(extra="forbid")

    tone: Literal["non_alarmist"] = "non_alarmist"
    guidance: str = Field(min_length=12, max_length=600)
    safe_practices: list[str] = Field(default_factory=list, max_length=8)
    gemstone_guardrail: str = Field(default="", max_length=400)

    @model_validator(mode="after")
    def _enforce_non_alarmist(self) -> RemedyOrGuidance:
        if _ALARMIST_PHRASE_RE.search(self.guidance):
            raise ValueError("Guidance must remain non-alarmist and constructive.")
        return self


class RuleCard(BaseModel):
    """Canonical structured Jyotisha Rule Card stored in ``Backend/data/kb/*.json``."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=3, max_length=96, pattern=r"^[a-z0-9_]+$")
    system: RuleSystemLiteral
    sub_system: RuleSubSystemLiteral
    domain: RuleDomainLiteral
    topic_tags: list[str] = Field(default_factory=list, max_length=12)
    title: str = Field(min_length=4, max_length=240)
    triggers: dict[str, Any] = Field(default_factory=dict)
    classical_synthesis: str = Field(min_length=20, max_length=2500)
    cancellations: list[str] = Field(default_factory=list, max_length=10)
    conflict_notes: str = Field(default="", max_length=600)
    remedy_or_guidance: RemedyOrGuidance
    provenance: RuleProvenance
    confidence: float = Field(ge=0.5, le=1.0)

    @model_validator(mode="after")
    def _validate_card_invariants(self) -> RuleCard:
        if self.system not in ASTRO_SYSTEMS:
            raise ValueError(f"Unsupported rule system: {self.system!r}")
        if self.domain not in ASTRO_DOMAINS:
            raise ValueError(f"Unsupported rule domain: {self.domain!r}")
        if not self.triggers:
            raise ValueError(f"RuleCard {self.id!r} must define non-empty triggers.")
        if _ALARMIST_PHRASE_RE.search(self.classical_synthesis):
            raise ValueError(f"RuleCard {self.id!r} contains alarmist phrasing.")

        is_dosha = (
            self.domain == "dosha"
            or self.sub_system == "dosha"
            or "manglik" in self.topic_tags
            or self.id.startswith("dosha_")
        )
        if is_dosha:
            clean_cancels = [c.strip() for c in self.cancellations if c and c.strip()]
            if not clean_cancels:
                raise ValueError(
                    f"Dosha RuleCard {self.id!r} must specify >= 1 non-empty cancellation/mitigation."
                )
            if not self.remedy_or_guidance.safe_practices:
                raise ValueError(
                    f"Dosha RuleCard {self.id!r} must include safe_practices in remedy_or_guidance."
                )
        return self


def has_unverified_citation_marker(text: str) -> bool:
    """Return True if text includes numbered chapter/verse/reader markers."""
    return bool(_UNVERIFIED_CITATION_RE.search(text or ""))


def sanitize_unverified_reference(raw_ref: str, *, default_label: str) -> str:
    """Strip unverified chapter/verse/reader citations when provenance is not verified_text."""
    cleaned = " ".join((raw_ref or "").split()).strip()
    if not cleaned or has_unverified_citation_marker(cleaned):
        return default_label[:180]
    return cleaned[:180]


def rule_card_to_condition_json(card: RuleCard) -> dict[str, Any]:
    """Serialize structured RuleCard metadata cleanly into ``AstrologicalRule.condition_json``."""
    return {
        "triggers": dict(card.triggers),
        "sub_system": card.sub_system,
        "topic_tags": list(card.topic_tags),
        "cancellations": list(card.cancellations),
        "conflict_notes": card.conflict_notes,
        "remedy_or_guidance": card.remedy_or_guidance.model_dump(),
        "provenance": {
            "status": card.provenance.status,
            "tradition": card.provenance.tradition,
        },
    }


def extract_structured_rule_metadata(condition_json: Mapping[str, Any] | None) -> dict[str, Any]:
    """Extract normalized structured RuleCard fields from persisted ``condition_json``."""
    cond = dict(condition_json or {})
    triggers = cond.get("triggers")
    if not isinstance(triggers, dict):
        # Legacy flat condition_json fallback
        reserved = {
            "sub_system",
            "topic_tags",
            "cancellations",
            "conflict_notes",
            "remedy_or_guidance",
            "provenance",
        }
        triggers = {k: v for k, v in cond.items() if k not in reserved}

    raw_cancellations = cond.get("cancellations")
    cancellations = (
        [str(c).strip() for c in raw_cancellations if str(c).strip()]
        if isinstance(raw_cancellations, list)
        else []
    )
    raw_tags = cond.get("topic_tags")
    topic_tags = (
        [str(t).strip().lower() for t in raw_tags if str(t).strip()]
        if isinstance(raw_tags, list)
        else []
    )
    remedy = cond.get("remedy_or_guidance")
    remedy_dict = dict(remedy) if isinstance(remedy, Mapping) else {}
    prov = cond.get("provenance")
    prov_dict = dict(prov) if isinstance(prov, Mapping) else {}

    return {
        "sub_system": str(cond.get("sub_system") or "").strip().lower(),
        "topic_tags": topic_tags,
        "triggers": triggers,
        "cancellations": cancellations,
        "conflict_notes": str(cond.get("conflict_notes") or "").strip(),
        "remedy_or_guidance": remedy_dict,
        "provenance": prov_dict,
    }


def _flatten_json_tokens(value: Any) -> set[str]:
    tokens: set[str] = set()
    if isinstance(value, Mapping):
        for k, v in value.items():
            tokens.update(_tokenize_text(str(k)))
            tokens.update(_flatten_json_tokens(v))
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            tokens.update(_flatten_json_tokens(item))
    elif value is not None:
        tokens.update(_tokenize_text(str(value)))
    return tokens


def _tokenize_text(text: str) -> set[str]:
    raw_tokens = re.findall(r"[a-z0-9_]{2,}", text.lower())
    out: set[str] = set()
    for tok in raw_tokens:
        if tok in _STOPWORDS:
            continue
        out.add(tok)
        if "_" in tok:
            for part in tok.split("_"):
                if len(part) >= 2 and part not in _STOPWORDS:
                    out.add(part)
    return out


def compute_rule_metadata_boost(
    *,
    condition_json: Mapping[str, Any] | None,
    system: str,
    domain: str,
    signal_tokens: Iterable[str],
    max_boost: float = 0.0012,
) -> float:
    """Compute a subtle bounded post-RRF tie-breaking boost from structured trigger overlap.

    Keeps semantic/colloquial RRF ranking dominant (typical dual-leg RRF ~0.032) while
    nudging rules matching active FactPack placements/cancellations without degrading Bucket B.
    """
    query_toks = {t.strip().lower() for t in signal_tokens if t and len(t.strip()) >= 2}
    if not query_toks:
        return 0.0

    meta = extract_structured_rule_metadata(condition_json)
    rule_toks: set[str] = set()
    if meta["sub_system"]:
        rule_toks.update(_tokenize_text(meta["sub_system"]))
    for tag in meta["topic_tags"]:
        rule_toks.update(_tokenize_text(tag))
    rule_toks.update(_flatten_json_tokens(meta["triggers"]))
    if meta["cancellations"]:
        for item in meta["cancellations"]:
            rule_toks.update(_tokenize_text(item))
    rule_toks.update(_tokenize_text(system))
    rule_toks.update(_tokenize_text(domain))

    overlap = len(query_toks & rule_toks)
    if overlap <= 0:
        return 0.0
    # Logarithmic saturation capped strictly at max_boost (default 0.0012)
    raw = min(max_boost, 0.00025 * overlap)
    return round(raw, 6)


def _add_tokens(bucket: list[str], seen: set[str], *terms: str) -> None:
    for term in terms:
        clean = " ".join(str(term or "").split()).strip()
        if not clean:
            continue
        low = clean.lower()
        if low in seen:
            continue
        seen.add(low)
        bucket.append(clean)


def _as_map(val: Any) -> Mapping[str, Any]:
    return val if isinstance(val, Mapping) else {}


def _as_list(val: Any) -> list[Any]:
    return val if isinstance(val, list) else []


def build_fact_pack_rag_query(
    *,
    user_message: str,
    domain: str,
    fact_pack: Mapping[str, Any] | None,
    max_chars: int = 800,
) -> tuple[str, list[str]]:
    """Build a bounded FactPack-enriched RAG query and structured signal tokens.

    Pulls active AI-1 deterministic signals (D-9/D-10, Neecha Bhanga, Shadbala, aspects,
    Dosha cancellations, Jaimini AK/AmK/DK/UL/Rashi Drishti, KP sub-lords/significators,
    Gochar Sade Sati/Vedha/Double Transit, and Muhurta keywords) prioritized by domain.
    """
    pack = dict(fact_pack or {})
    parashari = _as_map(pack.get("parashari"))
    kp = _as_map(pack.get("kp"))
    jaimini = _as_map(pack.get("jaimini"))
    gochar = _as_map(pack.get("gochar"))
    varshaphal = _as_map(pack.get("varshaphal"))
    dosha_root = _as_map(pack.get("doshas_and_remedies"))

    msg_clean = " ".join((user_message or "").split()).strip()
    msg_low = msg_clean.lower()

    terms: list[str] = []
    seen: set[str] = set()

    # 1. Active Dasha & Chart Baseline
    dasha = _as_map(parashari.get("active_dasha"))
    md = str(dasha.get("mahadasha") or "").strip()
    ad = str(dasha.get("antardasha") or "").strip()
    pd = str(dasha.get("pratyantardasha") or "").strip()
    nxt_ad = str(_as_map(dasha.get("next_antardasha")).get("lord") or "").strip()
    _add_tokens(terms, seen, domain, md, ad, pd, nxt_ad)

    lagna = str(parashari.get("lagna_rashi") or "").strip()
    moon_rashi = str(parashari.get("moon_rashi") or "").strip()
    if lagna:
        _add_tokens(terms, seen, lagna)
    if moon_rashi:
        _add_tokens(terms, seen, moon_rashi)

    # 2. Yogas, Neecha Bhanga, Varga & Shadbala Highlights
    for yoga in _as_list(parashari.get("key_yogas"))[:4]:
        y_map = _as_map(yoga)
        y_name = str(y_map.get("name") or y_map.get("code") or "").strip()
        if y_name:
            _add_tokens(terms, seen, y_name)

    planets = _as_map(parashari.get("planets"))
    for p_name, p_val in planets.items():
        p_data = _as_map(p_val)
        if not p_data:
            continue
        nb = _as_map(p_data.get("neecha_bhanga"))
        if nb.get("is_cancelled") is True:
            _add_tokens(terms, seen, f"{p_name} neecha bhanga cancellation")
        elif str(p_data.get("dignity") or "").lower() == "debilitated":
            _add_tokens(terms, seen, f"{p_name} debilitated")
        if p_data.get("is_vargottama") is True:
            _add_tokens(terms, seen, f"{p_name} vargottama d9")
        sb = _as_map(p_data.get("shadbala"))
        if sb.get("is_strong") is True and p_name.lower() in {md.lower(), ad.lower()}:
            _add_tokens(terms, seen, f"{p_name} shadbala")

    # Domain-targeted D-9 / D-10 / Education / Aspects / KP / Jaimini cues
    is_career = domain == "career" or any(
        w in msg_low
        for w in (
            "career",
            "job",
            "work",
            "promotion",
            "business",
            "education",
            "study",
            "degree",
        )
    )
    is_marriage = domain in ("marriage", "relationships") or any(
        w in msg_low for w in ("marriage", "spouse", "wife", "husband", "partner", "wedding")
    )
    is_finance = domain in ("finance", "wealth") or any(
        w in msg_low for w in ("wealth", "money", "finance", "salary", "debt", "income")
    )
    is_health = domain == "health" or any(
        w in msg_low for w in ("health", "surgery", "illness", "hospital", "medical")
    )
    is_muhurta = any(
        w in msg_low
        for w in (
            "muhurta",
            "sumuhurtam",
            "patrika",
            "auspicious date",
            "uttama",
            "shubha",
            "panchaka",
            "tarabala",
            "chandrabala",
            "bhadra",
            "rahu kalam",
            "griha pravesh",
        )
    )

    if any(w in msg_low for w in ("education", "study", "exam", "degree", "college", "academic")):
        _add_tokens(terms, seen, "education 4th 5th 9th mercury jupiter")

    cusp_sub_lords = _as_map(kp.get("cusp_sub_lords"))
    if is_career:
        d10_lagna = str(parashari.get("d10_lagna_rashi") or "").strip()
        _add_tokens(terms, seen, "d10 dasamsa 10th house", d10_lagna)
        c10 = _as_map(cusp_sub_lords.get("10"))
        if c10.get("sub_lord"):
            _add_tokens(terms, seen, f"kp 10th sublord {c10['sub_lord']}")
        if jaimini.get("amatyakaraka"):
            _add_tokens(terms, seen, f"jaimini amatyakaraka {jaimini['amatyakaraka']}")

    if is_marriage:
        d9_lagna = str(parashari.get("d9_lagna_rashi") or "").strip()
        _add_tokens(terms, seen, "d9 navamsha 7th house kalatra", d9_lagna)
        c7 = _as_map(cusp_sub_lords.get("7"))
        if c7.get("sub_lord"):
            _add_tokens(terms, seen, f"kp 7th sublord {c7['sub_lord']}")
        if jaimini.get("upapada_lagna_rashi"):
            _add_tokens(
                terms,
                seen,
                f"jaimini upapada lagna darakaraka {jaimini.get('darakaraka', '')}",
            )

    if is_finance:
        _add_tokens(terms, seen, "dhana 2nd 11th 5th 9th")
        c11 = _as_map(cusp_sub_lords.get("11"))
        if c11.get("sub_lord"):
            _add_tokens(terms, seen, f"kp 11th sublord {c11['sub_lord']}")

    if is_health:
        _add_tokens(terms, seen, "6th 8th 12th 64th navamsha 22nd drekkana")

    # 3. Doshas & Bhanga Cancellations
    for raw_dosha in _as_list(dosha_root.get("doshas")):
        dosha = _as_map(raw_dosha)
        if dosha.get("is_present"):
            d_code = str(dosha.get("code") or dosha.get("name") or "").strip()
            if dosha.get("is_effective") is False:
                _add_tokens(terms, seen, f"{d_code} cancellation bhanga")
            else:
                _add_tokens(terms, seen, d_code)

    # 4. Parashari Aspects & Jaimini Rashi Aspects
    aspects = _as_map(parashari.get("aspects"))
    jup_asp = _as_map(aspects.get("jupiter"))
    jup_houses = _as_list(jup_asp.get("houses"))
    if 7 in jup_houses or 10 in jup_houses or 1 in jup_houses:
        _add_tokens(terms, seen, "jupiter aspect drishti")

    if jaimini.get("atmakaraka"):
        _add_tokens(terms, seen, f"jaimini atmakaraka {jaimini['atmakaraka']}")
    if _as_map(jaimini.get("rashi_aspects")):
        _add_tokens(terms, seen, "jaimini rashi drishti chara dasha")

    # 5. Gochar & Varshaphal
    sade_sati = _as_map(gochar.get("sade_sati"))
    if sade_sati.get("is_active"):
        _add_tokens(terms, seen, "sade sati saturn transit ashtakavarga")
    dhaiya = _as_map(gochar.get("dhaiya"))
    if dhaiya.get("is_active"):
        _add_tokens(terms, seen, "dhaiya saturn transit")
    t_planets = _as_map(gochar.get("transiting_planets"))
    if any(
        _as_map(v).get("is_vedha_obstructed") or _as_map(v).get("is_vipareeta_vedha")
        for v in t_planets.values()
    ):
        _add_tokens(terms, seen, "gochar vedha vipareeta")
    if t_planets.get("jupiter") and t_planets.get("saturn"):
        _add_tokens(terms, seen, "double transit gochar")

    if varshaphal.get("varsheshwar"):
        _add_tokens(
            terms,
            seen,
            f"varshaphal muntha {varshaphal.get('muntha_house', '')} mudda",
        )

    if is_muhurta or isinstance(pack.get("muhurta"), Mapping):
        _add_tokens(
            terms,
            seen,
            "muhurta sumuhurtam uttama shubha panchaka tarabala chandrabala bhadra",
        )

    # Assemble bounded query keeping full user_message intact first
    head = msg_clean[:320]
    tail_parts: list[str] = []
    cur_len = len(head)
    for term in terms:
        if term.lower() in head.lower():
            continue
        addition = f" {term}"
        if cur_len + len(addition) > max_chars:
            break
        tail_parts.append(term)
        cur_len += len(addition)

    full_query = f"{head} {' '.join(tail_parts)}".strip()[:max_chars]
    sig_tokens = sorted(_tokenize_text(full_query))
    return full_query, sig_tokens


def load_kb_rule_cards(kb_dir: Path | None = None) -> list[RuleCard]:
    """Load and validate all structured JSON Rule Cards from ``Backend/data/kb/*.json``."""
    target_dir = kb_dir or (Path(__file__).resolve().parents[2] / "data" / "kb")
    if not target_dir.exists() or not target_dir.is_dir():
        raise FileNotFoundError(f"KB rule directory does not exist: {target_dir}")

    json_files = sorted(target_dir.glob("*.json"))
    if not json_files:
        raise ValueError(f"No JSON Rule-Card files found in: {target_dir}")

    cards: list[RuleCard] = []
    seen_ids: set[str] = set()
    for path in json_files:
        raw_data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw_data, dict) and isinstance(raw_data.get("rules"), list):
            items = raw_data["rules"]
        elif isinstance(raw_data, list):
            items = raw_data
        else:
            raise ValueError(
                f"Invalid Rule-Card JSON root in {path.name}: expected list or {{rules}}"
            )

        for item in items:
            card = RuleCard.model_validate(item)
            if card.id in seen_ids:
                raise ValueError(f"Duplicate RuleCard id {card.id!r} detected in {path.name}")
            seen_ids.add(card.id)
            cards.append(card)

    missing_legacy = [code for code in LEGACY_STARTER_RULE_CODES if code not in seen_ids]
    if missing_legacy:
        raise ValueError(
            f"Missing required legacy starter rule_codes in KB corpus: {missing_legacy}"
        )

    return cards
