from app.database import SessionLocal
from app.models import JobOffer
from app.services import offer_store

SRC = "TEST-Check"
offer = {
    "id": "t-1", "title": "Ingénieur données — مهندس بيانات", "company": "Société Test",
    "location": "Agadir", "contract_type": "CDI", "remote_allowed": True,
    "min_years_experience": 1, "source": SRC, "apply_url": None,
    "required_skills": ["Python"], "preferred_skills": ["Docker"],
    "description": "Éléphant café — نص تجريبي",
}
with SessionLocal() as db:
    try:
        print("1er upsert:", offer_store.upsert_offers(db, [offer], is_demo=True))
        print("2e upsert :", offer_store.upsert_offers(db, [offer], is_demo=True))
        rows = db.query(JobOffer).filter(JobOffer.source == SRC).all()
        print("lignes:", len(rows), "(attendu 1)")
        print("roundtrip OK:", offer_store.to_offer_dict(rows[0])["title"] == offer["title"]
              and rows[0].description == offer["description"])
        print("clés dict:", sorted(offer_store.to_offer_dict(rows[0]).keys()))
    finally:
        db.query(JobOffer).filter(JobOffer.source == SRC).delete()
        db.commit()
        print("lignes de test nettoyées")