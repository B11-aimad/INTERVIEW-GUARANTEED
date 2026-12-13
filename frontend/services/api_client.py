import os
import re
import requests


def _resolve_api_base_url() -> str:
    raw = (
        os.getenv("API_BASE_URL")
        or os.getenv("BACKEND_URL")
        or "http://backend:8000"
    )
    cleaned = raw.strip().strip('"').strip("'").rstrip("/")
    match = re.search(r"(https?://[^\s\"'\]\)]+)", cleaned)
    if match:
        return match.group(1).rstrip("/")
    return cleaned or "http://backend:8000"


API_BASE_URL = _resolve_api_base_url()


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def check_health() -> bool:
    try:
        return requests.get(f"{API_BASE_URL}/health", timeout=2.0).status_code == 200
    except requests.RequestException:
        return False


def register_user(full_name: str, email: str, password: str, plan: str = "Découverte") -> tuple[bool, str]:
    try:
        resp = requests.post(
            f"{API_BASE_URL}/auth/register",
            json={
                "full_name": full_name.strip(),
                "email": email.strip().lower(),
                "password": password,
                "plan": plan,
                "consent": {
                    "law_09_08_accepted": True,
                    "gdpr_accepted": True,
                    "ai_processing_accepted": True,
                },
            },
            timeout=10,
        )
        if resp.status_code == 201:
            return True, "Compte créé avec succès."
        detail = resp.json().get("detail", "Erreur lors de l'inscription.")
        return False, str(detail)
    except requests.RequestException as exc:
        return False, f"Erreur de communication avec le backend : {exc}"


def login_user(email: str, password: str) -> tuple[bool, str | None, str]:
    try:
        resp = requests.post(
            f"{API_BASE_URL}/auth/login",
            json={"email": email.strip().lower(), "password": password},
            timeout=10,
        )
        if resp.status_code == 200:
            token = resp.json().get("access_token")
            return True, token, "Connexion réussie."
        detail = resp.json().get("detail", "Identifiants invalides.")
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur de communication avec le backend : {exc}"


def get_me(token: str) -> tuple[bool, dict | None, str]:
    try:
        resp = requests.get(f"{API_BASE_URL}/auth/me", headers=_auth_headers(token), timeout=10)
        if resp.status_code == 200:
            return True, resp.json(), "OK"
        return False, None, "Session expirée ou invalide."
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"


def update_me(
    token: str,
    full_name: str | None = None,
    email: str | None = None,
    password: str | None = None,
) -> tuple[bool, dict | None, str]:
    payload = {
        k: v
        for k, v in {
            "full_name": full_name.strip() if full_name is not None else None,
            "email": email.strip().lower() if email is not None else None,
            "password": password if password else None,
        }.items()
        if v is not None
    }
    try:
        resp = requests.patch(f"{API_BASE_URL}/auth/me", json=payload, headers=_auth_headers(token), timeout=10)
        if resp.status_code == 200:
            return True, resp.json(), "Compte mis à jour."
        detail = resp.json().get("detail", "Impossible de mettre à jour le compte.")
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"


def update_my_subscription(token: str, plan: str) -> tuple[bool, dict | None, str]:
    try:
        resp = requests.patch(
            f"{API_BASE_URL}/auth/me/subscription",
            json={"plan": plan},
            headers=_auth_headers(token),
            timeout=10,
        )
        if resp.status_code == 200:
            return True, resp.json(), "Formule mise à jour."
        detail = resp.json().get("detail", "Impossible de mettre à jour la formule.")
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"


def delete_my_account(token: str) -> tuple[bool, str]:
    try:
        resp = requests.delete(f"{API_BASE_URL}/auth/me", headers=_auth_headers(token), timeout=10)
        if resp.status_code == 200:
            return True, "Compte supprimé."
        detail = resp.json().get("detail", "Impossible de supprimer le compte.")
        return False, str(detail)
    except requests.RequestException as exc:
        return False, f"Erreur réseau : {exc}"


def get_my_profile(token: str) -> tuple[bool, dict | None, str]:
    try:
        resp = requests.get(f"{API_BASE_URL}/profile/me", headers=_auth_headers(token), timeout=10)
        if resp.status_code == 200:
            return True, resp.json(), "OK"
        detail = resp.json().get("detail", "Impossible de charger le profil.")
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"


def update_my_profile(token: str, payload: dict) -> tuple[bool, dict | None, str]:
    try:
        resp = requests.put(
            f"{API_BASE_URL}/profile/me",
            json=payload,
            headers=_auth_headers(token),
            timeout=10,
        )
        if resp.status_code == 200:
            return True, resp.json(), "Profil enregistré."
        detail = resp.json().get("detail", "Erreur lors de l'enregistrement du profil.")
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"


def validate_my_profile(token: str, is_validated: bool = True) -> tuple[bool, dict | None, str]:
    try:
        resp = requests.post(
            f"{API_BASE_URL}/profile/me/validate",
            json={"is_validated": is_validated},
            headers=_auth_headers(token),
            timeout=10,
        )
        if resp.status_code == 200:
            return True, resp.json(), "Validation du profil mise à jour."
        detail = resp.json().get("detail", "Erreur lors de la validation du profil.")
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"


def parse_my_cv(
    token: str,
    file_bytes: bytes | None = None,
    filename: str | None = None,
    cv_text: str | None = None,
) -> tuple[bool, dict | None, str]:
    files = {}
    data = {}

    if file_bytes is not None and filename:
        files["file"] = (filename, file_bytes)
    if cv_text is not None and cv_text.strip():
        data["cv_text"] = cv_text.strip()

    if not files and not data:
        return False, None, "Veuillez fournir un fichier CV (.pdf ou .docx) ou saisir le texte du CV."

    try:
        resp = requests.post(
            f"{API_BASE_URL}/profile/me/parse-cv",
            headers=_auth_headers(token),
            files=files if files else None,
            data=data if data else None,
            timeout=90,
        )
        if resp.status_code in (200, 201):
            return True, resp.json(), "CV analysé et profil pré-rempli."
        try:
            detail = resp.json().get("detail", "Erreur lors de l'analyse du CV.")
        except ValueError:
            detail = resp.text or "Erreur lors de l'analyse du CV."
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"


def delete_my_profile(token: str) -> tuple[bool, str]:
    try:
        resp = requests.delete(f"{API_BASE_URL}/profile/me", headers=_auth_headers(token), timeout=10)
        if resp.status_code == 200:
            return True, "Profil réinitialisé."
        detail = resp.json().get("detail", "Impossible de supprimer le profil.")
        return False, str(detail)
    except requests.RequestException as exc:
        return False, f"Erreur réseau : {exc}"


def get_offers(
    token: str,
    query: str | None = None,
    location: str | None = None,
    contract_type: str | None = None,
    remote_only: bool = False,
    force_refresh: bool = False,
) -> tuple[bool, dict | None, str]:
    params = {
        k: v
        for k, v in {
            "query": query.strip() if query else None,
            "location": location.strip() if location else None,
            "contract_type": contract_type.strip() if contract_type and contract_type != "Tous" else None,
            "remote_only": bool(remote_only) if remote_only else None,
            "force_refresh": bool(force_refresh) if force_refresh else None,
        }.items()
        if v is not None
    }
    try:
        resp = requests.get(
            f"{API_BASE_URL}/matching/offers",
            params=params,
            headers=_auth_headers(token),
            timeout=20,
        )
        if resp.status_code == 200:
            return True, resp.json(), "OK"
        try:
            detail = resp.json().get("detail", "Impossible de charger les offres.")
        except ValueError:
            detail = resp.text or "Impossible de charger les offres."
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"


def evaluate_matches(
    token: str,
    query: str | None = None,
    location: str | None = None,
    contract_type: str | None = None,
    remote_only: bool = False,
    force_refresh: bool = False,
) -> tuple[bool, dict | None, str]:
    params = {
        k: v
        for k, v in {
            "query": query.strip() if query else None,
            "location": location.strip() if location else None,
            "contract_type": contract_type.strip() if contract_type and contract_type != "Tous" else None,
            "remote_only": bool(remote_only) if remote_only else None,
            "force_refresh": bool(force_refresh) if force_refresh else None,
        }.items()
        if v is not None
    }
    try:
        resp = requests.get(
            f"{API_BASE_URL}/matching/evaluate",
            params=params,
            headers=_auth_headers(token),
            timeout=25,
        )
        if resp.status_code == 200:
            return True, resp.json(), "Correspondance CV ↔ Offres calculée."
        try:
            detail = resp.json().get("detail", "Impossible d'évaluer le matching.")
        except ValueError:
            detail = resp.text or "Impossible d'évaluer le matching."
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"


def tailor_cv_for_offer(token: str, offer: dict) -> tuple[bool, dict | None, str]:
    try:
        resp = requests.post(
            f"{API_BASE_URL}/matching/tailor-cv",
            json={"offer": offer},
            headers=_auth_headers(token),
            timeout=25,
        )
        if resp.status_code == 200:
            return True, resp.json(), "CV adapté généré à partir de votre profil validé."
        try:
            detail = resp.json().get("detail", "Impossible d'adapter le CV à cette offre.")
        except ValueError:
            detail = resp.text or "Impossible d'adapter le CV à cette offre."
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"


def evaluate_custom_offer(
    token: str,
    raw_text: str,
    title: str | None = None,
    company: str | None = None,
    location: str | None = None,
    apply_url: str | None = None,
) -> tuple[bool, dict | None, str]:
    payload = {
        "raw_text": (raw_text or "").strip(),
        "title": title.strip() if title and title.strip() else None,
        "company": company.strip() if company and company.strip() else None,
        "location": location.strip() if location and location.strip() else None,
        "apply_url": apply_url.strip() if apply_url and apply_url.strip() else None,
    }
    try:
        resp = requests.post(
            f"{API_BASE_URL}/matching/evaluate-custom",
            json=payload,
            headers=_auth_headers(token),
            timeout=25,
        )
        if resp.status_code == 200:
            return True, resp.json(), "Correspondance CV ↔ Offre collée calculée."
        try:
            detail = resp.json().get("detail", "Impossible d'analyser l'offre collée.")
        except ValueError:
            detail = resp.text or "Impossible d'analyser l'offre collée."
        return False, None, str(detail)
    except requests.RequestException as exc:
        return False, None, f"Erreur réseau : {exc}"