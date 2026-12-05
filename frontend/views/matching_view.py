from __future__ import annotations

import html
from typing import Any

import streamlit as st

from services.api_client import evaluate_matches, get_offers


def _esc(val: Any) -> str:
    if val is None:
        return ""
    return html.escape(str(val).strip(), quote=True)


def _render_offer_card(offer: dict[str, Any], match_data: dict[str, Any] | None = None) -> None:
    title = _esc(offer.get("title")) or "Poste"
    company = _esc(offer.get("company")) or "Entreprise"
    location = _esc(offer.get("location")) or "Localisation non précisée"
    contract = _esc(offer.get("contract_type")) or "Contrat"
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

        badge_cls = "validated" if global_score >= 70.0 else "pending"
        score_badge = f'<span class="eg-status-badge {badge_cls}">Score XAI : {global_score:.1f} %</span>'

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

        matched_html = "".join(f'<span class="eg-skill-pill">✓ {_esc(sk)}</span>' for sk in matched)
        missing_html = "".join(
            f'<span class="eg-lang-pill" style="border-color:#FCA5A5; background:#FEF2F2; color:#991B1B;">✕ {_esc(sk)}</span>'
            for sk in missing
        )
        exp_items_html = "".join(f"<li>{_esc(pt)}</li>" for pt in explanations)

        xai_block = (
            '<div style="margin-top:10px; font-size:0.84rem;">'
            + (
                f'<div style="margin-bottom:6px;"><strong style="color:#0B192C;">Compétences validées alignées :</strong><div class="eg-skills-wrap">{matched_html}</div></div>'
                if matched_html
                else ""
            )
            + (
                f'<div style="margin-bottom:6px;"><strong style="color:#0B192C;">Écarts détectés :</strong><div style="margin-top:4px;">{missing_html}</div></div>'
                if missing_html
                else ""
            )
            + (
                f'<div style="background:#F8FAFC; border-radius:8px; padding:10px 14px; border:1px solid #E2E8F0;">'
                f'<strong style="color:#0B192C;">Justification explicable (XAI) :</strong>'
                f'<ul style="margin:6px 0 0 18px; padding:0; color:#475569; line-height:1.5;">{exp_items_html}</ul>'
                f"</div>"
                if exp_items_html
                else ""
            )
            + "</div>"
        )
    else:
        req_html = "".join(f'<span class="eg-skill-pill">{_esc(sk)}</span>' for sk in req_skills)
        breakdown_block = (
            f'<div style="margin-top:8px;"><small style="font-weight:700; color:#334155;">Compétences recherchées :</small>'
            f'<div class="eg-skills-wrap">{req_html}</div></div>'
            if req_html
            else ""
        )

    st.markdown(
        f"""
        <div class="eg-profile-hero-card" style="margin-top:10px;">
            <div class="eg-profile-hero-top">
                <div>
                    <div class="eg-profile-headline">{title}</div>
                    <div class="eg-item-sub" style="margin-top:2px;">{company} • {location} • {contract}</div>
                </div>
                <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
                    {remote_badge}
                    {score_badge}
                </div>
            </div>
            {f'<p class="eg-profile-summary">{desc}</p>' if desc else ''}
            {breakdown_block}
            {xai_block}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_matching_view() -> None:
    st.markdown('<div class="eg-center-heading">Offres &amp; Matching Explicable (XAI)</div>', unsafe_allow_html=True)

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
                "<strong>Pondération hybride XAI :</strong> "
                "<strong>45 %</strong> Compétences &amp; stack validés • "
                "<strong>35 %</strong> Expérience &amp; durée • "
                "<strong>20 %</strong> Contexte, localisation &amp; préférences"
                "</div>",
                unsafe_allow_html=True,
            )

            f1, f2, f3 = st.columns([2.2, 1.8, 1.5])
            with f1:
                query = st.text_input(
                    "Mot-clé / Métier / Stack",
                    placeholder="Ex: Python, Data, FastAPI, SQL...",
                    key="matching_filter_query",
                )
            with f2:
                location = st.text_input(
                    "Ville",
                    placeholder="Ex: Casablanca, Rabat, Agadir...",
                    key="matching_filter_location",
                )
            with f3:
                contract_type = st.selectbox(
                    "Type de contrat",
                    ["Tous", "CDI", "Stage", "CDD", "Freelance"],
                    key="matching_filter_contract",
                )

            remote_only = st.checkbox("Télétravail uniquement", key="matching_filter_remote")

            st.markdown('<div class="eg-aligned-btns">', unsafe_allow_html=True)
            b1, b2, b3 = st.columns([2.2, 1.5, 1.3], gap="medium")
            with b1:
                st.markdown('<div class="eg-btn-primary-blue">', unsafe_allow_html=True)
                run_match = st.button(
                    "Lancer le Matching XAI",
                    type="primary",
                    use_container_width=True,
                    key="btn_run_xai_matching",
                )
                st.markdown("</div>", unsafe_allow_html=True)
            with b2:
                load_catalog = st.button(
                    "Voir les offres",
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
                with st.spinner("Calcul des scores XAI (45 % / 35 % / 20 %) en cours..."):
                    ok, data, msg = evaluate_matches(
                        token,
                        query=query,
                        location=location,
                        contract_type=contract_type,
                        remote_only=remote_only,
                    )
                if ok and isinstance(data, dict):
                    st.session_state.matching_mode = "evaluated"
                    st.session_state.matching_payload = data
                    st.success(msg)
                else:
                    st.session_state.matching_payload = None
                    st.error(msg)
                    if "Validation humaine requise" in msg or "Aucun profil candidat" in msg:
                        if st.button("Aller valider mon profil dans le Dashboard", key="btn_go_validate_from_match"):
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
                    )
                if ok and isinstance(data, dict):
                    st.session_state.matching_mode = "catalog"
                    st.session_state.matching_payload = data
                else:
                    st.error(msg)

            payload = st.session_state.get("matching_payload")
            mode = st.session_state.get("matching_mode")

            if mode == "evaluated" and isinstance(payload, dict):
                results = payload.get("results") or []
                st.markdown(f"#### Résultats classés par score XAI ({len(results)} offre(s))")
                if not results:
                    st.info("Aucune offre ne correspond aux filtres sélectionnés.")
                for item in results:
                    _render_offer_card(item.get("offer") or {}, item.get("match") or {})

            elif mode == "catalog" and isinstance(payload, dict):
                offers = payload.get("offers") or []
                st.markdown(f"#### Catalogue d'offres ({len(offers)} offre(s))")
                if not offers:
                    st.info("Aucune offre ne correspond aux filtres sélectionnés.")
                for offer in offers:
                    _render_offer_card(offer, None)