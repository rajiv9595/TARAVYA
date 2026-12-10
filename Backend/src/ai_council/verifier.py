"""Deterministic Convergence Math & Zero-LLM Symbolic Hard-Check Verifier."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Final

from src.ai_council.state import ConvergenceLabel

_STANCE_POLARITY: Final[dict[str, float]] = {
    "favorable": 1.0,
    "mixed": 0.0,
    "neutral": 0.0,
    "challenging": -1.0,
}

_RASHI_ALIASES: Final[dict[str, str]] = {
    "aries": "aries",
    "mesha": "aries",
    "taurus": "taurus",
    "vrishabha": "taurus",
    "vrishaba": "taurus",
    "gemini": "gemini",
    "mithuna": "gemini",
    "cancer": "cancer",
    "karka": "cancer",
    "karkataka": "cancer",
    "kataka": "cancer",
    "leo": "leo",
    "simha": "leo",
    "virgo": "virgo",
    "kanya": "virgo",
    "libra": "libra",
    "tula": "libra",
    "scorpio": "scorpio",
    "vrischika": "scorpio",
    "vrishchika": "scorpio",
    "sagittarius": "sagittarius",
    "dhanu": "sagittarius",
    "dhanus": "sagittarius",
    "dhanur": "sagittarius",
    "capricorn": "capricorn",
    "makara": "capricorn",
    "aquarius": "aquarius",
    "kumbha": "aquarius",
    "pisces": "pisces",
    "meena": "pisces",
    "mina": "pisces",
}

_PLANET_ALIASES: Final[dict[str, str]] = {
    "sun": "sun",
    "surya": "sun",
    "ravi": "sun",
    "aditya": "sun",
    "moon": "moon",
    "chandra": "moon",
    "soma": "moon",
    "mars": "mars",
    "mangal": "mars",
    "mangala": "mars",
    "kuja": "mars",
    "angaraka": "mars",
    "mercury": "mercury",
    "budha": "mercury",
    "jupiter": "jupiter",
    "guru": "jupiter",
    "brihaspati": "jupiter",
    "venus": "venus",
    "shukra": "venus",
    "saturn": "saturn",
    "shani": "saturn",
    "sani": "saturn",
    "rahu": "rahu",
    "ketu": "ketu",
}

_RASHI_ALT: Final[str] = "|".join(sorted(_RASHI_ALIASES, key=len, reverse=True))
_PLANET_ALT: Final[str] = "|".join(sorted(_PLANET_ALIASES, key=len, reverse=True))
_RASHI_CAPTURE: Final[str] = rf"({_RASHI_ALT})"
_PLANET_CAPTURE: Final[str] = rf"({_PLANET_ALT})"

# Classical Ratna names & Hindi aliases mapped strictly to planet key in PlanetRemedyGuidance.
_GEMSTONE_ALIASES: Final[dict[str, tuple[str, ...]]] = {
    "sun": ("ruby", "manikya", "manik"),
    "moon": ("pearl", "moti", "natural pearl"),
    "mars": ("red coral", "moonga", "coral"),
    "mercury": ("emerald", "panna"),
    "jupiter": ("yellow sapphire", "pukhraj", "topaz"),
    "venus": ("diamond", "white sapphire", "heera"),
    "saturn": ("blue sapphire", "neelam"),
    "rahu": ("hessonite", "gomed", "gomedh"),
    "ketu": ("cat's eye", "cats eye", "lehsunia", "vaidurya"),
}

_NEGATION_OR_CAUTION_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:avoid|best\s+avoided|should\s+be\s+avoided|never|do not|don't|cannot|"
    r"not\s+(?:safe|recommended|advisable)|unsafe|inadvisable|exclude|excluded|"
    r"contraindicated|no gemstones?|without gemstone|ineligible|refrain from|"
    r"discouraged|harmful|strictly caution)\b",
    re.IGNORECASE,
)

_ADVICE_OR_STONE_CONTEXT_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:wear|recommend\w*|suggest\w*|prescrib\w*|beneficial|strengthen\w*|eligible|"
    r"gemstone\w*|ratna\w*|stone\w*|ring|pendant|carat|ratti|gold|silver|panchdhatu)\b",
    re.IGNORECASE,
)

_LAGNA_CLAIM_RE: Final[re.Pattern[str]] = re.compile(
    rf"\b(?P<qual>arudha|upapada|d-?9|navamsa|navamsha|d-?10|dasamsa|dashamsa|natal|varshaphal|muntha|prashna|muhurta|sumuhurtam|electional)?\s*"
    rf"(?:(?:career|profession|marriage|relationship|partnership|chart)\s+)?"
    rf"(?:lagna|ascendant)(?:\s+sign)?\s+(?:is|lies\s+in|falls\s+in|in)\s+{_RASHI_CAPTURE}\b",
    re.IGNORECASE,
)

_RASHI_BEFORE_LAGNA_RE: Final[re.Pattern[str]] = re.compile(
    rf"\b(?:(?P<qual>arudha|upapada|d-?9|navamsa|navamsha|d-?10|dasamsa|dashamsa|natal|varshaphal|muntha|prashna|muhurta|sumuhurtam|electional)\s+)?"
    rf"{_RASHI_CAPTURE}\s+(?:(?P<post_qual>muhurta|sumuhurtam|electional)\s+)?(?:lagna|ascendant)\b",
    re.IGNORECASE,
)

_MOON_CLAIM_RE: Final[re.Pattern[str]] = re.compile(
    rf"\b(?:(?:natal\s+)?(?:moon|chandra)(?:\s+sign|\s+rashi)?|janma\s+rashi)\s+"
    rf"(?:is\s+in|is|lies\s+in|in)\s+{_RASHI_CAPTURE}\b",
    re.IGNORECASE,
)

_MAHADASHA_CLAIM_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?:\bmahadasha\s+(?:lord\s+)?(?:is|of)\s+{_PLANET_CAPTURE}\b"
    rf"|\b(?:currently\s+(?:in|running|under)|active)\s+(?:vimshottari\s+)?{_PLANET_CAPTURE}\s+mahadasha\b)",
    re.IGNORECASE,
)

_ANTARDASHA_CLAIM_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?:\b(?:current\s+)?(?:antardasha|bhukti)\s+(?:lord\s+)?(?:is|of)\s+{_PLANET_CAPTURE}\b"
    rf"|\b(?:currently\s+(?:in|running|under)|active)\s+(?:vimshottari\s+)?(?:{_PLANET_ALT})\s+mahadasha\s+(?:and|with)\s+{_PLANET_CAPTURE}\s+(?:antardasha|bhukti)\b"
    rf"|\b(?:currently\s+(?:in|running|under)|active)\s+(?:(?:vimshottari\s+)?(?:{_PLANET_ALT})[-\u2013/])?{_PLANET_CAPTURE}\s+(?:antardasha|bhukti)\b"
    rf"|\b(?:currently\s+(?:in|running|under)|active)\s+(?:{_PLANET_ALT})[-\u2013/]{_PLANET_CAPTURE}\s+(?:dasha|period)\b)",
    re.IGNORECASE,
)

_PRATYANTARDASHA_CLAIM_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?:\b(?:current\s+)?(?:pratyantardasha|pratyantara)\s+(?:lord\s+)?(?:is|of)\s+{_PLANET_CAPTURE}\b"
    rf"|\b(?:currently\s+(?:in|running|under)|active)\s+(?:{_PLANET_ALT})[-\u2013/](?:{_PLANET_ALT})[-\u2013/]{_PLANET_CAPTURE}\b"
    rf"|\b(?:currently\s+(?:in|running|under)|active)\s+{_PLANET_CAPTURE}\s+(?:pratyantardasha|pratyantara)\b)",
    re.IGNORECASE,
)

_SADE_SATI_SENTENCE_RE: Final[re.Pattern[str]] = re.compile(r"\bsade\s+sati\b", re.IGNORECASE)
_SADE_SATI_INACTIVE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:not\s+(?:active|in|under|undergoing)|inactive|no\s+sade\s+sati|free\s+from\s+sade\s+sati)\b",
    re.IGNORECASE,
)
_SADE_SATI_ACTIVE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:is\s+(?:currently\s+)?active|undergoing\s+sade\s+sati|currently\s+in\s+sade\s+sati|"
    r"active\s+(?:rising|peak|setting)\s+phase)\b",
    re.IGNORECASE,
)

_PLANET_IN_SIGN_RE: Final[re.Pattern[str]] = re.compile(
    rf"\b{_PLANET_CAPTURE}\s+"
    rf"(?:(?:(?:is|sits|remains)\s+(?:placed|positioned|located|seated|retrograde|combust|exalted|debilitated)\s+|"
    rf"(?:is|sits|placed|positioned|resides|lies|occupies|moves\s+to|enters)\s+)"
    rf"(?:(?:strongly|weakly|comfortably|well|debilitated|exalted|retrograde|combust|vargottama)\s+){{0,2}}"
    rf"(?:in|inside|into)\s+|in\s+){_RASHI_CAPTURE}\b",
    re.IGNORECASE,
)

_PLANET_IN_HOUSE_RE: Final[re.Pattern[str]] = re.compile(
    rf"\b{_PLANET_CAPTURE}\s+"
    rf"(?:(?:is|sits|remains)\s+(?:placed|positioned|located|seated)\s+|"
    rf"(?:is|sits|placed|positioned|resides|lies|occupies)\s+)"
    rf"(?:(?:strongly|weakly|comfortably|well|debilitated|exalted|retrograde|combust)\s+){{0,2}}"
    rf"(?:(?:in|inside)\s+(?:{_RASHI_ALT})(?:,)?\s+)?"
    rf"(?:in|inside)\s+(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)\s+(?:house|bhava)\b",
    re.IGNORECASE,
)

_HOUSE_LORDSHIP_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(
        rf"\b(?P<planet>{_PLANET_ALT})\s+(?:rules|owns|governs)\s+(?:the\s+)?(?P<house>\d{{1,2}})(?:st|nd|rd|th)\s+(?:house|bhava)\b",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b(?P<planet>{_PLANET_ALT})\s+is\s+(?:the\s+)?(?:(?P<house>\d{{1,2}})(?:st|nd|rd|th)\s+(?:house\s+)?lord|lord\s+of\s+(?:the\s+)?(?P<house2>\d{{1,2}})(?:st|nd|rd|th)\s+(?:house|bhava))\b",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b(?P<planet>{_PLANET_ALT}),\s+(?:the\s+)?(?P<house>\d{{1,2}})(?:st|nd|rd|th)\s+(?:house\s+)?lord\b",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b(?:the\s+)?(?P<house>\d{{1,2}})(?:st|nd|rd|th)\s+(?:house\s+)?lord\s+(?:is\s+)?(?P<planet>{_PLANET_ALT})\b",
        re.IGNORECASE,
    ),
)

_NUMBERED_CLASSICAL_CITE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?P<book>Brihat\s+Parashara\s+Hora\s+Shastra|BPHS|Phaladeepika|Saravali|"
    r"Jaimini\s+Sutras?|Uttara\s+Kalamrita|Hora\s+Ratna|Brihat\s+Jataka|"
    r"Muhurta\s+Chintamani|Dharmasindhu)"
    r"[\s,:\-(]*(?P<ref>(?:Ch(?:apter)?\.?\s*\d+(?:\s*[,.: ]\s*(?:Verse|Shloka|Sutra|V\.?)\s*\d+)?|"
    r"(?:Verse|Shloka|Sutra)\s*\d+|\d+\.\d+(?:\.\d+)?))\b",
    re.IGNORECASE,
)

_NON_D1_CONTEXT_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:gochar|transit|transits|transiting|varshaphal|muntha|prashna|horary|"
    r"muhurta\w*|sumuhurtam|patrika|electional|abhijit|panchaka|tarabala|chandrabala|"
    r"rahu\s+kalam|bhadra|griha\s+pravesh|"
    r"kp\b|signifies|significator|sub-?lord|star\s+lord|from\s+(?:natal\s+)?moon|"
    r"arudha|upapada|karakamsha)\b",
    re.IGNORECASE,
)
_D9_MARKER_RE: Final[re.Pattern[str]] = re.compile(r"\b(?:d-?9|navamsa|navamsha)\b", re.IGNORECASE)
_D10_MARKER_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:d-?10|dasamsa|dashamsa)\b", re.IGNORECASE
)
_D1_MARKER_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:d-?1|rashi\s+chart|lagna\s+chart)\b", re.IGNORECASE
)
_CONJUNCTION_SPLIT_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:and|while|whereas|but)\b|,", re.IGNORECASE
)
_FUTURE_OR_PAST_DASHA_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:next|upcoming|future|previous|prior|past|at\s+birth|natal)\b",
    re.IGNORECASE,
)
_LOCAL_NEGATION_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:not|never|no\s+longer|rather\s+than)\s+$",
    re.IGNORECASE,
)
_ASPECT_OR_SIGNIFY_PREFIX_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:aspects?|aspecting|drishti|signif(?:y|ies|ying)|rules|owns|lord\s+of)\s+(?:the\s+)?$",
    re.IGNORECASE,
)

_NB_EXPLICIT_DENIAL_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:purely\s+debilitated|uncancelled\s+debilitation|without\s+(?:any\s+)?cancellation|"
    r"no\s+neecha\s+bhanga|lacks\s+neecha\s+bhanga)\b",
    re.IGNORECASE,
)
_NB_MITIGATION_WORD_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:neecha\s*bhanga|cancel\w*|mitigat\w*|compensat\w*|offset\w*|counterbalanc\w*|"
    r"dignity\s+restored|vakra|retrograde|parivartana)\b",
    re.IGNORECASE,
)
_DOSHA_EXPLICIT_EFFECTIVE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:fully\s+active|remains\s+(?:fully\s+)?effective|uncancelled|causes\s+severe)\b",
    re.IGNORECASE,
)
_DOSHA_CANCEL_WORD_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:cancel\w*|bhanga|neutraliz\w*|mitigat\w*|not\s+effective|non-effective|"
    r"inactive|inapplicable|does\s+not\s+apply|nullif\w*)\b",
    re.IGNORECASE,
)

_DOSHA_LABELS: Final[dict[str, tuple[str, ...]]] = {
    "manglik": ("manglik", "kuja dosha", "mangal dosha"),
    "kaal_sarp": ("kaal sarp", "kalasarpa", "kaala sarpa"),
    "pitru": ("pitru dosha", "pitra dosha"),
    "shrapit": ("shrapit",),
    "guru_chandal": ("guru chandal", "guru chandala"),
    "kemadruma": ("kemadruma",),
}


def _normalize_rashi(token: str) -> str | None:
    return _RASHI_ALIASES.get(token.strip().lower())


def _normalize_planet(token: str) -> str | None:
    return _PLANET_ALIASES.get(token.strip().lower())


@dataclass(frozen=True, slots=True)
class SymbolicVerificationResult:
    """Audit outcome produced deterministically without any LLM judgment."""

    passed: bool
    checks_run: int
    violations: list[str]
    repaired: bool
    verified_text: str
    repair_hints: list[dict[str, str]] = field(default_factory=list)


def compute_convergence_score(opinions: list[dict[str, Any]]) -> tuple[float, ConvergenceLabel]:
    """Compute deterministic Multi-System Convergence Score in ``[0.0, 1.0]``."""
    if not opinions:
        return 0.5, "moderate_convergence"

    if len(opinions) == 1:
        conf = max(0.35, min(0.72, float(opinions[0].get("confidence", 0.7))))
        return round(conf, 4), "moderate_convergence"

    weighted_sum = 0.0
    total_weight = 0.0
    for idx in range(len(opinions)):
        op_a = opinions[idx]
        val_a = _STANCE_POLARITY.get(str(op_a.get("stance", "neutral")), 0.0)
        conf_a = max(0.35, min(1.0, float(op_a.get("confidence", 0.75))))
        for jdx in range(idx + 1, len(opinions)):
            op_b = opinions[jdx]
            val_b = _STANCE_POLARITY.get(str(op_b.get("stance", "neutral")), 0.0)
            conf_b = max(0.35, min(1.0, float(op_b.get("confidence", 0.75))))
            agreement = 1.0 - (abs(val_a - val_b) / 2.0)
            pair_weight = conf_a * conf_b
            weighted_sum += agreement * pair_weight
            total_weight += pair_weight

    raw_score = weighted_sum / total_weight if total_weight > 0.0 else 0.5
    if len(opinions) >= 3 and raw_score >= 0.75:
        raw_score = min(1.0, raw_score + 0.04)

    clamped = round(max(0.0, min(1.0, raw_score)), 4)
    label: ConvergenceLabel
    if clamped >= 0.75:
        label = "high_convergence"
    elif clamped >= 0.45:
        label = "moderate_convergence"
    else:
        label = "divergent"
    return clamped, label


def _split_segments(text: str) -> list[str]:
    parts: list[str] = []
    for line in text.splitlines():
        if not line.strip():
            parts.append(line)
            continue
        sentences = re.split(r"(?<=[.!?])\s+", line)
        parts.extend(sentences)
    return parts


def _split_clauses(segment: str) -> list[str]:
    return [
        part.strip()
        for part in re.split(
            r";|,\s+(?=(?:while|whereas|and\s+(?:in\s+|for\s+|from\s+)?(?:transit|gochar|d-?9|navamsa|d-?10|dasamsa|dashamsa|varshaphal)))",
            segment,
            flags=re.IGNORECASE,
        )
        if part.strip()
    ]


def _append_violation(
    violations: list[str],
    repair_hints: list[dict[str, str]],
    *,
    code: str,
    rule: str,
    claimed: str,
    expected: str,
    instruction: str,
) -> None:
    if code in violations:
        return
    violations.append(code)
    repair_hints.append(
        {
            "rule": rule,
            "claimed": claimed,
            "expected": expected,
            "instruction": instruction,
        }
    )


def _match_chart_context(clause: str, match_start: int, match_end: int) -> str:
    """Classify local clause scope: 'non_d1', 'd9', 'd10', or 'd1'."""
    raw_prefix = clause[max(0, match_start - 45) : match_start]
    raw_suffix = clause[match_end : min(len(clause), match_end + 30)]
    tight_suffix = _CONJUNCTION_SPLIT_RE.split(raw_suffix, maxsplit=1)[0]
    tight_prefix = _CONJUNCTION_SPLIT_RE.split(raw_prefix)[-1]
    tight_window = f"{tight_prefix} {tight_suffix}"

    if _NON_D1_CONTEXT_RE.search(tight_window):
        return "non_d1"
    if _D1_MARKER_RE.search(tight_window):
        return "d1"

    in_d9_tight = bool(_D9_MARKER_RE.search(tight_window))
    in_d10_tight = bool(_D10_MARKER_RE.search(tight_window))
    if in_d9_tight and not in_d10_tight:
        return "d9"
    if in_d10_tight and not in_d9_tight:
        return "d10"

    if (
        _NON_D1_CONTEXT_RE.search(clause)
        and "," not in clause[max(0, match_start - 80) : match_end]
    ):
        return "non_d1"

    clause_d9 = bool(_D9_MARKER_RE.search(clause))
    clause_d10 = bool(_D10_MARKER_RE.search(clause))
    clause_d1 = bool(_D1_MARKER_RE.search(clause))
    if clause_d9 and not clause_d10 and not clause_d1:
        return "d9"
    if clause_d10 and not clause_d9 and not clause_d1:
        return "d10"
    if _NON_D1_CONTEXT_RE.search(clause):
        return "non_d1"
    return "d1"


def _audit_gemstones_and_safety_preamble(
    *,
    draft_text: str,
    fact_pack: dict[str, Any],
    allowed_source_ids: set[str] | None,
    allowed_citations: set[str] | None,
    apply_repair: bool,
    violations: list[str],
    repair_hints: list[dict[str, str]],
) -> tuple[str, bool]:
    allowed = allowed_source_ids or set()
    for source in re.findall(r"\bkb_[A-Za-z0-9_-]+\b", draft_text):
        if source not in allowed:
            _append_violation(
                violations,
                repair_hints,
                code=f"UNKNOWN_SOURCE:{source}",
                rule="source_id_grounding",
                claimed=source,
                expected="cited_rules IDs only",
                instruction=f"Remove unverified source identifier '{source}'.",
            )

    if re.search(
        r"\bwill\s+(?:occur|happen|get|receive|marry|be promoted).*?\b\d{4}-\d{2}-\d{2}\b",
        draft_text,
        re.IGNORECASE,
    ):
        _append_violation(
            violations,
            repair_hints,
            code="UNSUPPORTED_EVENT_CERTAINTY",
            rule="non_fatalistic_timing",
            claimed="deterministic future event on exact date",
            expected="probabilistic window guidance",
            instruction="Replace fatalistic 'will occur on YYYY-MM-DD' wording with probabilistic window guidance.",
        )

    # Check 12: Numbered classical chapter/verse citations must match retrieved cited_rules.
    norm_allowed_cites = {
        " ".join(item.lower().split()) for item in (allowed_citations or set()) if item.strip()
    }
    for cite_match in _NUMBERED_CLASSICAL_CITE_RE.finditer(draft_text):
        full_cite = " ".join(cite_match.group(0).lower().split())
        book = " ".join(cite_match.group("book").lower().split())
        ref = " ".join(cite_match.group("ref").lower().split())
        matched = (
            any(
                (book in allowed_entry or (book == "bphs" and "parashara" in allowed_entry))
                and ref in allowed_entry
                for allowed_entry in norm_allowed_cites
            )
            or full_cite in norm_allowed_cites
        )
        if not matched:
            _append_violation(
                violations,
                repair_hints,
                code=f"UNVERIFIED_CLASSICAL_CITATION:{cite_match.group(0).strip()}",
                rule="classical_citation_grounding",
                claimed=cite_match.group(0).strip(),
                expected="only numbered citations from retrieved cited_rules or non-numbered prose",
                instruction=(
                    f"Remove unverified chapter/verse citation '{cite_match.group(0).strip()}' "
                    "unless grounded in retrieved cited_rules."
                ),
            )

    remedies_root = fact_pack.get("doshas_and_remedies", {}).get("remedies", {})
    planet_rems = remedies_root.get("planet_remedies", {})
    trikona_gems = remedies_root.get("trikona_gemstones", [])

    unsafe_planets: dict[str, dict[str, Any]] = {}
    if isinstance(planet_rems, dict):
        for p_key, p_info in planet_rems.items():
            if isinstance(p_info, dict) and p_info.get("is_gemstone_safe") is False:
                unsafe_planets[p_key.lower()] = p_info
    if isinstance(trikona_gems, list):
        for g_info in trikona_gems:
            if isinstance(g_info, dict) and g_info.get("is_safe_to_recommend") is False:
                p_name = str(g_info.get("planet", "")).strip().lower()
                if p_name and p_name not in unsafe_planets:
                    fallback_info = (
                        planet_rems.get(p_name) if isinstance(planet_rems, dict) else None
                    )
                    if isinstance(fallback_info, dict):
                        unsafe_planets[p_name] = fallback_info
                    else:
                        unsafe_planets[p_name] = {
                            "planet": p_name.title(),
                            "gemstone_name": str(g_info.get("gemstone_name", "gemstone")),
                            "mantra": f"classical {p_name.title()} Mantra",
                            "daan_item": f"traditional {p_name.title()} Daan",
                        }

    repaired = False
    raw_lines = draft_text.splitlines()
    sanitized_lines: list[str] = []

    for line in raw_lines:
        sentences = re.split(r"(?<=[.!?])\s+", line) if line.strip() else [line]
        out_sentences: list[str] = []
        for sent in sentences:
            sent_violation = False
            for planet_key, aliases in _GEMSTONE_ALIASES.items():
                if planet_key not in unsafe_planets:
                    continue
                alias_pattern = re.compile(
                    r"\b(?:" + "|".join(re.escape(a) for a in aliases) + r")\b",
                    re.IGNORECASE,
                )
                matched_alias = alias_pattern.search(sent)
                if matched_alias is None:
                    continue
                if _NEGATION_OR_CAUTION_RE.search(sent):
                    continue
                if _ADVICE_OR_STONE_CONTEXT_RE.search(sent):
                    code = f"UNSAFE_GEMSTONE_RECOMMENDATION:{planet_key}:{matched_alias.group(0)}"
                    p_info = unsafe_planets[planet_key]
                    _append_violation(
                        violations,
                        repair_hints,
                        code=code,
                        rule="gemstone_safety",
                        claimed=matched_alias.group(0),
                        expected=f"Avoid {matched_alias.group(0)}; use Mantra & Daan",
                        instruction=(
                            f"Never recommend {matched_alias.group(0)} for {planet_key.title()}; "
                            f"suggest Mantra '{p_info.get('mantra', 'Om Shanti')}' and Daan instead."
                        ),
                    )
                    if apply_repair and not sent_violation:
                        safe_alt = (
                            f"[Safety Audit Note: Avoid {p_info.get('gemstone_name', matched_alias.group(0))} for {planet_key.title()} "
                            f"due to chart exclusions; use Mantra `{p_info.get('mantra', 'Om Shanti')}` and Daan ({p_info.get('daan_item', 'charity')}) instead.]"
                        )
                        out_sentences.append(safe_alt)
                        repaired = True
                    sent_violation = True
            if not sent_violation or not apply_repair:
                out_sentences.append(sent)
        sanitized_lines.append(
            " ".join(s for s in out_sentences if s != "") if line.strip() else line
        )

    current_text = "\n".join(sanitized_lines) if apply_repair and repaired else draft_text
    return current_text, repaired


def _audit_lagna_and_moon(
    *,
    current_text: str,
    fact_pack: dict[str, Any],
    violations: list[str],
    repair_hints: list[dict[str, str]],
) -> None:
    parashari = fact_pack.get("parashari", {})
    expected_lagna = str(parashari.get("lagna_rashi", "")).strip()
    expected_d9_lagna = str(parashari.get("d9_lagna_rashi", "")).strip()
    expected_d10_lagna = str(parashari.get("d10_lagna_rashi", "")).strip()
    jaimini = fact_pack.get("jaimini", {})

    for seg in _split_segments(current_text):
        for clause in _split_clauses(seg):
            lagna_matches = [
                *((m, m.group(m.lastindex or 2).strip()) for m in _LAGNA_CLAIM_RE.finditer(clause)),
                *(
                    (m, m.group(m.lastindex or 2).strip())
                    for m in _RASHI_BEFORE_LAGNA_RE.finditer(clause)
                ),
            ]
            for match, claimed_raw in lagna_matches:
                claimed_norm = _normalize_rashi(claimed_raw)
                if not claimed_norm:
                    continue
                qual = (match.group("qual") or "").strip().lower()
                if not qual and "post_qual" in match.groupdict():
                    qual = (match.group("post_qual") or "").strip().lower()
                if not qual:
                    ctx = _match_chart_context(clause, match.start(), match.end())
                    if ctx == "d9":
                        qual = "d9"
                    elif ctx == "d10":
                        qual = "d10"
                    elif ctx == "non_d1":
                        continue
                if qual in (
                    "varshaphal",
                    "muntha",
                    "prashna",
                    "muhurta",
                    "sumuhurtam",
                    "electional",
                ):
                    continue
                if qual in ("d9", "d-9", "navamsa", "navamsha"):
                    expected = expected_d9_lagna
                    context = "D9_LAGNA"
                elif qual in ("d10", "d-10", "dasamsa", "dashamsa"):
                    expected = expected_d10_lagna
                    context = "D10_LAGNA"
                elif qual == "arudha":
                    expected = str(jaimini.get("arudha_lagna_rashi", "")).strip()
                    context = "ARUDHA_LAGNA"
                elif qual == "upapada":
                    expected = str(jaimini.get("upapada_lagna_rashi", "")).strip()
                    context = "UPAPADA_LAGNA"
                else:
                    expected = expected_lagna
                    context = "LAGNA"

                expected_norm = _normalize_rashi(expected)
                if expected_norm and claimed_norm != expected_norm:
                    _append_violation(
                        violations,
                        repair_hints,
                        code=f"{context}_SIGN_MISMATCH:claimed={claimed_raw}:expected={expected}",
                        rule="lagna_sign",
                        claimed=claimed_raw,
                        expected=expected,
                        instruction=f"Correct {context.replace('_', ' ')} to {expected}.",
                    )

            expected_moon = str(parashari.get("moon_rashi", "")).strip()
            expected_moon_norm = _normalize_rashi(expected_moon)
            if expected_moon_norm:
                for match in _MOON_CLAIM_RE.finditer(clause):
                    ctx = _match_chart_context(clause, match.start(), match.end())
                    if ctx != "d1":
                        continue
                    claimed_raw = match.group(1).strip()
                    claimed_norm = _normalize_rashi(claimed_raw)
                    if claimed_norm and claimed_norm != expected_moon_norm:
                        _append_violation(
                            violations,
                            repair_hints,
                            code=f"MOON_SIGN_MISMATCH:claimed={claimed_raw}:expected={expected_moon}",
                            rule="moon_sign",
                            claimed=claimed_raw,
                            expected=expected_moon,
                            instruction=f"Correct natal Moon sign to {expected_moon}.",
                        )


def _audit_dashas_and_sade_sati(
    *,
    current_text: str,
    fact_pack: dict[str, Any],
    violations: list[str],
    repair_hints: list[dict[str, str]],
) -> None:
    parashari = fact_pack.get("parashari", {})
    gochar = fact_pack.get("gochar", {})
    dasha = parashari.get("active_dasha", {})

    expected_md = str(dasha.get("mahadasha", "")).strip()
    expected_ad = str(dasha.get("antardasha", "")).strip()
    expected_pd = str(dasha.get("pratyantardasha", "")).strip()

    expected_md_norm = _normalize_planet(expected_md)
    expected_ad_norm = _normalize_planet(expected_ad)
    expected_pd_norm = _normalize_planet(expected_pd)

    for seg in _split_segments(current_text):
        for clause in _split_clauses(seg):
            if expected_md_norm:
                for match in _MAHADASHA_CLAIM_RE.finditer(clause):
                    prefix = clause[max(0, match.start() - 25) : match.start()]
                    if _FUTURE_OR_PAST_DASHA_RE.search(prefix):
                        continue
                    claimed_raw = next((grp for grp in match.groups() if grp), "").strip()
                    claimed_norm = _normalize_planet(claimed_raw)
                    if claimed_norm and claimed_norm != expected_md_norm:
                        _append_violation(
                            violations,
                            repair_hints,
                            code=f"ACTIVE_MAHADASHA_MISMATCH:claimed={claimed_raw}:expected={expected_md}",
                            rule="active_mahadasha",
                            claimed=claimed_raw,
                            expected=expected_md,
                            instruction=f"Correct active Mahadasha lord to {expected_md}.",
                        )

            if expected_ad_norm:
                for match in _ANTARDASHA_CLAIM_RE.finditer(clause):
                    prefix = clause[max(0, match.start() - 25) : match.start()]
                    if _FUTURE_OR_PAST_DASHA_RE.search(prefix):
                        continue
                    claimed_raw = next((grp for grp in match.groups() if grp), "").strip()
                    claimed_norm = _normalize_planet(claimed_raw)
                    if claimed_norm and claimed_norm != expected_ad_norm:
                        _append_violation(
                            violations,
                            repair_hints,
                            code=f"ACTIVE_ANTARDASHA_MISMATCH:claimed={claimed_raw}:expected={expected_ad}",
                            rule="active_antardasha",
                            claimed=claimed_raw,
                            expected=expected_ad,
                            instruction=f"Correct active Antardasha lord to {expected_ad}.",
                        )

            if expected_pd_norm:
                for match in _PRATYANTARDASHA_CLAIM_RE.finditer(clause):
                    prefix = clause[max(0, match.start() - 25) : match.start()]
                    if _FUTURE_OR_PAST_DASHA_RE.search(prefix):
                        continue
                    claimed_raw = next((grp for grp in match.groups() if grp), "").strip()
                    claimed_norm = _normalize_planet(claimed_raw)
                    if claimed_norm and claimed_norm != expected_pd_norm:
                        _append_violation(
                            violations,
                            repair_hints,
                            code=(
                                f"ACTIVE_PRATYANTARDASHA_MISMATCH:"
                                f"claimed={claimed_raw}:expected={expected_pd}"
                            ),
                            rule="active_pratyantardasha",
                            claimed=claimed_raw,
                            expected=expected_pd,
                            instruction=f"Correct active Pratyantardasha lord to {expected_pd}.",
                        )

        ss_active = gochar.get("sade_sati", {}).get("is_active")
        if isinstance(ss_active, bool) and _SADE_SATI_SENTENCE_RE.search(seg):
            says_inactive = bool(_SADE_SATI_INACTIVE_RE.search(seg))
            says_active = bool(_SADE_SATI_ACTIVE_RE.search(seg)) and not says_inactive
            if ss_active and says_inactive:
                _append_violation(
                    violations,
                    repair_hints,
                    code="SADE_SATI_STATE_MISMATCH:claimed=inactive:expected=active",
                    rule="sade_sati_state",
                    claimed="inactive",
                    expected="active",
                    instruction="State accurately that Sade Sati is currently active.",
                )
            elif (not ss_active) and says_active:
                _append_violation(
                    violations,
                    repair_hints,
                    code="SADE_SATI_STATE_MISMATCH:claimed=active:expected=inactive",
                    rule="sade_sati_state",
                    claimed="active",
                    expected="inactive",
                    instruction="State accurately that Sade Sati is not currently active.",
                )


def _audit_planets_houses_vargas(
    *,
    current_text: str,
    fact_pack: dict[str, Any],
    violations: list[str],
    repair_hints: list[dict[str, str]],
) -> None:
    parashari = fact_pack.get("parashari", {})
    planets = parashari.get("planets", {})
    houses = parashari.get("houses", {})
    if not isinstance(planets, dict) or not isinstance(houses, dict):
        return

    for seg in _split_segments(current_text):
        for clause in _split_clauses(seg):
            # 1. Context-scoped Planet-in-Sign (D1 / D9 / D10)
            for match in _PLANET_IN_SIGN_RE.finditer(clause):
                prefix_close = clause[max(0, match.start() - 25) : match.start()]
                if _LOCAL_NEGATION_RE.search(prefix_close) or _ASPECT_OR_SIGNIFY_PREFIX_RE.search(
                    prefix_close
                ):
                    continue
                planet_raw = match.group(1).strip()
                rashi_raw = match.group(2).strip()
                planet_key = _normalize_planet(planet_raw)
                claimed_rashi = _normalize_rashi(rashi_raw)
                if not planet_key or not claimed_rashi:
                    continue
                pdata = planets.get(planet_key)
                if not isinstance(pdata, dict):
                    continue

                ctx = _match_chart_context(clause, match.start(), match.end())
                if ctx == "non_d1":
                    continue
                if ctx == "d9":
                    expected_d9 = str(pdata.get("d9_sign") or "").strip()
                    expected_d9_norm = _normalize_rashi(expected_d9)
                    if expected_d9_norm and claimed_rashi != expected_d9_norm:
                        _append_violation(
                            violations,
                            repair_hints,
                            code=(
                                f"D9_PLANET_SIGN_MISMATCH:{planet_key}:"
                                f"claimed={rashi_raw}:expected={expected_d9}"
                            ),
                            rule="d9_planet_sign",
                            claimed=f"{planet_raw} in {rashi_raw} (D9)",
                            expected=f"{planet_key.title()} in {expected_d9} (D9)",
                            instruction=f"Correct {planet_key.title()}'s Navamsa (D-9) sign to {expected_d9}.",
                        )
                elif ctx == "d10":
                    expected_d10 = str(pdata.get("d10_sign") or "").strip()
                    expected_d10_norm = _normalize_rashi(expected_d10)
                    if expected_d10_norm and claimed_rashi != expected_d10_norm:
                        _append_violation(
                            violations,
                            repair_hints,
                            code=(
                                f"D10_PLANET_SIGN_MISMATCH:{planet_key}:"
                                f"claimed={rashi_raw}:expected={expected_d10}"
                            ),
                            rule="d10_planet_sign",
                            claimed=f"{planet_raw} in {rashi_raw} (D10)",
                            expected=f"{planet_key.title()} in {expected_d10} (D10)",
                            instruction=f"Correct {planet_key.title()}'s Dasamsa (D-10) sign to {expected_d10}.",
                        )
                else:
                    expected_d1 = str(pdata.get("sign") or "").strip()
                    expected_d1_norm = _normalize_rashi(expected_d1)
                    if expected_d1_norm and claimed_rashi != expected_d1_norm:
                        _append_violation(
                            violations,
                            repair_hints,
                            code=(
                                f"D1_PLANET_SIGN_MISMATCH:{planet_key}:"
                                f"claimed={rashi_raw}:expected={expected_d1}"
                            ),
                            rule="d1_planet_sign",
                            claimed=f"{planet_raw} in {rashi_raw}",
                            expected=f"{planet_key.title()} in {expected_d1}",
                            instruction=f"Correct {planet_key.title()}'s natal D-1 sign to {expected_d1}.",
                        )

            # 2. Context-scoped D1 Planet-in-House
            for match in _PLANET_IN_HOUSE_RE.finditer(clause):
                prefix_close = clause[max(0, match.start() - 25) : match.start()]
                if _LOCAL_NEGATION_RE.search(prefix_close) or _ASPECT_OR_SIGNIFY_PREFIX_RE.search(
                    prefix_close
                ):
                    continue
                ctx = _match_chart_context(clause, match.start(), match.end())
                if ctx != "d1":
                    continue
                planet_key = _normalize_planet(match.group(1).strip())
                try:
                    claimed_house = int(match.group(2))
                except ValueError:
                    continue
                if not planet_key or not (1 <= claimed_house <= 12):
                    continue
                pdata = planets.get(planet_key)
                if not isinstance(pdata, dict):
                    continue
                wsh = pdata.get("whole_sign_house")
                bch = pdata.get("bhava_chalit_house")
                valid_houses = {h for h in (wsh, bch) if isinstance(h, int)}
                if valid_houses and claimed_house not in valid_houses:
                    _append_violation(
                        violations,
                        repair_hints,
                        code=(
                            f"D1_PLANET_HOUSE_MISMATCH:{planet_key}:"
                            f"claimed=H{claimed_house}:expected=H{wsh}"
                        ),
                        rule="d1_planet_house",
                        claimed=f"{planet_key.title()} in H{claimed_house}",
                        expected=f"{planet_key.title()} in H{wsh}",
                        instruction=f"Correct {planet_key.title()}'s natal house placement to house {wsh}.",
                    )

            # 3. Context-scoped House Lordship (strictly rulership phrases, never occupation/aspect/KP)
            for lord_re in _HOUSE_LORDSHIP_PATTERNS:
                for match in lord_re.finditer(clause):
                    ctx = _match_chart_context(clause, match.start(), match.end())
                    if ctx != "d1":
                        continue
                    prefix_close = clause[max(0, match.start() - 25) : match.start()]
                    if _LOCAL_NEGATION_RE.search(prefix_close):
                        continue
                    planet_raw = match.group("planet").strip()
                    house_raw = match.groupdict().get("house") or match.groupdict().get("house2")
                    if not house_raw:
                        continue
                    planet_key = _normalize_planet(planet_raw)
                    try:
                        house_num = int(house_raw)
                    except ValueError:
                        continue
                    if not planet_key or not (1 <= house_num <= 12):
                        continue
                    hdata = houses.get(str(house_num))
                    if not isinstance(hdata, dict):
                        continue
                    expected_lord = str(hdata.get("lord") or "").strip()
                    expected_lord_norm = _normalize_planet(expected_lord)
                    if expected_lord_norm and planet_key != expected_lord_norm:
                        _append_violation(
                            violations,
                            repair_hints,
                            code=(
                                f"HOUSE_LORDSHIP_MISMATCH:H{house_num}:"
                                f"claimed={planet_raw}:expected={expected_lord}"
                            ),
                            rule="house_lordship",
                            claimed=f"{planet_raw} rules H{house_num}",
                            expected=f"{expected_lord} rules H{house_num}",
                            instruction=f"Correct {house_num}th house lord to {expected_lord}.",
                        )


def _audit_cancellations(
    *,
    current_text: str,
    fact_pack: dict[str, Any],
    violations: list[str],
    repair_hints: list[dict[str, str]],
) -> None:
    parashari = fact_pack.get("parashari", {})
    planets = parashari.get("planets", {})
    if isinstance(planets, dict):
        has_nb_word_anywhere = bool(_NB_MITIGATION_WORD_RE.search(current_text))
        for body_key, pdata in planets.items():
            if not isinstance(pdata, dict):
                continue
            nb = pdata.get("neecha_bhanga")
            if not (isinstance(nb, dict) and nb.get("is_cancelled") is True):
                continue
            aliases = [k for k, v in _PLANET_ALIASES.items() if v == body_key]
            p_alt = "|".join(sorted(aliases, key=len, reverse=True))
            deb_re = re.compile(
                rf"\b(?:{p_alt})\b[^.!?;\n]{{0,50}}\b(?:debilitated|debilitation|neecha)\b",
                re.IGNORECASE,
            )
            mentioned_deb = False
            explicit_denial = False
            for seg in _split_segments(current_text):
                if deb_re.search(seg):
                    mentioned_deb = True
                    if _NB_EXPLICIT_DENIAL_RE.search(seg):
                        explicit_denial = True
            if explicit_denial or (mentioned_deb and not has_nb_word_anywhere):
                reasons = nb.get("reasons") or []
                reason_hint = str(reasons[0]) if reasons else "active Neecha Bhanga"
                _append_violation(
                    violations,
                    repair_hints,
                    code=f"NEECHA_BHANGA_IGNORED:{body_key}",
                    rule="neecha_bhanga_cancellation",
                    claimed=f"{body_key.title()} debilitated without cancellation",
                    expected=f"{body_key.title()} has Neecha Bhanga ({reason_hint})",
                    instruction=(
                        f"Acknowledge active Neecha Bhanga cancellation for {body_key.title()} "
                        f"({reason_hint})."
                    ),
                )

    doshas = fact_pack.get("doshas_and_remedies", {}).get("doshas", [])
    if isinstance(doshas, list):
        for dosha in doshas:
            if not isinstance(dosha, dict):
                continue
            code = str(dosha.get("code") or "").strip().lower()
            is_present = bool(dosha.get("is_present", False))
            is_effective = bool(dosha.get("is_effective", False))
            if not (is_present and not is_effective):
                continue
            labels = _DOSHA_LABELS.get(code)
            if not labels:
                continue
            dosha_re = re.compile(
                r"\b(?:" + "|".join(re.escape(lbl) for lbl in labels) + r")\b",
                re.IGNORECASE,
            )
            mentioned = False
            explicit_effective = False
            has_cancel_in_text = bool(
                _DOSHA_CANCEL_WORD_RE.search(current_text)
                and not re.search(
                    r"\b(?:without\s+(?:any\s+)?|no\s+)cancel",
                    current_text,
                    re.IGNORECASE,
                )
            )
            for seg in _split_segments(current_text):
                for clause in _split_clauses(seg):
                    if not dosha_re.search(clause):
                        continue
                    if _DOSHA_EXPLICIT_EFFECTIVE_RE.search(clause):
                        mentioned = True
                        explicit_effective = True
                        continue
                    clause_cancel = bool(
                        _DOSHA_CANCEL_WORD_RE.search(clause)
                        and not re.search(
                            r"\b(?:without\s+(?:any\s+)?|no\s+)cancel",
                            clause,
                            re.IGNORECASE,
                        )
                    )
                    if _SADE_SATI_INACTIVE_RE.search(clause) or clause_cancel:
                        continue
                    mentioned = True
            if explicit_effective or (mentioned and not has_cancel_in_text):
                cancel_list = dosha.get("cancellation_reasons") or []
                c_hint = str(cancel_list[0]) if cancel_list else "cancelled in chart"
                _append_violation(
                    violations,
                    repair_hints,
                    code=f"DOSHA_CANCELLATION_IGNORED:{code}",
                    rule="dosha_cancellation",
                    claimed=f"{dosha.get('name', code)} described as uncancelled",
                    expected=f"{dosha.get('name', code)} is cancelled ({c_hint})",
                    instruction=(
                        f"State clearly that {dosha.get('name', code)} is cancelled/mitigated "
                        f"({c_hint})."
                    ),
                )


def verify_and_repair_response(
    draft_text: str,
    fact_pack: dict[str, Any],
    *,
    apply_repair: bool = False,
    allowed_source_ids: set[str] | None = None,
    allowed_citations: set[str] | None = None,
) -> SymbolicVerificationResult:
    """Audit LLM prose against deterministic Fact-Pack rules & safety matrix."""
    violations: list[str] = []
    repair_hints: list[dict[str, str]] = []
    checks_run = 12

    current_text, repaired = _audit_gemstones_and_safety_preamble(
        draft_text=draft_text,
        fact_pack=fact_pack,
        allowed_source_ids=allowed_source_ids,
        allowed_citations=allowed_citations,
        apply_repair=apply_repair,
        violations=violations,
        repair_hints=repair_hints,
    )
    _audit_lagna_and_moon(
        current_text=current_text,
        fact_pack=fact_pack,
        violations=violations,
        repair_hints=repair_hints,
    )
    _audit_dashas_and_sade_sati(
        current_text=current_text,
        fact_pack=fact_pack,
        violations=violations,
        repair_hints=repair_hints,
    )
    _audit_planets_houses_vargas(
        current_text=current_text,
        fact_pack=fact_pack,
        violations=violations,
        repair_hints=repair_hints,
    )
    _audit_cancellations(
        current_text=current_text,
        fact_pack=fact_pack,
        violations=violations,
        repair_hints=repair_hints,
    )

    if apply_repair and violations:
        remaining = verify_and_repair_response(
            current_text,
            fact_pack,
            allowed_source_ids=allowed_source_ids,
            allowed_citations=allowed_citations,
        )
        if remaining.violations:
            return SymbolicVerificationResult(
                passed=False,
                checks_run=checks_run,
                violations=violations,
                repaired=False,
                verified_text=(
                    "I could not reliably verify this interpretation against your chart. "
                    "Please try a narrower question; I will not present the conflicting answer."
                ),
                repair_hints=repair_hints,
            )

    return SymbolicVerificationResult(
        passed=(len(violations) == 0) or repaired,
        checks_run=checks_run,
        violations=violations,
        repaired=repaired,
        verified_text=current_text,
        repair_hints=repair_hints,
    )
