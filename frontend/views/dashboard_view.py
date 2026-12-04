import html
import re
import streamlit as st

from services.api_client import (
    delete_my_account,
    delete_my_profile,
    get_me,
    get_my_profile,
    update_me,
    update_my_profile,
    update_my_subscription,
    validate_my_profile,
)


def _esc(val: str | None) -> str:
    return html.escape(str(val or "").strip())


def _compute_profile_completeness(profile: dict) -> int:
    checks = [
        bool((profile.get("headline") or "").strip()),
        bool((profile.get("summary") or "").strip()),
        len(profile.get("skills") or []) >= 3,
        len(profile.get("experiences") or []) >= 1,
        len(profile.get("educations") or []) >= 1,
        len(profile.get("languages") or []) >= 1,
        bool(((profile.get("preferences") or {}).get("target_role") or "").strip()),
    ]
    return int(round((sum(checks) / len(checks)) * 100))


def _looks_like_date(val: str) -> bool:
    v = val.strip()
    if not v or len(v) > 40:
        return False
    if v.startswith(("•", "-", "*", "–", "—")):
        return False
    return bool(re.search(r"\b(19\d{2}|20\d{2}|présent|actuel|en cours|current)\b", v, re.I))


def _parse_lines_to_experiences(raw_text: str) -> list[dict]:
    items = []
    for line in raw_text.splitlines():
        clean = line.strip()
        if not clean:
            continue

        parts = [p.strip() for p in clean.split("|")]
        role = (parts[0] if len(parts) > 0 and parts[0] else "Poste")[:200]
        company = (parts[1] if len(parts) > 1 and parts[1] else "Entreprise")[:200]

        start_date = None
        end_date = None
        desc_parts: list[str] = []

        for extra in parts[2:]:
            if not extra:
                continue
            if start_date is None and _looks_like_date(extra):
                start_date = extra[:40]
            elif end_date is None and _looks_like_date(extra):
                end_date = extra[:40]
            else:
                desc_parts.append(extra)

        items.append(
            {
                "role": role,
                "company": company,
                "start_date": start_date,
                "end_date": end_date,
                "description": " | ".join(desc_parts)[:1000] if desc_parts else None,
            }
        )
    return items


def _parse_lines_to_educations(raw_text: str) -> list[dict]:
    items = []
    for line in raw_text.splitlines():
        clean = line.strip()
        if not clean:
            continue
        parts = [p.strip() for p in clean.split("|")]
        items.append(
            {
                "degree": (parts[0] if len(parts) > 0 and parts[0] else "Diplôme")[:200],
                "institution": (parts[1] if len(parts) > 1 and parts[1] else "Établissement")[:200],
                "year": (parts[2] if len(parts) > 2 and parts[2] else None)[:40]
                if len(parts) > 2 and parts[2]
                else None,
            }
        )
    return items


def _parse_lines_to_languages(raw_text: str) -> list[dict]:
    items = []
    for line in raw_text.splitlines():
        clean = line.strip()
        if not clean:
            continue
        parts = [p.strip() for p in clean.split("|")]
        items.append(
            {
                "name": (parts[0] if len(parts) > 0 and parts[0] else "Langue")[:100],
                "level": (parts[1] if len(parts) > 1 and parts[1] else None)[:100]
                if len(parts) > 1 and parts[1]
                else None,
            }
        )
    return items


def _render_profile_showcase(profile_data: dict):
    is_validated = bool(profile_data.get("is_validated"))
    badge_cls = "validated" if is_validated else "pending"
    badge_label = "Profil validé (prêt pour matching)" if is_validated else "Validation humaine requise"

    headline = _esc(profile_data.get("headline")) or "Titre professionnel à compléter"
    summary = _esc(profile_data.get("summary"))
    skills = profile_data.get("skills") or []
    experiences = profile_data.get("experiences") or []
    educations = profile_data.get("educations") or []
    languages = profile_data.get("languages") or []
    prefs = profile_data.get("preferences") or {}
    completeness = _compute_profile_completeness(profile_data)

    skills_html = (
        "".join(f'<span class="eg-skill-pill">{_esc(s)}</span>' for s in skills)
        if skills
        else '<span style="color:#64748B; font-size:0.86rem;">Aucune compétence renseignée pour le moment.</span>'
    )

    st.markdown(
        f"""
        <div class="eg-profile-hero-card">
            <div class="eg-profile-hero-top">
                <div>
                    <div class="eg-profile-headline">{headline}</div>
                    <small style="color:#64748B;">
                        Complétude du profil : <strong>{completeness} %</strong> •
                        {len(skills)} compétence(s) • {len(experiences)} expérience(s) • {len(educations)} formation(s)
                    </small>
                </div>
                <span class="eg-status-badge {badge_cls}">{badge_label}</span>
            </div>
            {f'<p class="eg-profile-summary">{summary}</p>' if summary else ''}
            <div style="margin-top:10px; font-size:0.82rem; font-weight:700; color:#334155;">COMPÉTENCES CLÉS</div>
            <div class="eg-skills-wrap">{skills_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.progress(completeness / 100.0)

    p_cols = st.columns(4)
    p_cols[0].markdown(
        f'<div class="eg-step-pill"><small>Poste ciblé</small><br><strong>{_esc(prefs.get("target_role")) or "Non précisé"}</strong></div>',
        unsafe_allow_html=True,
    )
    p_cols[1].markdown(
        f'<div class="eg-step-pill"><small>Localisation</small><br><strong>{_esc(prefs.get("city")) or "Toutes villes"}</strong></div>',
        unsafe_allow_html=True,
    )
    p_cols[2].markdown(
        f'<div class="eg-step-pill"><small>Contrat</small><br><strong>{_esc(prefs.get("contract_type")) or "Tout contrat"}</strong></div>',
        unsafe_allow_html=True,
    )
    p_cols[3].markdown(
        f'<div class="eg-step-pill"><small>Télétravail</small><br><strong>{"Accepté" if prefs.get("remote_allowed") else "Sur site / Hybride"}</strong></div>',
        unsafe_allow_html=True,
    )

    st.markdown("#### Parcours Professionnel")
    if experiences:
        for exp in experiences:
            role = _esc(exp.get("role")) or "Poste"
            company = _esc(exp.get("company")) or "Entreprise"
            d_start = _esc(exp.get("start_date"))
            d_end = _esc(exp.get("end_date"))
            period = f"{d_start} — {d_end}" if (d_start or d_end) else "Période non précisée"
            desc = _esc(exp.get("description"))
            st.markdown(
                f"""
                <div class="eg-item-card">
                    <div class="eg-item-card-header">
                        <div>
                            <div class="eg-item-title">{role}</div>
                            <div class="eg-item-sub">{company}</div>
                        </div>
                        <span class="eg-item-date">{period}</span>
                    </div>
                    {f'<p style="margin:6px 0 0 0; font-size:0.88rem; color:#475569; line-height:1.55;">{desc}</p>' if desc else ''}
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        st.caption("Aucune expérience ajoutée. Utilisez le formulaire ci-dessous pour compléter votre parcours.")

    col_edu, col_lang = st.columns([1.4, 1.0])
    with col_edu:
        st.markdown("#### Formations & Diplômes")
        if educations:
            for edu in educations:
                degree = _esc(edu.get("degree")) or "Diplôme"
                inst = _esc(edu.get("institution")) or "Établissement"
                yr = _esc(edu.get("year")) or "—"
                st.markdown(
                    f"""
                    <div class="eg-item-card">
                        <div class="eg-item-card-header">
                            <div>
                                <div class="eg-item-title">{degree}</div>
                                <div class="eg-item-sub">{inst}</div>
                            </div>
                            <span class="eg-item-date">{yr}</span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.caption("Aucune formation renseignée.")

    with col_lang:
        st.markdown("#### Langues")
        if languages:
            langs_html = "".join(
                f"""
                <span class="eg-lang-pill">
                    <span>{_esc(lg.get('name'))}</span>
                    {f"<span class='eg-lang-level'>{_esc(lg.get('level'))}</span>" if lg.get('level') else ""}
                </span>
                """
                for lg in languages
            )
            st.markdown(f'<div style="padding-top:4px;">{langs_html}</div>', unsafe_allow_html=True)
        else:
            st.caption("Aucune langue renseignée.")


def render_profile_section(token: str):
    p_ok, profile_data, p_msg = get_my_profile(token)
    if not p_ok or not profile_data:
        st.error(p_msg)
        return

    _render_profile_showcase(profile_data)

    v_col1, v_col2 = st.columns(2)
    with v_col1:
        st.markdown('<div class="eg-btn-primary-blue">', unsafe_allow_html=True)
        if st.button(
            "Valider mon profil (Contrôle Humain)",
            type="primary",
            use_container_width=True,
            disabled=bool(profile_data.get("is_validated")),
        ):
            v_ok, _, v_msg = validate_my_profile(token, True)
            if v_ok:
                st.success(v_msg)
                st.rerun()
            else:
                st.error(v_msg)
        st.markdown("</div>", unsafe_allow_html=True)
    with v_col2:
        if st.button("Réinitialiser le profil", use_container_width=True):
            d_ok, d_msg = delete_my_profile(token)
            if d_ok:
                st.session_state.cv_payload = None
                st.success(d_msg)
                st.rerun()
            else:
                st.error(d_msg)

    prefs = profile_data.get("preferences") or {}
    exp_default = "\n".join(
        " | ".join(
            filter(None, [e.get("role"), e.get("company"), e.get("start_date"), e.get("end_date"), e.get("description")])
        )
        for e in profile_data.get("experiences", [])
    )
    edu_default = "\n".join(
        " | ".join(filter(None, [ed.get("degree"), ed.get("institution"), ed.get("year")]))
        for ed in profile_data.get("educations", [])
    )
    lang_default = "\n".join(
        " | ".join(filter(None, [lg.get("name"), lg.get("level")]))
        for lg in profile_data.get("languages", [])
    )

    with st.expander("Modifier les informations de mon profil", expanded=not bool(profile_data.get("is_validated"))):
        with st.form("candidate_profile_form"):
            headline = st.text_input("Titre du profil", value=profile_data.get("headline") or "")
            summary = st.text_area("Résumé professionnel", value=profile_data.get("summary") or "", height=100)
            skills_str = st.text_input(
                "Compétences (séparées par des virgules)",
                value=", ".join(profile_data.get("skills") or []),
            )

            st.markdown("**Préférences de recherche**")
            pr1, pr2 = st.columns(2)
            with pr1:
                pref_role = st.text_input("Poste recherché", value=prefs.get("target_role") or "")
                pref_contract = st.text_input(
                    "Type de contrat (CDI, Stage, Freelance...)", value=prefs.get("contract_type") or ""
                )
            with pr2:
                pref_city = st.text_input("Ville souhaitée", value=prefs.get("city") or "")
                pref_remote = st.checkbox("Télétravail accepté", value=bool(prefs.get("remote_allowed", False)))

            exp_raw = st.text_area(
                "Expériences (une par ligne : Poste | Entreprise | Début | Fin | Description)",
                value=exp_default,
                height=110,
            )
            edu_raw = st.text_area(
                "Formations (une par ligne : Diplôme | Établissement | Année)",
                value=edu_default,
                height=90,
            )
            lang_raw = st.text_area(
                "Langues (une par ligne : Langue | Niveau)",
                value=lang_default,
                height=80,
            )

            if st.form_submit_button("Enregistrer les modifications du profil", type="primary", use_container_width=True):
                skills_list = [s.strip() for s in skills_str.split(",") if s.strip()]
                payload = {
                    "headline": headline,
                    "summary": summary,
                    "skills": skills_list,
                    "experiences": _parse_lines_to_experiences(exp_raw),
                    "educations": _parse_lines_to_educations(edu_raw),
                    "languages": _parse_lines_to_languages(lang_raw),
                    "preferences": {
                        "target_role": pref_role.strip() or None,
                        "city": pref_city.strip() or None,
                        "contract_type": pref_contract.strip() or None,
                        "remote_allowed": pref_remote,
                    },
                }
                u_ok, _, u_msg = update_my_profile(token, payload)
                if u_ok:
                    st.success(u_msg)
                    st.rerun()
                else:
                    st.error(u_msg)


def render_dashboard_view(set_token_fn, logout_fn):
    st.markdown('<div class="eg-center-heading">Dashboard Candidat</div>', unsafe_allow_html=True)

    token = st.session_state.jwt_token
    if not token:
        st.session_state.active_view = "auth"
        st.rerun()
        return

    ok, user_data, msg = get_me(token)
    if not ok or not user_data:
        st.warning(msg)
        set_token_fn(None)
        st.session_state.active_view = "auth"
        st.rerun()
        return

    st.session_state.agent_state = user_data.get("agent_status", "ACTIF")
    sub = user_data.get("subscription") or {}

    _, dash_col, _ = st.columns([0.8, 8.4, 0.8])
    with dash_col:
        with st.container(border=True):
            top_left, top_right = st.columns([3, 1.4])
            with top_left:
                st.markdown(f"### {_esc(user_data['full_name'])}")
                st.caption(f"{_esc(user_data['email'])}")
            with top_right:
                agent_status = user_data.get("agent_status", "ACTIF")
                badge_type = "validated" if agent_status == "ACTIF" else "pending"
                st.markdown(
                    f'<div style="text-align:right; padding-top:8px;"><span class="eg-status-badge {badge_type}">Agent : {_esc(agent_status)}</span></div>',
                    unsafe_allow_html=True,
                )

            m1, m2, m3 = st.columns(3)
            m1.markdown(
                f'<div class="eg-step-pill"><small>Formule active</small><br><strong>{_esc(sub.get("plan", "Découverte"))}</strong></div>',
                unsafe_allow_html=True,
            )
            m2.markdown(
                f'<div class="eg-step-pill"><small>Candidatures</small><br><strong>{sub.get("applications_used", 0)} / {sub.get("max_applications") or "Illimité"}</strong></div>',
                unsafe_allow_html=True,
            )
            m3.markdown(
                f'<div class="eg-step-pill"><small>Générations IA</small><br><strong>{sub.get("ai_generations_used", 0)} / {sub.get("max_ai_generations") or "Illimité"}</strong></div>',
                unsafe_allow_html=True,
            )

            c1, c2 = st.columns(2)
            with c1:
                if st.button("Importer / Mettre à jour mon CV", use_container_width=True):
                    st.session_state.active_view = "home"
                    st.rerun()
            with c2:
                if st.button("Se déconnecter", use_container_width=True):
                    logout_fn()
                    st.rerun()

            st.divider()
            st.markdown("### Profil Candidat")
            render_profile_section(token)

            st.divider()
            with st.expander("Modifier le compte / Formule / Supprimer"):
                with st.form("update_user_form"):
                    upd_name = st.text_input("Nom complet", value=user_data["full_name"])
                    upd_email = st.text_input("Adresse email", value=user_data["email"])
                    upd_password = st.text_input("Nouveau mot de passe (optionnel)", type="password")
                    if st.form_submit_button("Enregistrer les modifications", type="primary", use_container_width=True):
                        u_ok, _, u_msg = update_me(token, full_name=upd_name, email=upd_email, password=upd_password or None)
                        if u_ok:
                            st.success(u_msg)
                            st.rerun()
                        else:
                            st.error(u_msg)

                plans = ["Découverte", "Accélérateur", "Garanti"]
                current_plan = sub.get("plan", "Découverte")
                idx = plans.index(current_plan) if current_plan in plans else 0
                chosen_plan = st.selectbox("Formule", plans, index=idx)
                if st.button("Mettre à jour la formule", use_container_width=True):
                    s_ok, _, s_msg = update_my_subscription(token, chosen_plan)
                    if s_ok:
                        st.success(s_msg)
                        st.rerun()
                    else:
                        st.error(s_msg)

                if st.button("Confirmer la suppression définitive du compte", use_container_width=True):
                    d_ok, d_msg = delete_my_account(token)
                    if d_ok:
                        set_token_fn(None)
                        st.session_state.profile_menu_open = False
                        st.session_state.active_view = "home"
                        st.rerun()
                    else:
                        st.error(d_msg)