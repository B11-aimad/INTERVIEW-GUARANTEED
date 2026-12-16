
"""
Générateur de données synthétiques pour INTERVIEW-GUARANTEED.

Les entreprises et les offres générées sont entièrement fictives.
Ces données servent uniquement aux tests et aux démonstrations.
"""

import random
from datetime import datetime, timedelta, timezone
from typing import Any


SOURCE = "Synthetic-Morocco"

# Entreprises fictives : ne représentent pas de véritables recruteurs.
COMPANIES = [
    "Atlas Digital Solutions (FICTIF)",
    "Maghreb Tech Lab (FICTIF)",
    "Souss Data Services (FICTIF)",
    "Casablanca Innovation Group (FICTIF)",
    "Rif Engineering Studio (FICTIF)",
    "Marrakech Business Analytics (FICTIF)",
    "Digital Horizon Morocco (FICTIF)",
    "Agadir Smart Systems (FICTIF)",
    "North Africa Cloud Lab (FICTIF)",
    "Oasis Software Factory (FICTIF)",
    "Maroc Future Technologies (FICTIF)",
    "Atlantic Consulting Lab (FICTIF)",
    "Capital Fintech Studio (FICTIF)",
    "Green Energy Analytics (FICTIF)",
    "Sahara Logistics Tech (FICTIF)",
]

# Ville et région.
LOCATIONS = [
    ("Casablanca", "Casablanca-Settat"),
    ("Rabat", "Rabat-Salé-Kénitra"),
    ("Agadir", "Souss-Massa"),
    ("Marrakech", "Marrakech-Safi"),
    ("Tanger", "Tanger-Tétouan-Al Hoceïma"),
    ("Fès", "Fès-Meknès"),
    ("Kénitra", "Rabat-Salé-Kénitra"),
    ("Oujda", "Oriental"),
    ("Meknès", "Fès-Meknès"),
    ("Tétouan", "Tanger-Tétouan-Al Hoceïma"),
    ("El Jadida", "Casablanca-Settat"),
    ("Béni Mellal", "Béni Mellal-Khénifra"),
    ("Laâyoune", "Laâyoune-Sakia El Hamra"),
    ("Dakhla", "Dakhla-Oued Ed-Dahab"),
]

# Métiers et compétences cohérentes avec chaque domaine.
JOB_TEMPLATES = [
    {
        "title": "Data Analyst",
        "sector": "Data Analytics",
        "required": ["Python", "SQL", "Excel", "Power BI"],
        "preferred": ["Pandas", "NumPy", "Tableau"],
    },
    {
        "title": "Data Scientist Junior",
        "sector": "Intelligence Artificielle",
        "required": ["Python", "SQL", "Scikit-learn", "Pandas"],
        "preferred": ["TensorFlow", "PyTorch", "MLflow"],
    },
    {
        "title": "Ingénieur Machine Learning",
        "sector": "Intelligence Artificielle",
        "required": ["Python", "Machine Learning", "SQL", "Git"],
        "preferred": ["PyTorch", "TensorFlow", "Docker"],
    },
    {
        "title": "Développeur Python",
        "sector": "Développement logiciel",
        "required": ["Python", "FastAPI", "SQL", "Git"],
        "preferred": ["Docker", "PostgreSQL", "Redis"],
    },
    {
        "title": "Développeur Full Stack",
        "sector": "Développement logiciel",
        "required": ["JavaScript", "Python", "HTML", "CSS"],
        "preferred": ["React", "FastAPI", "PostgreSQL"],
    },
    {
        "title": "Développeur Java",
        "sector": "Développement logiciel",
        "required": ["Java", "Spring Boot", "SQL", "Git"],
        "preferred": ["Docker", "Microservices", "REST API"],
    },
    {
        "title": "Ingénieur DevOps",
        "sector": "Cloud et Infrastructure",
        "required": ["Linux", "Docker", "Git", "CI/CD"],
        "preferred": ["Kubernetes", "AWS", "Terraform"],
    },
    {
        "title": "Administrateur Base de Données",
        "sector": "Systèmes et Bases de données",
        "required": ["SQL", "PostgreSQL", "Linux"],
        "preferred": ["Oracle", "Docker", "MongoDB"],
    },
    {
        "title": "Ingénieur IoT",
        "sector": "Industrie et IoT",
        "required": ["Python", "C++", "MQTT", "Linux"],
        "preferred": ["Arduino", "ESP32", "Raspberry Pi"],
    },
    {
        "title": "Ingénieur Cybersécurité Junior",
        "sector": "Cybersécurité",
        "required": ["Linux", "Networking", "Python"],
        "preferred": ["SIEM", "OWASP", "Kali Linux"],
    },
    {
        "title": "Business Analyst",
        "sector": "Finance et Conseil",
        "required": ["Excel", "SQL", "Power BI"],
        "preferred": ["Python", "Tableau", "UML"],
    },
    {
        "title": "Contrôleur de Gestion",
        "sector": "Finance et Comptabilité",
        "required": ["Excel", "Comptabilité", "Reporting"],
        "preferred": ["Power BI", "SAP", "SQL"],
    },
    {
        "title": "Responsable Marketing Digital",
        "sector": "Marketing et Communication",
        "required": ["SEO", "Google Analytics", "Marketing Digital"],
        "preferred": ["Google Ads", "Social Media", "Excel"],
    },
    {
        "title": "Responsable Logistique Junior",
        "sector": "Transport et Logistique",
        "required": ["Excel", "Supply Chain", "Gestion des stocks"],
        "preferred": ["ERP", "SQL", "Power BI"],
    },
    {
        "title": "Ingénieur Énergie Renouvelable",
        "sector": "Énergie et Environnement",
        "required": ["Énergie solaire", "Excel", "AutoCAD"],
        "preferred": ["Python", "Électricité", "Simulation"],
    },
]

CONTRACT_TYPES = [
    "CDI",
    "CDD",
    "Stage",
    "Freelance",
]

EXPERIENCE_LEVELS = [
    (0, "Débutant"),
    (1, "Junior"),
    (2, "Junior"),
    (3, "Confirmé"),
    (5, "Senior"),
]

LANGUAGES = [
    "Arabe",
    "Français",
    "Anglais",
]


def _make_description(
    title: str,
    company: str,
    city: str,
    sector: str,
    required_skills: list[str],
    preferred_skills: list[str],
    experience: int,
    contract: str,
    publication_date: datetime,
) -> str:
    """Construit une description synthétique en français."""

    required = ", ".join(required_skills)
    preferred = ", ".join(preferred_skills)

    return (
        "[ANNONCE FICTIVE - DONNÉES DE SIMULATION]\n\n"
        f"Poste : {title}\n"
        f"Entreprise fictive : {company}\n"
        f"Secteur : {sector}\n"
        f"Localisation : {city}, Maroc\n"
        f"Type de contrat : {contract}\n\n"
        "Présentation :\n"
        f"Cette annonce est un exemple synthétique pour un poste de "
        f"{title} dans le secteur {sector}. "
        "Elle a été créée automatiquement pour tester "
        "la plateforme INTERVIEW-GUARANTEED.\n\n"
        "Missions principales :\n"
        "- Participer aux projets de l'équipe.\n"
        "- Analyser les besoins et proposer des solutions.\n"
        "- Produire des livrables et documenter le travail.\n"
        "- Collaborer avec les autres membres de l'équipe.\n\n"
        f"Compétences requises : {required}.\n"
        f"Compétences souhaitées : {preferred}.\n"
        f"Expérience minimale : {experience} an(s).\n"
        f"Date de publication simulée : "
        f"{publication_date.date().isoformat()}.\n\n"
        "Attention : cette offre n'est pas un recrutement réel."
    )


def generate_offers(
    count: int = 500,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """
    Génère une liste reproductible d'offres synthétiques.

    Args:
        count: nombre d'offres à générer.
        seed: graine aléatoire pour reproduire le dataset.

    Returns:
        Liste de dictionnaires compatibles avec offer_store.normalize_offer.
    """

    if count < 0:
        raise ValueError("Le nombre d'offres doit être positif ou nul.")

    rng = random.Random(seed)
    now = datetime.now(timezone.utc)

    offers = []

    for index in range(1, count + 1):
        template = rng.choice(JOB_TEMPLATES)
        company = rng.choice(COMPANIES)
        city, region = rng.choice(LOCATIONS)

        contract = rng.choices(
            CONTRACT_TYPES,
            weights=[50, 20, 20, 10],
            k=1,
        )[0]

        experience, experience_label = rng.choice(EXPERIENCE_LEVELS)

        publication_date = now - timedelta(
            days=rng.randint(0, 60),
            hours=rng.randint(0, 23),
        )

        required_skills = list(template["required"])

        # Ajouter quelques variations aux compétences souhaitées.
        preferred_skills = list(template["preferred"])

        if rng.random() < 0.30:
            required_skills.append(rng.choice(preferred_skills))

        if rng.random() < 0.25:
            preferred_skills.append(rng.choice(LANGUAGES))

        remote_allowed = rng.random() < 0.20

        description = _make_description(
            title=template["title"],
            company=company,
            city=city,
            sector=template["sector"],
            required_skills=required_skills,
            preferred_skills=preferred_skills,
            experience=experience,
            contract=contract,
            publication_date=publication_date,
        )

        offer = {
            "id": f"MA-SYN-{index:06d}",
            "source": SOURCE,
            "title": template["title"],
            "company": company,
            "location": city,
            "country": "Maroc",
            "contract_type": contract,
            "remote_allowed": remote_allowed,
            "min_years_experience": experience,
            "required_skills": required_skills,
            "preferred_skills": preferred_skills,
            "description": description,
            "requirements": (
                f"Expérience : {experience_label}. "
                f"Compétences : {', '.join(required_skills)}. "
                f"Langues : français et arabe."
            ),
            # Pas de vrai lien de candidature pour une annonce fictive.
            # offer_store accepte cette absence avec is_demo=True.
            "apply_url": None,
            "publication_date": publication_date,
            # Métadonnées supplémentaires pour les exports CSV/JSON.
            "sector": template["sector"],
            "region": region,
            "experience_level": experience_label,
            "is_synthetic": True,
        }

        offers.append(offer)

    return offers


if __name__ == "__main__":
    dataset = generate_offers(count=500, seed=42)

    print("Génération terminée.")
    print("Source :", SOURCE)
    print("Nombre d'offres :", len(dataset))
    print("Première offre :")
    print(dataset[0])