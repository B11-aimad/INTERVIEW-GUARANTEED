from __future__ import annotations

import os
import re
import time
from typing import Any

import html

import requests

import logging
from app.database import SessionLocal
from app.services import offer_store

logger = logging.getLogger(__name__)


def _persist_offers(offers: list[dict[str, Any]]) -> None:
    try:
        with SessionLocal() as db:
            stats = offer_store.upsert_offers(db, offers)
            if stats["error"] or stats["rejected"]:
                logger.warning("Persistance offres: %s", stats)
    except Exception:
        logger.exception("Persistance des offres impossible (non bloquant)")


def _load_stored_offers() -> list[dict[str, Any]]:
    try:
        with SessionLocal() as db:
            return offer_store.list_stored_offers(db)
    except Exception:
        logger.exception("Lecture des offres stockées impossible (non bloquant)")
        return []


# Cache en mémoire avec TTL (en secondes) pour éviter de marteler les sources externes
_CACHE_TTL_SECONDS = int(os.getenv("OFFERS_CACHE_TTL_SECONDS", "900"))
_OFFERS_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}

_KNOWN_SKILLS: list[str] = [
    "Python",
    "FastAPI",
    "Django",
    "Flask",
    "SQL",
    "PostgreSQL",
    "MySQL",
    "MongoDB",
    "Machine Learning",
    "Deep Learning",
    "NLP",
    "Computer Vision",
    "Pandas",
    "NumPy",
    "Scikit-learn",
    "PyTorch",
    "TensorFlow",
    "Docker",
    "Kubernetes",
    "Git",
    "REST API",
    "CI/CD",
    "Power BI",
    "ETL",
    "AWS",
    "Google Cloud",
    "JavaScript",
    "TypeScript",
    "React",
    "PHP",
    "Laravel",
]

# Catalogue de démonstration local (sans fausse URL externe)
_FALLBACK_OFFERS: list[dict[str, Any]] = [
    {
        "id": "garant-001",
        "title": "Data Scientist / Machine Learning Engineer",
        "company": "Atlas Data Solutions",
        "location": "Casablanca",
        "contract_type": "CDI",
        "remote_allowed": True,
        "min_years_experience": 2,
        "source": "GARANT-Demo",
        "apply_url": None,
        "required_skills": ["Python", "Machine Learning", "SQL", "Pandas", "Scikit-learn"],
        "preferred_skills": ["FastAPI", "Docker", "Git"],
        "description": (
            "Conception de pipelines de données, modélisation prédictive et déploiement "
            "de modèles Machine Learning en production sur des données clients et opérationnelles."
        ),
    },
    {
        "id": "garant-002",
        "title": "Data Analyst / Business Intelligence",
        "company": "Maghreb FinTech Lab",
        "location": "Rabat",
        "contract_type": "CDI",
        "remote_allowed": True,
        "min_years_experience": 1,
        "source": "GARANT-Demo",
        "apply_url": None,
        "required_skills": ["SQL", "Python", "Power BI"],
        "preferred_skills": ["PostgreSQL", "ETL", "Git"],
        "description": (
            "Analyse exploratoire de données, création de tableaux de bord décisionnels, "
            "suivi de KPIs et restitution d'insights métier aux équipes produit et direction."
        ),
    },
    {
        "id": "garant-003",
        "title": "Ingénieur IA & Backend Python (FastAPI)",
        "company": "Souss Cloud Systems",
        "location": "Agadir",
        "contract_type": "CDI",
        "remote_allowed": True,
        "min_years_experience": 1,
        "source": "GARANT-Demo",
        "apply_url": None,
        "required_skills": ["Python", "FastAPI", "REST API", "SQL"],
        "preferred_skills": ["Docker", "PostgreSQL", "Machine Learning"],
        "description": (
            "Développement d'API backend haute fiabilité avec FastAPI et SQLAlchemy, "
            "intégration de services IA explicables et structuration de données métier."
        ),
    },
    {
        "id": "garant-004",
        "title": "Développeur Full-Stack Web (PHP / Laravel / JS)",
        "company": "Horizon Digital Studio",
        "location": "Casablanca",
        "contract_type": "Stage",
        "remote_allowed": False,
        "min_years_experience": 0,
        "source": "GARANT-Demo",
        "apply_url": None,
        "required_skills": ["PHP", "Laravel", "JavaScript", "SQL"],
        "preferred_skills": ["Git", "REST API"],
        "description": (
            "Développement, maintenance et optimisation de plateformes web et d'interfaces "
            "utilisateurs en collaboration avec l'équipe design et produit."
        ),
    },
    {
        "id": "garant-005",
        "title": "Data Engineer Junior",
        "company": "Kech Analytics",
        "location": "Marrakech",
        "contract_type": "CDI",
        "remote_allowed": True,
        "min_years_experience": 1,
        "source": "GARANT-Demo",
        "apply_url": None,
        "required_skills": ["Python", "SQL", "ETL", "PostgreSQL"],
        "preferred_skills": ["Docker", "Git"],
        "description": (
            "Structuration de flux ETL/ELT, qualité et normalisation des données, "
            "et alimentation d'entrepôts analytiques pour les équipes Data et IA."
        ),
    },
]



def _strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = html.unescape(raw_html)           # &lt;h4&gt; -> <h4>
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)               # &amp; et &#39; restants
    return re.sub(r"\s+", " ", text).strip()


def _valid_http_url(raw_url: Any) -> str | None:
    val = str(raw_url or "").strip()
    if val.startswith(("http://", "https://")):
        return val
    return None


def _extract_skills_from_text(text: str, explicit_tags: list[str] | None = None) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()

    for tag in explicit_tags or []:
        t = (tag or "").strip()
        if not t:
            continue
        for known in _KNOWN_SKILLS:
            if known.lower() == t.lower() or known.lower() in t.lower():
                if known.lower() not in seen:
                    seen.add(known.lower())
                    found.append(known)
        if len(t) <= 30 and t.lower() not in seen:
            seen.add(t.lower())
            found.append(t.title() if t.islower() else t)

    lower_text = (text or "").lower()
    for known in _KNOWN_SKILLS:
        pattern = r"(?<![a-z0-9+.#-])" + re.escape(known.lower()) + r"(?![a-z0-9+.#-])"
        if re.search(pattern, lower_text) and known.lower() not in seen:
            seen.add(known.lower())
            found.append(known)

    return found[:10]


def _scrape_remoteok_offers(query: str | None = None, limit: int = 15) -> list[dict[str, Any]]:
    """Collecte des offres structurées via l'API publique RemoteOK avec leur URL officielle."""
    url = "https://remoteok.com/api"
    headers = {
        "User-Agent": "GARANT-AI-JobCollector/1.0 (+https://garant.ai)",
        "Accept": "application/json",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=6.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
        if not isinstance(payload, list):
            return []
    except Exception:
        return []

    q_filter = (query or "").strip().lower()
    collected: list[dict[str, Any]] = []

    for item in payload:
        if not isinstance(item, dict) or not item.get("position") or not item.get("company"):
            continue

        official_url = _valid_http_url(item.get("url")) or _valid_http_url(item.get("apply_url"))
        if not official_url:
            continue

        title = _strip_html(str(item.get("position") or ""))
        company = _strip_html(str(item.get("company") or ""))
        location = _strip_html(str(item.get("location") or "Remote")) or "Remote"
        description = _strip_html(str(item.get("description") or ""))[:700]
        tags = [str(t) for t in (item.get("tags") or []) if isinstance(t, (str, int, float))]

        if q_filter:
            blob = f"{title} {company} {location} {description} {' '.join(tags)}".lower()
            if q_filter not in blob:
                continue

        skills = _extract_skills_from_text(f"{title} {description}", explicit_tags=tags)
        offer_id = f"remoteok-{item.get('id') or len(collected) + 1}"

        collected.append(
            {
                "id": offer_id,
                "title": title[:200],
                "company": company[:150],
                "location": location[:120],
                "contract_type": "CDI / Remote",
                "remote_allowed": True,
                "min_years_experience": 1,
                "source": "RemoteOK",
                "apply_url": official_url,
                "required_skills": skills[:6],
                "preferred_skills": skills[6:9],
                "description": description or f"Opportunité {title} chez {company} ({location}).",
            }
        )
        if len(collected) >= limit:
            break

    return collected


def _scrape_arbeitnow_offers(query: str | None = None, limit: int = 12) -> list[dict[str, Any]]:
    """Collecte des offres structurées via l'API publique Arbeitnow avec leur URL officielle."""
    url = "https://www.arbeitnow.com/api/job-board-api"
    headers = {
        "User-Agent": "GARANT-AI-JobCollector/1.0 (+https://garant.ai)",
        "Accept": "application/json",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=6.0)
        if resp.status_code != 200:
            return []
        data = resp.json().get("data")
        if not isinstance(data, list):
            return []
    except Exception:
        return []

    q_filter = (query or "").strip().lower()
    collected: list[dict[str, Any]] = []

    for item in data:
        if not isinstance(item, dict) or not item.get("title") or not item.get("company_name"):
            continue

        official_url = _valid_http_url(item.get("url"))
        if not official_url:
            continue

        title = _strip_html(str(item.get("title") or ""))
        company = _strip_html(str(item.get("company_name") or ""))
        location = _strip_html(str(item.get("location") or "Europe / Remote")) or "Europe / Remote"
        description = _strip_html(str(item.get("description") or ""))[:700]
        tags = [str(t) for t in (item.get("tags") or []) if isinstance(t, (str, int, float))]
        job_types = [str(j) for j in (item.get("job_types") or []) if isinstance(j, str)]

        if q_filter:
            blob = f"{title} {company} {location} {description} {' '.join(tags)}".lower()
            if q_filter not in blob:
                continue

        skills = _extract_skills_from_text(f"{title} {description}", explicit_tags=tags)
        contract_label = job_types[0] if job_types else ("CDI / Remote" if item.get("remote") else "CDI")

        collected.append(
            {
                "id": f"arbeitnow-{item.get('slug') or len(collected) + 1}",
                "title": title[:200],
                "company": company[:150],
                "location": location[:120],
                "contract_type": contract_label[:60],
                "remote_allowed": bool(item.get("remote", False)),
                "min_years_experience": 1,
                "source": "Arbeitnow",
                "apply_url": official_url,
                "required_skills": skills[:6],
                "preferred_skills": skills[6:9],
                "description": description or f"Opportunité {title} chez {company} ({location}).",
            }
        )
        if len(collected) >= limit:
            break

    return collected


def _deduplicate_offers(offers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for offer in offers:
        title_key = re.sub(r"\W+", "", (offer.get("title") or "").lower())
        comp_key = re.sub(r"\W+", "", (offer.get("company") or "").lower())
        key = f"{title_key}::{comp_key}"
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(offer)
    return deduped


def collect_offers(query: str | None = None, force_refresh: bool = False) -> list[dict[str, Any]]:
    """Collecte multi-sources (RemoteOK + Arbeitnow + catalogue de référence) avec cache TTL et déduplication."""
    cache_key = (query or "").strip().lower() or "__all__"
    now = time.monotonic()

    if not force_refresh and cache_key in _OFFERS_CACHE:
        ts, cached_items = _OFFERS_CACHE[cache_key]
        if (now - ts) < _CACHE_TTL_SECONDS:
            return [dict(o) for o in cached_items]

    enable_external = os.getenv("ENABLE_EXTERNAL_OFFERS_SCRAPE", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


    external_offers: list[dict[str, Any]] = []
    if enable_external:
        external_offers.extend(_scrape_remoteok_offers(query=query, limit=15))
        external_offers.extend(_scrape_arbeitnow_offers(query=query, limit=12))

    deduped_external = _deduplicate_offers(external_offers)
    if deduped_external:
        _persist_offers(deduped_external)
        final_offers = deduped_external
    else:
        final_offers = _load_stored_offers() or _deduplicate_offers(list(_FALLBACK_OFFERS))

    _OFFERS_CACHE[cache_key] = (now, final_offers)
    return [dict(o) for o in final_offers]




def list_offers(
    query: str | None = None,
    location: str | None = None,
    contract_type: str | None = None,
    remote_only: bool = False,
    force_refresh: bool = False,
) -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    loc = (location or "").strip().lower()
    contract = (contract_type or "").strip().lower()

    raw_offers = collect_offers(query=query, force_refresh=force_refresh)
    results: list[dict[str, Any]] = []

    for offer in raw_offers:
        if remote_only and not bool(offer.get("remote_allowed")):
            continue
        if loc and loc not in (offer.get("location") or "").lower():
            continue
        if contract and contract not in (offer.get("contract_type") or "").lower():
            continue
        if q:
            haystack = " ".join(
                [
                    offer.get("title") or "",
                    offer.get("company") or "",
                    offer.get("location") or "",
                    offer.get("description") or "",
                    " ".join(offer.get("required_skills") or []),
                    " ".join(offer.get("preferred_skills") or []),
                ]
            ).lower()
            if q not in haystack:
                continue
        results.append(dict(offer))

    return results


def parse_raw_offer_text(
    raw_text: str,
    title_hint: str | None = None,
    company_hint: str | None = None,
    location_hint: str | None = None,
    apply_url_hint: str | None = None,
) -> dict[str, Any]:
    """Transforme le texte brut d'une offre collée en dictionnaire structuré compatible XAI."""
    cleaned = re.sub(r"\r\n?", "\n", (raw_text or "")).strip()
    lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]

    title = (title_hint or "").strip() or (lines[0][:180] if lines else "Offre personnalisée")
    company = (company_hint or "").strip() or (lines[1][:120] if len(lines) > 1 else "Entreprise non précisée")
    location = (location_hint or "").strip() or "Non précisée"

    raw_url = (apply_url_hint or "").strip()
    if not raw_url:
        url_match = re.search(r"https?://[^\s<>\"']+", cleaned)
        raw_url = url_match.group(0) if url_match else ""
    safe_url = _valid_http_url(raw_url)

    lower_blob = cleaned.lower()

    contract_type = "CDI"
    if re.search(r"\bstage\b|\binternship\b|\bpfe\b", lower_blob):
        contract_type = "Stage"
    elif re.search(r"\bfreelance\b|\bindépendant\b|\bmission\b", lower_blob):
        contract_type = "Freelance"
    elif re.search(r"\bcdd\b", lower_blob):
        contract_type = "CDD"
    elif re.search(r"\balternance\b|\bapprentissage\b", lower_blob):
        contract_type = "Alternance"

    remote_allowed = bool(
        re.search(r"\b(remote|télétravail|teletravail|hybride|hybrid|full remote)\b", lower_blob)
    )

    min_years = 0
    years_match = re.search(
        r"\b(\d{1,2})\s*\+?\s*(?:ans?|years?)\s*(?:d['’]exp|of exp|minimum|min)?",
        lower_blob,
    )
    if years_match:
        min_years = min(int(years_match.group(1)), 15)

    skills = _extract_skills_from_text(f"{title}\n{cleaned}")

    return {
        "id": f"custom-{abs(hash(cleaned)) % 1000000}",
        "title": title,
        "company": company,
        "location": location,
        "contract_type": contract_type,
        "remote_allowed": remote_allowed,
        "min_years_experience": min_years,
        "source": "Offre Collée",
        "apply_url": safe_url,
        "required_skills": skills[:7],
        "preferred_skills": skills[7:10],
        "description": cleaned[:1500],
    }
