import streamlit as st
import streamlit.components.v1 as components
from services.api_client import parse_my_cv


def render_home_view():
    _, main_col, _ = st.columns([0.2, 9.6, 0.2])

    with main_col:
        with st.container(border=True):
            is_logged = bool(st.session_state.get("jwt_token"))
            cta_href = "#upload-cv" if is_logged else "?go=upload"
            cta_target = "" if is_logged else 'target="_self"'

            st.markdown(
                f"""
                <div class="eg-hero-box">
                    <h1 class="eg-hero-title">
                        Optimisez votre CV pour un <span class="eg-hero-mark">matching exact</span>
                    </h1>
                    <p class="eg-hero-sub">
                        GARANT.AI structure votre profil avec validation humaine, analyse les offres compatibles,
                        génère des lettres fidèles à votre parcours et arrête automatiquement l'agent dès
                        l'obtention d'un entretien.
                    </p>
                    <a href="{cta_href}" {cta_target} class="eg-hero-cta">Importer mon CV</a>
                </div>
                """,
                unsafe_allow_html=True,
            )

            p1, p2, p3, p4 = st.columns(4)
            p1.markdown('<div class="eg-step-pill"><strong>Analyse CV &amp; OCR</strong><br><small>PDF &amp; DOCX</small></div>', unsafe_allow_html=True)
            p2.markdown('<div class="eg-step-pill"><strong>Validation Humaine</strong><br><small>Contrôle du profil</small></div>', unsafe_allow_html=True)
            p3.markdown('<div class="eg-step-pill"><strong>Lettres Fidèles</strong><br><small>Sans hallucination</small></div>', unsafe_allow_html=True)
            p4.markdown('<div class="eg-step-pill"><strong>Règle d\'Arrêt</strong><br><small>ACTIF / ARRETE</small></div>', unsafe_allow_html=True)

        st.markdown('<div id="upload-cv"></div>', unsafe_allow_html=True)
        st.markdown('<div class="eg-center-heading">1. Importer votre CV</div>', unsafe_allow_html=True)

        with st.container(border=True):
            has_parsed = isinstance(st.session_state.get("cv_payload"), dict) and bool(
                st.session_state["cv_payload"].get("profile")
            )
            step2_cls = "active" if has_parsed else "pending"

            st.markdown(
                f"""
                <div class="eg-stepper">
                    <div class="eg-stepper-item">
                        <div class="eg-stepper-circle active">1</div>
                        <div class="eg-stepper-label active">Importer le CV</div>
                    </div>
                    <div class="eg-stepper-line"></div>
                    <div class="eg-stepper-item">
                        <div class="eg-stepper-circle {step2_cls}">2</div>
                        <div class="eg-stepper-label {step2_cls}">Offres &amp; Profil</div>
                    </div>
                    <div class="eg-stepper-line"></div>
                    <div class="eg-stepper-item">
                        <div class="eg-stepper-circle pending">3</div>
                        <div class="eg-stepper-label pending">Résultats</div>
                    </div>
                </div>

                <div id="eg-clickable-dropzone" class="eg-dropzone-card">
                    <div class="eg-dropzone-icon">↑</div>
                    <div class="eg-dropzone-title">Glissez-déposez ou <span>Choisissez un fichier</span> à importer</div>
                    <div class="eg-dropzone-sub">au format .pdf ou .docx (max 5 Mo)</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            # Rend le clic sur la carte pointillée déclencheur du file_uploader natif
            components.html(
                """
                <script>
                (function() {
                    const doc = window.parent.document;
                    const zone = doc.getElementById("eg-clickable-dropzone");
                    if (zone && !zone.dataset.boundClick) {
                        zone.dataset.boundClick = "1";
                        zone.addEventListener("click", function() {
                            const uploader = doc.querySelector('[data-testid="stFileUploader"] input[type="file"]');
                            if (uploader) {
                                uploader.click();
                            }
                        });
                    }
                })();
                </script>
                """,
                height=0,
            )

            _, up_col, _ = st.columns([1.8, 6.4, 1.8])
            with up_col:
                cv_file = st.file_uploader(
                    "Choisir un fichier CV (.pdf ou .docx)",
                    type=["pdf", "docx"],
                    label_visibility="collapsed",
                )

            _, act_col, _ = st.columns([2.2, 5.6, 2.2])
            with act_col:
                if st.button("Ou coller le texte du CV", type="secondary", use_container_width=True):
                    st.session_state.show_cv_text = not st.session_state.show_cv_text
                    st.rerun()

                st.markdown('<div class="eg-btn-primary-blue">', unsafe_allow_html=True)
                analyze_clicked = st.button("Préparer / Analyser le CV", type="primary", use_container_width=True)
                st.markdown("</div>", unsafe_allow_html=True)

            cv_text = ""
            if st.session_state.show_cv_text:
                _, txt_col, _ = st.columns([1.8, 6.4, 1.8])
                with txt_col:
                    cv_text = st.text_area(
                        "Texte du CV",
                        height=130,
                        placeholder="Collez ici le contenu de votre CV...",
                    )

            if cv_file is not None:
                st.success(f"Fichier sélectionné : **{cv_file.name}** ({cv_file.size} octets)")

            if analyze_clicked:
                if st.session_state.get("agent_state") == "ARRETE":
                    st.warning("L'agent est à l'état ARRETE suite à l'obtention d'un entretien.")
                elif cv_file is None and not cv_text.strip():
                    st.info("Veuillez importer un fichier PDF/DOCX ou coller le texte de votre CV.")
                elif not st.session_state.get("jwt_token"):
                    st.session_state.auth_redirect_after = "home"
                    st.session_state.active_view = "auth"
                    st.warning("Connectez-vous pour enregistrer et pré-remplir votre profil candidat.")
                    st.rerun()
                else:
                    file_bytes = cv_file.getvalue() if cv_file is not None else None
                    filename = cv_file.name if cv_file is not None else None

                    with st.spinner("Analyse du CV et structuration du profil en cours..."):
                        ok, data, msg = parse_my_cv(
                            st.session_state.jwt_token,
                            file_bytes=file_bytes,
                            filename=filename,
                            cv_text=cv_text,
                        )

                    if ok and isinstance(data, dict):
                        profile_data = data.get("profile") or {}
                        meta_data = data.get("parsing_meta") or {}
                        st.session_state.cv_payload = {
                            "filename": filename or "texte_colle.txt",
                            "size_bytes": cv_file.size if cv_file else len(cv_text.encode("utf-8")),
                            "has_text": bool(cv_text.strip()),
                            "human_validated": bool(profile_data.get("is_validated", False)),
                            "parsing_meta": meta_data,
                            "profile": profile_data,
                        }
                        st.success(f"{msg} — Profil enregistré en statut **À valider**.")
                        st.rerun()
                    else:
                        st.error(msg)

            payload = st.session_state.get("cv_payload")
            if isinstance(payload, dict) and payload.get("profile"):
                prof = payload["profile"]
                skills = prof.get("skills") or []
                exps = prof.get("experiences") or []
                edus = prof.get("educations") or []
                langs = prof.get("languages") or []
                summary_txt = (prof.get("summary") or "").strip()

                skills_html = "".join(f'<span class="eg-skill-pill">{s}</span>' for s in skills[:14])
                exp_html = "".join(
                    f"""
                    <div class="eg-item-card">
                        <div class="eg-item-card-header">
                            <div>
                                <div class="eg-item-title">{e.get('role') or 'Poste'}</div>
                                <div class="eg-item-sub">{e.get('company') or ''}</div>
                            </div>
                            <span class="eg-item-date">{e.get('start_date') or ''} — {e.get('end_date') or ''}</span>
                        </div>
                    </div>
                    """
                    for e in exps[:3]
                )
                langs_html = "".join(
                    f"""
                    <span class="eg-lang-pill">
                        <span>{l.get('name') or ''}</span>
                        {f"<span class='eg-lang-level'>{l.get('level')}</span>" if l.get('level') else ""}
                    </span>
                    """
                    for l in langs
                )

                st.markdown(
                    f"""
                    <div class="eg-profile-hero-card">
                        <div class="eg-profile-hero-top">
                            <div>
                                <div class="eg-profile-headline">{prof.get('headline') or 'Profil candidat structuré'}</div>
                                <small style="color: #64748B;">
                                    {len(skills)} compétence(s) • {len(exps)} expérience(s) • {len(edus)} formation(s) • {len(langs)} langue(s)
                                </small>
                            </div>
                            <span class="eg-status-badge pending">À valider par le candidat</span>
                        </div>
                        {f'<p class="eg-profile-summary">{summary_txt[:360]}{"..." if len(summary_txt) > 360 else ""}</p>' if summary_txt else ''}
                        <div class="eg-skills-wrap">{skills_html}</div>
                        {exp_html}
                        {f'<div style="margin-top: 8px;">{langs_html}</div>' if langs_html else ''}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                _, btn_col, _ = st.columns([2.2, 5.6, 2.2])
                with btn_col:
                    st.markdown('<div class="eg-btn-primary-blue">', unsafe_allow_html=True)
                    if st.button(
                        "Relire, ajuster et valider mon profil dans le Dashboard",
                        type="primary",
                        use_container_width=True,
                        key="home_go_validate_profile",
                    ):
                        st.session_state.dashboard_tab_hint = "profile"
                        st.session_state.active_view = "dashboard"
                        st.rerun()
                    st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div id="footer-desc"></div>', unsafe_allow_html=True)
        st.divider()
        st.markdown(
            """
            <div class="eg-footer-box">
                <div class="eg-logo">GARANT<span>.AI</span></div>
                <p class="eg-footer-text" style="margin-top: 8px; margin-bottom: 6px;">
                    GARANT.AI accompagne les candidats dans l'analyse de leur CV, la sélection d'offres
                    compatibles, la génération de lettres fidèles au parcours avec validation humaine et
                    l'arrêt automatique de l'agent dès l'obtention d'un entretien.
                </p>
                <small>GARANT.AI • Agent IA d'aide à la candidature</small>
            </div>
            """,
            unsafe_allow_html=True,
        )