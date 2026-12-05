from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CandidateProfile, User
from app.security import get_current_user
from app.services.cv_tailor_service import tailor_cv_to_offer
from app.services.matching_engine import compute_xai_match
from app.services.offers_service import list_offers, parse_raw_offer_text

router = APIRouter(prefix="/matching", tags=["Matching & Offres"])


class CustomOfferMatchRequest(BaseModel):
    raw_text: str = Field(..., min_length=20, max_length=15000)
    title: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default=None, max_length=150)
    location: str | None = Field(default=None, max_length=120)
    apply_url: str | None = Field(default=None, max_length=500)


class TailorCvRequest(BaseModel):
    offer: dict[str, Any] = Field(...)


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


def _candidate_snapshot(profile: CandidateProfile) -> dict[str, Any]:
    prefs = profile.preferences if isinstance(profile.preferences, dict) else {}
    return {
        "headline": profile.headline or "",
        "skills": profile.skills or [],
        "experiences_count": len(profile.experiences or []),
        "target_role": prefs.get("target_role") or "",
        "city": prefs.get("city") or "",
        "contract_type": prefs.get("contract_type") or "",
        "remote_allowed": bool(prefs.get("remote_allowed", False)),
    }


@router.get("/offers")
def get_offers_catalog(
    query: str | None = Query(default=None),
    location: str | None = Query(default=None),
    contract_type: str | None = Query(default=None),
    remote_only: bool = Query(default=False),
    force_refresh: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
):
    offers = list_offers(
        query=query,
        location=location,
        contract_type=contract_type,
        remote_only=remote_only,
        force_refresh=force_refresh,
    )
    return {"total": len(offers), "offers": offers}


@router.get("/evaluate")
def evaluate_candidate_matches(
    query: str | None = Query(default=None),
    location: str | None = Query(default=None),
    contract_type: str | None = Query(default=None),
    remote_only: bool = Query(default=False),
    force_refresh: bool = Query(default=False),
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
        force_refresh=force_refresh,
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
        "candidate": _candidate_snapshot(profile),
        "is_validated": True,
        "agent_status": getattr(current_user, "agent_status", "ACTIF"),
        "weights": {"skills": 0.45, "experience": 0.35, "context": 0.20},
        "results": evaluated,
    }


@router.post("/evaluate-custom")
def evaluate_custom_pasted_offer(
    payload: CustomOfferMatchRequest,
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

    offer_dict = parse_raw_offer_text(
        raw_text=payload.raw_text,
        title_hint=payload.title,
        company_hint=payload.company,
        location_hint=payload.location,
        apply_url_hint=payload.apply_url,
    )
    match_result = compute_xai_match(_profile_to_dict(profile), offer_dict)

    return {
        "candidate": _candidate_snapshot(profile),
        "is_validated": True,
        "agent_status": getattr(current_user, "agent_status", "ACTIF"),
        "weights": {"skills": 0.45, "experience": 0.35, "context": 0.20},
        "results": [{"offer": offer_dict, "match": match_result}],
    }


@router.post("/tailor-cv")
def tailor_candidate_cv_for_offer(
    payload: TailorCvRequest,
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
            detail="Validation humaine requise : validez votre profil avant d'adapter votre CV.",
        )

    if not isinstance(payload.offer, dict) or not payload.offer.get("title"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Offre invalide ou incomplète pour l'adaptation du CV.",
        )

    return tailor_cv_to_offer(
        profile=_profile_to_dict(profile),
        offer=payload.offer,
        candidate_name=getattr(current_user, "full_name", None) or "Candidat",
    )