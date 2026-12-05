from __future__ import annotations

import base64
import io
import re
from typing import Any

from app.services.matching_engine import compute_xai_match


def _norm(val: Any) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()


def _skill_key(skill: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", skill.lower())


def _build_docx_bytes(
    candidate_name: str,
    tailored_headline: str,
    tailored_summary: str,
    prioritized_skills: list[str],
    highlighted_experiences: list[dict[str, Any]],
    educations: list[dict[str, Any]],
    languages: list[dict[str, Any]],
    offer: dict[str, Any],
) -> bytes | None:
    try:
        from docx import Document  # type: ignore
    except Exception:
        return None

    doc = Document()
    if candidate_name:
        doc.add_heading(candidate_name, level=0)
    doc.add_heading(tailored_headline, level=1)

    p_target = doc.add_paragraph()
    p_target.add_run(
        f"Candidature ciblée : {_norm(offer.get('title'))} — {_norm(offer.get('company'))} "
        f"({_norm(offer.get('location')) or 'Non précisé'})"
    ).italic = True

    doc.add_heading("Résumé professionnel", level=2)
    doc.add_paragraph(tailored_summary)

    doc.add_heading("Compétences clés (priorisées pour le poste)", level=2)
    doc.add_paragraph(", ".join(prioritized_skills) if prioritized_skills else "Aucune compétence renseignée.")

    doc.add_heading("Expériences professionnelles", level=2)
    if highlighted_experiences:
        for exp in highlighted_experiences:
            role = _norm(exp.get("role")) or "Poste"
            company = _norm(exp.get("company")) or "Entreprise"
            period = " — ".join(
                p for p in [_norm(exp.get("start_date")), _norm(exp.get("end_date"))] if p
            )
            header = f"{role} | {company}" + (f" ({period})" if period else "")
            doc.add_heading(header, level=3)
            desc = _norm(exp.get("description"))
            if desc:
                doc.add_paragraph(desc)
    else:
        doc.add_paragraph("Aucune expérience renseignée.")

    if educations:
        doc.add_heading("Formations", level=2)
        for edu in educations:
            deg = _norm(edu.get("degree")) or "Diplôme"
            inst = _norm(edu.get("institution")) or "Établissement"
            yr = _norm(edu.get("year"))
            line = f"{deg} — {inst}" + (f" ({yr})" if yr else "")
            doc.add_paragraph(line, style="List Bullet")

    if languages:
        doc.add_heading("Langues", level=2)
        langs_txt = ", ".join(
            f"{_norm(lg.get('name'))}" + (f" ({_norm(lg.get('level'))})" if _norm(lg.get("level")) else "")
            for lg in languages
            if _norm(lg.get("name"))
        )
        if langs_txt:
            doc.add_paragraph(langs_txt)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def tailor_cv_to_offer(
    profile: dict[str, Any],
    offer: dict[str, Any],
    candidate_name: str = "Candidat",
) -> dict[str, Any]:
    """
    Adapte et réorganise un CV validé selon une offre sélectionnée sans inventer
    de compétences, expériences ou diplômes absents du profil d'origine.
    """
    match_info = compute_xai_match(profile, offer)
    matched_skills_raw = [str(s) for s in (match_info.get("matched_skills") or []) if str(s).strip()]
    missing_skills = [str(s) for s in (match_info.get("missing_skills") or []) if str(s).strip()]

    raw_skills = [_norm(s) for s in (profile.get("skills") or []) if _norm(s)]
    seen_skill_keys: set[str] = set()
    unique_skills: list[str] = []
    for sk in raw_skills:
        k = _skill_key(sk)
        if k and k not in seen_skill_keys:
            seen_skill_keys.add(k)
            unique_skills.append(sk)

    matched_keys = {_skill_key(s) for s in matched_skills_raw}
    prioritized_skills = [s for s in unique_skills if _skill_key(s) in matched_keys] + [
        s for s in unique_skills if _skill_key(s) not in matched_keys
    ]

    offer_title = _norm(offer.get("title")) or "Poste ciblé"
    offer_company = _norm(offer.get("company")) or "Entreprise"
    base_headline = _norm(profile.get("headline")) or "Profil Professionnel"

    # Titre adapté : conserve le positionnement réel du candidat tout en l'alignant sur l'offre
    if offer_title.lower() in base_headline.lower():
        tailored_headline = base_headline
    else:
        tailored_headline = f"{base_headline} — Candidature {offer_title}"

    base_summary = _norm(profile.get("summary"))
    top_matched_str = ", ".join(prioritized_skills[:5]) if prioritized_skills else "vos compétences validées"

    if base_summary:
        tailored_summary = (
            f"{base_summary} Positionnement ciblé sur le poste de {offer_title} chez {offer_company}, "
            f"en mettant en avant les compétences validées suivantes : {top_matched_str}."
        )
    else:
        tailored_summary = (
            f"Profil aligné sur le poste de {offer_title} chez {offer_company}, "
            f"appuyé sur les compétences validées suivantes : {top_matched_str}."
        )

    # Classement des expériences selon la pertinence avec l'offre (sans modifier les faits)
    offer_terms = {
        tok
        for tok in re.findall(
            r"[a-zA-Zéèêàçùîôû0-9+#.-]{3,}",
            f"{offer_title} {' '.join(offer.get('required_skills') or [])} {' '.join(offer.get('preferred_skills') or [])}".lower(),
        )
    }

    experiences = [dict(e) for e in (profile.get("experiences") or []) if isinstance(e, dict)]

    def _exp_relevance(exp: dict[str, Any]) -> tuple[int, int]:
        blob = f"{_norm(exp.get('role'))} {_norm(exp.get('company'))} {_norm(exp.get('description'))}".lower()
        hits = sum(1 for tok in offer_terms if tok in blob)
        has_desc = 1 if _norm(exp.get("description")) else 0
        return (hits, has_desc)

    highlighted_experiences = sorted(experiences, key=_exp_relevance, reverse=True)

    educations = [dict(ed) for ed in (profile.get("educations") or []) if isinstance(ed, dict)]
    languages = [dict(lg) for lg in (profile.get("languages") or []) if isinstance(lg, dict)]

    guardrails: list[str] = [
        "Zéro hallucination : seules les compétences, expériences et formations présentes dans votre CV validé sont utilisées.",
    ]
    if missing_skills:
        guardrails.append(
            "Compétences demandées par l'offre non présentes dans votre CV (non ajoutées) : "
            + ", ".join(missing_skills)
            + "."
        )
    else:
        guardrails.append("Toutes les compétences clés identifiées sur l'offre sont couvertes par votre CV validé.")

    # Construction du document Markdown téléchargeable
    md_lines: list[str] = [
        f"# {_norm(candidate_name)}",
        f"## {tailored_headline}",
        "",
        f"**Offre ciblée :** {offer_title} — {offer_company}"
        + (f" ({_norm(offer.get('location'))})" if _norm(offer.get("location")) else ""),
        f"**Score XAI de correspondance :** {float(match_info.get('global_score') or 0.0):.1f} %",
        "",
        "### Résumé professionnel",
        tailored_summary,
        "",
        "### Compétences clés (ordre de priorité pour l'offre)",
        ", ".join(prioritized_skills) if prioritized_skills else "Aucune compétence renseignée.",
        "",
        "### Expériences professionnelles",
    ]

    if highlighted_experiences:
        for exp in highlighted_experiences:
            role = _norm(exp.get("role")) or "Poste"
            company = _norm(exp.get("company")) or "Entreprise"
            period = " — ".join(
                p for p in [_norm(exp.get("start_date")), _norm(exp.get("end_date"))] if p
            )
            md_lines.append(f"#### {role} — {company}" + (f" ({period})" if period else ""))
            desc = _norm(exp.get("description"))
            if desc:
                md_lines.append(desc)
            md_lines.append("")
    else:
        md_lines.extend(["Aucune expérience renseignée.", ""])

    if educations:
        md_lines.append("### Formations")
        for edu in educations:
            deg = _norm(edu.get("degree")) or "Diplôme"
            inst = _norm(edu.get("institution")) or "Établissement"
            yr = _norm(edu.get("year"))
            md_lines.append(f"- {deg} — {inst}" + (f" ({yr})" if yr else ""))
        md_lines.append("")

    if languages:
        md_lines.append("### Langues")
        for lg in languages:
            name = _norm(lg.get("name"))
            if not name:
                continue
            lvl = _norm(lg.get("level"))
            md_lines.append(f"- {name}" + (f" : {lvl}" if lvl else ""))
        md_lines.append("")

    md_content = "\n".join(md_lines).strip() + "\n"
    docx_bytes = _build_docx_bytes(
        candidate_name=candidate_name,
        tailored_headline=tailored_headline,
        tailored_summary=tailored_summary,
        prioritized_skills=prioritized_skills,
        highlighted_experiences=highlighted_experiences,
        educations=educations,
        languages=languages,
        offer=offer,
    )

    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"CV_{offer_title}_{offer_company}").strip("_")[:60] or "CV_adapte"

    return {
        "offer": {
            "id": offer.get("id"),
            "title": offer_title,
            "company": offer_company,
            "location": _norm(offer.get("location")),
            "source": _norm(offer.get("source")),
        },
        "global_score": float(match_info.get("global_score") or 0.0),
        "tailored_headline": tailored_headline,
        "tailored_summary": tailored_summary,
        "prioritized_skills": prioritized_skills,
        "matched_skills": matched_skills_raw,
        "missing_skills": missing_skills,
        "highlighted_experiences": highlighted_experiences,
        "guardrails": guardrails,
        "markdown_content": md_content,
        "markdown_filename": f"{safe_slug}.md",
        "docx_base64": base64.b64encode(docx_bytes).decode("ascii") if docx_bytes else None,
        "docx_filename": f"{safe_slug}.docx" if docx_bytes else None,
    }