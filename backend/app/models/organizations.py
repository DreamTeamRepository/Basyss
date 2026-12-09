"""Organizaciones, planes, membresías e invitaciones (ADR 0003 y 0005)."""

import re
import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import EmailStr, field_validator
from sqlalchemy import JSON, Column, String, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc

SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"

# Slugs que chocan con rutas propias de la app (ADR 0005).
RESERVED_SLUGS = frozenset(
    {
        "admin",
        "api",
        "assets",
        "carrera",
        "docs",
        "invitacion",
        "login",
        "mesa",
        "plataforma",
        "ranking",
        "recover-password",
        "reset-password",
        "settings",
        "static",
    }
)


class Feature(StrEnum):
    """Funciones que un plan puede habilitar."""

    PUBLIC_SITE = "public_site"
    PLAYER_STATS = "player_stats"
    LIVE = "live"
    ADVANCED_STATS = "advanced_stats"
    # El sponsor del torneo (E11.3): su nombre y logo en las páginas públicas y las placas.
    SPONSOR = "sponsor"


class OrgRole(StrEnum):
    ORG_ADMIN = "org_admin"
    SCOREKEEPER = "scorekeeper"
    DELEGATE = "delegate"
    COACH = "coach"
    REFEREE = "referee"
    PLAYER = "player"


# --- Plan ---------------------------------------------------------------------


class Plan(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, index=True, max_length=50)
    name: str = Field(max_length=100)
    features: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


class PlanPublic(SQLModel):
    code: str
    name: str
    features: list[Feature]


class PlanCreate(SQLModel):
    code: str = Field(min_length=1, max_length=50, regex=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=100)
    features: list[Feature] = []


class PlanUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    features: list[Feature] | None = None


class PlansPublic(SQLModel):
    data: list[PlanPublic]


# --- Organización -------------------------------------------------------------


def _validate_slug(value: str) -> str:
    if not re.fullmatch(SLUG_PATTERN, value):
        raise ValueError(
            "Usá solo minúsculas, números y guiones, sin guiones al principio ni al final"
        )
    if value in RESERVED_SLUGS:
        raise ValueError("Ese identificador está reservado")
    return value


class OrganizationBase(SQLModel):
    name: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=2, max_length=63)


class Organization(OrganizationBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    slug: str = Field(unique=True, index=True, max_length=63)
    plan_id: uuid.UUID = Field(foreign_key="plan.id", nullable=False)
    is_active: bool = True
    # Organización de demo (E11.1): datos de ejemplo. Solo la cambia el administrador de
    # la plataforma; sus datos no cuentan para la carrera de nadie fuera de ella.
    is_demo: bool = Field(default=False, sa_column_kwargs={"server_default": "false"})
    # La ciudad y su provincia, con los códigos de Georef (ADR 0014). Los nombres los
    # pone el servidor desde la copia de Georef y quedan guardados: si un código
    # desaparece del listado, la organización no se rompe. Nulas hasta que se cargan.
    city_code: str | None = Field(default=None, max_length=20)
    city_name: str | None = Field(default=None, max_length=255)
    province_code: str | None = Field(default=None, max_length=10)
    province_name: str | None = Field(default=None, max_length=100)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class OrganizationCityInput(SQLModel):
    """La ciudad de la organización: la provincia y la localidad de Georef, juntas o
    ninguna (en null, se borran)."""

    province_code: str | None = Field(default=None, max_length=10)
    city_code: str | None = Field(default=None, max_length=20)


class OrganizationCreate(OrganizationBase, OrganizationCityInput):
    plan_code: str = "gratis"
    # Si se indica, se invita a esa persona como administradora de la organización.
    admin_email: EmailStr | None = None
    is_demo: bool = False

    @field_validator("slug")
    @classmethod
    def _slug_not_reserved(cls, value: str) -> str:
        return _validate_slug(value)


class OrganizationUpdate(OrganizationCityInput):
    """Solo cambia lo que se manda. La ciudad cambia si se manda la provincia o la
    localidad, y se valida con las dos."""

    name: str | None = Field(default=None, min_length=1, max_length=255)


class OrganizationPlatformUpdate(OrganizationUpdate):
    plan_code: str | None = None
    is_active: bool | None = None
    is_demo: bool | None = None


class OrganizationPublic(OrganizationBase):
    id: uuid.UUID
    is_active: bool
    is_demo: bool
    city_code: str | None = None
    city_name: str | None = None
    province_code: str | None = None
    province_name: str | None = None
    created_at: datetime
    plan: PlanPublic


class OrganizationsPublic(SQLModel):
    data: list[OrganizationPublic]
    count: int


class MyOrganization(OrganizationPublic):
    """Una organización vista por el usuario actual, con sus roles en ella."""

    roles: list[OrgRole]


# --- Membresía ----------------------------------------------------------------


class Membership(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("user_id", "organization_id", "role", name="uq_membership"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    role: OrgRole = Field(sa_type=String(30))
    created_at: datetime = Field(default_factory=get_datetime_utc)


class MemberPublic(SQLModel):
    membership_id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr
    full_name: str | None
    role: OrgRole
    created_at: datetime


class MembersPublic(SQLModel):
    data: list[MemberPublic]
    count: int


# --- Invitación ---------------------------------------------------------------


class InvitationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"
    EXPIRED = "expired"


class Invitation(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    email: str = Field(max_length=255, index=True)
    role: OrgRole = Field(sa_type=String(30))
    # Se guarda el hash del token, nunca el token.
    token_hash: str = Field(unique=True, index=True, max_length=64)
    invited_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    # Si está, al aceptar el usuario queda vinculado a esa persona (reclamo, ADR 0006).
    person_id: uuid.UUID | None = Field(
        default=None, foreign_key="person.id", ondelete="CASCADE"
    )
    # Si está (solo con el rol de delegado), al aceptar el usuario queda además como
    # delegado de ese equipo. Borrar el equipo borra la invitación.
    team_id: uuid.UUID | None = Field(
        default=None, foreign_key="team.id", ondelete="CASCADE", index=True
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)
    expires_at: datetime
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None

    def status(self, now: datetime) -> InvitationStatus:
        if self.accepted_at:
            return InvitationStatus.ACCEPTED
        if self.revoked_at:
            return InvitationStatus.REVOKED
        if self.expires_at <= now:
            return InvitationStatus.EXPIRED
        return InvitationStatus.PENDING


class InvitationCreate(SQLModel):
    email: EmailStr = Field(max_length=255)
    role: OrgRole


class InvitationPublic(SQLModel):
    id: uuid.UUID
    email: str
    role: OrgRole
    status: InvitationStatus
    created_at: datetime
    expires_at: datetime
    # La invitación a ser delegado de un equipo (E3.13).
    team_id: uuid.UUID | None = None
    team_name: str | None = None


class InvitationCreated(InvitationPublic):
    """La invitación recién creada. Sin email configurado, trae el link para que el
    administrador lo comparta (por ejemplo, por WhatsApp); con email, el link solo viaja
    por email y acá queda vacío."""

    link: str | None = None


class InvitationsPublic(SQLModel):
    data: list[InvitationPublic]
    count: int


class InvitationPreview(SQLModel):
    """Lo que ve quien abre el link de una invitación, antes de aceptarla."""

    organization_name: str
    organization_slug: str
    email: str
    role: OrgRole
    status: InvitationStatus
    user_exists: bool
    # Si es para ser delegado de un equipo, cuál.
    team_name: str | None = None


class InvitationAccept(SQLModel):
    # Solo hacen falta si el email todavía no tiene cuenta.
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)
