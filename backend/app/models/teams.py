"""Equipos de una organización, sus delegados y su inscripción en torneos."""

import uuid
from datetime import datetime

from pydantic import EmailStr, field_validator
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc
from app.models.competition import NamedInput
from app.models.organizations import InvitationCreated

SHORT_NAME_MAX = 6


def clean_short_name(value: str | None) -> str | None:
    """La sigla sin espacios de más. Una en blanco no vale."""
    if value is None:
        return None
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError("Escribí una sigla")
    if len(cleaned) > SHORT_NAME_MAX:
        raise ValueError(f"La sigla tiene que tener hasta {SHORT_NAME_MAX} caracteres")
    return cleaned


# --- Tablas ---------------------------------------------------------------------


class Team(SQLModel, table=True):
    """Un conjunto de jugadores de una organización que puede competir en varios
    torneos."""

    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_team_name"),
        UniqueConstraint("organization_id", "short_name", name="uq_team_short_name"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    name: str = Field(max_length=100)
    # La sigla, como en el marcador: "MKT", "TyG", "RN19".
    short_name: str = Field(max_length=SHORT_NAME_MAX)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class TeamDelegate(SQLModel, table=True):
    """Un usuario delegado de un equipo. Tiene que tener membresía de delegado en la
    organización del equipo."""

    __table_args__ = (UniqueConstraint("team_id", "user_id", name="uq_team_delegate"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    team_id: uuid.UUID = Field(
        foreign_key="team.id", nullable=False, ondelete="CASCADE", index=True
    )
    user_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


class Registration(SQLModel, table=True):
    """La inscripción de un equipo en un torneo."""

    __table_args__ = (
        UniqueConstraint("tournament_id", "team_id", name="uq_registration"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tournament_id: uuid.UUID = Field(
        foreign_key="tournament.id", nullable=False, ondelete="CASCADE", index=True
    )
    # Sin borrado en cascada: no se borra un equipo inscripto en algún torneo.
    team_id: uuid.UUID = Field(foreign_key="team.id", nullable=False, index=True)
    created_at: datetime = Field(default_factory=get_datetime_utc)


# --- Esquemas de la API -----------------------------------------------------------


class ShortNamedInput(NamedInput):
    @field_validator("short_name", check_fields=False)
    @classmethod
    def _short_name(cls, value: str | None) -> str | None:
        return clean_short_name(value)


class TeamCreate(ShortNamedInput):
    name: str = Field(min_length=1, max_length=100)
    short_name: str = Field(min_length=1)


class TeamUpdate(ShortNamedInput):
    """Solo cambia lo que se manda; un null no cambia nada."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    short_name: str | None = Field(default=None, min_length=1)


class TeamDelegateCreate(SQLModel):
    user_id: uuid.UUID


class TeamDelegatePublic(SQLModel):
    user_id: uuid.UUID
    full_name: str | None
    email: EmailStr


class TeamPublic(SQLModel):
    id: uuid.UUID
    name: str
    short_name: str
    delegates: list[TeamDelegatePublic]
    created_at: datetime


class TeamsPublic(SQLModel):
    data: list[TeamPublic]
    count: int


class TeamDelegateInvite(SQLModel):
    email: EmailStr = Field(max_length=255)


class TeamDelegateInvited(SQLModel):
    """Lo que pasó al invitar a un delegado desde el equipo: si el email ya era de un
    delegado de la organización, quedó asignado (`invitation` vacía); si no, se creó la
    invitación, que al aceptarla lo asigna."""

    team: TeamPublic
    invitation: InvitationCreated | None = None


class RegistrationTeam(SQLModel):
    id: uuid.UUID
    name: str
    short_name: str


class RegistrationCreate(SQLModel):
    """Uno o varios equipos de la organización para inscribir en el torneo."""

    team_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class RegistrationPublic(SQLModel):
    id: uuid.UUID
    tournament_id: uuid.UUID
    team: RegistrationTeam
    created_at: datetime


class RegistrationsPublic(SQLModel):
    data: list[RegistrationPublic]
    count: int
