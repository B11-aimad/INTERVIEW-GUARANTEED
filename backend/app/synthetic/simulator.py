
from __future__ import annotations

import argparse
import random
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.models import JobOffer, RefreshRun
from app.services.offer_store import upsert_offers
from app.synthetic.generator import SOURCE, generate_offers


def simulate_refresh(
    new_count: int = 20,
    update_count: int = 15,
    expire_count: int = 10,
    seed: int = 123,
    dry_run: bool = True,
    cycle_key: str | None = None,
) -> dict[str, Any]:

    if min(new_count, update_count, expire_count) < 0:
        raise ValueError("Les quantités doivent être positives ou nulles.")

    if cycle_key is None:
        cycle_key = str(uuid.uuid4())

    db = SessionLocal()
    run: RefreshRun | None = None

    stats: dict[str, Any] = {
        "dry_run": dry_run,
        "cycle_key": cycle_key,
        "new_requested": new_count,
        "updated": 0,
        "expired": 0,
        "inserted": 0,
        "errors": [],
    }

    try:
        # 1. Vérifier si ce cycle a déjà été enregistré.
        if not dry_run:
            existing_run = db.query(RefreshRun).filter(
                RefreshRun.cycle_key == cycle_key
            ).first()

            if existing_run:
                stats["message"] = "Cycle déjà enregistré : exécution refusée."
                stats["duplicate"] = True
                return stats

            # 2. Créer le journal du cycle.
            run = RefreshRun(
                cycle_key=cycle_key,
                source=SOURCE,
                trigger="manual",
                status="running",
                started_at=datetime.now(timezone.utc),
            )
            db.add(run)

            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                stats["message"] = "Cycle déjà enregistré : exécution refusée."
                stats["duplicate"] = True
                return stats

        # 3. Lire exclusivement les offres fictives.
        existing = db.execute(
            select(JobOffer).where(
                JobOffer.source == SOURCE,
                JobOffer.is_demo.is_(True),
            )
        ).scalars().all()

        active = [offer for offer in existing if offer.is_active]

        rng = random.Random(seed)

        # 4. Sélectionner les offres à mettre à jour.
        update_candidates = [
            offer for offer in active
            if offer.title and offer.company
        ]

        selected_updates = rng.sample(
            update_candidates,
            min(update_count, len(update_candidates)),
        )

        updated_payloads = []

        for row in selected_updates:
            updated_payloads.append({
                "id": row.external_id,
                "source": SOURCE,
                "title": row.title,
                "company": row.company,
                "location": row.location,
                "country": row.country or "Maroc",
                "contract_type": row.employment_type,
                "remote_allowed": row.remote_allowed,
                "min_years_experience": row.min_years_experience,
                "required_skills": list(row.skills or []),
                "preferred_skills": list(row.preferred_skills or []),
                "description": (
                    (row.description or "")
                    + "\n\n[Mise à jour simulée : "
                    + datetime.now(timezone.utc).isoformat()
                    + "]"
                ),
                "requirements": row.requirements,
                "apply_url": None,
                "publication_date": row.publication_date,
            })

        # 5. Générer les nouvelles offres avec des IDs uniques.
        existing_ids = {row.external_id for row in existing}
        used_numbers = []

        for external_id in existing_ids:
            if external_id.startswith("MA-SYN-"):
                try:
                    used_numbers.append(int(external_id.rsplit("-", 1)[1]))
                except ValueError:
                    continue

        next_index = max(used_numbers, default=0) + 1

        new_offers = generate_offers(
            count=new_count,
            seed=seed + 1,
        )

        for offset, offer in enumerate(new_offers):
            offer["id"] = f"MA-SYN-{next_index + offset:06d}"
            offer["source"] = SOURCE

        # 6. Sélectionner les offres à expirer.
        expiration_candidates = [
            row for row in active
            if row not in selected_updates
        ]

        selected_expirations = rng.sample(
            expiration_candidates,
            min(expire_count, len(expiration_candidates)),
        )

        stats["updated"] = len(updated_payloads)
        stats["inserted"] = len(new_offers)
        stats["expired"] = len(selected_expirations)

        # 7. En mode simulation, aucune écriture en base.
        if dry_run:
            stats["message"] = (
                "Simulation terminée : aucune modification enregistrée."
            )
            return stats

        # 8. Enregistrer les nouvelles offres.
        if new_offers:
            insert_stats = upsert_offers(
                db,
                new_offers,
                is_demo=True,
                country="Maroc",
            )
            stats["insert_result"] = insert_stats

            if insert_stats.get("error"):
                raise RuntimeError("Échec de l'insertion des nouvelles offres.")

            if insert_stats["valid"] != insert_stats["received"]:
                raise RuntimeError("Certaines nouvelles offres ont été rejetées.")

            stats["inserted"] = insert_stats["valid"]

        # 9. Enregistrer les mises à jour.
        if updated_payloads:
            update_stats = upsert_offers(
                db,
                updated_payloads,
                is_demo=True,
                country="Maroc",
            )
            stats["update_result"] = update_stats

            if update_stats.get("error"):
                raise RuntimeError("Échec de la mise à jour des offres.")

            if update_stats["valid"] != update_stats["received"]:
                raise RuntimeError("Certaines mises à jour ont été rejetées.")

            stats["updated"] = update_stats["valid"]

        # 10. Expirer uniquement les offres fictives sélectionnées.
        if selected_expirations:
            selected_ids = [row.id for row in selected_expirations]

            db.execute(
                update(JobOffer)
                .where(
                    JobOffer.id.in_(selected_ids),
                    JobOffer.source == SOURCE,
                    JobOffer.is_demo.is_(True),
                    JobOffer.is_active.is_(True),
                )
                .values(is_active=False)
            )
            db.commit()

        # 11. Finaliser le journal.
        run.status = "success"
        run.finished_at = datetime.now(timezone.utc)
        run.new_count = stats["inserted"]
        run.updated_count = stats["updated"]
        run.expired_count = stats["expired"]
        db.commit()

        stats["message"] = "Actualisation fictive enregistrée avec succès."
        return stats

    except Exception as exc:
        db.rollback()
        stats["errors"].append(str(exc))
        stats["message"] = "Échec de l'actualisation."

        # Enregistrer l'échec si le cycle avait été créé.
        if run is not None:
            try:
                run = db.query(RefreshRun).filter(
                    RefreshRun.cycle_key == cycle_key
                ).first()

                if run:
                    run.status = "failed"
                    run.finished_at = datetime.now(timezone.utc)
                    run.error_message = str(exc)[:5000]
                    run.new_count = stats["inserted"]
                    run.updated_count = stats["updated"]
                    run.expired_count = stats["expired"]
                    db.commit()
            except Exception:
                db.rollback()

        return stats

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Simulateur d'actualisation des offres fictives."
    )

    parser.add_argument("--new", type=int, default=20)
    parser.add_argument("--update", type=int, default=15)
    parser.add_argument("--expire", type=int, default=10)
    parser.add_argument("--seed", type=int, default=123)
    parser.add_argument("--cycle-key", type=str, default=None)

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Enregistre réellement les modifications en base.",
    )

    args = parser.parse_args()

    result = simulate_refresh(
        new_count=args.new,
        update_count=args.update,
        expire_count=args.expire,
        seed=args.seed,
        dry_run=not args.apply,
        cycle_key=args.cycle_key,
    )

    print("\n===== SIMULATION D'ACTUALISATION =====")

    for key, value in result.items():
        print(f"{key} : {value}")
