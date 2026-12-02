"""Jugadas del partido (E7.1, ADR 0009): append-only, nunca se editan ni se borran.

La identidad es el id que genera el dispositivo (crear es idempotente); `seq` es el orden
en que las aceptó el servidor, que es el que leen el público y las proyecciones.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, Column, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.domain.plays import FoulOn, FoulType, PlayKind, PlayTag, ReboundType, Side
from app.models.common import get_datetime_utc


class Play(SQLModel, table=True):
    __tablename__ = "play"
    __table_args__ = (UniqueConstraint("game_id", "seq", name="uq_play_game_seq"),)

    id: uuid.UUID = Field(primary_key=True)
    game_id: uuid.UUID = Field(
        foreign_key="game.id", nullable=False, ondelete="CASCADE", index=True
    )
    seq: int = Field(sa_column=Column(BigInteger, nullable=False))
    kind: str = Field(max_length=30)
    side: str | None = Field(default=None, max_length=10)
    roster_entry_id: uuid.UUID | None = Field(
        default=None, foreign_key="roster_entry.id", ondelete="RESTRICT"
    )
    period: int = Field(ge=1)
    # Lo que marcaba el reloj de juego (milisegundos que faltan del período).
    clock_ms: int = Field(ge=0)
    linked_play_id: uuid.UUID | None = Field(
        default=None, foreign_key="play.id", ondelete="RESTRICT"
    )
    # Orden de juego (E7.2): período + reloj + esta clave fraccional.
    order_key: str = Field(default="V", max_length=64)
    # Corrección (E7.2): la anulación (`kind = void`) o el reemplazo (cualquier otra) de
    # esta jugada. `conflict`: la jugada ya estaba corregida (la resuelve una persona).
    corrects_play_id: uuid.UUID | None = Field(
        default=None, foreign_key="play.id", ondelete="RESTRICT"
    )
    conflict: bool = False
    # Los datos propios de cada tipo (puntos, rebote, falta, cambio, titulares, n de m).
    details: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    tags: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    x: float | None = Field(default=None, ge=0, le=1)
    y: float | None = Field(default=None, ge=0, le=1)
    # Quién la cargó (se conserva la jugada si se borra el usuario).
    created_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


# --- Esquemas de la API ---------------------------------------------------------------


class PlayCreate(SQLModel):
    """Una jugada como la manda la mesa. `id` lo genera el dispositivo: mandarla dos
    veces no la duplica."""

    id: uuid.UUID
    kind: PlayKind
    side: Side | None = None
    roster_entry_id: uuid.UUID | None = None
    period: int = Field(ge=1, le=20)
    clock_ms: int = Field(ge=0, le=20 * 60 * 1000)
    linked_play_id: uuid.UUID | None = None
    points: int | None = None
    made: bool | None = None
    free_throw_number: int | None = None
    free_throw_of: int | None = None
    rebound: ReboundType | None = None
    foul: FoulType | None = None
    foul_on: FoulOn | None = None
    # Cambio: `roster_entry_id` sale, `player_in_id` entra.
    player_in_id: uuid.UUID | None = None
    starters: list[uuid.UUID] = Field(default_factory=list, max_length=5)
    tags: list[PlayTag] = Field(default_factory=list, max_length=4)
    x: float | None = Field(default=None, ge=0, le=1)
    y: float | None = Field(default=None, ge=0, le=1)
    # Anular (`kind = void`) o reemplazar esta jugada.
    corrects_play_id: uuid.UUID | None = None
    # Para insertar una jugada olvidada justo después de otra del mismo instante.
    after_play_id: uuid.UUID | None = None


class PlayPublic(PlayCreate):
    seq: int
    order_key: str
    conflict: bool
    # Si cuenta: no la anularon ni la reemplazaron, y no es una anulación.
    effective: bool = True
    corrected_by: uuid.UUID | None = None
    created_at: datetime


class PlaysPublic(SQLModel):
    data: list[PlayPublic]
    count: int
    home_score: int
    away_score: int


# --- Proyecciones (E7.4) --------------------------------------------------------------


class PlayerPlayStats(SQLModel):
    roster_entry_id: uuid.UUID
    side: Side
    points: int
    minutes: float
    plus_minus: int


class LineupPlayStats(SQLModel):
    side: Side
    roster_entry_ids: list[uuid.UUID]
    minutes: float
    points_for: int
    points_against: int
    plus_minus: int


class TeamPlayStats(SQLModel):
    points: int
    possessions: float
    # Puntos cada 100 posesiones.
    efficiency: float | None


class GamePlayStatsPublic(SQLModel):
    """Lo que sale de las jugadas del partido, con la versión del cálculo."""

    version: int
    players: list[PlayerPlayStats]
    lineups: list[LineupPlayStats]
    home: TeamPlayStats
    away: TeamPlayStats
    warnings: list[str]
