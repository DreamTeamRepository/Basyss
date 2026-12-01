"""Fixture de un cuadro: fechas o rondas, cruces de eliminación y partidos.

E3.6 crea las tablas y su lectura; el armado lo hacen E3.7 (todos contra todos: rondas y
partidos) y E3.8 (eliminación: rondas, cruces y partidos). Borrar un cuadro borra todo lo
suyo (cascada).
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, String, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.domain.knockout import MatchupResult
from app.models.common import get_datetime_utc


class GameStatus(StrEnum):
    """Los estados de un partido. Por ahora todos nacen programados (etapa 4: el resto)."""

    SCHEDULED = "scheduled"
    LIVE = "live"
    FINAL = "final"
    CLOSED = "closed"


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
    scheduled_at: datetime | None = None
    # Al borrar la sede o el usuario, el partido queda sin asignar.
    venue_id: uuid.UUID | None = Field(
        default=None, foreign_key="venue.id", ondelete="SET NULL", index=True
    )
    scorekeeper_user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL", index=True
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


# --- Esquemas de la API (lectura) ---------------------------------------------------


class MatchupSidePublic(SQLModel):
    """Un lado de un cruce o de un partido, con su etiqueta para mostrar."""

    slot_id: uuid.UUID | None
    from_matchup_id: uuid.UUID | None
    from_result: MatchupResult | None
    # "Maxikiosco Tato", "1° de Fase regular", "Ganador del cruce 1" o "A definir".
    label: str


class MatchupPublic(SQLModel):
    id: uuid.UUID
    round_id: uuid.UUID
    number: int
    best_of: int
    home: MatchupSidePublic
    away: MatchupSidePublic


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
    referee_ids: list[uuid.UUID]
    # Eliminación: un partido de la serie que se juega solo si hace falta (al mejor de 3,
    # el 3).
    if_needed: bool = False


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
