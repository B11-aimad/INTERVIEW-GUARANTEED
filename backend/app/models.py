
import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean, Column, Date, DateTime, Enum, ForeignKey, Index, Integer, JSON, String, Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship


from app.database import Base


class AgentStatus(str, enum.Enum):
    ACTIF = "ACTIF"
    ARRETE = "ARRETE"


class PlanTier(str, enum.Enum):
    DECOUVERTE = "Découverte"
    ACCELERATEUR = "Accélérateur"
    GARANTI = "Garanti"


PLAN_QUOTAS: dict[PlanTier, tuple[int | None, int | None]] = {
    PlanTier.DECOUVERTE: (5, 5),
    PlanTier.ACCELERATEUR: (25, 30),
    PlanTier.GARANTI: (None, None),
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    agent_status = Column(Enum(AgentStatus), default=AgentStatus.ACTIF, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    consent = relationship("Consent", back_populates="user", uselist=False, cascade="all, delete-orphan")
    subscription = relationship(
        "Subscription", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    profile = relationship(
        "CandidateProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class Consent(Base):
    __tablename__ = "consents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    law_09_08_accepted = Column(Boolean, nullable=False, default=False)
    gdpr_accepted = Column(Boolean, nullable=False, default=False)
    ai_processing_accepted = Column(Boolean, nullable=False, default=False)
    policy_version = Column(String(64), nullable=False)
    consented_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="consent")


class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    plan = Column(Enum(PlanTier), default=PlanTier.DECOUVERTE, nullable=False)
    max_applications = Column(Integer, nullable=True)
    max_ai_generations = Column(Integer, nullable=True)
    applications_used = Column(Integer, default=0, nullable=False)
    ai_generations_used = Column(Integer, default=0, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="subscription")
class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    headline = Column(String(200), nullable=True)
    summary = Column(Text, nullable=True)
    skills = Column(JSON, default=list, nullable=False)
    experiences = Column(JSON, default=list, nullable=False)
    educations = Column(JSON, default=list, nullable=False)
    languages = Column(JSON, default=list, nullable=False)
    preferences = Column(JSON, default=dict, nullable=False)
    is_validated = Column(Boolean, default=False, nullable=False)
    validated_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="profile")


class JobOffer(Base):
    __tablename__ = "job_offers"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_job_offers_source_external_id"),
        Index("ix_job_offers_active_country", "is_active", "country"),
        Index("ix_job_offers_publication_date", "publication_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String(50), nullable=False)
    external_id = Column(String(255), nullable=False)
    title = Column(String(500), nullable=False)
    company = Column(String(255), nullable=True)
    location = Column(String(255), nullable=True)
    country = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    requirements = Column(Text, nullable=True)
    skills = Column(JSONB, default=list, nullable=False)              # = required_skills
    preferred_skills = Column(JSONB, default=list, nullable=False)
    employment_type = Column(String(60), nullable=True)               # = contract_type
    remote_allowed = Column(Boolean, default=False, nullable=False)
    min_years_experience = Column(Integer, default=0, nullable=False)
    url = Column(Text, nullable=True)                                 # = apply_url (obligatoire si non démo)
    publication_date = Column(DateTime(timezone=True), nullable=True)
    collected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)  # 1re collecte
    last_seen_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)  # dernière vue
    is_active = Column(Boolean, default=True, nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)


class PublicRecruitmentArchive(Base):
    __tablename__ = "public_recruitment_archives"

    __table_args__ = (
        UniqueConstraint(
            "source",
            "external_id",
            name="uq_public_recruitment_source_external_id",
        ),
        Index("ix_public_recruitment_deadline", "deadline"),
        Index("ix_public_recruitment_employer", "employer"),
    )

    id = Column(Integer, primary_key=True, index=True)

    # Identification de la source
    source = Column(String(50), nullable=False, default="WadifaInfo")
    external_id = Column(String(255), nullable=False)

    # Informations du concours
    title = Column(String(500), nullable=True)
    title_ar = Column(String(500), nullable=True)
    employer = Column(String(255), nullable=True)
    employer_ar = Column(String(255), nullable=True)

    location = Column(String(255), nullable=True)
    region = Column(String(255), nullable=True)
    country = Column(String(100), nullable=False, default="Maroc")

    diplomas = Column(Text, nullable=True)
    specialties = Column(Text, nullable=True)
    recruitment_type = Column(String(255), nullable=True)
    employer_type = Column(String(100), nullable=True)
    posts = Column(Integer, nullable=True)

    # Dates
    published_at = Column(Date, nullable=True)
    deadline = Column(Date, nullable=True)
    exam_date = Column(Date, nullable=True)

    # Provenance
    url = Column(Text, nullable=False)
    url_ar = Column(Text, nullable=True)
    license_name = Column(String(100), nullable=False, default="CC BY 4.0")

    # Statut calculé selon la date limite
    is_open = Column(Boolean, nullable=False, default=False)

    imported_at = Column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )

class RefreshRun(Base):
    __tablename__ = "refresh_runs"

    __table_args__ = (
        UniqueConstraint("cycle_key", name="uq_refresh_runs_cycle_key"),
        Index("ix_refresh_runs_started_at", "started_at"),
    )

    id = Column(Integer, primary_key=True, index=True)

    # Identifiant unique pour empêcher le double enregistrement d'un cycle
    cycle_key = Column(String(100), nullable=False)

    source = Column(String(100), nullable=False, default="Synthetic-Morocco")
    trigger = Column(String(50), nullable=False, default="manual")

    status = Column(String(30), nullable=False, default="running")

    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    new_count = Column(Integer, default=0, nullable=False)
    updated_count = Column(Integer, default=0, nullable=False)
    expired_count = Column(Integer, default=0, nullable=False)

    error_message = Column(Text, nullable=True)
