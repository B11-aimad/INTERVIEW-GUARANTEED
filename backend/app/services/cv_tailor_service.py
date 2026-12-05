from __future__ import annotations

import base64
from datetime import datetime
import io
import re
from typing import Any
from zoneinfo import ZoneInfo

from app.services.matching_engine import compute_xai_match


def _norm(val: Any) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()


def _skill_key(skill: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", skill.lower())


def _split_experience_bullets(description: str, max_bullets: int = 3) -> list[str]:
    """Découpe une description d'expérience en puces claires lisibles par les systèmes ATS."""
    clean = _norm(description)
    if not clean:
        return []
    parts = [
        _norm(p.lstrip("•-*–— "))
        for p in re.split(r"\s*\|\s*|;\s*|\.\s+(?=[A-ZÀ-Ü])", clean)
        if _norm(p.lstrip("•-*–— "))
    ]
    bullets = parts if parts else [clean]
    return bullets[:max_bullets]


def _estimate_layout_mode(
    summary: str,
    skills: list[str],
    experiences: list[dict[str, Any]],
    educations: list[dict[str, Any]],
) -> str:
    """Choisit 'one_page' pour un CV concis d'une page ou 'two_pages' si les détails sont denses."""
    total_chars = len(summary) + sum(len(s) for s in skills)
    total_bullets = 0
    for exp in experiences:
        desc = _norm(exp.get("description"))
        total_chars += len(desc) + len(_norm(exp.get("role"))) + len(_norm(exp.get("company")))
        total_bullets += len(_split_experience_bullets(desc, max_bullets=4))
    total_chars += sum(len(_norm(ed.get("degree"))) + len(_norm(ed.get("institution"))) for ed in educations)

    if len(experiences) >= 4 or total_bullets >= 8 or total_chars >= 1650:
        return "two_pages"
    return "one_page"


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


def _build_docx_bytes(
    tailored_headline: str,
    tailored_summary: str,
    prioritized_skills: list[str],
    highlighted_experiences: list[dict[str, Any]],
    educations: list[dict[str, Any]],
    languages: list[dict[str, Any]],
    offer: dict[str, Any],
    layout_mode: str,
) -> bytes | None:
    try:
        from docx import Document  # type: ignore
        from docx.shared import Inches, Pt, RGBColor  # type: ignore
    except Exception:
        return None

    is_compact = layout_mode == "one_page"
    doc = Document()

    for section in doc.sections:
        v_margin = Inches(0.45 if is_compact else 0.65)
        h_margin = Inches(0.60 if is_compact else 0.72)
        section.top_margin = v_margin
        section.bottom_margin = v_margin
        section.left_margin = h_margin
        section.right_margin = h_margin

    base_font_pt = 9.5 if is_compact else 10.2
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(base_font_pt)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)

    role_p = doc.add_paragraph()
    role_p.paragraph_format.space_before = Pt(0)
    role_p.paragraph_format.space_after = Pt(2)
    role_run = role_p.add_run(tailored_headline)
    role_run.bold = True
    role_run.font.size = Pt(13.5 if is_compact else 14.5)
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
        meta_p.paragraph_format.space_before = Pt(0)
        meta_p.paragraph_format.space_after = Pt(4 if is_compact else 6)
        meta_run = meta_p.add_run("Cible : " + " • ".join(target_bits))
        meta_run.font.size = Pt(8.8 if is_compact else 9.5)
        meta_run.font.color.rgb = RGBColor(100, 116, 139)

    def _add_ats_heading(title_text: str) -> None:
        h_p = doc.add_paragraph()
        h_p.paragraph_format.space_before = Pt(6.5 if is_compact else 9.5)
        h_p.paragraph_format.space_after = Pt(2 if is_compact else 3)
        h_p.paragraph_format.keep_with_next = True
        h_run = h_p.add_run(title_text.upper())
        h_run.bold = True
        h_run.font.size = Pt(9.8 if is_compact else 10.5)
        h_run.font.color.rgb = RGBColor(11, 25, 44)

    _add_ats_heading("Résumé professionnel")
    sum_p = doc.add_paragraph(tailored_summary)
    sum_p.paragraph_format.space_before = Pt(0)
    sum_p.paragraph_format.space_after = Pt(2 if is_compact else 4)
    sum_p.paragraph_format.line_spacing = 1.08 if is_compact else 1.15

    _add_ats_heading("Compétences clés")
    skills_limit = 12 if is_compact else 20
    shown_skills = prioritized_skills[:skills_limit]
    skills_txt = " • ".join(shown_skills) if shown_skills else "Aucune compétence renseignée."
    sk_p = doc.add_paragraph(skills_txt)
    sk_p.paragraph_format.space_before = Pt(0)
    sk_p.paragraph_format.space_after = Pt(2 if is_compact else 4)
    sk_p.paragraph_format.line_spacing = 1.08 if is_compact else 1.15

    _add_ats_heading("Expériences professionnelles")
    exps_to_render = highlighted_experiences[:3] if is_compact else highlighted_experiences
    bullets_per_exp = 2 if is_compact else 3
    if exps_to_render:
        for exp in exps_to_render:
            role = _norm(exp.get("role")) or "Poste"
            company = _norm(exp.get("company")) or "Entreprise"
            period = " — ".join(
                p for p in [_norm(exp.get("start_date")), _norm(exp.get("end_date"))] if p
            )
            title_line = f"{role} — {company}" + (f" ({period})" if period else "")
            xp_head = doc.add_paragraph()
            xp_head.paragraph_format.space_before = Pt(2.5 if is_compact else 4.5)
            xp_head.paragraph_format.space_after = Pt(0.5)
            xp_head.paragraph_format.keep_with_next = True
            xp_run = xp_head.add_run(title_line)
            xp_run.bold = True
            xp_run.font.size = Pt(9.5 if is_compact else 10.2)

            for bullet in _split_experience_bullets(str(exp.get("description") or ""), max_bullets=bullets_per_exp):
                b_p = doc.add_paragraph(bullet, style="List Bullet")
                b_p.paragraph_format.space_before = Pt(0)
                b_p.paragraph_format.space_after = Pt(0.8 if is_compact else 1.5)
                b_p.paragraph_format.line_spacing = 1.05 if is_compact else 1.14
    else:
        doc.add_paragraph("Aucune expérience renseignée.")

    if educations:
        _add_ats_heading("Formations")
        edus_to_render = educations[:2] if is_compact else educations
        for edu in edus_to_render:
            deg = _norm(edu.get("degree")) or "Diplôme"
            inst = _norm(edu.get("institution")) or "Établissement"
            yr = _norm(edu.get("year"))
            line = f"{deg} — {inst}" + (f" ({yr})" if yr else "")
            e_p = doc.add_paragraph(line, style="List Bullet")
            e_p.paragraph_format.space_before = Pt(0)
            e_p.paragraph_format.space_after = Pt(0.8 if is_compact else 1.5)

    if languages:
        langs_items = [
            f"{_norm(lg.get('name'))}" + (f" ({_norm(lg.get('level'))})" if _norm(lg.get("level")) else "")
            for lg in languages
            if _norm(lg.get("name"))
        ]
        if langs_items:
            _add_ats_heading("Langues")
            l_p = doc.add_paragraph(" • ".join(langs_items))
            l_p.paragraph_format.space_before = Pt(0)
            l_p.paragraph_format.space_after = Pt(0)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _build_pdf_bytes(
    tailored_headline: str,
    tailored_summary: str,
    prioritized_skills: list[str],
    highlighted_experiences: list[dict[str, Any]],
    educations: list[dict[str, Any]],
    languages: list[dict[str, Any]],
    offer: dict[str, Any],
    layout_mode: str,
) -> bytes | None:
    try:
        from fpdf import FPDF  # type: ignore
    except Exception:
        return None

    is_compact = layout_mode == "one_page"
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=11 if is_compact else 15)
    pdf.set_margins(left=14 if is_compact else 16, top=11 if is_compact else 15, right=14 if is_compact else 16)
    pdf.add_page()
    usable_w = pdf.w - pdf.l_margin - pdf.r_margin

    body_pt = 9.0 if is_compact else 10.0
    line_h = 4.2 if is_compact else 5.0
    sec_gap = 1.8 if is_compact else 3.0

    def _section_title(label: str) -> None:
        pdf.ln(sec_gap)
        pdf.set_font("Helvetica", "B", 9.8 if is_compact else 10.8)
        pdf.set_text_color(11, 25, 44)
        pdf.cell(usable_w, 5.2 if is_compact else 6.0, _to_pdf_latin1(label.upper()), ln=1)
        pdf.set_draw_color(203, 213, 225)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + usable_w, pdf.get_y())
        pdf.ln(1.4 if is_compact else 2.0)
        pdf.set_font("Helvetica", "", body_pt)
        pdf.set_text_color(30, 41, 59)

    pdf.set_font("Helvetica", "B", 13.5 if is_compact else 14.5)
    pdf.set_text_color(10, 110, 209)
    pdf.multi_cell(usable_w, 5.5 if is_compact else 6.2, _to_pdf_latin1(tailored_headline))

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
        pdf.set_font("Helvetica", "I", 8.5 if is_compact else 9.2)
        pdf.set_text_color(100, 116, 139)
        pdf.multi_cell(usable_w, 4.4 if is_compact else 5.0, _to_pdf_latin1("Cible : " + " | ".join(target_bits)))

    _section_title("Resume professionnel")
    pdf.multi_cell(usable_w, line_h, _to_pdf_latin1(tailored_summary))

    _section_title("Competences cles")
    skills_limit = 12 if is_compact else 20
    shown_skills = prioritized_skills[:skills_limit]
    skills_str = " | ".join(shown_skills) if shown_skills else "Aucune competence renseignee."
    pdf.multi_cell(usable_w, line_h, _to_pdf_latin1(skills_str))

    _section_title("Experiences professionnelles")
    exps_to_render = highlighted_experiences[:3] if is_compact else highlighted_experiences
    bullets_per_exp = 2 if is_compact else 3
    if exps_to_render:
        for exp in exps_to_render:
            role = _norm(exp.get("role")) or "Poste"
            company = _norm(exp.get("company")) or "Entreprise"
            period = " - ".join(
                p for p in [_norm(exp.get("start_date")), _norm(exp.get("end_date"))] if p
            )
            header = f"{role} | {company}" + (f" ({period})" if period else "")
            pdf.set_font("Helvetica", "B", body_pt)
            pdf.set_text_color(15, 23, 42)
            pdf.multi_cell(usable_w, line_h, _to_pdf_latin1(header))

            pdf.set_font("Helvetica", "", 8.8 if is_compact else 9.5)
            pdf.set_text_color(51, 65, 85)
            for bullet in _split_experience_bullets(str(exp.get("description") or ""), max_bullets=bullets_per_exp):
                pdf.multi_cell(usable_w, 4.0 if is_compact else 4.8, _to_pdf_latin1(f"  - {bullet}"))
            pdf.ln(0.8 if is_compact else 1.5)
    else:
        pdf.multi_cell(usable_w, line_h, _to_pdf_latin1("Aucune experience renseignee."))

    if educations:
        _section_title("Formations")
        edus_to_render = educations[:2] if is_compact else educations
        for edu in edus_to_render:
            deg = _norm(edu.get("degree")) or "Diplome"
            inst = _norm(edu.get("institution")) or "Etablissement"
            yr = _norm(edu.get("year"))
            line = f"- {deg} - {inst}" + (f" ({yr})" if yr else "")
            pdf.multi_cell(usable_w, line_h, _to_pdf_latin1(line))

    if languages:
        langs_items = [
            f"{_norm(lg.get('name'))}" + (f" ({_norm(lg.get('level'))})" if _norm(lg.get("level")) else "")
            for lg in languages
            if _norm(lg.get("name"))
        ]
        if langs_items:
            _section_title("Langues")
            pdf.multi_cell(usable_w, line_h, _to_pdf_latin1(" | ".join(langs_items)))

    raw_out = pdf.output(dest="S")
    if isinstance(raw_out, (bytes, bytearray)):
        return bytes(raw_out)
    return str(raw_out).encode("latin-1", errors="replace")


def _build_cover_letter_docx_bytes(
    candidate_name: str,
    contact_lines: list[str],
    recipient_lines: list[str],
    place_date_line: str,
    subject_line: str,
    salutation_line: str,
    body_paragraphs: list[str],
    closing_line: str,
) -> bytes | None:
    try:
        from docx import Document  # type: ignore
        from docx.enum.text import WD_ALIGN_PARAGRAPH  # type: ignore
        from docx.oxml import OxmlElement  # type: ignore
        from docx.oxml.ns import qn  # type: ignore
        from docx.shared import Inches, Pt, RGBColor  # type: ignore
    except Exception:
        return None

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.65)
        section.bottom_margin = Inches(0.65)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.2)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)

    def _clear_table_borders(tbl: Any) -> None:
        tblPr = tbl._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = OxmlElement(f"w:{edge}")
            el.set(qn("w:val"), "none")
            borders.append(el)
        tblPr.append(borders)

    top_tbl = doc.add_table(rows=1, cols=2)
    top_tbl.autofit = False
    _clear_table_borders(top_tbl)

    left_cell = top_tbl.cell(0, 0)
    right_cell = top_tbl.cell(0, 1)
    left_cell.width = Inches(3.5)
    right_cell.width = Inches(3.5)

    lp0 = left_cell.paragraphs[0]
    lp0.paragraph_format.space_before = Pt(0)
    lp0.paragraph_format.space_after = Pt(2)
    r_name = lp0.add_run((_norm(candidate_name) or "Candidat").upper())
    r_name.bold = True
    r_name.font.size = Pt(11.5)
    r_name.font.color.rgb = RGBColor(11, 25, 44)

    for idx_c, cline in enumerate(contact_lines):
        pc = left_cell.add_paragraph()
        pc.paragraph_format.space_before = Pt(0)
        pc.paragraph_format.space_after = Pt(1.5 if idx_c < len(contact_lines) - 1 else 0)
        rc = pc.add_run(cline)
        rc.font.size = Pt(9.5)
        rc.font.color.rgb = RGBColor(71, 85, 105)

    rp0 = right_cell.paragraphs[0]
    rp0.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rp0.paragraph_format.space_before = Pt(0)
    rp0.paragraph_format.space_after = Pt(2)
    r_dest_hdr = rp0.add_run("Destinataire")
    r_dest_hdr.bold = True
    r_dest_hdr.font.size = Pt(9.5)
    r_dest_hdr.font.color.rgb = RGBColor(100, 116, 139)

    for idx_r, rline in enumerate(recipient_lines):
        pr = right_cell.add_paragraph()
        pr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        pr.paragraph_format.space_before = Pt(0)
        pr.paragraph_format.space_after = Pt(1.5 if idx_r < len(recipient_lines) - 1 else 0)
        rr = pr.add_run(rline)
        rr.bold = idx_r == 0
        rr.font.size = Pt(9.8)
        rr.font.color.rgb = RGBColor(15, 23, 42)

    if place_date_line:
        pd_p = doc.add_paragraph()
        pd_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        pd_p.paragraph_format.space_before = Pt(8)
        pd_p.paragraph_format.space_after = Pt(6)
        pd_r = pd_p.add_run(place_date_line)
        pd_r.font.size = Pt(9.8)
        pd_r.font.color.rgb = RGBColor(51, 65, 85)

    sub_p = doc.add_paragraph()
    sub_p.paragraph_format.space_before = Pt(2)
    sub_p.paragraph_format.space_after = Pt(8)
    sub_r = sub_p.add_run(subject_line)
    sub_r.bold = True
    sub_r.font.size = Pt(10.5)
    sub_r.font.color.rgb = RGBColor(10, 110, 209)

    sal_p = doc.add_paragraph()
    sal_p.paragraph_format.space_before = Pt(0)
    sal_p.paragraph_format.space_after = Pt(6)
    sal_r = sal_p.add_run(salutation_line)
    sal_r.font.size = Pt(10.2)

    for para in body_paragraphs:
        p = doc.add_paragraph(para)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1.15

    close_p = doc.add_paragraph()
    close_p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    close_p.paragraph_format.space_before = Pt(4)
    close_p.paragraph_format.space_after = Pt(8)
    close_p.paragraph_format.line_spacing = 1.15
    close_r = close_p.add_run(closing_line)
    close_r.font.size = Pt(10.2)

    sig_p = doc.add_paragraph()
    sig_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    sig_p.paragraph_format.space_before = Pt(4)
    sig_p.paragraph_format.space_after = Pt(0)
    sig_r = sig_p.add_run(_norm(candidate_name) or "Candidat")
    sig_r.bold = True
    sig_r.font.size = Pt(10.5)
    sig_r.font.color.rgb = RGBColor(11, 25, 44)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _build_cover_letter_pdf_bytes(
    candidate_name: str,
    contact_lines: list[str],
    recipient_lines: list[str],
    place_date_line: str,
    subject_line: str,
    salutation_line: str,
    body_paragraphs: list[str],
    closing_line: str,
) -> bytes | None:
    try:
        from fpdf import FPDF  # type: ignore
    except Exception:
        return None

    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.set_margins(left=16, top=15, right=16)
    pdf.add_page()
    usable_w = pdf.w - pdf.l_margin - pdf.r_margin
    col_w = usable_w / 2.0

    y_start = pdf.get_y()

    pdf.set_xy(pdf.l_margin, y_start)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(11, 25, 44)
    pdf.multi_cell(col_w - 2, 5.2, _to_pdf_latin1((_norm(candidate_name) or "Candidat").upper()))

    pdf.set_font("Helvetica", "", 9.2)
    pdf.set_text_color(71, 85, 105)
    for cline in contact_lines:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(col_w - 2, 4.5, _to_pdf_latin1(cline))
    y_left_end = pdf.get_y()

    pdf.set_xy(pdf.l_margin + col_w + 2, y_start)
    pdf.set_font("Helvetica", "B", 9.2)
    pdf.set_text_color(100, 116, 139)
    pdf.multi_cell(col_w - 2, 5.2, _to_pdf_latin1("Destinataire"), align="R")

    for idx_r, rline in enumerate(recipient_lines):
        pdf.set_x(pdf.l_margin + col_w + 2)
        pdf.set_font("Helvetica", "B" if idx_r == 0 else "", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.multi_cell(col_w - 2, 4.6, _to_pdf_latin1(rline), align="R")
    y_right_end = pdf.get_y()

    pdf.set_y(max(y_left_end, y_right_end) + 4)

    if place_date_line:
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(usable_w, 5.0, _to_pdf_latin1(place_date_line), align="R")
        pdf.ln(2)

    pdf.set_font("Helvetica", "B", 10.2)
    pdf.set_text_color(10, 110, 209)
    pdf.multi_cell(usable_w, 5.5, _to_pdf_latin1(subject_line))
    pdf.ln(3)

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(30, 41, 59)
    pdf.multi_cell(usable_w, 5.2, _to_pdf_latin1(salutation_line), align="L")
    pdf.ln(2.5)

    for para in body_paragraphs:
        pdf.multi_cell(usable_w, 5.1, _to_pdf_latin1(para), align="J")
        pdf.ln(2.8)

    pdf.ln(1)
    pdf.multi_cell(usable_w, 5.1, _to_pdf_latin1(closing_line), align="J")
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(11, 25, 44)
    pdf.multi_cell(usable_w, 5.5, _to_pdf_latin1(_norm(candidate_name) or "Candidat"), align="R")

    raw_out = pdf.output(dest="S")
    if isinstance(raw_out, (bytes, bytearray)):
        return bytes(raw_out)
    return str(raw_out).encode("latin-1", errors="replace")


def build_cover_letter_payload(
    profile: dict[str, Any],
    offer: dict[str, Any],
    candidate_name: str = "Candidat",
    candidate_email: str | None = None,
) -> dict[str, Any]:
    """Génère une lettre de motivation professionnelle structurée et fidèle au profil validé."""
    clean_name = _norm(candidate_name) or "Candidat"
    prefs = profile.get("preferences") if isinstance(profile.get("preferences"), dict) else {}
    city = _norm(prefs.get("city"))
    email = _norm(candidate_email)
    phone = _norm(profile.get("phone"))

    contact_lines = [line for line in [city, email, phone] if line]

    offer_title = _norm(offer.get("title")) or "le poste proposé"
    offer_company = _norm(offer.get("company")) or "Entreprise"
    offer_location = _norm(offer.get("location"))

    recipient_lines = [offer_company]
    if offer_location:
        recipient_lines.append(offer_location)

    now_dt = datetime.now(ZoneInfo("Africa/Casablanca"))
    formatted_date = now_dt.strftime("%d/%m/%Y")
    place_date_line = f"{city}, le {formatted_date}" if city else f"Le {formatted_date}"

    subject_line = f"Objet : Candidature au poste de {offer_title}"
    salutation_line = "Madame, Monsieur,"

    raw_skills = [_norm(s) for s in (profile.get("skills") or []) if _norm(s)]
    top_skills = raw_skills[:4]
    skills_phrase = ", ".join(top_skills) if top_skills else "les compétences validées de mon profil"

    experiences = [dict(e) for e in (profile.get("experiences") or []) if isinstance(e, dict)]
    top_exp_phrase = ""
    if experiences:
        first_exp = experiences[0]
        exp_role = _norm(first_exp.get("role"))
        exp_company = _norm(first_exp.get("company"))
        if exp_role and exp_company:
            top_exp_phrase = (
                f" Mon expérience en tant que {exp_role} chez {exp_company} a renforcé ma maîtrise "
                f"opérationnelle sur ces enjeux."
            )
        elif exp_role:
            top_exp_phrase = f" Mon expérience en tant que {exp_role} a consolidé ma pratique sur ces sujets."

    body_paragraphs = [
        (
            f"Je vous adresse ma candidature pour le poste de {offer_title} au sein de {offer_company}. "
            f"Mon parcours, centré sur {skills_phrase}, s'inscrit directement dans les objectifs de cette mission."
        ),
        (
            f"Au fil de mes expériences et formations validées, j'ai développé des acquis concrets autour de "
            f"{skills_phrase}.{top_exp_phrase} Je m'appuie strictement sur mon parcours vérifié afin d'apporter "
            f"une contribution fiable, rigoureuse et immédiatement opérationnelle."
        ),
        (
            f"Je serais ravi d'échanger avec vous lors d'un entretien afin de présenter la valeur que je peux "
            f"apporter à {offer_company} sur le poste de {offer_title}."
        ),
    ]
    closing_line = "Je vous prie d'agréer, Madame, Monsieur, l'expression de mes salutations distinguées."

    header_md = "\n".join(
        [
            f"**{clean_name.upper()}** — *Destinataire : {' • '.join(recipient_lines)}*",
            *([f"{'  |  '.join(contact_lines)}"] if contact_lines else []),
            f"*{place_date_line}*",
            "",
            f"**{subject_line}**",
        ]
    )
    letter_text = (
        f"{header_md}\n\n"
        f"{salutation_line}\n\n"
        + "\n\n".join(body_paragraphs)
        + f"\n\n{closing_line}\n\n"
        + f"**{clean_name}**\n"
    )

    docx_bytes = _build_cover_letter_docx_bytes(
        candidate_name=clean_name,
        contact_lines=contact_lines,
        recipient_lines=recipient_lines,
        place_date_line=place_date_line,
        subject_line=subject_line,
        salutation_line=salutation_line,
        body_paragraphs=body_paragraphs,
        closing_line=closing_line,
    )
    pdf_bytes = _build_cover_letter_pdf_bytes(
        candidate_name=clean_name,
        contact_lines=contact_lines,
        recipient_lines=recipient_lines,
        place_date_line=place_date_line,
        subject_line=subject_line,
        salutation_line=salutation_line,
        body_paragraphs=body_paragraphs,
        closing_line=closing_line,
    )
    safe_slug = (
        re.sub(r"[^a-zA-Z0-9_-]+", "_", f"Lettre_Motivation_{offer_title}_{offer_company}").strip("_")[:60]
        or "Lettre_Motivation"
    )

    return {
        "letter_text": letter_text,
        "letter_filename": f"{safe_slug}.md",
        "letter_docx_base64": base64.b64encode(docx_bytes).decode("ascii") if docx_bytes else None,
        "letter_docx_filename": f"{safe_slug}.docx" if docx_bytes else None,
        "letter_pdf_base64": base64.b64encode(pdf_bytes).decode("ascii") if pdf_bytes else None,
        "letter_pdf_filename": f"{safe_slug}.pdf" if pdf_bytes else None,
    }


def tailor_cv_to_offer(
    profile: dict[str, Any],
    offer: dict[str, Any],
    candidate_name: str = "Candidat",
    candidate_email: str | None = None,
) -> dict[str, Any]:
    """
    Adapte et réorganise un CV validé selon une offre sélectionnée (format anti-ATS,
    1 page par défaut ou 2 pages si le profil est détaillé) et génère la lettre de motivation
    associée sans aucune hallucination.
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
    top_matched_str = ", ".join(prioritized_skills[:5]) if prioritized_skills else "compétences validées"

    if base_summary:
        tailored_summary = (
            f"{base_summary} Positionnement aligné sur {offer_title} ({offer_company}), "
            f"en mettant en avant : {top_matched_str}."
        )
    else:
        tailored_summary = (
            f"Profil aligné sur {offer_title} ({offer_company}), "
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

    layout_mode = _estimate_layout_mode(
        summary=tailored_summary,
        skills=prioritized_skills,
        experiences=highlighted_experiences,
        educations=educations,
    )
    page_label = "1 page synthétique" if layout_mode == "one_page" else "2 pages détaillées"

    guardrails: list[str] = [
        "Zéro hallucination : seules les compétences, expériences et formations présentes dans votre CV validé sont utilisées.",
        f"Format anti-ATS calibré ({page_label}) sans duplication de l'en-tête d'identité du CV initial.",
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
        f"# {tailored_headline}",
        "",
        f"**Cible :** {offer_title} — {offer_company}"
        + (f" ({_norm(offer.get('location'))})" if _norm(offer.get("location")) else ""),
        f"**Score XAI :** {float(match_info.get('global_score') or 0.0):.1f} % • **Format :** {page_label}",
        "",
        "### Résumé professionnel",
        tailored_summary,
        "",
        "### Compétences clés",
        " • ".join(prioritized_skills) if prioritized_skills else "Aucune compétence renseignée.",
        "",
        "### Expériences professionnelles",
    ]

    exps_md = highlighted_experiences[:3] if layout_mode == "one_page" else highlighted_experiences
    bullets_md = 2 if layout_mode == "one_page" else 3
    if exps_md:
        for exp in exps_md:
            role = _norm(exp.get("role")) or "Poste"
            company = _norm(exp.get("company")) or "Entreprise"
            period = " — ".join(
                p for p in [_norm(exp.get("start_date")), _norm(exp.get("end_date"))] if p
            )
            md_lines.append(f"#### {role} — {company}" + (f" ({period})" if period else ""))
            for b in _split_experience_bullets(str(exp.get("description") or ""), max_bullets=bullets_md):
                md_lines.append(f"- {b}")
            md_lines.append("")
    else:
        md_lines.extend(["Aucune expérience renseignée.", ""])

    if educations:
        md_lines.append("### Formations")
        edus_md = educations[:2] if layout_mode == "one_page" else educations
        for edu in edus_md:
            deg = _norm(edu.get("degree")) or "Diplôme"
            inst = _norm(edu.get("institution")) or "Établissement"
            yr = _norm(edu.get("year"))
            md_lines.append(f"- {deg} — {inst}" + (f" ({yr})" if yr else ""))
        md_lines.append("")

    if languages:
        langs_items = [
            f"{_norm(lg.get('name'))}" + (f" ({_norm(lg.get('level'))})" if _norm(lg.get("level")) else "")
            for lg in languages
            if _norm(lg.get("name"))
        ]
        if langs_items:
            md_lines.append("### Langues")
            md_lines.append(" • ".join(langs_items))
            md_lines.append("")

    md_content = "\n".join(md_lines).strip() + "\n"

    docx_bytes = _build_docx_bytes(
        tailored_headline=tailored_headline,
        tailored_summary=tailored_summary,
        prioritized_skills=prioritized_skills,
        highlighted_experiences=highlighted_experiences,
        educations=educations,
        languages=languages,
        offer=offer,
        layout_mode=layout_mode,
    )
    pdf_bytes = _build_pdf_bytes(
        tailored_headline=tailored_headline,
        tailored_summary=tailored_summary,
        prioritized_skills=prioritized_skills,
        highlighted_experiences=highlighted_experiences,
        educations=educations,
        languages=languages,
        offer=offer,
        layout_mode=layout_mode,
    )
    cover_letter = build_cover_letter_payload(
        profile=profile,
        offer=offer,
        candidate_name=candidate_name,
        candidate_email=candidate_email,
    )

    safe_slug = (
        re.sub(r"[^a-zA-Z0-9_-]+", "_", f"CV_ATS_{offer_title}_{offer_company}").strip("_")[:60]
        or "CV_ATS_adapte"
    )

    return {
        "offer": {
            "id": offer.get("id"),
            "title": offer_title,
            "company": offer_company,
            "location": _norm(offer.get("location")),
            "source": _norm(offer.get("source")),
        },
        "global_score": float(match_info.get("global_score") or 0.0),
        "layout_mode": layout_mode,
        "page_label": page_label,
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
        **cover_letter,
    }