"""Planteles: los jugadores inscriptos en un equipo para un torneo, con alta y baja."""

import uuid
from datetime import date, datetime

from pydantic import EmailStr
from sqlalchemy import CheckConstraint, Index, text
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc
from app.models.people import IdentityFields
from app.models.teams import RegistrationPublic

JERSEY_MIN = 0
JERSEY_MAX = 99

# --- Tablas ---------------------------------------------------------------------


class RosterEntry(SQLModel, table=True):
    """Un jugador en el plantel de una inscripción, desde su alta hasta su baja.

    La baja no borra la fila: pone `left_on` y conserva el historial. Volver a dar de alta
    al mismo jugador crea otra fila.
    """

    __tablename__ = "roster_entry"
    __table_args__ = (
        # Activo una sola vez por plantel, y una camiseta por jugador activo.
        Index(
            "uq_roster_entry_active_player",
            "registration_id",
            "org_person_id",
            unique=True,
            postgresql_where=text("left_on IS NULL"),
        ),
        Index(
            "uq_roster_entry_active_jersey",
            "registration_id",
            "jersey_number",
            unique=True,
            postgresql_where=text("left_on IS NULL AND jersey_number IS NOT NULL"),
        ),
        CheckConstraint(
            "left_on IS NULL OR left_on >= joined_on", name="ck_roster_entry_dates"
        ),
        CheckConstraint(
            f"jersey_number IS NULL OR jersey_number BETWEEN {JERSEY_MIN} AND {JERSEY_MAX}",
            name="ck_roster_entry_jersey",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # El plantel es del torneo: dar de baja la inscripción (o borrar el torneo) lo borra.
    registration_id: uuid.UUID = Field(
        foreign_key="registration.id", nullable=False, ondelete="CASCADE", index=True
    )
    # Sin borrado en cascada: no se quita de la organización a alguien con planteles.
    org_person_id: uuid.UUID = Field(
        foreign_key="org_person.id", nullable=False, index=True
    )
    joined_on: date
    left_on: date | None = None
    jersey_number: int | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


# --- Esquemas de la API -----------------------------------------------------------


class RosterPlayerAdd(SQLModel):
    """Una persona de la organización, con rol jugador, para sumar al plantel."""

    person_id: uuid.UUID
    jersey_number: int | None = Field(default=None, ge=JERSEY_MIN, le=JERSEY_MAX)


class RosterEntriesCreate(SQLModel):
    """Uno o varios jugadores, con la misma fecha de alta (por defecto, hoy)."""

    players: list[RosterPlayerAdd] = Field(min_length=1, max_length=50)
    joined_on: date | None = None


class RosterNewPlayer(IdentityFields):
    """Una persona que todavía no está en la organización: se carga con el rol jugador
    (si su documento ya existe, se vincula a esa persona) y entra al plantel."""

    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=50)
    jersey_number: int | None = Field(default=None, ge=JERSEY_MIN, le=JERSEY_MAX)
    joined_on: date | None = None


class RosterEntryUpdate(SQLModel):
    """Solo cambia lo que se manda. La camiseta en null la saca; una fecha en null no
    cambia nada (para volver a dar de alta a un jugador se crea otra entrada)."""

    jersey_number: int | None = Field(default=None, ge=JERSEY_MIN, le=JERSEY_MAX)
    joined_on: date | None = None
    left_on: date | None = None


class RosterLeave(SQLModel):
    """La baja de un jugador del plantel (por defecto, hoy)."""

    left_on: date | None = None


class RosterEntryPublic(SQLModel):
    id: uuid.UUID
    registration_id: uuid.UUID
    person_id: uuid.UUID
    first_name: str
    last_name: str
    is_minor: bool
    # Menor sin el consentimiento de su padre, madre o tutor: es un aviso, no un bloqueo.
    needs_consent: bool
    jersey_number: int | None
    joined_on: date
    left_on: date | None
    active: bool
    created_at: datetime


class RosterEntriesPublic(SQLModel):
    data: list[RosterEntryPublic]
    count: int


class RosterPublic(SQLModel):
    """El plantel de una inscripción."""

    registration: RegistrationPublic
    # Si el usuario actual lo puede gestionar: el administrador o un delegado del equipo.
    can_manage: bool
    data: list[RosterEntryPublic]
    count: int
    active_count: int
    # El día en que cierran las altas del torneo: el del primer partido de la fase de
    # playoffs (null si todavía no está programada). Las bajas siguen abiertas.
    roster_closes_on: date | None
    # Si las altas ya cerraron (hoy, en Argentina, es ese día o posterior).
    roster_closed: bool


class TeamRosterPublic(SQLModel):
    """Un plantel de un equipo: el torneo en el que está inscripto."""

    registration_id: uuid.UUID
    tournament_id: uuid.UUID
    tournament_name: str
    season_name: str
    category_name: str
    active_count: int


class TeamRostersPublic(SQLModel):
    data: list[TeamRosterPublic]
    count: int
