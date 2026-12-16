
import argparse
import csv
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.database import SessionLocal
from app.models import PublicRecruitmentArchive


CSV_PATH = Path("/app/data/raw/wadifa_notices.csv")
SOURCE = "WadifaInfo"
LICENSE_NAME = "CC BY 4.0"


def parse_date(value):
    if not value or not value.strip():
        return None
    return date.fromisoformat(value.strip())


def parse_posts(value):
    if not value or not value.strip():
        return None
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return None


def clean(value):
    if value is None:
        return None
    value = value.strip()
    return value if value else None


def load_csv():
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"CSV introuvable : {CSV_PATH}")

    records = []

    with CSV_PATH.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            external_id = clean(row.get("id"))
            url = clean(row.get("url"))

            if not external_id or not url:
                continue

            deadline = parse_date(row.get("deadline"))

            records.append({
                "source": SOURCE,
                "external_id": external_id,
                "title": clean(row.get("grade_fr")),
                "title_ar": clean(row.get("grade_ar")),
                "employer": clean(row.get("employer_fr")),
                "employer_ar": clean(row.get("employer_ar")),
                "location": clean(row.get("city_fr")),
                "region": clean(row.get("region_fr")),
                "country": "Maroc",
                "diplomas": clean(row.get("diplomas_fr")),
                "specialties": clean(row.get("specialties_fr")),
                "recruitment_type": clean(
                    row.get("recruitment_type_fr")
                ),
                "employer_type": clean(row.get("employer_type")),
                "posts": parse_posts(row.get("posts")),
                "published_at": parse_date(row.get("published")),
                "deadline": deadline,
                "exam_date": parse_date(row.get("exam_date")),
                "url": url,
                "url_ar": clean(row.get("url_ar")),
                "license_name": LICENSE_NAME,
                "is_open": deadline is not None and deadline >= date.today(),
            })

    return records


def main():
    parser = argparse.ArgumentParser(
        description="Importation des archives de concours Wadifa Info"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simuler l'importation sans écrire dans PostgreSQL",
    )
    args = parser.parse_args()

    records = load_csv()
    ids = [record["external_id"] for record in records]

    db = SessionLocal()

    try:
        existing_ids = set()

        for start in range(0, len(ids), 1000):
            batch = ids[start:start + 1000]

            result = db.execute(
                select(PublicRecruitmentArchive.external_id).where(
                    PublicRecruitmentArchive.source == SOURCE,
                    PublicRecruitmentArchive.external_id.in_(batch),
                )
            )
            existing_ids.update(result.scalars().all())

        new_count = len(records) - len(existing_ids)
        update_count = len(existing_ids)

        print(f"Source : {SOURCE}")
        print(f"Annonces valides : {len(records)}")
        print(f"Nouvelles annonces : {new_count}")
        print(f"Annonces déjà présentes : {update_count}")
        print(
            "Annonces ouvertes selon la date limite :",
            sum(1 for r in records if r["is_open"]),
        )
        print(
            "Archives expirées ou sans date limite :",
            sum(1 for r in records if not r["is_open"]),
        )

        if args.dry_run:
            print("\nSIMULATION : aucune donnée modifiée.")
            return

        if not records:
            print("Aucune annonce à importer.")
            return

        stmt = insert(PublicRecruitmentArchive).values(records)

        update_fields = {
            key: getattr(stmt.excluded, key)
            for key in records[0]
            if key not in ("source", "external_id")
        }

        stmt = stmt.on_conflict_do_update(
            constraint="uq_public_recruitment_source_external_id",
            set_=update_fields,
        )

        db.execute(stmt)
        db.commit()

        print("\nImportation terminée avec succès.")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
