from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CandidateProfile, User
from app.security import get_current_user
from app.services.matching_engine import compute_xai_match
from app.services.offers_service import list_offers

router = APIRouter(prefix="/matching", tags=["Matching & Offres"])


def _profile_to_dict(profile: CandidateProfile) -> dict[str, Any]:
    return {
        "headline": profile.headline,
        "summary": profile.summary,
        "skills": profile.skills or [],
        "experiences": profile.experiences or [],
        "educations": profile.educations or [],
        "languages": profile.languages or [],
        "preferences": profile.preferences or {},
        "is_validated": bool(profile.is_validated),
    }


@router.get("/offers")
def get_offers_catalog(
    query: str | None = Query(default=None),
    location: str | None = Query(default=None),
    contract_type: str | None = Query(default=None),
    remote_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
):
    offers = list_offers(
        query=query,
        location=location,
        contract_type=contract_type,
        remote_only=remote_only,
    )
    return {"total": len(offers), "offers": offers}


@router.get("/evaluate")
def evaluate_candidate_matches(
    query: str | None = Query(default=None),
    location: str | None = Query(default=None),
    contract_type: str | None = Query(default=None),
    remote_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if getattr(current_user, "agent_status", "ACTIF") == "ARRETE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="L'agent est à l'état ARRETE suite à l'obtention d'un entretien.",
        )

    profile = db.query(CandidateProfile).filter(CandidateProfile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Aucun profil candidat trouvé. Importez ou complétez votre profil d'abord.",
        )

    if not bool(profile.is_validated):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Validation humaine requise : validez votre profil avant de lancer le matching XAI.",
        )

    profile_dict = _profile_to_dict(profile)
    offers = list_offers(
        query=query,
        location=location,
        contract_type=contract_type,
        remote_only=remote_only,
    )

    evaluated: list[dict[str, Any]] = []
    for offer in offers:
        match_result = compute_xai_match(profile_dict, offer)
        evaluated.append({
            "offer": offer,
            "match": match_result,
        })

    evaluated.sort(key=lambda item: item["match"]["global_score"], reverse=True)

    return {
        "candidate_headline": profile.headline,
        "is_validated": True,
        "agent_status": getattr(current_user, "agent_status", "ACTIF"),
        "weights": {"skills": 0.45, "experience": 0.35, "context": 0.20},
        "results": evaluated,
    }