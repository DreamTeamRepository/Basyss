"""Personas: únicas en toda la plataforma, con su rol dentro de cada organización (ADR 0006)."""

import re
import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any, Self

from pydantic import EmailStr, field_validator, model_validator
from sqlalchemy import JSON, Column, String, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc

ADULT_AGE = 18


class DocumentType(StrEnum):
    DNI = "dni"
    PASSPORT = "passport"
    OTHER = "other"


class PersonRole(StrEnum):
    """Lo que una persona es dentro de una organización (distinto del rol de acceso)."""

    PLAYER = "player"
    COACH = "coach"
    DELEGATE = "delegate"
    REFEREE = "referee"


def normalize_document(document_type: DocumentType, number: str) -> str:
    """Documento sin puntos, espacios ni guiones, en mayúsculas. El DNI son 7 u 8 dígitos."""
    normalized = re.sub(r"[\s.\-]", "", number).upper()
    if document_type == DocumentType.DNI:
        if not re.fullmatch(r"\d{7,8}", normalized):
            raise ValueError("El DNI tiene que tener 7 u 8 números")
    elif not re.fullmatch(r"[A-Z0-9]{3,30}", normalized):
        raise ValueError("El documento solo puede tener letras y números")
    return normalized


def age_on(birth_date: date, today: date) -> int:
    years = today.year - birth_date.year
    if (today.month, today.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


# --- Tablas ---------------------------------------------------------------------


class Person(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("document_type", "document_number", name="uq_person_document"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)
    # Obligatorios para toda persona, sea cual sea su rol: la misma persona puede ser
    # jugador en un torneo y entrenador en otro.
    birth_date: date
    document_type: DocumentType = Field(sa_type=String(20))
    document_number: str = Field(max_length=30)
    photo_key: str | None = Field(default=None, max_length=255)
    # El usuario que reclamó esta persona (por invitación).
    user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL", unique=True
    )
    # La organización que la cargó primero.
    created_by_organization_id: uuid.UUID | None = Field(
        default=None, foreign_key="organization.id", ondelete="SET NULL"
    )
    # El link propio del perfil de carrera (E13.2, `/j/<link>`): nace con el primer
    # partido que cuenta siendo mayor (`app/services/profile_links.py`).
    profile_link: str | None = Field(
        default=None, max_length=100, unique=True, index=True
    )
    # Quien reclamó a la persona ocultó su perfil de carrera (E13.4): sin link propio,
    # ranking, página del jugador, logros ni placas individuales. Sus planillas, los
    # líderes, el equipo ideal y el plantel siguen igual. Solo lo cambia esa cuenta.
    profile_hidden: bool = Field(
        default=False, sa_column_kwargs={"server_default": "false"}
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class OrgPerson(SQLModel, table=True):
    """Una persona dentro de una organización, con los datos privados de esa organización."""

    __tablename__ = "org_person"
    __table_args__ = (
        UniqueConstraint("organization_id", "person_id", name="uq_org_person"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    person_id: uuid.UUID = Field(
        foreign_key="person.id", nullable=False, ondelete="CASCADE", index=True
    )
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=50)
    guardian_name: str | None = Field(default=None, max_length=200)
    guardian_consent_at: datetime | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)


class OrgPersonRole(SQLModel, table=True):
    __tablename__ = "org_person_role"
    __table_args__ = (
        UniqueConstraint("org_person_id", "role", name="uq_org_person_role"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    org_person_id: uuid.UUID = Field(
        foreign_key="org_person.id", nullable=False, ondelete="CASCADE", index=True
    )
    role: PersonRole = Field(sa_type=String(20))


class PersonMerge(SQLModel, table=True):
    """Registro de una fusión: la persona de origen desapareció dentro de la de destino."""

    __tablename__ = "person_merge"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    source_person_id: uuid.UUID
    target_person_id: uuid.UUID = Field(
        foreign_key="person.id", nullable=False, ondelete="CASCADE"
    )
    merged_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    merged_at: datetime = Field(default_factory=get_datetime_utc)
    source_snapshot: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))


class ProfileLinkRedirect(SQLModel, table=True):
    """Un link propio viejo (E13.2): el de antes de una corrección del nombre, el de la
    demo o el de una persona fusionada. Redirige al link vigente de la persona y nunca
    se reasigna a otra."""

    __tablename__ = "profile_link_redirect"

    link: str = Field(primary_key=True, max_length=100)
    person_id: uuid.UUID = Field(
        foreign_key="person.id", nullable=False, ondelete="CASCADE", index=True
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


class IdentityCorrection(SQLModel, table=True):
    """Pedido de una organización para corregir los datos de identidad de una persona
    que ya no puede editar. Lo resuelve el administrador de la plataforma."""

    __tablename__ = "identity_correction"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    person_id: uuid.UUID = Field(
        foreign_key="person.id", nullable=False, ondelete="CASCADE", index=True
    )
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE"
    )
    requested_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    changes: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    note: str | None = Field(default=None, max_length=500)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    resolved_at: datetime | None = None
    approved: bool | None = None


# --- Esquemas de la API -----------------------------------------------------------


class IdentityFields(SQLModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    birth_date: date
    document_type: DocumentType
    document_number: str = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def _document(self) -> Self:
        self.document_number = normalize_document(
            self.document_type, self.document_number
        )
        return self


class IdentityUpdate(SQLModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    birth_date: date | None = None
    document_type: DocumentType | None = None
    document_number: str | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def _document(self) -> Self:
        if bool(self.document_type) != bool(self.document_number):
            raise ValueError("Indicá el tipo y el número de documento")
        if self.document_type and self.document_number:
            self.document_number = normalize_document(
                self.document_type, self.document_number
            )
        return self


class OrgPersonCreate(IdentityFields):
    roles: list[PersonRole] = Field(min_length=1)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=50)


class OrgPersonUpdate(IdentityUpdate):
    roles: list[PersonRole] | None = Field(default=None, min_length=1)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=50)


class OrgPersonPublic(SQLModel):
    """Una persona vista desde una organización."""

    person_id: uuid.UUID
    first_name: str
    last_name: str
    birth_date: date
    is_minor: bool
    # Solo los ven el administrador y los delegados de la organización.
    document_type: DocumentType | None
    document_number: str | None
    photo_url: str | None
    roles: list[PersonRole]
    contact_email: str | None
    contact_phone: str | None
    guardian_name: str | None
    guardian_consent_at: datetime | None
    needs_consent: bool
    can_edit_identity: bool
    claimed: bool
    created_at: datetime


class OrgPeoplePublic(SQLModel):
    data: list[OrgPersonPublic]
    count: int


class ConsentCreate(SQLModel):
    guardian_name: str = Field(min_length=1, max_length=200)


class CorrectionCreate(SQLModel):
    changes: IdentityUpdate
    note: str | None = Field(default=None, max_length=500)

    @field_validator("changes")
    @classmethod
    def _not_empty(cls, value: IdentityUpdate) -> IdentityUpdate:
        if not value.model_dump(exclude_none=True):
            raise ValueError("Indicá qué dato hay que corregir")
        return value


class PersonPublic(SQLModel):
    """Una persona vista por el administrador de la plataforma o por ella misma."""

    id: uuid.UUID
    first_name: str
    last_name: str
    birth_date: date
    document_type: DocumentType
    document_number: str
    photo_url: str | None
    claimed: bool
    organization_count: int
    created_at: datetime
    # El link propio (E13.2; null si es menor o todavía no tiene) y si su perfil de
    # carrera está oculto (E13.4).
    profile_link: str | None = None
    profile_hidden: bool = False


class ProfileVisibilityUpdate(SQLModel):
    """Ocultar o volver a mostrar el perfil de carrera (E13.4)."""

    hidden: bool


class CorrectionPublic(SQLModel):
    id: uuid.UUID
    person_id: uuid.UUID
    organization_id: uuid.UUID
    changes: dict[str, Any]
    note: str | None
    created_at: datetime
    resolved_at: datetime | None
    approved: bool | None


class CorrectionDetail(CorrectionPublic):
    """Un pedido de corrección visto por el administrador de la plataforma: con la
    identidad actual de la persona y quién lo pidió."""

    person: PersonPublic
    organization_name: str


class CorrectionsPublic(SQLModel):
    data: list[CorrectionDetail]
    count: int


class CorrectionResolve(SQLModel):
    approved: bool


class PeoplePublic(SQLModel):
    data: list[PersonPublic]
    count: int


class PersonMergeCreate(SQLModel):
    source_person_id: uuid.UUID
    target_person_id: uuid.UUID

    @model_validator(mode="after")
    def _different(self) -> Self:
        if self.source_person_id == self.target_person_id:
            raise ValueError("Elegí dos personas distintas")
        return self


class ClaimInvitationCreate(SQLModel):
    email: EmailStr = Field(max_length=255)
