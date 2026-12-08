"""Deterministic Convergence Math & Zero-LLM Symbolic Hard-Check Verifier."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Final

from src.ai_council.state import ConvergenceLabel

_STANCE_POLARITY: Final[dict[str, float]] = {
    "favorable": 1.0,
    "mixed": 0.0,
    "neutral": 0.0,
    "challenging": -1.0,
}

_RASHI_NAMES: Final[frozenset[str]] = frozenset(
    {
        "aries",
        "taurus",
        "gemini",
        "cancer",
        "leo",
        "virgo",
        "libra",
        "scorpio",
        "sagittarius",
        "capricorn",
        "aquarius",
        "pisces",
    }
)

_PLANET_NAMES: Final[frozenset[str]] = frozenset(
    {"sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu"}
)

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
    r"\b(?:natal\s+)?(?:lagna|ascendant)(?:\s+sign)?\s+(?:is|lies\s+in|in)\s+([A-Za-z]+)\b",
    re.IGNORECASE,
)

_MOON_CLAIM_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:natal\s+moon(?:\s+sign)?|janma\s+rashi)\s+(?:is|lies\s+in|in)\s+([A-Za-z]+)\b",
    re.IGNORECASE,
)

_PLANET_CAPTURE: Final[str] = (
    r"(?!(?:vimshottari|mahadasha|antardasha|bhukti|dasha|lord|period)\b)([A-Za-z]+)"
)

_MAHADASHA_CLAIM_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?:\bmahadasha\s+(?:lord\s+)?(?:is|of)\s+{_PLANET_CAPTURE}\b"
    rf"|\b(?:currently\s+(?:in|running|under)|active)\s+(?:vimshottari\s+)?{_PLANET_CAPTURE}\s+mahadasha\b)",
    re.IGNORECASE,
)

_ANTARDASHA_CLAIM_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?:\b(?:current\s+)?(?:antardasha|bhukti)\s+(?:lord\s+)?(?:is|of)\s+{_PLANET_CAPTURE}\b"
    rf"|\b(?:currently\s+(?:in|running|under)|active)\s+(?:vimshottari\s+)?[A-Za-z]+\s+mahadasha\s+(?:and|with)\s+{_PLANET_CAPTURE}\s+(?:antardasha|bhukti)\b"
    rf"|\b(?:currently\s+(?:in|running|under)|active)\s+(?:(?:vimshottari\s+)?[A-Za-z]+[-\u2013/])?{_PLANET_CAPTURE}\s+(?:antardasha|bhukti)\b"
    rf"|\b(?:currently\s+(?:in|running|under)|active)\s+(?:[A-Za-z]+)[-\u2013/]{_PLANET_CAPTURE}\s+(?:dasha|period)\b)",
    re.IGNORECASE,
)

_SADE_SATI_SENTENCE_RE: Final[re.Pattern[str]] = re.compile(
    r"\bsade\s+sati\b",
    re.IGNORECASE,
)

_SADE_SATI_INACTIVE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:not\s+(?:active|in|under|undergoing)|inactive|no\s+sade\s+sati|free\s+from\s+sade\s+sati)\b",
    re.IGNORECASE,
)

_SADE_SATI_ACTIVE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:is\s+(?:currently\s+)?active|undergoing\s+sade\s+sati|currently\s+in\s+sade\s+sati|"
    r"active\s+(?:rising|peak|setting)\s+phase)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class SymbolicVerificationResult:
    """Audit outcome produced deterministically without any LLM judgment."""

    passed: bool
    checks_run: int
    violations: list[str]
    repaired: bool
    verified_text: str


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


def verify_and_repair_response(
    draft_text: str,
    fact_pack: dict[str, Any],
    *,
    apply_repair: bool = False,
) -> SymbolicVerificationResult:
    """Audit LLM prose against deterministic Fact-Pack rules & safety matrix."""
    violations: list[str] = []
    checks_run = 6

    parashari = fact_pack.get("parashari", {})
    gochar = fact_pack.get("gochar", {})
    remedies_root = fact_pack.get("doshas_and_remedies", {}).get("remedies", {})
    planet_rems = remedies_root.get("planet_remedies", {})
    trikona_gems = remedies_root.get("trikona_gemstones", [])

    # Determine exact unsafe planets map -> {planet_key: safe_guidance_dict}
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

    # 1. Gemstone Safety Check + optional segment-level deterministic replacement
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
                    if code not in violations:
                        violations.append(code)
                    if apply_repair and not sent_violation:
                        p_info = unsafe_planets[planet_key]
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

    # 2. Lagna Rashi consistency
    expected_lagna = str(parashari.get("lagna_rashi", "")).strip()
    if expected_lagna:
        for match in _LAGNA_CLAIM_RE.finditer(current_text):
            claimed = match.group(1).strip()
            if claimed.lower() in _RASHI_NAMES and claimed.lower() != expected_lagna.lower():
                code = f"LAGNA_SIGN_MISMATCH:claimed={claimed}:expected={expected_lagna}"
                if code not in violations:
                    violations.append(code)

    # 3. Moon Rashi consistency
    expected_moon = str(parashari.get("moon_rashi", "")).strip()
    if expected_moon:
        for match in _MOON_CLAIM_RE.finditer(current_text):
            claimed = match.group(1).strip()
            if claimed.lower() in _RASHI_NAMES and claimed.lower() != expected_moon.lower():
                code = f"MOON_SIGN_MISMATCH:claimed={claimed}:expected={expected_moon}"
                if code not in violations:
                    violations.append(code)

    # 4. Active Vimshottari Mahadasha lord consistency
    expected_md = str(parashari.get("active_dasha", {}).get("mahadasha", "")).strip()
    if expected_md and expected_md.lower() != "unknown":
        for match in _MAHADASHA_CLAIM_RE.finditer(current_text):
            claimed = (match.group(1) or match.group(2) or "").strip()
            if claimed.lower() in _PLANET_NAMES and claimed.lower() != expected_md.lower():
                code = f"ACTIVE_MAHADASHA_MISMATCH:claimed={claimed}:expected={expected_md}"
                if code not in violations:
                    violations.append(code)

    # 5. Active Vimshottari Antardasha lord consistency
    expected_ad = str(parashari.get("active_dasha", {}).get("antardasha", "")).strip()
    if expected_ad and expected_ad.lower() != "unknown":
        for match in _ANTARDASHA_CLAIM_RE.finditer(current_text):
            claimed = next((grp for grp in match.groups() if grp), "").strip()
            if claimed.lower() in _PLANET_NAMES and claimed.lower() != expected_ad.lower():
                code = f"ACTIVE_ANTARDASHA_MISMATCH:claimed={claimed}:expected={expected_ad}"
                if code not in violations:
                    violations.append(code)

    # 6. Sade Sati Active/Inactive state consistency
    ss_active = gochar.get("sade_sati", {}).get("is_active")
    if isinstance(ss_active, bool):
        for seg in _split_segments(current_text):
            if not _SADE_SATI_SENTENCE_RE.search(seg):
                continue
            says_inactive = bool(_SADE_SATI_INACTIVE_RE.search(seg))
            says_active = bool(_SADE_SATI_ACTIVE_RE.search(seg)) and not says_inactive
            if ss_active and says_inactive:
                code = "SADE_SATI_STATE_MISMATCH:claimed=inactive:expected=active"
                if code not in violations:
                    violations.append(code)
            elif (not ss_active) and says_active:
                code = "SADE_SATI_STATE_MISMATCH:claimed=active:expected=inactive"
                if code not in violations:
                    violations.append(code)

    if apply_repair and violations and any(not v.startswith("UNSAFE_GEMSTONE") for v in violations):
        repaired = True
        ss_label = "Active" if ss_active else "Inactive"
        ad_lord = str(parashari.get("active_dasha", {}).get("antardasha", "Unknown"))
        correction_footer = (
            f"\n\n**Symbolic Verification Correction:** "
            f"Confirmed Engine v{fact_pack.get('engine_version', '1.5.0')} anchors -> "
            f"Lagna: {expected_lagna}, Moon: {expected_moon}, "
            f"Active Vimshottari: {expected_md}-{ad_lord}, Sade Sati: {ss_label}."
        )
        current_text = current_text.rstrip() + correction_footer

    return SymbolicVerificationResult(
        passed=(len(violations) == 0) or repaired,
        checks_run=checks_run,
        violations=violations,
        repaired=repaired,
        verified_text=current_text,
    )
