from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import JobOffer

logger = logging.getLogger(__name__)

_CONSTRAINT = "uq_job_offers_source_external_id"


def _txt(value: Any, max_len: int) -> str | None:
    if value is None:
        return None
    s = str(value).replace("\x00", "").strip()  # PostgreSQL refuse le caractère NUL
    return s[:max_len] or None


def _clean_url(raw: Any) -> str | None:
    val = _txt(raw, 2000)
    if not val:
        return None
    parsed = urlparse(val)
    return val if parsed.scheme in ("http", "https") and parsed.netloc else None


def _skills(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [s for s in (_txt(x, 100) for x in value) if s]


def normalize_offer(offer: dict[str, Any], *, is_demo: bool = False, country: str | None = None) -> dict[str, Any] | None:
    """Convertit un dict d'offre en ligne JobOffer. Retourne None si l'offre est invalide."""
    source = _txt(offer.get("source"), 50)
    title = _txt(offer.get("title"), 500)
    url = _clean_url(offer.get("apply_url"))
    if not source or not title:
        return None
    if not is_demo and not url:
        return None

    external_id = _txt(offer.get("id"), 255) or (hashlib.sha256(url.encode()).hexdigest() if url else None)
    if not external_id:
        return None

    try:
        years = max(0, min(int(offer.get("min_years_experience") or 0), 50))
    except (TypeError, ValueError):
        years = 0

    return {
        "source": source,
        "external_id": external_id,
        "title": title,
        "company": _txt(offer.get("company"), 255),
        "location": _txt(offer.get("location"), 255),
        "country": _txt(country or offer.get("country"), 100),
        "description": _txt(offer.get("description"), 100_000),
        "requirements": _txt(offer.get("requirements"), 100_000),
        "skills": _skills(offer.get("required_skills")),
        "preferred_skills": _skills(offer.get("preferred_skills")),
        "employment_type": _txt(offer.get("contract_type"), 60),
        "remote_allowed": bool(offer.get("remote_allowed", False)),
        "min_years_experience": years,
        "url": url,
        "publication_date": offer.get("publication_date") if isinstance(offer.get("publication_date"), datetime) else None,
    }


def upsert_offers(db: Session, offers: list[dict[str, Any]], *, is_demo: bool = False, country: str | None = None) -> dict[str, Any]:
    """INSERT ... ON CONFLICT (source, external_id) DO UPDATE. Ne supprime jamais rien."""
    now = datetime.now(timezone.utc)
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    rejected = 0
    for offer in offers:
        row = normalize_offer(offer, is_demo=is_demo, country=country)
        if row is None:
            rejected += 1
            continue
        row.update(collected_at=now, last_seen_at=now, is_active=True, is_demo=is_demo)
        rows[(row["source"], row["external_id"])] = row  # dédoublonne le lot (sinon erreur PG)

    stats: dict[str, Any] = {"received": len(offers), "valid": len(rows), "rejected": rejected, "error": None}
    if not rows:
        return stats

    stmt = pg_insert(JobOffer).values(list(rows.values()))
    skip = {"source", "external_id", "collected_at"}  # collected_at = 1re collecte, conservée
    update_cols = {c: stmt.excluded[c] for c in next(iter(rows.values())) if c not in skip}
    stmt = stmt.on_conflict_do_update(constraint=_CONSTRAINT, set_=update_cols)
    try:
        db.execute(stmt)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Échec upsert job_offers")
        stats["error"] = str(exc.__class__.__name__)
    return stats


def to_offer_dict(row: JobOffer) -> dict[str, Any]:
    """Même structure que les dicts actuellement renvoyés par offers_service."""
    return {
        "id": row.external_id,
        "title": row.title,
        "company": row.company or "",
        "location": row.location or "",
        "contract_type": row.employment_type or "",
        "remote_allowed": bool(row.remote_allowed),
        "min_years_experience": row.min_years_experience or 0,
        "source": row.source,
        "apply_url": row.url,
        "required_skills": list(row.skills or []),
        "preferred_skills": list(row.preferred_skills or []),
        "description": row.description or "",
    }


def list_stored_offers(db: Session, limit: int = 200) -> list[dict[str, Any]]:
    """Offres réelles actives (jamais les offres de démo)."""
    rows = (
        db.query(JobOffer)
        .filter(JobOffer.is_active.is_(True), JobOffer.is_demo.is_(False))
        .order_by(JobOffer.last_seen_at.desc())
        .limit(limit)
        .all()
    )
    return [to_offer_dict(r) for r in rows]


def deactivate_stale(db: Session, source: str, older_than_days: int) -> int:
    """Désactive (sans supprimer) les offres d'une source non revues depuis N jours.
    À utiliser seulement quand un connecteur fait une collecte complète."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)
    try:
        res = db.execute(
            update(JobOffer)
            .where(JobOffer.source == source, JobOffer.is_demo.is_(False),
                   JobOffer.is_active.is_(True), JobOffer.last_seen_at < cutoff)
            .values(is_active=False)
        )
        db.commit()
        return res.rowcount or 0
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Échec désactivation job_offers")
        return 0