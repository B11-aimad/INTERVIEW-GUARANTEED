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


def _split_experience_bullets(description: str) -> list[str]:
    """Découpe une description d'expérience en puces claires lisibles par les systèmes ATS."""
    clean = _norm(description)
    if not clean:
        return []
    parts = [
        _norm(p.lstrip("•-*–— "))
        for p in re.split(r"\s*\|\s*|;\s*|\.\s+(?=[A-ZÀ-Ü])", clean)
        if _norm(p.lstrip("•-*–— "))
    ]
    return parts if parts else [clean]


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
        from docx.shared import Inches, Pt, RGBColor  # type: ignore
    except Exception:
        return None

    doc = Document()

    # Marges équilibrées et structure monoclonne 100% lisible par les parseurs ATS
    for section in doc.sections:
        section.top_margin = Inches(0.65)
        section.bottom_margin = Inches(0.65)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)

    name_p = doc.add_paragraph()
    name_run = name_p.add_run(_norm(candidate_name) or "Candidat")
    name_run.bold = True
    name_run.font.size = Pt(18)
    name_run.font.color.rgb = RGBColor(11, 25, 44)

    role_p = doc.add_paragraph()
    role_run = role_p.add_run(tailored_headline)
    role_run.bold = True
    role_run.font.size = Pt(12)
    role_run.font.color.rgb = RGBColor(10, 110, 209)

    target_bits = [
        p
        for p in [
            _norm(offer.get("title")),
            _norm(offer.get("company")),
            _norm(offer.get("location")),
            _norm(offer.get("contract_type")),
        ]
        if p
    ]
    if target_bits:
        meta_p = doc.add_paragraph()
        meta_run = meta_p.add_run("Poste visé : " + " • ".join(target_bits))
        meta_run.font.size = Pt(9.5)
        meta_run.font.color.rgb = RGBColor(100, 116, 139)

    def _add_ats_heading(title_text: str) -> None:
        h_p = doc.add_paragraph()
        h_p.paragraph_format.space_before = Pt(10)
        h_p.paragraph_format.space_after = Pt(3)
        h_run = h_p.add_run(title_text.upper())
        h_run.bold = True
        h_run.font.size = Pt(10.5)
        h_run.font.color.rgb = RGBColor(11, 25, 44)

    _add_ats_heading("Résumé professionnel")
    sum_p = doc.add_paragraph(tailored_summary)
    sum_p.paragraph_format.space_after = Pt(4)

    _add_ats_heading("Compétences clés")
    skills_txt = " • ".join(prioritized_skills) if prioritized_skills else "Aucune compétence renseignée."
    sk_p = doc.add_paragraph(skills_txt)
    sk_p.paragraph_format.space_after = Pt(4)

    _add_ats_heading("Expériences professionnelles")
    if highlighted_experiences:
        for exp in highlighted_experiences:
            role = _norm(exp.get("role")) or "Poste"
            company = _norm(exp.get("company")) or "Entreprise"
            period = " — ".join(
                p for p in [_norm(exp.get("start_date")), _norm(exp.get("end_date"))] if p
            )
            title_line = f"{role} — {company}" + (f" ({period})" if period else "")
            xp_head = doc.add_paragraph()
            xp_head.paragraph_format.space_before = Pt(4)
            xp_head.paragraph_format.space_after = Pt(1)
            xp_run = xp_head.add_run(title_line)
            xp_run.bold = True

            for bullet in _split_experience_bullets(str(exp.get("description") or "")):
                b_p = doc.add_paragraph(bullet, style="List Bullet")
                b_p.paragraph_format.space_before = Pt(0)
                b_p.paragraph_format.space_after = Pt(1.5)
    else:
        doc.add_paragraph("Aucune expérience renseignée.")

    if educations:
        _add_ats_heading("Formations")
        for edu in educations:
            deg = _norm(edu.get("degree")) or "Diplôme"
            inst = _norm(edu.get("institution")) or "Établissement"
            yr = _norm(edu.get("year"))
            line = f"{deg} — {inst}" + (f" ({yr})" if yr else "")
            e_p = doc.add_paragraph(line, style="List Bullet")
            e_p.paragraph_format.space_after = Pt(1.5)

    if languages:
        _add_ats_heading("Langues")
        langs_items = [
            f"{_norm(lg.get('name'))}" + (f" ({_norm(lg.get('level'))})" if _norm(lg.get("level")) else "")
            for lg in languages
            if _norm(lg.get("name"))
        ]
        if langs_items:
            doc.add_paragraph(" • ".join(langs_items))

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _to_pdf_latin1(text: str) -> str:
    replacements = {
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "—": "-",
        "–": "-",
        "•": "-",
        "…": "...",
        "✓": "[OK]",
        "✕": "[x]",
        "↔": "<->",
    }
    cleaned = str(text or "")
    for src, dst in replacements.items():
        cleaned = cleaned.replace(src, dst)
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")


def _build_pdf_bytes(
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
        from fpdf import FPDF  # type: ignore
    except Exception:
        return None

    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_margins(left=16, top=15, right=16)
    pdf.add_page()
    usable_w = pdf.w - pdf.l_margin - pdf.r_margin

    def _section_title(label: str) -> None:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(11, 25, 44)
        pdf.cell(usable_w, 6, _to_pdf_latin1(label.upper()), ln=1)
        pdf.set_draw_color(203, 213, 225)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + usable_w, pdf.get_y())
        pdf.ln(2)
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(30, 41, 59)

    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(11, 25, 44)
    pdf.cell(usable_w, 8, _to_pdf_latin1(_norm(candidate_name) or "Candidat"), ln=1)

    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(10, 110, 209)
    pdf.multi_cell(usable_w, 5.5, _to_pdf_latin1(tailored_headline))

    target_bits = [
        p
        for p in [
            _norm(offer.get("title")),
            _norm(offer.get("company")),
            _norm(offer.get("location")),
        ]
        if p
    ]
    if target_bits:
        pdf.set_font("Helvetica", "I", 9)
        pdf.set_text_color(100, 116, 139)
        pdf.multi_cell(usable_w, 5, _to_pdf_latin1("Offre ciblee : " + " | ".join(target_bits)))

    _section_title("Resume professionnel")
    pdf.multi_cell(usable_w, 5, _to_pdf_latin1(tailored_summary))

    _section_title("Competences cles")
    skills_str = " | ".join(prioritized_skills) if prioritized_skills else "Aucune competence renseignee."
    pdf.multi_cell(usable_w, 5, _to_pdf_latin1(skills_str))

    _section_title("Experiences professionnelles")
    if highlighted_experiences:
        for exp in highlighted_experiences:
            role = _norm(exp.get("role")) or "Poste"
            company = _norm(exp.get("company")) or "Entreprise"
            period = " - ".join(
                p for p in [_norm(exp.get("start_date")), _norm(exp.get("end_date"))] if p
            )
            header = f"{role} | {company}" + (f" ({period})" if period else "")
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(15, 23, 42)
            pdf.multi_cell(usable_w, 5, _to_pdf_latin1(header))

            pdf.set_font("Helvetica", "", 9.5)
            pdf.set_text_color(51, 65, 85)
            for bullet in _split_experience_bullets(str(exp.get("description") or "")):
                pdf.multi_cell(usable_w, 4.8, _to_pdf_latin1(f"  - {bullet}"))
            pdf.ln(1.5)
    else:
        pdf.multi_cell(usable_w, 5, _to_pdf_latin1("Aucune experience renseignee."))

    if educations:
        _section_title("Formations")
        for edu in educations:
            deg = _norm(edu.get("degree")) or "Diplome"
            inst = _norm(edu.get("institution")) or "Etablissement"
            yr = _norm(edu.get("year"))
            line = f"- {deg} - {inst}" + (f" ({yr})" if yr else "")
            pdf.multi_cell(usable_w, 5, _to_pdf_latin1(line))

    if languages:
        _section_title("Langues")
        langs_items = [
            f"{_norm(lg.get('name'))}" + (f" ({_norm(lg.get('level'))})" if _norm(lg.get("level")) else "")
            for lg in languages
            if _norm(lg.get("name"))
        ]
        if langs_items:
            pdf.multi_cell(usable_w, 5, _to_pdf_latin1(" | ".join(langs_items)))

    raw_out = pdf.output(dest="S")
    if isinstance(raw_out, (bytes, bytearray)):
        return bytes(raw_out)
    return str(raw_out).encode("latin-1", errors="replace")


def tailor_cv_to_offer(
    profile: dict[str, Any],
    offer: dict[str, Any],
    candidate_name: str = "Candidat",
) -> dict[str, Any]:
    """
    Adapte et réorganise un CV validé selon une offre sélectionnée (format anti-ATS)
    sans inventer de compétences, expériences ou diplômes absents du profil d'origine.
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

    if offer_title.lower() in base_headline.lower():
        tailored_headline = base_headline
    else:
        tailored_headline = f"{base_headline} — {offer_title}"

    base_summary = _norm(profile.get("summary"))
    top_matched_str = ", ".join(prioritized_skills[:5]) if prioritized_skills else "vos compétences validées"

    if base_summary:
        tailored_summary = (
            f"{base_summary} Positionnement aligné sur le poste de {offer_title} chez {offer_company}, "
            f"en mettant en avant les compétences validées suivantes : {top_matched_str}."
        )
    else:
        tailored_summary = (
            f"Profil aligné sur le poste de {offer_title} chez {offer_company}, "
            f"appuyé sur les compétences validées suivantes : {top_matched_str}."
        )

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
        "Mise en page anti-ATS : structure monoclonne linéaire, titres standardisés et puces sans tableaux complexes.",
    ]
    if missing_skills:
        guardrails.append(
            "Compétences demandées par l'offre non présentes dans votre CV (non ajoutées) : "
            + ", ".join(missing_skills)
            + "."
        )
    else:
        guardrails.append("Toutes les compétences clés identifiées sur l'offre sont couvertes par votre CV validé.")

    md_lines: list[str] = [
        f"# {_norm(candidate_name) or 'Candidat'}",
        f"## {tailored_headline}",
        "",
        f"**Offre ciblée :** {offer_title} — {offer_company}"
        + (f" ({_norm(offer.get('location'))})" if _norm(offer.get("location")) else ""),
        f"**Score XAI de correspondance :** {float(match_info.get('global_score') or 0.0):.1f} %",
        "",
        "### Résumé professionnel",
        tailored_summary,
        "",
        "### Compétences clés",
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
            bullets = _split_experience_bullets(str(exp.get("description") or ""))
            for b in bullets:
                md_lines.append(f"- {b}")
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
    pdf_bytes = _build_pdf_bytes(
        candidate_name=candidate_name,
        tailored_headline=tailored_headline,
        tailored_summary=tailored_summary,
        prioritized_skills=prioritized_skills,
        highlighted_experiences=highlighted_experiences,
        educations=educations,
        languages=languages,
        offer=offer,
    )

    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"CV_ATS_{offer_title}_{offer_company}").strip("_")[:60] or "CV_ATS_adapte"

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
        "pdf_base64": base64.b64encode(pdf_bytes).decode("ascii") if pdf_bytes else None,
        "pdf_filename": f"{safe_slug}.pdf" if pdf_bytes else None,
    }