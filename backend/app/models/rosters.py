"""Planteles: los jugadores y el cuerpo técnico (DT y asistentes) de un equipo para un
torneo, con alta y baja."""

import uuid
from datetime import date, datetime

from pydantic import EmailStr
from sqlalchemy import CheckConstraint, Index, String, text
from sqlmodel import Field, SQLModel

from app.domain.roster import STAFF_ROLES, RosterRole
from app.models.common import get_datetime_utc
from app.models.people import IdentityFields
from app.models.teams import RegistrationPublic

JERSEY_MIN = 0
JERSEY_MAX = 99

_ROLES_SQL = ", ".join(f"'{role.value}'" for role in RosterRole)
_STAFF_SQL = ", ".join(f"'{role.value}'" for role in STAFF_ROLES)

# --- Tablas ---------------------------------------------------------------------


class RosterEntry(SQLModel, table=True):
    """Una persona en el plantel de una inscripción, con su rol (jugador, DT o
    asistente), desde su alta hasta su baja.

    La baja no borra la fila: pone `left_on` y conserva el historial. Volver a dar de alta
    a la misma persona crea otra fila.
    """

    __tablename__ = "roster_entry"
    __table_args__ = (
        # Activa una sola vez como jugador y una sola vez en el cuerpo técnico de cada
        # plantel (puede ser las dos cosas: el jugador que además dirige).
        Index(
            "uq_roster_entry_active_player",
            "registration_id",
            "org_person_id",
            unique=True,
            postgresql_where=text(
                f"left_on IS NULL AND role = '{RosterRole.PLAYER.value}'"
            ),
        ),
        Index(
            "uq_roster_entry_active_staff",
            "registration_id",
            "org_person_id",
            unique=True,
            postgresql_where=text(f"left_on IS NULL AND role IN ({_STAFF_SQL})"),
        ),
        # A lo sumo un DT activo por plantel.
        Index(
            "uq_roster_entry_active_head_coach",
            "registration_id",
            unique=True,
            postgresql_where=text(
                f"left_on IS NULL AND role = '{RosterRole.HEAD_COACH.value}'"
            ),
        ),
        # Una camiseta por jugador activo.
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
        CheckConstraint(f"role IN ({_ROLES_SQL})", name="ck_roster_entry_role"),
        # Solo los jugadores llevan camiseta.
        CheckConstraint(
            f"role = '{RosterRole.PLAYER.value}' OR jersey_number IS NULL",
            name="ck_roster_entry_jersey_player",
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
    role: RosterRole = Field(
        default=RosterRole.PLAYER,
        sa_type=String(20),
        sa_column_kwargs={"server_default": RosterRole.PLAYER.value},
    )
    joined_on: date
    left_on: date | None = None
    jersey_number: int | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


# --- Esquemas de la API -----------------------------------------------------------


class RosterPlayerAdd(SQLModel):
    """Una persona de la organización para sumar al plantel. Como jugador, con el rol
    jugador; en el cuerpo técnico, cualquiera (suma el rol entrenador)."""

    person_id: uuid.UUID
    jersey_number: int | None = Field(default=None, ge=JERSEY_MIN, le=JERSEY_MAX)


class RosterEntriesCreate(SQLModel):
    """Una o varias personas con el mismo rol en el plantel (por defecto, jugadores) y la
    misma fecha de alta (por defecto, hoy). El cuerpo técnico va sin camiseta."""

    players: list[RosterPlayerAdd] = Field(min_length=1, max_length=50)
    role: RosterRole = RosterRole.PLAYER
    joined_on: date | None = None


class RosterNewPlayer(IdentityFields):
    """Una persona que todavía no está en la organización: se carga con el rol jugador
    (o entrenador, si va al cuerpo técnico; si su documento ya existe, se vincula a esa
    persona) y entra al plantel."""

    role: RosterRole = RosterRole.PLAYER
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=50)
    jersey_number: int | None = Field(default=None, ge=JERSEY_MIN, le=JERSEY_MAX)
    joined_on: date | None = None


class RosterEntryUpdate(SQLModel):
    """Solo cambia lo que se manda. La camiseta en null la saca; una fecha en null no
    cambia nada (para volver a dar de alta a un jugador se crea otra entrada). El rol no
    cambia: el asistente que pasa a DT se da de baja como asistente y de alta como DT,
    y así queda en el historial."""

    jersey_number: int | None = Field(default=None, ge=JERSEY_MIN, le=JERSEY_MAX)
    joined_on: date | None = None
    left_on: date | None = None


class RosterLeave(SQLModel):
    """La baja de una persona del plantel (por defecto, hoy)."""

    left_on: date | None = None


class RosterEntryPublic(SQLModel):
    id: uuid.UUID
    registration_id: uuid.UUID
    person_id: uuid.UUID
    first_name: str
    last_name: str
    role: RosterRole
    is_minor: bool
    # Jugador menor sin el consentimiento de su padre, madre o tutor: es un aviso, no un
    # bloqueo.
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
    """El plantel de una inscripción: jugadores y cuerpo técnico."""

    registration: RegistrationPublic
    # Si el usuario actual lo puede gestionar: el administrador o un delegado del equipo.
    can_manage: bool
    # Jugadores y cuerpo técnico, cada uno con su `role`.
    data: list[RosterEntryPublic]
    count: int
    # Jugadores activos: el cuerpo técnico no cuenta.
    active_count: int
    # El día en que cierran las altas de jugadores del torneo: el del primer partido de
    # la fase de playoffs (null si todavía no está programada). Las bajas siguen
    # abiertas, y el cuerpo técnico se puede cambiar siempre.
    roster_closes_on: date | None
    # Si las altas de jugadores ya cerraron (hoy, en Argentina, es ese día o posterior).
    roster_closed: bool


class RosterCandidate(SQLModel):
    """Una persona de la organización que se puede sumar al plantel."""

    person_id: uuid.UUID
    first_name: str
    last_name: str
    is_minor: bool
    # Menor sin consentimiento (solo como jugador): es un aviso, no un bloqueo.
    needs_consent: bool
    # Si ya tiene el rol entrenador en la organización.
    is_coach: bool


class RosterCandidatesPublic(SQLModel):
    data: list[RosterCandidate]
    count: int


class TeamRosterPublic(SQLModel):
    """Un plantel de un equipo: el torneo en el que está inscripto."""

    registration_id: uuid.UUID
    tournament_id: uuid.UUID
    tournament_name: str
    season_name: str
    category_name: str
    # Jugadores activos (sin el cuerpo técnico).
    active_count: int


class TeamRostersPublic(SQLModel):
    data: list[TeamRosterPublic]
    count: int
