from __future__ import annotations

import base64
import html
from typing import Any

import streamlit as st

from services.api_client import (
    evaluate_custom_offer,
    evaluate_matches,
    get_offers,
    tailor_cv_for_offer,
)


def _esc(val: Any) -> str:
    if val is None:
        return ""
    return html.escape(str(val).strip(), quote=True)


def _valid_external_url(url: Any) -> str | None:
    raw = str(url or "").strip()
    if raw.startswith(("http://", "https://")):
        return html.escape(raw, quote=True)
    return None


def _render_candidate_banner(candidate: dict[str, Any]) -> None:
    if not isinstance(candidate, dict):
        return
    headline = _esc(candidate.get("headline")) or "Profil candidat validé"
    skills = candidate.get("skills") or []
    target_role = _esc(candidate.get("target_role")) or "Non précisé"
    city = _esc(candidate.get("city")) or "Toutes villes"
    contract = _esc(candidate.get("contract_type")) or "Tout contrat"
    exp_count = int(candidate.get("experiences_count") or 0)

    skills_preview = "".join(f'<span class="eg-skill-pill">{_esc(s)}</span>' for s in skills[:12])
    if len(skills) > 12:
        skills_preview += f'<span class="eg-skill-pill">+{len(skills) - 12} autres</span>'

    banner_html = (
        '<div class="eg-item-card" style="background:#F8FAFC; margin-bottom:12px;">'
        '<div class="eg-item-card-header">'
        "<div>"
        f'<div class="eg-item-title">Référentiel CV Validé : {headline}</div>'
        '<small style="color:#475569;">'
        f"Poste ciblé : <strong>{target_role}</strong> • Ville : <strong>{city}</strong> • "
        f"Contrat : <strong>{contract}</strong> • {exp_count} expérience(s)"
        "</small>"
        "</div>"
        '<span class="eg-status-badge validated">Profil vérifié</span>'
        "</div>"
        f'<div class="eg-skills-wrap">{skills_preview}</div>'
        "</div>"
    )
    st.markdown(banner_html, unsafe_allow_html=True)


def _render_offer_card(
    offer: dict[str, Any],
    match_data: dict[str, Any] | None = None,
    candidate_info: dict[str, Any] | None = None,
    idx: int = 0,
) -> None:
    raw_title = str(offer.get("title") or "Poste").strip()
    raw_company = str(offer.get("company") or "Entreprise").strip()
    raw_location = str(offer.get("location") or "Localisation non précisée").strip()

    title = _esc(raw_title)
    company = _esc(raw_company)
    location = _esc(raw_location)
    contract = _esc(offer.get("contract_type")) or "Contrat"
    source = _esc(offer.get("source")) or "Catalogue"
    official_url = _valid_external_url(offer.get("apply_url"))

    remote_badge = (
        '<span class="eg-status-badge validated">Télétravail possible</span>'
        if offer.get("remote_allowed")
        else '<span class="eg-status-badge pending">Sur site / Hybride</span>'
    )
    desc = _esc(offer.get("description"))
    req_skills = offer.get("required_skills") or []

    score_badge = ""
    breakdown_block = ""
    xai_block = ""

    if isinstance(match_data, dict):
        global_score = float(match_data.get("global_score") or 0.0)
        breakdown = match_data.get("breakdown") or {}
        s_score = breakdown.get("skills_score", 0.0)
        e_score = breakdown.get("experience_score", 0.0)
        c_score = breakdown.get("context_score", 0.0)

        if global_score >= 75.0:
            badge_cls = "validated"
            verdict = "Forte correspondance"
        elif global_score >= 55.0:
            badge_cls = "pending"
            verdict = "Correspondance modérée"
        else:
            badge_cls = "pending"
            verdict = "Écart important"

        score_badge = f'<span class="eg-status-badge {badge_cls}">{verdict} • {global_score:.1f} %</span>'

        breakdown_block = (
            '<div style="display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-top:10px;">'
            f'<div class="eg-step-pill" style="margin:0;"><small>Compétences (45%)</small><br><strong>{_esc(s_score)} %</strong></div>'
            f'<div class="eg-step-pill" style="margin:0;"><small>Expérience (35%)</small><br><strong>{_esc(e_score)} %</strong></div>'
            f'<div class="eg-step-pill" style="margin:0;"><small>Contexte (20%)</small><br><strong>{_esc(c_score)} %</strong></div>'
            "</div>"
        )

        matched = match_data.get("matched_skills") or []
        missing = match_data.get("missing_skills") or []
        explanations = match_data.get("explanation") or []

        matched_html = (
            "".join(f'<span class="eg-skill-pill">✓ {_esc(sk)}</span>' for sk in matched)
            if matched
            else '<span style="color:#64748B; font-size:0.82rem;">Aucune compétence commune directe.</span>'
        )
        missing_html = (
            "".join(
                f'<span class="eg-lang-pill" style="border-color:#FCA5A5; background:#FEF2F2; color:#991B1B;">✕ {_esc(sk)}</span>'
                for sk in missing
            )
            if missing
            else '<span style="color:#047857; font-size:0.82rem; font-weight:600;">Toutes les compétences requises sont couvertes.</span>'
        )

        cand_city = _esc((candidate_info or {}).get("city")) or "Toutes villes"
        cand_contract = _esc((candidate_info or {}).get("contract_type")) or "Tout contrat"
        cand_remote = "Oui" if (candidate_info or {}).get("remote_allowed") else "Non / Sur site"
        offer_remote = "Oui" if offer.get("remote_allowed") else "Non"

        comparison_grid = (
            '<div style="display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:10px;">'
            '<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:10px 12px;">'
            '<div style="font-size:0.78rem; font-weight:700; color:#0A6ED1; margin-bottom:4px;">CE QUE VOTRE CV COUVRE</div>'
            f'<div class="eg-skills-wrap" style="margin-top:4px;">{matched_html}</div>'
            f'<div style="margin-top:8px; font-size:0.8rem; color:#475569;">Préférences CV : <strong>{cand_city}</strong> • <strong>{cand_contract}</strong> • Remote : <strong>{cand_remote}</strong></div>'
            "</div>"
            '<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:10px 12px;">'
            '<div style="font-size:0.78rem; font-weight:700; color:#B45309; margin-bottom:4px;">ÉCARTS &amp; CRITÈRES DE L\'OFFRE</div>'
            f'<div style="margin-top:4px;">{missing_html}</div>'
            f'<div style="margin-top:8px; font-size:0.8rem; color:#475569;">Offre : <strong>{location}</strong> • <strong>{contract}</strong> • Remote : <strong>{offer_remote}</strong></div>'
            "</div>"
            "</div>"
        )

        exp_items_html = "".join(f"<li>{_esc(pt)}</li>" for pt in explanations)
        xai_block = comparison_grid + (
            f'<div style="background:#F8FAFC; border-radius:8px; padding:10px 14px; border:1px solid #E2E8F0; margin-top:8px; font-size:0.84rem;">'
            f'<strong style="color:#0B192C;">Analyse détaillée de la correspondance (XAI) :</strong>'
            f'<ul style="margin:6px 0 0 18px; padding:0; color:#475569; line-height:1.55;">{exp_items_html}</ul>'
            f"</div>"
            if exp_items_html
            else ""
        )
    else:
        req_html = "".join(f'<span class="eg-skill-pill">{_esc(sk)}</span>' for sk in req_skills)
        breakdown_block = (
            f'<div style="margin-top:8px;"><small style="font-weight:700; color:#334155;">Compétences recherchées :</small>'
            f'<div class="eg-skills-wrap">{req_html}</div></div>'
            if req_html
            else ""
        )

    desc_html = f'<p class="eg-profile-summary">{desc}</p>' if desc else ""
    if official_url:
        link_btn_html = (
            '<div style="margin-top:12px; display:flex; justify-content:flex-end;">'
            f'<a href="{official_url}" target="_blank" rel="noopener noreferrer" '
            'style="display:inline-flex; align-items:center; gap:6px; padding:7px 14px; border-radius:8px; '
            'background:#0A6ED1; color:#FFFFFF; font-size:0.84rem; font-weight:700; text-decoration:none;">'
            f"Voir l&#x27;annonce sur {source} &#8599;</a>"
            "</div>"
        )
    else:
        link_btn_html = (
            '<div style="margin-top:12px; display:flex; justify-content:flex-end;">'
            '<span style="font-size:0.8rem; color:#64748B; background:#F1F5F9; padding:5px 10px; border-radius:6px;">'
            "Offre interne sans lien externe"
            "</span>"
            "</div>"
        )

    card_html = (
        '<div class="eg-profile-hero-card" style="margin-top:10px;">'
        '<div class="eg-profile-hero-top">'
        "<div>"
        f'<div class="eg-profile-headline">{title}</div>'
        f'<div class="eg-item-sub" style="margin-top:2px;">{company} • {location} • {contract} • <span style="color:#64748B;">Source : {source}</span></div>'
        "</div>"
        f'<div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">{remote_badge}{score_badge}</div>'
        "</div>"
        f"{desc_html}"
        f"{breakdown_block}"
        f"{xai_block}"
        f"{link_btn_html}"
        "</div>"
    )
    st.markdown(card_html, unsafe_allow_html=True)

    token = st.session_state.get("jwt_token")
    if isinstance(match_data, dict) and token:
        safe_id = "".join(ch if ch.isalnum() else "_" for ch in str(offer.get("id") or "offer"))[:32]
        if st.button(
            "Adapter mon CV à cette offre",
            key=f"btn_tailor_cv_{idx}_{safe_id}",
        ):
            with st.spinner("Adaptation fidèle de votre CV et préparation de la lettre de motivation..."):
                t_ok, t_data, t_msg = tailor_cv_for_offer(token, offer)
            if t_ok and isinstance(t_data, dict):
                st.session_state["tailored_cv_result"] = t_data
                st.session_state["tailored_cv_notice"] = t_msg
                st.session_state["active_doc_preview"] = None
                st.toast("CV adapté et lettre de motivation prêts — téléchargement disponible en haut.")
                st.rerun()
            else:
                st.error(t_msg)


def _render_cv_sheet_preview(tailored: dict[str, Any]) -> None:
    t_offer = tailored.get("offer") or {}
    headline = _esc(tailored.get("tailored_headline")) or "Profil Professionnel"
    summary = _esc(tailored.get("tailored_summary"))
    skills = tailored.get("prioritized_skills") or []
    experiences = tailored.get("highlighted_experiences") or []
    page_label = _esc(tailored.get("page_label")) or "Format ATS"
    score = float(tailored.get("global_score") or 0.0)

    cible_parts = [
        _esc(p)
        for p in [
            t_offer.get("title"),
            t_offer.get("company"),
            t_offer.get("location"),
        ]
        if str(p or "").strip()
    ]
    cible_str = " • ".join(cible_parts)

    skills_chips = "".join(
        f'<span style="display:inline-block; background:#EFF6FF; color:#1D4ED8; border:1px solid #BFDBFE; '
        f'border-radius:999px; padding:3px 10px; font-size:0.78rem; font-weight:600; margin:0 6px 6px 0;">{_esc(s)}</span>'
        for s in skills[:16]
    )

    exp_blocks = []
    for exp in experiences[:4]:
        role = _esc(exp.get("role")) or "Poste"
        company = _esc(exp.get("company")) or "Entreprise"
        period = " — ".join(
            _esc(p) for p in [exp.get("start_date"), exp.get("end_date")] if str(p or "").strip()
        )
        desc = _esc(exp.get("description"))
        exp_blocks.append(
            '<div style="margin-bottom:12px; padding-bottom:10px; border-bottom:1px solid #F1F5F9;">'
            f'<div style="display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap;">'
            f'<span style="font-weight:700; color:#0F172A; font-size:0.92rem;">{role} — <span style="color:#0A6ED1;">{company}</span></span>'
            f'<span style="font-size:0.8rem; color:#64748B; font-weight:600;">{period}</span>'
            "</div>"
            + (f'<p style="margin:5px 0 0 0; font-size:0.86rem; color:#334155; line-height:1.5;">{desc}</p>' if desc else "")
            + "</div>"
        )

    sheet_html = (
        '<div style="max-width:780px; margin:12px auto 0 auto; background:#FFFFFF; border:1px solid #CBD5E1; '
        'border-top:4px solid #0A6ED1; border-radius:10px; padding:28px 34px; '
        'box-shadow:0 10px 25px rgba(15,23,42,0.06); color:#1E293B; font-family:inherit;">'
        '<div style="display:flex; justify-content:space-between; align-items:flex-start; gap:12px; '
        'padding-bottom:14px; border-bottom:1px solid #E2E8F0;">'
        "<div>"
        '<div style="font-size:0.72rem; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:#64748B;">Aperçu document • CV optimisé ATS</div>'
        f'<div style="font-size:1.25rem; font-weight:800; color:#0B192C; margin-top:4px;">{headline}</div>'
        + (f'<div style="font-size:0.84rem; color:#475569; margin-top:4px;">Cible : <strong>{cible_str}</strong></div>' if cible_str else "")
        + "</div>"
        '<div style="text-align:right; font-size:0.78rem; color:#475569;">'
        f'<div style="font-weight:700; color:#0A6ED1;">{score:.1f} % XAI</div>'
        f"<div>{page_label}</div>"
        "</div>"
        "</div>"
        '<div style="margin-top:16px;">'
        '<div style="font-size:0.78rem; font-weight:800; text-transform:uppercase; letter-spacing:0.06em; color:#0B192C; margin-bottom:6px;">Synthèse professionnelle</div>'
        f'<p style="margin:0; font-size:0.88rem; color:#334155; line-height:1.6;">{summary}</p>'
        "</div>"
        + (
            '<div style="margin-top:16px;">'
            '<div style="font-size:0.78rem; font-weight:800; text-transform:uppercase; letter-spacing:0.06em; color:#0B192C; margin-bottom:8px;">Compétences clés</div>'
            f"<div>{skills_chips}</div>"
            "</div>"
            if skills_chips
            else ""
        )
        + (
            '<div style="margin-top:16px;">'
            '<div style="font-size:0.78rem; font-weight:800; text-transform:uppercase; letter-spacing:0.06em; color:#0B192C; margin-bottom:10px;">Expériences professionnelles</div>'
            + "".join(exp_blocks)
            + "</div>"
            if exp_blocks
            else ""
        )
        + "</div>"
    )
    st.markdown(sheet_html, unsafe_allow_html=True)


def _render_letter_sheet_preview(tailored: dict[str, Any]) -> None:
    raw_letter = str(tailored.get("letter_text") or "").strip()
    if not raw_letter:
        return

    t_offer = tailored.get("offer") or {}
    offer_title = _esc(t_offer.get("title")) or "Poste ciblé"
    offer_company = _esc(t_offer.get("company")) or "Entreprise"
    offer_location = _esc(t_offer.get("location"))

    blocks = [b.strip() for b in raw_letter.split("\n\n") if b.strip()]
    cleaned_blocks = [
        b.replace("**", "").replace("*", "").strip()
        for b in blocks
        if not set(b.strip()) <= {"=", "-", "*"}
    ]

    meta_block = cleaned_blocks[0] if cleaned_blocks else ""
    body_blocks = cleaned_blocks[1:-1] if len(cleaned_blocks) > 2 else cleaned_blocks[1:]
    signature_block = cleaned_blocks[-1] if len(cleaned_blocks) > 1 else ""

    body_html = "".join(
        f'<p style="margin:0 0 11px 0; font-size:0.9rem; color:#1E293B; line-height:1.65; text-align:justify;">{_esc(bp)}</p>'
        for bp in body_blocks
    )

    sheet_html = (
        '<div style="max-width:780px; margin:12px auto 0 auto; background:#FFFFFF; border:1px solid #CBD5E1; '
        'border-top:4px solid #0F172A; border-radius:10px; padding:30px 36px; '
        'box-shadow:0 10px 25px rgba(15,23,42,0.06); color:#1E293B; font-family:inherit;">'
        '<div style="display:flex; justify-content:space-between; align-items:flex-start; gap:16px; '
        'padding-bottom:14px; margin-bottom:18px; border-bottom:1px solid #E2E8F0;">'
        "<div>"
        '<div style="font-size:0.72rem; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:#64748B;">Aperçu document • Lettre de motivation</div>'
        f'<div style="font-size:1.05rem; font-weight:800; color:#0B192C; margin-top:4px;">Candidature — {offer_title}</div>'
        + (f'<div style="font-size:0.84rem; color:#475569; margin-top:3px;">{_esc(meta_block)}</div>' if meta_block else "")
        + "</div>"
        '<div style="text-align:right; font-size:0.84rem; color:#334155;">'
        f'<div style="font-weight:700; color:#0A6ED1;">{offer_company}</div>'
        + (f"<div>{offer_location}</div>" if offer_location else "")
        + "</div>"
        "</div>"
        f"{body_html}"
        + (
            '<div style="margin-top:18px; padding-top:10px; border-top:1px solid #F1F5F9; text-align:right; '
            f'font-weight:700; font-size:0.95rem; color:#0B192C;">{_esc(signature_block)}</div>'
            if signature_block
            else ""
        )
        + "</div>"
    )
    st.markdown(sheet_html, unsafe_allow_html=True)


def _render_tailored_cv_panel() -> None:
    tailored = st.session_state.get("tailored_cv_result")
    if not isinstance(tailored, dict):
        return

    with st.container(border=True):
        t_notice = st.session_state.pop("tailored_cv_notice", None)
        if t_notice:
            st.success(t_notice)

        t_offer = tailored.get("offer") or {}
        st.markdown(
            f"### Dossier de candidature prêt — {_esc(t_offer.get('title'))} ({_esc(t_offer.get('company'))})"
        )
        for note in tailored.get("guardrails") or []:
            st.caption(f"• {_esc(note)}")

        st.markdown("**CV adapté (téléchargement & aperçu) :**")
        cv_c1, cv_c2, cv_c3, cv_c4, cv_c5 = st.columns([1.15, 1.15, 1.15, 1.25, 0.9])
        with cv_c1:
            docx_b64 = tailored.get("docx_base64")
            if docx_b64:
                st.download_button(
                    "CV (.docx)",
                    data=base64.b64decode(docx_b64),
                    file_name=tailored.get("docx_filename") or "CV_ATS_adapte.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    use_container_width=True,
                    key="btn_download_tailored_cv_docx",
                )
        with cv_c2:
            pdf_b64 = tailored.get("pdf_base64")
            if pdf_b64:
                st.download_button(
                    "CV (.pdf)",
                    data=base64.b64decode(pdf_b64),
                    file_name=tailored.get("pdf_filename") or "CV_ATS_adapte.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    key="btn_download_tailored_cv_pdf",
                )
        with cv_c3:
            md_text = tailored.get("markdown_content") or ""
            st.download_button(
                "CV (.md)",
                data=md_text.encode("utf-8"),
                file_name=tailored.get("markdown_filename") or "CV_ATS_adapte.md",
                mime="text/markdown",
                use_container_width=True,
                key="btn_download_tailored_cv_md",
            )
        with cv_c4:
            is_cv_prev = st.session_state.get("active_doc_preview") == "cv"
            if st.button(
                "Masquer Aperçu CV" if is_cv_prev else "Aperçu CV",
                use_container_width=True,
                key="btn_toggle_preview_cv",
            ):
                st.session_state["active_doc_preview"] = None if is_cv_prev else "cv"
                st.rerun()
        with cv_c5:
            if st.button("Fermer", use_container_width=True, key="btn_close_tailored_cv"):
                st.session_state.pop("tailored_cv_result", None)
                st.session_state.pop("active_doc_preview", None)
                st.rerun()

        letter_text = tailored.get("letter_text") or ""
        if letter_text:
            st.markdown("**Lettre de motivation (téléchargement & aperçu) :**")
            lc1, lc2, lc3, lc4, lc5 = st.columns([1.15, 1.15, 1.15, 1.25, 0.9])
            with lc1:
                ldocx_b64 = tailored.get("letter_docx_base64")
                if ldocx_b64:
                    st.download_button(
                        "Lettre (.docx)",
                        data=base64.b64decode(ldocx_b64),
                        file_name=tailored.get("letter_docx_filename") or "Lettre_Motivation.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        use_container_width=True,
                        key="btn_download_letter_docx",
                    )
            with lc2:
                lpdf_b64 = tailored.get("letter_pdf_base64")
                if lpdf_b64:
                    st.download_button(
                        "Lettre (.pdf)",
                        data=base64.b64decode(lpdf_b64),
                        file_name=tailored.get("letter_pdf_filename") or "Lettre_Motivation.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                        key="btn_download_letter_pdf",
                    )
            with lc3:
                st.download_button(
                    "Lettre (.md)",
                    data=letter_text.encode("utf-8"),
                    file_name=tailored.get("letter_filename") or "Lettre_Motivation.md",
                    mime="text/markdown",
                    use_container_width=True,
                    key="btn_download_letter_md",
                )
            with lc4:
                is_letter_prev = st.session_state.get("active_doc_preview") == "letter"
                if st.button(
                    "Masquer Aperçu Lettre" if is_letter_prev else "Aperçu Lettre",
                    use_container_width=True,
                    key="btn_toggle_preview_letter",
                ):
                    st.session_state["active_doc_preview"] = None if is_letter_prev else "letter"
                    st.rerun()
            with lc5:
                st.empty()

        active_preview = st.session_state.get("active_doc_preview")
        if active_preview == "cv":
            _render_cv_sheet_preview(tailored)
        elif active_preview == "letter" and letter_text:
            _render_letter_sheet_preview(tailored)


def render_matching_view() -> None:
    st.markdown('<div class="eg-center-heading">Correspondance CV &amp; Offres (XAI)</div>', unsafe_allow_html=True)

    token = st.session_state.get("jwt_token")
    if not token:
        st.session_state.auth_redirect_after = "matching"
        st.session_state.active_view = "auth"
        st.rerun()
        return

    if st.session_state.get("agent_state") == "ARRETE":
        st.warning(
            "L'agent est à l'état **ARRETE** suite à l'obtention d'un entretien : "
            "l'évaluation et le déclenchement de nouvelles candidatures sont suspendus."
        )

    _, main_col, _ = st.columns([0.8, 8.4, 0.8])
    with main_col:
        with st.container(border=True):
            st.markdown(
                '<div class="eg-step-pill" style="text-align:left;">'
                "<strong>Modèle explicable GARANT.AI :</strong> "
                "<strong>45 %</strong> Compétences validées • "
                "<strong>35 %</strong> Expérience &amp; durée • "
                "<strong>20 %</strong> Contexte, localisation &amp; préférences"
                "</div>",
                unsafe_allow_html=True,
            )

            tab_collect, tab_paste = st.tabs([
                "Offres collectées (Multi-sources & Catalogue)",
                "Coller une offre externe (LinkedIn, Rekrute, Indeed...)",
            ])

            with tab_collect:
                f1, f2, f3 = st.columns([2.2, 1.8, 1.5])
                with f1:
                    query = st.text_input(
                        "Mot-clé / Métier / Stack",
                        placeholder="Ex: Python, Data, FastAPI, SQL...",
                        key="matching_filter_query",
                    )
                with f2:
                    location = st.text_input(
                        "Ville / Zone",
                        placeholder="Ex: Casablanca, Rabat, Agadir, Remote...",
                        key="matching_filter_location",
                    )
                with f3:
                    contract_type = st.selectbox(
                        "Type de contrat",
                        ["Tous", "CDI", "Stage", "CDD", "Freelance"],
                        key="matching_filter_contract",
                    )

                opt1, opt2 = st.columns([1.5, 2.5])
                with opt1:
                    remote_only = st.checkbox("Télétravail uniquement", key="matching_filter_remote")
                with opt2:
                    force_refresh = st.checkbox("Actualiser la collecte externe", key="matching_force_refresh")

                st.markdown('<div class="eg-aligned-btns">', unsafe_allow_html=True)
                b1, b2, b3 = st.columns([2.3, 1.5, 1.2], gap="medium")
                with b1:
                    st.markdown('<div class="eg-btn-primary-blue">', unsafe_allow_html=True)
                    run_match = st.button(
                        "Afficher la correspondance CV ↔ Offres",
                        type="primary",
                        use_container_width=True,
                        key="btn_run_xai_matching",
                    )
                    st.markdown("</div>", unsafe_allow_html=True)
                with b2:
                    load_catalog = st.button(
                        "Parcourir les offres",
                        use_container_width=True,
                        key="btn_load_offers_catalog",
                    )
                with b3:
                    if st.button(
                        "Mon Profil",
                        use_container_width=True,
                        key="btn_matching_go_dashboard",
                    ):
                        st.session_state.active_view = "dashboard"
                        st.rerun()
                st.markdown("</div>", unsafe_allow_html=True)

                if run_match:
                    with st.spinner("Collecte des offres et calcul de la correspondance XAI..."):
                        ok, data, msg = evaluate_matches(
                            token,
                            query=query,
                            location=location,
                            contract_type=contract_type,
                            remote_only=remote_only,
                            force_refresh=force_refresh,
                        )
                    if ok and isinstance(data, dict):
                        st.session_state.matching_mode = "evaluated"
                        st.session_state.matching_payload = data
                        st.success(msg)
                    else:
                        st.session_state.matching_payload = None
                        st.error(msg)
                        if "Validation humaine requise" in msg or "Aucun profil candidat" in msg:
                            if st.button("Valider mon profil dans le Dashboard", key="btn_go_validate_from_match"):
                                st.session_state.active_view = "dashboard"
                                st.rerun()

                elif load_catalog:
                    with st.spinner("Chargement des offres disponibles..."):
                        ok, data, msg = get_offers(
                            token,
                            query=query,
                            location=location,
                            contract_type=contract_type,
                            remote_only=remote_only,
                            force_refresh=force_refresh,
                        )
                    if ok and isinstance(data, dict):
                        st.session_state.matching_mode = "catalog"
                        st.session_state.matching_payload = data
                    else:
                        st.error(msg)

            with tab_paste:
                st.caption(
                    "Copiez l'annonce depuis une plateforme d'emploi et collez son contenu ci-dessous "
                    "pour afficher immédiatement la correspondance détaillée avec votre CV validé."
                )
                p_c1, p_c2, p_c3 = st.columns([2, 1.5, 1.5])
                with p_c1:
                    custom_title = st.text_input(
                        "Intitulé du poste (optionnel)",
                        placeholder="Ex: Data Scientist Python",
                        key="custom_offer_title",
                    )
                with p_c2:
                    custom_company = st.text_input(
                        "Entreprise (optionnel)",
                        placeholder="Ex: Atlas Data...",
                        key="custom_offer_company",
                    )
                with p_c3:
                    custom_location = st.text_input(
                        "Ville (optionnel)",
                        placeholder="Ex: Casablanca, Agadir, Remote...",
                        key="custom_offer_location",
                    )

                custom_url = st.text_input(
                    "Lien vers l'annonce officielle (optionnel)",
                    placeholder="https://...",
                    key="custom_offer_apply_url",
                )

                custom_raw = st.text_area(
                    "Texte complet de l'offre d'emploi",
                    height=175,
                    placeholder="Collez ici la description du poste, les missions et les compétences demandées...",
                    key="custom_offer_raw_text",
                )

                st.markdown('<div class="eg-btn-primary-blue">', unsafe_allow_html=True)
                eval_custom_btn = st.button(
                    "Analyser la correspondance CV ↔ Offre collée",
                    type="primary",
                    use_container_width=True,
                    key="btn_evaluate_custom_offer",
                )
                st.markdown("</div>", unsafe_allow_html=True)

                if eval_custom_btn:
                    if len((custom_raw or "").strip()) < 20:
                        st.warning("Veuillez coller le texte complet de l'offre (au moins 20 caractères).")
                    else:
                        with st.spinner("Extraction des exigences et analyse de correspondance..."):
                            c_ok, c_data, c_msg = evaluate_custom_offer(
                                token,
                                raw_text=custom_raw,
                                title=custom_title,
                                company=custom_company,
                                location=custom_location,
                                apply_url=custom_url,
                            )
                        if c_ok and isinstance(c_data, dict):
                            st.session_state.matching_mode = "evaluated"
                            st.session_state.matching_payload = c_data
                            st.success(c_msg)
                        else:
                            st.error(c_msg)
                            if "Validation humaine requise" in c_msg or "Aucun profil candidat" in c_msg:
                                if st.button("Valider mon profil dans le Dashboard", key="btn_go_validate_from_custom"):
                                    st.session_state.active_view = "dashboard"
                                    st.rerun()

            st.divider()
            _render_tailored_cv_panel()

            payload = st.session_state.get("matching_payload")
            mode = st.session_state.get("matching_mode")

            if mode == "evaluated" and isinstance(payload, dict):
                candidate_info = payload.get("candidate") or {}
                _render_candidate_banner(candidate_info)

                results = payload.get("results") or []
                st.markdown(f"#### Résultats de correspondance CV ↔ Offre ({len(results)} offre(s))")
                if not results:
                    st.info("Aucune offre ne correspond aux filtres sélectionnés.")
                for idx, item in enumerate(results):
                    _render_offer_card(
                        item.get("offer") or {},
                        item.get("match") or {},
                        candidate_info=candidate_info,
                        idx=idx,
                    )

            elif mode == "catalog" and isinstance(payload, dict):
                offers = payload.get("offers") or []
                st.markdown(f"#### Offres collectées ({len(offers)} offre(s))")
                if not offers:
                    st.info("Aucune offre ne correspond aux filtres sélectionnés.")
                for idx, offer in enumerate(offers):
                    _render_offer_card(offer, None, idx=idx)