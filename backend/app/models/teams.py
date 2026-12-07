"""Equipos de una organización, sus delegados y su inscripción en torneos."""

import re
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


HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def clean_color(value: str | None) -> str | None:
    """Un color como `#RRGGBB`, en mayúsculas. Vacío (o null) borra el color: el equipo
    vuelve al par por defecto."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not cleaned.startswith("#"):
        cleaned = f"#{cleaned}"
    if not HEX_COLOR.match(cleaned):
        raise ValueError("El color tiene que ser como #1D4ED8 (# y seis dígitos hex)")
    return cleaned.upper()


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
    # El escudo (E11.2): dos colores (`#RRGGBB`) y la imagen, en el almacenamiento de
    # siempre (app/core/storage.py). Sin colores, un par por defecto (`team_brands`).
    primary_color: str | None = Field(default=None, max_length=7)
    secondary_color: str | None = Field(default=None, max_length=7)
    crest_key: str | None = Field(default=None, max_length=255)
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


class TeamBrandUpdate(SQLModel):
    """Los colores del escudo. Solo cambia lo que se manda; null o vacío borra el color
    (el equipo vuelve al par por defecto). La imagen va aparte (PUT .../crest)."""

    primary_color: str | None = None
    secondary_color: str | None = None

    @field_validator("primary_color", "secondary_color")
    @classmethod
    def _color(cls, value: str | None) -> str | None:
        return clean_color(value)


class TeamBrand(SQLModel):
    """Cómo se ve un equipo: sus colores ya resueltos (los suyos o el par por defecto)
    y la URL de su escudo, si tiene. Sin escudo se muestra la sigla sobre el principal."""

    primary_color: str
    secondary_color: str
    crest_url: str | None = None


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
    # Los cargados (null si no tiene): los del formulario. Los que se muestran, en `brand`.
    primary_color: str | None
    secondary_color: str | None
    brand: TeamBrand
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
    brand: TeamBrand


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
