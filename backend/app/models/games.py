"""Fixture de un cuadro: fechas o rondas, cruces de eliminación y partidos.

E3.6 crea las tablas y su lectura; el armado lo hacen E3.7 (todos contra todos: rondas y
partidos) y E3.8 (eliminación: rondas, cruces y partidos). Borrar un cuadro borra todo lo
suyo (cascada).
"""

import uuid
from datetime import date, datetime, time
from enum import StrEnum
from typing import Any

from pydantic import field_validator
from sqlalchemy import JSON, CheckConstraint, Index, String, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.domain.game_status import GameStatus as GameStatus
from app.domain.knockout import MatchupResult
from app.domain.results import Outcome, Side
from app.domain.scheduling import MAX_INTERVAL_MINUTES, ConflictKind, to_utc
from app.models.common import get_datetime_utc
from app.models.stages import BEST_OF_CHECK


class DetailLevel(StrEnum):
    """Lo que se registró del partido (ADR 0002): solo el resultado, la planilla
    posterior (E6.2) o jugada a jugada (etapa 7)."""

    RESULT_ONLY = "result_only"
    BOX_SCORE = "box_score"
    PLAY_BY_PLAY = "play_by_play"


# Árbitros de un partido: en el básquet amateur, uno a tres (FIBA usa dos o tres).
MAX_REFEREES = 3


def _side_check(side: str) -> str:
    """Un lado de un cruce es un cupo, el ganador o perdedor de otro cruce, o ninguno."""
    return (
        f"NOT ({side}_slot_id IS NOT NULL AND {side}_from_matchup_id IS NOT NULL)"
        f" AND (({side}_from_matchup_id IS NULL) = ({side}_from_result IS NULL))"
    )


# --- Tablas ---------------------------------------------------------------------


class Round(SQLModel, table=True):
    """Una fecha (todos contra todos) o una ronda (eliminación) de un cuadro."""

    __table_args__ = (UniqueConstraint("group_id", "number", name="uq_round_number"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    group_id: uuid.UUID = Field(
        foreign_key="stage_group.id", nullable=False, ondelete="CASCADE", index=True
    )
    number: int
    # "Fecha 3", "Semifinal", "Final", "Tercer puesto".
    name: str = Field(max_length=100)
    created_at: datetime = Field(default_factory=get_datetime_utc)


# Las claves a cupos y a otros cruces también van en cascada: un cuadro con fixture no
# cambia sus cupos (409 en los servicios), y así se puede borrar el cuadro o el torneo de
# una vez (Postgres chequea cada clave antes de terminar las cascadas paralelas).


class Matchup(SQLModel, table=True):
    """Un cruce de eliminación: una serie al mejor de `best_of` partidos.

    Cada lado es un cupo (`*_slot_id`), el ganador o perdedor de otro cruce
    (`*_from_matchup_id` + `*_from_result`) o ninguno (rondas intermedias con reacomodo
    mejor contra peor: se completan al avanzar, en la etapa 4).
    """

    __table_args__ = (
        UniqueConstraint("group_id", "number", name="uq_matchup_number"),
        CheckConstraint(_side_check("home"), name="ck_matchup_home"),
        CheckConstraint(_side_check("away"), name="ck_matchup_away"),
        CheckConstraint(BEST_OF_CHECK, name="ck_matchup_best_of"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    group_id: uuid.UUID = Field(
        foreign_key="stage_group.id", nullable=False, ondelete="CASCADE", index=True
    )
    round_id: uuid.UUID = Field(
        foreign_key="round.id", nullable=False, ondelete="CASCADE", index=True
    )
    # El número del cruce en la llave (el de `MatchupSpec`).
    number: int
    best_of: int = 1
    home_slot_id: uuid.UUID | None = Field(
        default=None, foreign_key="group_slot.id", ondelete="CASCADE"
    )
    home_from_matchup_id: uuid.UUID | None = Field(
        default=None, foreign_key="matchup.id", ondelete="CASCADE"
    )
    home_from_result: MatchupResult | None = Field(default=None, sa_type=String(10))
    away_slot_id: uuid.UUID | None = Field(
        default=None, foreign_key="group_slot.id", ondelete="CASCADE"
    )
    away_from_matchup_id: uuid.UUID | None = Field(
        default=None, foreign_key="matchup.id", ondelete="CASCADE"
    )
    away_from_result: MatchupResult | None = Field(default=None, sa_type=String(10))
    created_at: datetime = Field(default_factory=get_datetime_utc)


class Game(SQLModel, table=True):
    """Un partido de un cuadro. En todos contra todos lleva sus cupos; en eliminación,
    el cruce (los cupos salen de él) y su número dentro de la serie."""

    # Los partidos de una organización por día (vista por fecha, mis partidos y avisos).
    __table_args__ = (
        Index("ix_game_organization_scheduled_at", "organization_id", "scheduled_at"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    group_id: uuid.UUID = Field(
        foreign_key="stage_group.id", nullable=False, ondelete="CASCADE", index=True
    )
    round_id: uuid.UUID = Field(
        foreign_key="round.id", nullable=False, ondelete="CASCADE", index=True
    )
    matchup_id: uuid.UUID | None = Field(
        default=None, foreign_key="matchup.id", ondelete="CASCADE", index=True
    )
    home_slot_id: uuid.UUID | None = Field(
        default=None, foreign_key="group_slot.id", ondelete="CASCADE"
    )
    away_slot_id: uuid.UUID | None = Field(
        default=None, foreign_key="group_slot.id", ondelete="CASCADE"
    )
    # El número del partido dentro de la serie (1 si es a un partido).
    game_number: int = 1
    status: GameStatus = Field(default=GameStatus.SCHEDULED, sa_type=String(20))
    # En UTC; se muestra en la hora de Argentina (`app/domain/scheduling.py`).
    scheduled_at: datetime | None = None
    # Al borrar la sede o el usuario, el partido queda sin asignar.
    venue_id: uuid.UUID | None = Field(
        default=None, foreign_key="venue.id", ondelete="SET NULL", index=True
    )
    scorekeeper_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL", index=True
    )
    # Resultado (E4.2, `app/domain/results.py`): vacío hasta que se carga. `periods`: un
    # par [local, visitante] por cuarto y por suplementario, si se cargaron. `loser_side`
    # solo en un W.O. o una derrota por default (en un partido jugado sale del marcador).
    home_score: int | None = None
    away_score: int | None = None
    periods: list[list[int]] | None = Field(default=None, sa_type=JSON, nullable=True)
    outcome: Outcome | None = Field(default=None, sa_type=String(20))
    loser_side: Side | None = Field(default=None, sa_type=String(10))
    detail_level: DetailLevel = Field(
        default=DetailLevel.RESULT_ONLY,
        sa_type=String(20),
        sa_column_kwargs={"server_default": DetailLevel.RESULT_ONLY.value},
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class GameReferee(SQLModel, table=True):
    """Un árbitro de un partido: una persona con rol árbitro en la organización."""

    __tablename__ = "game_referee"
    __table_args__ = (
        UniqueConstraint("game_id", "org_person_id", name="uq_game_referee"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    game_id: uuid.UUID = Field(
        foreign_key="game.id", nullable=False, ondelete="CASCADE", index=True
    )
    org_person_id: uuid.UUID = Field(
        foreign_key="org_person.id", nullable=False, ondelete="CASCADE", index=True
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


class GameCorrection(SQLModel, table=True):
    """Un cambio a un partido cerrado (E4.1): quién, cuándo, qué dato y sus valores antes
    y después. Nunca se edita ni se borra; se va con el partido."""

    __tablename__ = "game_correction"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    game_id: uuid.UUID = Field(
        foreign_key="game.id", nullable=False, ondelete="CASCADE", index=True
    )
    # Si se borra el usuario, la corrección queda (sin autor).
    user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    # El dato que cambió ("status", y en E4.2 el resultado).
    field: str = Field(max_length=50)
    before: Any = Field(default=None, sa_type=JSON, nullable=True)
    after: Any = Field(default=None, sa_type=JSON, nullable=True)
    created_at: datetime = Field(default_factory=get_datetime_utc, index=True)


# --- Esquemas de la API (programación) -----------------------------------------------


class GameScheduleUpdate(SQLModel):
    """Programación de un partido: solo cambia lo que se manda, y null lo borra.

    `scheduled_at` sin zona horaria se toma como hora de Argentina. `referee_ids` son
    personas (`person_id`) con rol árbitro en la organización.
    """

    scheduled_at: datetime | None = None
    venue_id: uuid.UUID | None = None
    scorekeeper_user_id: uuid.UUID | None = None
    referee_ids: list[uuid.UUID] | None = None

    @field_validator("scheduled_at")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        return None if value is None else to_utc(value)

    @field_validator("referee_ids")
    @classmethod
    def _referees(cls, value: list[uuid.UUID] | None) -> list[uuid.UUID] | None:
        if value is None:
            return None
        if len(set(value)) != len(value):
            raise ValueError("Elegiste dos veces al mismo árbitro")
        if len(value) > MAX_REFEREES:
            raise ValueError(f"Un partido lleva hasta {MAX_REFEREES} árbitros")
        return value


class RoundScheduleCreate(SQLModel):
    """Programar una fecha o ronda entera: todos sus partidos el mismo día, en el orden
    en que se muestran, el primero a `start_time` (hora de Argentina) y cada uno
    `interval_minutes` después. Con `venue_id`, todos en esa sede; sin ella, cada partido
    conserva la suya."""

    day: date
    start_time: time
    interval_minutes: int = Field(ge=0, le=MAX_INTERVAL_MINUTES)
    venue_id: uuid.UUID | None = None


# --- Esquemas de la API (lectura) ---------------------------------------------------


class MatchupSidePublic(SQLModel):
    """Un lado de un cruce o de un partido, con su etiqueta para mostrar."""

    slot_id: uuid.UUID | None
    from_matchup_id: uuid.UUID | None
    from_result: MatchupResult | None
    # "Maxikiosco Tato", "1° de Fase regular", "Ganador del cruce 1" o "A definir".
    label: str
    # La inscripción del equipo, cuando ya se sabe (E4.5): cupo con equipo, posición de
    # un cuadro que terminó o ganador/perdedor de un cruce definido.
    registration_id: uuid.UUID | None = None


class MatchupPublic(SQLModel):
    id: uuid.UUID
    round_id: uuid.UUID
    number: int
    best_of: int
    home: MatchupSidePublic
    away: MatchupSidePublic


class GameRefereePublic(SQLModel):
    person_id: uuid.UUID
    # "Nombre Apellido".
    name: str


class GameWarning(SQLModel):
    """Un aviso que no bloquea: algo que este partido comparte con otro (`other_game_id`)
    a la misma hora (sede, árbitro o planillero) o el mismo día (equipo)."""

    kind: ConflictKind
    message: str
    other_game_id: uuid.UUID


class GamePublic(SQLModel):
    id: uuid.UUID
    group_id: uuid.UUID
    round_id: uuid.UUID
    matchup_id: uuid.UUID | None
    game_number: int
    status: GameStatus
    home: MatchupSidePublic
    away: MatchupSidePublic
    scheduled_at: datetime | None
    venue_id: uuid.UUID | None
    scorekeeper_user_id: uuid.UUID | None
    # Las personas (`person_id`) que lo arbitran, en el orden en que se asignaron.
    referee_ids: list[uuid.UUID]
    home_score: int | None = None
    away_score: int | None = None
    periods: list[list[int]] | None = None
    outcome: Outcome | None = None
    loser_side: Side | None = None
    detail_level: DetailLevel = DetailLevel.RESULT_ONLY
    # Eliminación: un partido de la serie que se juega solo si hace falta (al mejor de 3,
    # el 3).
    if_needed: bool = False
    # Para mostrar la programación sin otra consulta.
    venue_name: str | None = None
    scorekeeper_name: str | None = None
    referees: list[GameRefereePublic] = Field(default_factory=list)
    warnings: list[GameWarning] = Field(default_factory=list)


class RoundPublic(SQLModel):
    id: uuid.UUID
    number: int
    name: str
    matchups: list[MatchupPublic]
    games: list[GamePublic]
    # Los cupos que no juegan esa ronda, calculados al leer: la fecha libre de todos contra
    # todos (a lo sumo uno) o los que pasan directo la primera ronda de una eliminación.
    byes: list[MatchupSidePublic]


class FixturePublic(SQLModel):
    """Lo generado de un cuadro: vacío hasta que se arma el fixture."""

    group_id: uuid.UUID
    rounds: list[RoundPublic]


class GameRole(StrEnum):
    """Lo que hace el usuario actual en un partido (mis partidos)."""

    REFEREE = "referee"
    SCOREKEEPER = "scorekeeper"


class TournamentGamePublic(GamePublic):
    """Un partido fuera de su cuadro (vista por fecha y mis partidos), con dónde está."""

    tournament_id: uuid.UUID
    tournament_name: str
    stage_id: uuid.UUID
    stage_name: str
    group_name: str
    round_name: str
    # Solo en mis partidos.
    my_roles: list[GameRole] = Field(default_factory=list)


class TournamentGamesPublic(SQLModel):
    data: list[TournamentGamePublic]
    count: int


# --- Esquemas de la API (estados y correcciones, E4.1) -------------------------------


class GameStatusUpdate(SQLModel):
    status: GameStatus


class GameCorrectionPublic(SQLModel):
    id: uuid.UUID
    field: str
    before: Any
    after: Any
    created_at: datetime
    user_id: uuid.UUID | None
    # El nombre o el correo de quien corrigió (vacío si el usuario ya no existe).
    user_name: str | None


class GameCorrectionsPublic(SQLModel):
    data: list[GameCorrectionPublic]
    count: int


class GameResultUpdate(SQLModel):
    """El resultado de un partido. Jugado: los tantos de cada equipo y, si se tienen, los
    parciales ([local, visitante] por cuarto y suplementario). W.O.: solo `loser_side`
    (queda 20 a 0). Derrota por default: los tantos de ese momento y `loser_side`."""

    outcome: Outcome = Outcome.PLAYED
    home_score: int | None = Field(default=None, ge=0, le=999)
    away_score: int | None = Field(default=None, ge=0, le=999)
    periods: list[tuple[int, int]] | None = Field(default=None, max_length=20)
    loser_side: Side | None = None
