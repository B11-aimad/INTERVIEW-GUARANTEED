
import csv
import json
from pathlib import Path
from typing import Any

from app.synthetic.generator import generate_offers


def export_dataset(
    count: int = 500,
    seed: int = 42,
    output_dir: str = "/app/data/synthetic",
) -> dict[str, Any]:
    """Génère et exporte le dataset synthétique en CSV et JSON."""

    offers = generate_offers(count=count, seed=seed)

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)

    csv_path = directory / "morocco_synthetic_jobs.csv"
    json_path = directory / "morocco_synthetic_jobs.json"

    # Conversion des dates pour les exports.
    export_rows = []

    for offer in offers:
        row = offer.copy()
        publication_date = row.get("publication_date")

        if publication_date:
            row["publication_date"] = publication_date.isoformat()

        row["required_skills"] = json.dumps(
            row["required_skills"], ensure_ascii=False
        )
        row["preferred_skills"] = json.dumps(
            row["preferred_skills"], ensure_ascii=False
        )

        export_rows.append(row)

    # Export CSV
    if export_rows:
        with csv_path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(export_rows[0].keys()),
            )
            writer.writeheader()
            writer.writerows(export_rows)

    # Export JSON
    with json_path.open("w", encoding="utf-8") as file:
        json.dump(
            offers,
            file,
            ensure_ascii=False,
            indent=2,
            default=lambda value: value.isoformat()
            if hasattr(value, "isoformat")
            else str(value),
        )

    return {
        "count": len(offers),
        "csv_path": str(csv_path),
        "json_path": str(json_path),
    }


if __name__ == "__main__":
    result = export_dataset()
    print("Export terminé :", result)
