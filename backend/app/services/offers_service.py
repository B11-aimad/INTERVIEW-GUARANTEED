from __future__ import annotations

from typing import Any

# Catalogue d'offres structuré pour l'évaluation XAI (extensible vers collecte externe)
_SAMPLE_OFFERS: list[dict[str, Any]] = [
    {
        "id": "offer-001",
        "title": "Data Scientist / Machine Learning Engineer",
        "company": "Atlas Data Solutions",
        "location": "Casablanca",
        "contract_type": "CDI",
        "remote_allowed": True,
        "min_years_experience": 2,
        "source": "GARANT-Feed",
        "required_skills": ["Python", "Machine Learning", "SQL", "Pandas", "Scikit-learn"],
        "preferred_skills": ["FastAPI", "Docker", "Git"],
        "description": (
            "Conception de pipelines de données, modélisation prédictive et déploiement "
            "de modèles Machine Learning en production sur des données clients et opérationnelles."
        ),
    },
    {
        "id": "offer-002",
        "title": "Data Analyst / Business Intelligence",
        "company": "Maghreb FinTech Lab",
        "location": "Rabat",
        "contract_type": "CDI",
        "remote_allowed": True,
        "min_years_experience": 1,
        "source": "GARANT-Feed",
        "required_skills": ["SQL", "Python", "Data Analysis", "Power BI"],
        "preferred_skills": ["PostgreSQL", "Excel", "ETL"],
        "description": (
            "Analyse exploratoire de données, création de tableaux de bord décisionnels, "
            "suivi de KPIs et restitution d'insights métier aux équipes produit et direction."
        ),
    },
    {
        "id": "offer-003",
        "title": "Ingénieur IA & Backend Python (FastAPI)",
        "company": "Souss Cloud Systems",
        "location": "Agadir",
        "contract_type": "CDI",
        "remote_allowed": True,
        "min_years_experience": 1,
        "source": "GARANT-Feed",
        "required_skills": ["Python", "FastAPI", "REST API", "SQL"],
        "preferred_skills": ["Docker", "PostgreSQL", "Machine Learning"],
        "description": (
            "Développement d'API backend haute fiabilité avec FastAPI et SQLAlchemy, "
            "intégration de services IA explicables et structuration de données métier."
        ),
    },
    {
        "id": "offer-004",
        "title": "Développeur Full-Stack Web (PHP / Laravel / JS)",
        "company": "Horizon Digital Studio",
        "location": "Casablanca",
        "contract_type": "Stage",
        "remote_allowed": False,
        "min_years_experience": 0,
        "source": "GARANT-Feed",
        "required_skills": ["PHP", "Laravel", "JavaScript", "HTML/CSS", "SQL"],
        "preferred_skills": ["WordPress", "Git"],
        "description": (
            "Développement, maintenance et optimisation de plateformes web et d'interfaces "
            "utilisateurs en collaboration avec l'équipe design et produit."
        ),
    },
    {
        "id": "offer-005",
        "title": "Data Engineer Junior",
        "company": "Kech Analytics",
        "location": "Marrakech",
        "contract_type": "CDI",
        "remote_allowed": True,
        "min_years_experience": 1,
        "source": "GARANT-Feed",
        "required_skills": ["Python", "SQL", "ETL", "PostgreSQL"],
        "preferred_skills": ["Docker", "Airflow", "Git"],
        "description": (
            "Structuration de flux ETL/ELT, qualité et normalisation des données, "
            "et alimentation d'entrepôts analytiques pour les équipes Data et IA."
        ),
    },
]


def list_offers(
    query: str | None = None,
    location: str | None = None,
    contract_type: str | None = None,
    remote_only: bool = False,
) -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    loc = (location or "").strip().lower()
    contract = (contract_type or "").strip().lower()

    results: list[dict[str, Any]] = []
    for offer in _SAMPLE_OFFERS:
        if remote_only and not bool(offer.get("remote_allowed")):
            continue
        if loc and loc not in (offer.get("location") or "").lower():
            continue
        if contract and contract not in (offer.get("contract_type") or "").lower():
            continue
        if q:
            haystack = " ".join([
                offer.get("title") or "",
                offer.get("company") or "",
                offer.get("location") or "",
                offer.get("description") or "",
                " ".join(offer.get("required_skills") or []),
                " ".join(offer.get("preferred_skills") or []),
            ]).lower()
            if q not in haystack:
                continue
        results.append(dict(offer))
    return results