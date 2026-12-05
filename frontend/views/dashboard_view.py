from __future__ import annotations

import html
import re
from typing import Any

import streamlit as st

from services.api_client import (
    delete_my_account,
    delete_my_profile,
    get_me,
    get_my_profile,
    parse_my_cv,
    update_me,
    update_my_profile,
    update_my_subscription,
    validate_my_profile,
)

_DATE_TOKEN_RE = re.compile(
    r"\b(?:19\d{2}|20\d{2}|présent|present|actuel|en cours|current)\b",
    re.IGNORECASE,
)


def _esc(val: Any) -> str:
    if val is None:
        return ""
    return html.escape(str(val).strip(), quote=True)


def _clean_str(val: Any, max_len: int | None = None) -> str:
    if val is None:
        return ""
    text = re.sub(r"\s+", " ", str(val)).strip()
    if max_len is not None and len(text) > max_len:
        return text[:max_len].strip()
    return text


def _looks_like_date(val: Any) -> bool:
    txt = _clean_str(val, max_len=40)
    if not txt:
        return False
    if txt.startswith(("•", "-", "*", "–", "—")):
        return False
    return bool(_DATE_TOKEN_RE.search(txt))


def _compute_profile_completeness(profile: dict[str, Any]) -> int:
    prefs = profile.get("preferences") if isinstance(profile.get("preferences"), dict) else {}
    checks = [
        bool(_clean_str(profile.get("headline"))),
        bool(_clean_str(profile.get("summary"))),
        len(profile.get("skills") or []) >= 3,
        len(profile.get("experiences") or []) >= 1,
        len(profile.get("educations") or []) >= 1,
        len(profile.get("languages") or []) >= 1,
        bool(_clean_str(prefs.get("target_role"))),
    ]
    return int(round((sum(checks) / len(checks)) * 100))


def _parse_lines_to_experiences(raw_text: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for raw_line in (raw_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue

        parts = [p.strip() for p in line.split("|")]
        role = _clean_str(parts[0] if len(parts) > 0 else "", max_len=200) or "Poste"
        company = _clean_str(parts[1] if len(parts) > 1 else "", max_len=200) or "Entreprise"

        start_date: str | None = None
        end_date: str | None = None
        description_chunks: list[str] = []

        for extra in parts[2:]:
            cleaned_extra = _clean_str(extra, max_len=1000)
            if not cleaned_extra:
                continue
            if start_date is None and _looks_like_date(cleaned_extra):
                start_date = _clean_str(cleaned_extra, max_len=40)
            elif end_date is None and _looks_like_date(cleaned_extra):
                end_date = _clean_str(cleaned_extra, max_len=40)
            else:
                description_chunks.append(cleaned_extra)

        description = _clean_str(" | ".join(description_chunks), max_len=1000) or None

        items.append(
            {
                "role": role,
                "company": company,
                "start_date": start_date,
                "end_date": end_date,
                "description": description,
            }
        )
    return items[:15]


def _parse_lines_to_educations(raw_text: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for raw_line in (raw_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue

        parts = [p.strip() for p in line.split("|")]
        degree = _clean_str(parts[0] if len(parts) > 0 else "", max_len=200) or "Diplôme"
        institution = _clean_str(parts[1] if len(parts) > 1 else "", max_len=200) or "Établissement"
        raw_year = _clean_str(parts[2] if len(parts) > 2 else "", max_len=40)
        year = raw_year if raw_year else None

        items.append(
            {
                "degree": degree,
                "institution": institution,
                "year": year,
            }
        )
    return items[:12]


def _parse_lines_to_languages(raw_text: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for raw_line in (raw_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue

        parts = [p.strip() for p in line.split("|")]
        name = _clean_str(parts[0] if len(parts) > 0 else "", max_len=100)
        if not name:
            continue
        dedup_key = name.lower()
        if dedup_key in seen_names:
            continue
        seen_names.add(dedup_key)

        raw_level = _clean_str(parts[1] if len(parts) > 1 else "", max_len=100)
        level = raw_level if raw_level else None

        items.append(
            {
                "name": name,
                "level": level,
            }
        )
    return items[:12]


def _render_profile_showcase(profile_data: dict[str, Any]) -> None:
    is_validated = bool(profile_data.get("is_validated"))
    badge_cls = "validated" if is_validated else "pending"
    badge_label = "Profil validé (prêt pour matching)" if is_validated else "Validation humaine requise"

    headline = _esc(_clean_str(profile_data.get("headline"), max_len=200)) or "Titre professionnel à compléter"
    summary = _esc(_clean_str(profile_data.get("summary"), max_len=1200))
    skills = [_clean_str(s, max_len=80) for s in (profile_data.get("skills") or []) if _clean_str(s)]
    experiences = profile_data.get("experiences") if isinstance(profile_data.get("experiences"), list) else []
    educations = profile_data.get("educations") if isinstance(profile_data.get("educations"), list) else []
    languages = profile_data.get("languages") if isinstance(profile_data.get("languages"), list) else []
    prefs = profile_data.get("preferences") if isinstance(profile_data.get("preferences"), dict) else {}

    completeness = _compute_profile_completeness(profile_data)
    progress_ratio = min(max(completeness / 100.0, 0.0), 1.0)

    if skills:
        skills_html = "".join(f'<span class="eg-skill-pill">{_esc(s)}</span>' for s in skills)
    else:
        skills_html = '<span style="color:#64748B; font-size:0.86rem;">Aucune compétence renseignée pour le moment.</span>'

    summary_block = f'<p class="eg-profile-summary">{summary}</p>' if summary else ""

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
            {summary_block}
            <div style="margin-top:10px; font-size:0.82rem; font-weight:700; color:#334155;">COMPÉTENCES CLÉS</div>
            <div class="eg-skills-wrap">{skills_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.progress(progress_ratio)

    target_role = _esc(_clean_str(prefs.get("target_role"), max_len=150)) or "Non précisé"
    city = _esc(_clean_str(prefs.get("city"), max_len=120)) or "Toutes villes"
    contract_type = _esc(_clean_str(prefs.get("contract_type"), max_len=80)) or "Tout contrat"
    remote_label = "Accepté" if bool(prefs.get("remote_allowed")) else "Sur site / Hybride"

    p_cols = st.columns(4)
    p_cols[0].markdown(
        f'<div class="eg-step-pill"><small>Poste ciblé</small><br><strong>{target_role}</strong></div>',
        unsafe_allow_html=True,
    )
    p_cols[1].markdown(
        f'<div class="eg-step-pill"><small>Localisation</small><br><strong>{city}</strong></div>',
        unsafe_allow_html=True,
    )
    p_cols[2].markdown(
        f'<div class="eg-step-pill"><small>Contrat</small><br><strong>{contract_type}</strong></div>',
        unsafe_allow_html=True,
    )
    p_cols[3].markdown(
        f'<div class="eg-step-pill"><small>Télétravail</small><br><strong>{_esc(remote_label)}</strong></div>',
        unsafe_allow_html=True,
    )

    keywords_str = _clean_str(prefs.get("search_keywords"), max_len=250)
    if keywords_str:
        st.caption(f"Mots-clés de collecte d'offres : **{keywords_str}**")

    st.markdown("#### Parcours Professionnel")
    if experiences:
        for exp in experiences:
            if not isinstance(exp, dict):
                continue
            role = _esc(_clean_str(exp.get("role"), max_len=200)) or "Poste"
            company = _esc(_clean_str(exp.get("company"), max_len=200)) or "Entreprise"
            raw_start = _clean_str(exp.get("start_date"), max_len=40)
            raw_end = _clean_str(exp.get("end_date"), max_len=40)
            d_start = _esc(raw_start if _looks_like_date(raw_start) else "")
            d_end = _esc(raw_end if _looks_like_date(raw_end) else "")
            period = f"{d_start} — {d_end}" if (d_start and d_end) else (d_start or d_end or "Période non précisée")
            desc = _esc(_clean_str(exp.get("description"), max_len=1000))
            desc_block = (
                f'<p style="margin:6px 0 0 0; font-size:0.88rem; color:#475569; line-height:1.55;">{desc}</p>'
                if desc
                else ""
            )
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
                    {desc_block}
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        st.caption("Aucune expérience ajoutée. Utilisez le formulaire ci-dessous ou importez un CV pour pré-remplir.")

    col_edu, col_lang = st.columns([1.4, 1.0])
    with col_edu:
        st.markdown("#### Formations & Diplômes")
        if educations:
            for edu in educations:
                if not isinstance(edu, dict):
                    continue
                degree = _esc(_clean_str(edu.get("degree"), max_len=200)) or "Diplôme"
                inst = _esc(_clean_str(edu.get("institution"), max_len=200)) or "Établissement"
                yr = _esc(_clean_str(edu.get("year"), max_len=40)) or "—"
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
        lang_pills: list[str] = []
        for lg in languages:
            if not isinstance(lg, dict):
                continue
            lang_name = _esc(_clean_str(lg.get("name"), max_len=100))
            if not lang_name:
                continue
            lang_level = _esc(_clean_str(lg.get("level"), max_len=100))
            level_badge = f"<span class='eg-lang-level'>{lang_level}</span>" if lang_level else ""
            lang_pills.append(f"<span class='eg-lang-pill'><span>{lang_name}</span>{level_badge}</span>")

        if lang_pills:
            st.markdown(f'<div style="padding-top:4px;">{"".join(lang_pills)}</div>', unsafe_allow_html=True)
        else:
            st.caption("Aucune langue renseignée.")


def _render_inline_cv_importer(token: str, user_key: str) -> None:
    """Permet d'importer un fichier CV (.pdf/.docx) ou du texte et de pré-remplir le profil sur place."""
    with st.expander("Importer / Mettre à jour le profil depuis un CV (PDF, DOCX ou Texte)", expanded=False):
        st.caption(
            "L'extraction pré-remplit vos champs sur place et repasse le profil en statut "
            "« Validation humaine requise » afin que vous puissiez vérifier avant validation."
        )
        imp_file = st.file_uploader(
            "Fichier CV (.pdf ou .docx — max 5 Mo)",
            type=["pdf", "docx"],
            key=f"dash_cv_file_{user_key}",
        )
        imp_text = st.text_area(
            "Ou coller le texte du CV",
            height=110,
            placeholder="Collez ici le texte de votre CV pour mettre à jour et pré-remplir votre profil...",
            key=f"dash_cv_text_{user_key}",
        )

        st.markdown('<div class="eg-btn-primary-blue">', unsafe_allow_html=True)
        import_clicked = st.button(
            "Extraire et pré-remplir le profil",
            type="primary",
            use_container_width=True,
            key=f"btn_dash_parse_cv_{user_key}",
        )
        st.markdown("</div>", unsafe_allow_html=True)

        if import_clicked:
            if st.session_state.get("agent_state") == "ARRETE":
                st.warning("L'agent est à l'état ARRETE suite à l'obtention d'un entretien.")
            elif imp_file is None and not (imp_text or "").strip():
                st.info("Veuillez choisir un fichier (.pdf / .docx) ou coller le texte de votre CV.")
            else:
                file_bytes = imp_file.getvalue() if imp_file is not None else None
                filename = imp_file.name if imp_file is not None else None

                with st.spinner("Analyse du CV et pré-remplissage du profil en cours..."):
                    ok, data, msg = parse_my_cv(
                        token,
                        file_bytes=file_bytes,
                        filename=filename,
                        cv_text=imp_text,
                    )

                if ok and isinstance(data, dict):
                    profile_data = data.get("profile") or {}
                    st.session_state.cv_payload = {
                        "filename": filename or "texte_colle.txt",
                        "size_bytes": imp_file.size if imp_file else len((imp_text or "").encode("utf-8")),
                        "has_text": bool((imp_text or "").strip()),
                        "human_validated": bool(profile_data.get("is_validated", False)),
                        "parsing_meta": data.get("parsing_meta") or {},
                        "profile": profile_data,
                    }
                    st.session_state.dashboard_notice = (
                        f"{msg} Vérifiez les champs pré-remplis ci-dessous puis cliquez sur « Valider mon profil »."
                    )
                    st.rerun()
                else:
                    st.error(msg)


def render_profile_section(token: str, user_key: str = "user") -> None:
    notice = st.session_state.pop("dashboard_notice", None)
    if notice:
        st.success(notice)

    p_ok, profile_data, p_msg = get_my_profile(token)
    if not p_ok or not isinstance(profile_data, dict):
        st.error(p_msg or "Impossible de charger le profil candidat.")
        return

    # 1. Import / pré-remplissage direct depuis le Dashboard (sans redirection vers home)
    _render_inline_cv_importer(token, user_key=user_key)

    # 2. Présentation structurée et professionnelle du profil
    _render_profile_showcase(profile_data)

    is_validated = bool(profile_data.get("is_validated"))

    # 3. Boutons alignés côte à côte : Valider mon profil / Réinitialiser le profil
    st.markdown('<div class="eg-aligned-btns">', unsafe_allow_html=True)
    v_col1, v_col2 = st.columns(2, gap="medium")
    with v_col1:
        st.markdown('<div class="eg-btn-primary-blue">', unsafe_allow_html=True)
        if st.button(
            "Valider mon profil",
            type="primary",
            use_container_width=True,
            disabled=is_validated,
            key=f"btn_validate_profile_{user_key}",
        ):
            v_ok, _, v_msg = validate_my_profile(token, True)
            if v_ok:
                st.session_state.cv_payload = None
                st.session_state.dashboard_notice = v_msg
                st.rerun()
            else:
                st.error(v_msg)
        st.markdown("</div>", unsafe_allow_html=True)

    with v_col2:
        if st.button(
            "Réinitialiser le profil",
            use_container_width=True,
            key=f"btn_reset_profile_{user_key}",
        ):
            d_ok, d_msg = delete_my_profile(token)
            if d_ok:
                st.session_state.cv_payload = None
                st.session_state.dashboard_notice = d_msg
                st.rerun()
            else:
                st.error(d_msg)
    st.markdown("</div>", unsafe_allow_html=True)

    # 4. Formulaire d'édition / modification structuré
    prefs = profile_data.get("preferences") if isinstance(profile_data.get("preferences"), dict) else {}

    exp_lines: list[str] = []
    for exp in profile_data.get("experiences") or []:
        if not isinstance(exp, dict):
            continue
        raw_start = _clean_str(exp.get("start_date"), max_len=40)
        raw_end = _clean_str(exp.get("end_date"), max_len=40)
        row = [
            _clean_str(exp.get("role"), max_len=200) or "Poste",
            _clean_str(exp.get("company"), max_len=200) or "Entreprise",
            raw_start if _looks_like_date(raw_start) else "",
            raw_end if _looks_like_date(raw_end) else "",
            _clean_str(exp.get("description"), max_len=1000),
        ]
        exp_lines.append(" | ".join(part for part in row if part))

    edu_lines: list[str] = []
    for edu in profile_data.get("educations") or []:
        if not isinstance(edu, dict):
            continue
        row = [
            _clean_str(edu.get("degree"), max_len=200) or "Diplôme",
            _clean_str(edu.get("institution"), max_len=200) or "Établissement",
            _clean_str(edu.get("year"), max_len=40),
        ]
        edu_lines.append(" | ".join(part for part in row if part))

    lang_lines: list[str] = []
    for lg in profile_data.get("languages") or []:
        if not isinstance(lg, dict):
            continue
        name = _clean_str(lg.get("name"), max_len=100)
        if not name:
            continue
        level = _clean_str(lg.get("level"), max_len=100)
        lang_lines.append(f"{name} | {level}" if level else name)

    with st.expander("Modifier / Mettre à jour les champs du profil", expanded=not is_validated):
        with st.form(f"candidate_profile_form_{user_key}"):
            headline = st.text_input(
                "Titre du profil",
                value=_clean_str(profile_data.get("headline"), max_len=200),
            )
            summary = st.text_area(
                "Résumé professionnel",
                value=_clean_str(profile_data.get("summary"), max_len=1200),
                height=100,
            )
            skills_str = st.text_input(
                "Compétences (séparées par des virgules)",
                value=", ".join(_clean_str(s, max_len=80) for s in (profile_data.get("skills") or []) if _clean_str(s)),
            )

            st.markdown("**Préférences de recherche & ciblage des offres**")
            pr1, pr2 = st.columns(2)
            with pr1:
                pref_role = st.text_input(
                    "Poste recherché",
                    value=_clean_str(prefs.get("target_role"), max_len=150),
                )
                pref_contract = st.text_input(
                    "Type de contrat (CDI, Stage, Freelance...)",
                    value=_clean_str(prefs.get("contract_type"), max_len=80),
                )
            with pr2:
                pref_city = st.text_input(
                    "Ville souhaitée",
                    value=_clean_str(prefs.get("city"), max_len=120),
                )
                pref_remote = st.checkbox(
                    "Télétravail accepté",
                    value=bool(prefs.get("remote_allowed", False)),
                )

            pref_keywords = st.text_input(
                "Mots-clés de collecte d'offres (séparés par des virgules)",
                value=_clean_str(prefs.get("search_keywords"), max_len=250),
                placeholder="Ex: Data Scientist, Python, FastAPI, Machine Learning",
            )

            exp_raw = st.text_area(
                "Expériences (une par ligne : Poste | Entreprise | Début | Fin | Description)",
                value="\n".join(exp_lines),
                height=115,
            )
            edu_raw = st.text_area(
                "Formations (une par ligne : Diplôme | Établissement | Année)",
                value="\n".join(edu_lines),
                height=90,
            )
            lang_raw = st.text_area(
                "Langues (une par ligne : Langue | Niveau)",
                value="\n".join(lang_lines),
                height=80,
            )

            if st.form_submit_button(
                "Enregistrer les modifications du profil",
                type="primary",
                use_container_width=True,
            ):
                skills_list = sorted(
                    {_clean_str(s, max_len=80) for s in skills_str.split(",") if _clean_str(s)}
                )
                payload = {
                    "headline": _clean_str(headline, max_len=200),
                    "summary": _clean_str(summary, max_len=1200),
                    "skills": skills_list,
                    "experiences": _parse_lines_to_experiences(exp_raw),
                    "educations": _parse_lines_to_educations(edu_raw),
                    "languages": _parse_lines_to_languages(lang_raw),
                    "preferences": {
                        "target_role": _clean_str(pref_role, max_len=150) or None,
                        "city": _clean_str(pref_city, max_len=120) or None,
                        "contract_type": _clean_str(pref_contract, max_len=80) or None,
                        "remote_allowed": bool(pref_remote),
                        "search_keywords": _clean_str(pref_keywords, max_len=250) or None,
                    },
                }
                u_ok, _, u_msg = update_my_profile(token, payload)
                if u_ok:
                    st.session_state.cv_payload = None
                    st.session_state.dashboard_notice = u_msg
                    st.rerun()
                else:
                    st.error(u_msg)


def render_dashboard_view(set_token_fn, logout_fn) -> None:
    st.markdown('<div class="eg-center-heading">Dashboard Candidat</div>', unsafe_allow_html=True)

    token = st.session_state.get("jwt_token")
    if not token:
        st.session_state.active_view = "auth"
        st.rerun()
        return

    ok, user_data, msg = get_me(token)
    if not ok or not isinstance(user_data, dict):
        st.warning(msg)
        set_token_fn(None)
        st.session_state.active_view = "auth"
        st.rerun()
        return

    user_key = str(user_data.get("id") or _clean_str(user_data.get("email")) or "candidate")
    agent_status = _clean_str(user_data.get("agent_status"), max_len=30) or "ACTIF"
    st.session_state.agent_state = agent_status
    sub = user_data.get("subscription") if isinstance(user_data.get("subscription"), dict) else {}

    full_name = _esc(_clean_str(user_data.get("full_name"), max_len=150)) or "Candidat"
    email_str = _esc(_clean_str(user_data.get("email"), max_len=150))
    plan_str = _esc(_clean_str(sub.get("plan"), max_len=60)) or "Découverte"
    apps_used = int(sub.get("applications_used") or 0)
    max_apps = sub.get("max_applications")
    gens_used = int(sub.get("ai_generations_used") or 0)
    max_gens = sub.get("max_ai_generations")

    apps_label = f"{apps_used} / {max_apps if max_apps is not None else 'Illimité'}"
    gens_label = f"{gens_used} / {max_gens if max_gens is not None else 'Illimité'}"

    _, dash_col, _ = st.columns([0.8, 8.4, 0.8])
    with dash_col:
        with st.container(border=True):
            top_left, top_right = st.columns([3, 1.4])
            with top_left:
                st.markdown(f"### {full_name}")
                st.caption(email_str)
            with top_right:
                badge_type = "validated" if agent_status == "ACTIF" else "pending"
                st.markdown(
                    f'<div style="text-align:right; padding-top:8px;"><span class="eg-status-badge {badge_type}">Agent : {_esc(agent_status)}</span></div>',
                    unsafe_allow_html=True,
                )

            if agent_status == "ARRETE":
                st.warning(
                    "L'agent est à l'état **ARRETE** suite à l'obtention d'un entretien : "
                    "aucune nouvelle candidature automatique ne sera déclenchée."
                )

            m1, m2, m3 = st.columns(3)
            m1.markdown(
                f'<div class="eg-step-pill"><small>Formule active</small><br><strong>{plan_str}</strong></div>',
                unsafe_allow_html=True,
            )
            m2.markdown(
                f'<div class="eg-step-pill"><small>Candidatures</small><br><strong>{_esc(apps_label)}</strong></div>',
                unsafe_allow_html=True,
            )
            m3.markdown(
                f'<div class="eg-step-pill"><small>Générations IA</small><br><strong>{_esc(gens_label)}</strong></div>',
                unsafe_allow_html=True,
            )

            st.markdown('<div class="eg-aligned-btns">', unsafe_allow_html=True)
            c1, c2, c3 = st.columns(3, gap="medium")
            with c1:
                if st.button(
                    "Accueil GARANT.AI",
                    use_container_width=True,
                    key=f"btn_dash_go_home_{user_key}",
                ):
                    st.session_state.active_view = "home"
                    st.rerun()
            with c2:
                st.markdown('<div class="eg-btn-primary-blue">', unsafe_allow_html=True)
                if st.button(
                    "Offres & Matching XAI",
                    type="primary",
                    use_container_width=True,
                    key=f"btn_dash_go_matching_{user_key}",
                ):
                    st.session_state.active_view = "matching"
                    st.rerun()
                st.markdown("</div>", unsafe_allow_html=True)
            with c3:
                if st.button(
                    "Se déconnecter",
                    use_container_width=True,
                    key=f"btn_dash_logout_{user_key}",
                ):
                    st.session_state.cv_payload = None
                    st.session_state.matching_payload = None
                    st.session_state.matching_mode = None
                    logout_fn()
                    st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

            st.divider()
            st.markdown("### Profil Candidat")
            render_profile_section(token, user_key=user_key)

            st.divider()
            with st.expander("Modifier le compte / Formule / Supprimer"):
                with st.form(f"update_user_form_{user_key}"):
                    upd_name = st.text_input("Nom complet", value=_clean_str(user_data.get("full_name"), max_len=150))
                    upd_email = st.text_input("Adresse email", value=_clean_str(user_data.get("email"), max_len=150))
                    upd_password = st.text_input("Nouveau mot de passe (optionnel)", type="password")
                    if st.form_submit_button("Enregistrer les modifications", type="primary", use_container_width=True):
                        u_ok, _, u_msg = update_me(
                            token,
                            full_name=upd_name,
                            email=upd_email,
                            password=upd_password or None,
                        )
                        if u_ok:
                            st.success(u_msg)
                            st.rerun()
                        else:
                            st.error(u_msg)

                plans = ["Découverte", "Accélérateur", "Garanti"]
                current_plan = _clean_str(sub.get("plan")) or "Découverte"
                idx = plans.index(current_plan) if current_plan in plans else 0
                chosen_plan = st.selectbox("Formule", plans, index=idx, key=f"sel_plan_{user_key}")
                if st.button("Mettre à jour la formule", use_container_width=True, key=f"btn_upd_plan_{user_key}"):
                    s_ok, _, s_msg = update_my_subscription(token, chosen_plan)
                    if s_ok:
                        st.success(s_msg)
                        st.rerun()
                    else:
                        st.error(s_msg)

                if st.button(
                    "Confirmer la suppression définitive du compte",
                    use_container_width=True,
                    key=f"btn_delete_account_{user_key}",
                ):
                    d_ok, d_msg = delete_my_account(token)
                    if d_ok:
                        st.session_state.cv_payload = None
                        st.session_state.matching_payload = None
                        st.session_state.matching_mode = None
                        set_token_fn(None)
                        st.session_state.profile_menu_open = False
                        st.session_state.active_view = "home"
                        st.rerun()
                    else:
                        st.error(d_msg)