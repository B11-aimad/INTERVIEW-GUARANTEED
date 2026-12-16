
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import func

from app.database import SessionLocal
from app.models import JobOffer
from app.services.offer_store import upsert_offers
from app.synthetic.generator import SOURCE


DATASET_PATH = Path("/app/data/synthetic/morocco_synthetic_jobs.json")


def load_dataset() -> list[dict]:
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"Dataset introuvable : {DATASET_PATH}")

    with DATASET_PATH.open("r", encoding="utf-8") as file:
        offers = json.load(file)

    if not isinstance(offers, list):
        raise ValueError("Le fichier JSON doit contenir une liste.")

    for offer in offers:
        if not isinstance(offer, dict):
            raise ValueError("Une entrée du dataset n'est pas un objet.")

        if offer.get("source") != SOURCE:
            raise ValueError("Source inattendue dans le dataset.")

        if offer.get("is_synthetic") is not True:
            raise ValueError("Une offre n'est pas identifiée comme fictive.")

        publication_date = offer.get("publication_date")
        if isinstance(publication_date, str):
            offer["publication_date"] = datetime.fromisoformat(
                publication_date.replace("Z", "+00:00")
            )

    return offers


def import_dataset(apply: bool = False) -> None:
    offers = load_dataset()
    db = SessionLocal()

    try:
        existing_count = (
            db.query(func.count(JobOffer.id))
            .filter(
                JobOffer.source == SOURCE,
                JobOffer.is_demo.is_(True),
            )
            .scalar()
        )

        print(f"Offres dans le fichier : {len(offers)}")
        print(f"Offres fictives déjà en base : {existing_count}")

        if not apply:
            print("DRY-RUN : aucune modification en base.")
            return

        result = upsert_offers(
            db,
            offers,
            is_demo=True,
            country="Maroc",
        )

        print("\nRésultat de l'importation :")
        for key, value in result.items():
            print(f"{key} : {value}")

        if result.get("error"):
            raise RuntimeError("L'importation a échoué.")

        if result["valid"] != len(offers):
            raise RuntimeError("Certaines offres n'ont pas été importées.")

        print("\nImportation terminée avec succès.")

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Confirme l'écriture des offres dans PostgreSQL.",
    )
    args = parser.parse_args()

    import_dataset(apply=args.apply)
