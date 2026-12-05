from __future__ import annotations

import re
from typing import Any

# Alias normalisés pour éviter les faux négatifs sur des libellés équivalents
SKILL_ALIASES: dict[str, str] = {
    "js": "javascript",
    "javascript": "javascript",
    "ts": "typescript",
    "typescript": "typescript",
    "postgres": "postgresql",
    "postgresql": "postgresql",
    "ml": "machine learning",
    "machine learning": "machine learning",
    "dl": "deep learning",
    "deep learning": "deep learning",
    "rest": "rest api",
    "rest api": "rest api",
    "api rest": "rest api",
    "ci/cd": "ci/cd",
    "cicd": "ci/cd",
    "powerbi": "power bi",
    "power bi": "power bi",
}


def _normalize_token(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    return SKILL_ALIASES.get(cleaned, cleaned)


def _tokenize_words(text: str) -> set[str]:
    words = re.findall(r"[a-zàâäéèêëïîôùûüç0-9+#.-]{2,}", (text or "").lower())
    stop_words = {
        "avec", "pour", "dans", "les", "des", "une", "sur", "par", "aux", "et",
        "ou", "de", "du", "la", "le", "en", "au", "the", "and", "for", "with",
    }
    return {w for w in words if w not in stop_words}


def _score_skills(
    candidate_skills: list[str],
    required_skills: list[str],
    preferred_skills: list[str] | None = None,
) -> tuple[float, list[str], list[str], list[str]]:
    """Retourne (score_0_100, matched_skills, missing_required_skills, matched_preferred)."""
    cand_norm = {_normalize_token(s): s.strip() for s in candidate_skills if (s or "").strip()}
    req_norm = {_normalize_token(s): s.strip() for s in required_skills if (s or "").strip()}
    pref_norm = {_normalize_token(s): s.strip() for s in (preferred_skills or []) if (s or "").strip()}

    matched_req = [req_norm[k] for k in req_norm if k in cand_norm]
    missing_req = [req_norm[k] for k in req_norm if k not in cand_norm]
    matched_pref = [pref_norm[k] for k in pref_norm if k in cand_norm]

    if not req_norm and not pref_norm:
        # Repli textuel léger si l'offre ne liste pas explicitement de compétences structurées
        base = 75.0 if cand_norm else 40.0
        return base, list(cand_norm.values())[:8], [], []

    req_score = (len(matched_req) / len(req_norm)) * 100.0 if req_norm else 100.0
    pref_score = (len(matched_pref) / len(pref_norm)) * 100.0 if pref_norm else req_score

    if req_norm and pref_norm:
        final_score = 0.8 * req_score + 0.2 * pref_score
    elif req_norm:
        final_score = req_score
    else:
        final_score = pref_score

    all_matched = list(dict.fromkeys(matched_req + matched_pref))
    return round(min(max(final_score, 0.0), 100.0), 1), all_matched, missing_req, matched_pref


def _score_experience(profile: dict[str, Any], offer: dict[str, Any]) -> tuple[float, str]:
    """Évalue l'adéquation expérience / titre / domaine (score 0..100 + explication)."""
    experiences = profile.get("experiences") if isinstance(profile.get("experiences"), list) else []
    headline = (profile.get("headline") or "").strip()
    summary = (profile.get("summary") or "").strip()

    offer_title = (offer.get("title") or "").strip()
    offer_desc = (offer.get("description") or "").strip()
    min_years = offer.get("min_years_experience")

    exp_count = len(experiences)
    exp_text_parts = [headline, summary]
    for exp in experiences:
        if isinstance(exp, dict):
            exp_text_parts.extend([
                exp.get("role") or "",
                exp.get("company") or "",
                exp.get("description") or "",
            ])
    cand_tokens = _tokenize_words(" ".join(exp_text_parts))
    offer_tokens = _tokenize_words(f"{offer_title} {offer_desc}")

    overlap_ratio = (
        len(cand_tokens & offer_tokens) / max(len(offer_tokens), 1)
        if offer_tokens
        else 0.0
    )
    lexical_component = min(overlap_ratio * 240.0, 65.0)

    if exp_count >= 2:
        volume_component = 35.0
    elif exp_count == 1:
        volume_component = 25.0
    elif headline or summary:
        volume_component = 15.0
    else:
        volume_component = 5.0

    score = min(max(lexical_component + volume_component, 0.0), 100.0)

    if isinstance(min_years, (int, float)) and min_years > 0:
        estimated_years = float(exp_count) * 1.5
        if estimated_years < min_years:
            penalty = min((min_years - estimated_years) * 10.0, 25.0)
            score = max(score - penalty, 10.0)

    if exp_count == 0:
        reason = "Aucune expérience structurée renseignée ; score basé sur le titre et le résumé."
    else:
        reason = (
            f"{exp_count} expérience(s) analysée(s) face au poste « {offer_title or 'ciblé'} » "
            f"(alignement thématique observé)."
        )

    return round(score, 1), reason


def _score_context_and_preferences(profile: dict[str, Any], offer: dict[str, Any]) -> tuple[float, list[str]]:
    """Évalue localisation, télétravail, contrat et poste recherché (score 0..100 + notes)."""
    prefs = profile.get("preferences") if isinstance(profile.get("preferences"), dict) else {}
    target_role = _normalize_token(prefs.get("target_role") or "")
    pref_city = _normalize_token(prefs.get("city") or "")
    pref_contract = _normalize_token(prefs.get("contract_type") or "")
    pref_remote = bool(prefs.get("remote_allowed", False))

    offer_title = _normalize_token(offer.get("title") or "")
    offer_city = _normalize_token(offer.get("location") or "")
    offer_contract = _normalize_token(offer.get("contract_type") or "")
    offer_remote = bool(offer.get("remote_allowed", False))

    points: list[float] = []
    notes: list[str] = []

    # 1. Poste recherché
    if target_role:
        target_words = _tokenize_words(target_role)
        offer_words = _tokenize_words(offer_title)
        if target_role in offer_title or offer_title in target_role or (target_words & offer_words):
            points.append(100.0)
            notes.append("Intitulé aligné avec le poste recherché.")
        else:
            points.append(45.0)
            notes.append("Intitulé différent du poste cible indiqué.")
    else:
        points.append(70.0)

    # 2. Localisation & télétravail
    if pref_city:
        if pref_city in offer_city or offer_city in pref_city:
            points.append(100.0)
            notes.append(f"Localisation compatible ({offer.get('location')}).")
        elif pref_remote and offer_remote:
            points.append(85.0)
            notes.append("Ville différente mais télétravail compatible.")
        else:
            points.append(35.0)
            notes.append(f"Localisation différente ({offer.get('location') or 'non précisée'}).")
    else:
        points.append(80.0)

    # 3. Type de contrat
    if pref_contract and offer_contract:
        if pref_contract == offer_contract or pref_contract in offer_contract or offer_contract in pref_contract:
            points.append(100.0)
            notes.append(f"Type de contrat compatible ({offer.get('contract_type')}).")
        else:
            points.append(40.0)
            notes.append(f"Contrat ({offer.get('contract_type')}) différent de la préférence ({prefs.get('contract_type')}).")
    else:
        points.append(75.0)

    score = round(sum(points) / len(points), 1) if points else 70.0
    return score, notes


def compute_xai_match(profile: dict[str, Any], offer: dict[str, Any]) -> dict[str, Any]:
    """Calcule le score hybride explicable XAI (45 % compétences, 35 % expérience, 20 % contexte)."""
    skills_score, matched_skills, missing_skills, matched_pref = _score_skills(
        candidate_skills=profile.get("skills") or [],
        required_skills=offer.get("required_skills") or [],
        preferred_skills=offer.get("preferred_skills") or [],
    )
    exp_score, exp_reason = _score_experience(profile, offer)
    ctx_score, ctx_notes = _score_context_and_preferences(profile, offer)

    global_score = round(
        0.45 * skills_score + 0.35 * exp_score + 0.20 * ctx_score,
        1,
    )

    explanation_points: list[str] = []
    if matched_skills:
        explanation_points.append(
            f"Compétences validées correspondantes ({len(matched_skills)}) : {', '.join(matched_skills)}."
        )
    if missing_skills:
        explanation_points.append(
            f"Compétences non trouvées dans le profil validé : {', '.join(missing_skills)}."
        )
    if matched_pref:
        explanation_points.append(f"Atouts complémentaires détectés : {', '.join(matched_pref)}.")
    explanation_points.append(exp_reason)
    explanation_points.extend(ctx_notes)

    return {
        "global_score": global_score,
        "weights": {
            "skills": 0.45,
            "experience": 0.35,
            "context": 0.20,
        },
        "breakdown": {
            "skills_score": skills_score,
            "experience_score": exp_score,
            "context_score": ctx_score,
        },
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "explanation": explanation_points,
    }