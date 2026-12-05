from __future__ import annotations

import re
from datetime import date
from typing import Any

# Référentiel normalisé d'alias techniques et métiers (sans inventer de compétence absente)
SKILL_ALIASES: dict[str, str] = {
    "js": "javascript",
    "javascript": "javascript",
    "ts": "typescript",
    "typescript": "typescript",
    "postgres": "postgresql",
    "postgresql": "postgresql",
    "mysql": "mysql",
    "mongo": "mongodb",
    "mongodb": "mongodb",
    "ml": "machine learning",
    "machine learning": "machine learning",
    "apprentissage automatique": "machine learning",
    "dl": "deep learning",
    "deep learning": "deep learning",
    "apprentissage profond": "deep learning",
    "nlp": "nlp",
    "traitement du langage naturel": "nlp",
    "natural language processing": "nlp",
    "cv": "computer vision",
    "vision par ordinateur": "computer vision",
    "computer vision": "computer vision",
    "ia": "intelligence artificielle",
    "ai": "intelligence artificielle",
    "intelligence artificielle": "intelligence artificielle",
    "rest": "rest api",
    "rest api": "rest api",
    "api rest": "rest api",
    "restful": "rest api",
    "ci/cd": "ci/cd",
    "cicd": "ci/cd",
    "powerbi": "power bi",
    "power bi": "power bi",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "scikit-learn": "scikit-learn",
    "tf": "tensorflow",
    "tensorflow": "tensorflow",
    "pytorch": "pytorch",
    "k8s": "kubernetes",
    "kubernetes": "kubernetes",
    "gcp": "google cloud",
    "google cloud": "google cloud",
    "aws": "aws",
    "amazon web services": "aws",
    "html": "html/css",
    "css": "html/css",
    "html/css": "html/css",
}

_STOP_WORDS: set[str] = {
    "avec", "pour", "dans", "les", "des", "une", "sur", "par", "aux", "et",
    "ou", "de", "du", "la", "le", "en", "au", "the", "and", "for", "with",
    "projet", "projets", "équipe", "equipe", "développement", "developpement",
    "mise", "place", "gestion", "travail", "expérience", "experience", "poste",
    "mission", "missions", "réalisation", "realisation", "sein", "vers",
}

_MONTH_MAP: dict[str, int] = {
    "jan": 1, "janv": 1, "janvier": 1, "january": 1,
    "feb": 2, "fev": 2, "févr": 2, "février": 2, "fevrier": 2, "february": 2,
    "mar": 3, "mars": 3, "march": 3,
    "apr": 4, "avr": 4, "avril": 4, "april": 4,
    "may": 5, "mai": 5,
    "jun": 6, "juin": 6, "june": 6,
    "jul": 7, "juil": 7, "juillet": 7, "july": 7,
    "aug": 8, "aou": 8, "aoû": 8, "août": 8, "aout": 8, "august": 8,
    "sep": 9, "sept": 9, "septembre": 9, "september": 9,
    "oct": 10, "octobre": 10, "october": 10,
    "nov": 11, "novembre": 11, "november": 11,
    "dec": 12, "déc": 12, "décembre": 12, "decembre": 12, "december": 12,
}


def _normalize_token(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    return SKILL_ALIASES.get(cleaned, cleaned)


def _tokenize_words(text: str) -> set[str]:
    words = re.findall(r"[a-zàâäéèêëïîôùûüç0-9+#.-]{2,}", (text or "").lower())
    return {w for w in words if w not in _STOP_WORDS and not w.isdigit()}


def _parse_year_month(raw_date: str | None, is_end: bool = False) -> tuple[int, int] | None:
    """Extrait (année, mois) depuis une date CV libre ('2023', 'Septembre 2023', '09/2023', 'Présent')."""
    txt = (raw_date or "").strip().lower()
    if not txt:
        return None

    if any(k in txt for k in ("présent", "present", "actuel", "en cours", "current", "aujourd")):
        today = date.today()
        return today.year, today.month

    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", txt)
    if not year_match:
        return None
    year = int(year_match.group(1))

    # Recherche format numérique MM/YYYY ou YYYY-MM
    num_month_match = re.search(r"\b(0?[1-9]|1[0-2])[/\-](?:19\d{2}|20\d{2})\b", txt)
    if num_month_match:
        return year, int(num_month_match.group(1))

    iso_month_match = re.search(r"\b(?:19\d{2}|20\d{2})[/\-](0?[1-9]|1[0-2])\b", txt)
    if iso_month_match:
        return year, int(iso_month_match.group(1))

    # Recherche mois textuel
    for token in re.findall(r"[a-zàâäéèêëïîôùûüç]+", txt):
        if token in _MONTH_MAP:
            return year, _MONTH_MAP[token]

    return year, (12 if is_end else 1)


def _estimate_experience_years(experiences: list[dict[str, Any]]) -> tuple[float, bool]:
    """Calcule la durée cumulée d'expérience en années. Retourne (années, dates_exploitées)."""
    total_months = 0
    dated_entries = 0

    for exp in experiences:
        if not isinstance(exp, dict):
            continue
        start_ym = _parse_year_month(exp.get("start_date"), is_end=False)
        end_ym = _parse_year_month(exp.get("end_date"), is_end=True)

        if start_ym and end_ym:
            months = (end_ym[0] - start_ym[0]) * 12 + (end_ym[1] - start_ym[1]) + 1
            if months > 0:
                total_months += min(months, 120)
                dated_entries += 1
        elif start_ym:
            total_months += 12
            dated_entries += 1

    if dated_entries > 0:
        return round(total_months / 12.0, 1), True

    # Repli prudent si aucune date n'a été renseignée
    fallback_years = round(len(experiences) * 1.0, 1)
    return fallback_years, False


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
    """Évalue l'adéquation expérience / durée / domaine (score 0..100 + explication)."""
    experiences = [e for e in (profile.get("experiences") or []) if isinstance(e, dict)]
    headline = (profile.get("headline") or "").strip()
    summary = (profile.get("summary") or "").strip()

    offer_title = (offer.get("title") or "").strip()
    offer_desc = (offer.get("description") or "").strip()
    min_years = offer.get("min_years_experience")

    exp_count = len(experiences)
    estimated_years, has_real_dates = _estimate_experience_years(experiences)

    exp_text_parts = [headline, headline, summary]  # Double poids sur l'intitulé principal
    for exp in experiences:
        exp_text_parts.extend([
            exp.get("role") or "",
            exp.get("role") or "",
            exp.get("company") or "",
            exp.get("description") or "",
        ])

    cand_tokens = _tokenize_words(" ".join(exp_text_parts))
    offer_tokens = _tokenize_words(f"{offer_title} {offer_title} {offer_desc}")

    overlap_ratio = (
        len(cand_tokens & offer_tokens) / max(len(offer_tokens), 1)
        if offer_tokens
        else 0.0
    )
    lexical_component = min(overlap_ratio * 230.0, 65.0)

    if estimated_years >= 3.0 or exp_count >= 3:
        volume_component = 35.0
    elif estimated_years >= 1.5 or exp_count == 2:
        volume_component = 28.0
    elif estimated_years >= 0.5 or exp_count == 1:
        volume_component = 22.0
    elif headline or summary:
        volume_component = 14.0
    else:
        volume_component = 5.0

    score = min(max(lexical_component + volume_component, 0.0), 100.0)

    seniority_note = ""
    if isinstance(min_years, (int, float)) and min_years > 0:
        if estimated_years < min_years:
            penalty = min((min_years - estimated_years) * 9.0, 22.0)
            score = max(score - penalty, 12.0)
            seniority_note = f" (séniorité estimée : {estimated_years} an(s) vs {min_years} an(s) demandés)"
        else:
            seniority_note = f" (séniorité estimée : {estimated_years} an(s), conforme aux {min_years} an(s) attendus)"

    if exp_count == 0:
        reason = "Aucune expérience structurée renseignée ; score basé sur le titre et le résumé."
    else:
        date_precision = f"~{estimated_years} an(s)" if has_real_dates else f"{exp_count} expérience(s)"
        reason = (
            f"Parcours analysé ({date_precision}) face au poste « {offer_title or 'ciblé'} »"
            f"{seniority_note}."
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
        points.append(75.0)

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
            notes.append(
                f"Contrat ({offer.get('contract_type')}) différent de la préférence ({prefs.get('contract_type')})."
            )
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
            f"Compétences demandées absentes du profil validé : {', '.join(missing_skills)}."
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