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
    # La carga con que llegó (E7.3): `stale_lease` si ya no era la vigente (se acepta y
    # se marca para que la revise el planillero).
    device_id: str | None = Field(default=None, max_length=100)
    lease_epoch: int | None = None
    stale_lease: bool = False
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
    # La carga con que se cargó (E7.3).
    device_id: str | None = Field(default=None, max_length=100)
    lease_epoch: int | None = None


class PlayPublic(PlayCreate):
    seq: int
    order_key: str
    conflict: bool
    stale_lease: bool = False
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


# --- Carga y reloj de juego (E7.3) ----------------------------------------------------


class ScoringLease(SQLModel, table=True):
    """Cada permiso de carga que dio el servidor (el modelo TLA+ los numera: epoch). Se
    guardan todos para saber si una jugada vino con un permiso que ya no es el vigente."""

    __tablename__ = "scoring_lease"
    __table_args__ = (
        UniqueConstraint("game_id", "epoch", name="uq_scoring_lease_epoch"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    game_id: uuid.UUID = Field(
        foreign_key="game.id", nullable=False, ondelete="CASCADE", index=True
    )
    epoch: int = Field(ge=1)
    # Lo genera el dispositivo y lo guarda (una tablet, un navegador).
    device_id: str = Field(min_length=1, max_length=100)
    user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", ondelete="SET NULL"
    )
    expires_at: datetime
    released: bool = False
    # Cuándo se soltó o se pasó (E8.5).
    released_at: datetime | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)


class GameClock(SQLModel, table=True):
    """El reloj de juego del partido: lo arranca y lo frena quien tiene la carga."""

    __tablename__ = "game_clock"

    game_id: uuid.UUID = Field(
        foreign_key="game.id", primary_key=True, ondelete="CASCADE"
    )
    period: int = Field(default=1, ge=1)
    # Lo que faltaba del período en `updated_at`; si corre, sigue bajando desde ahí.
    remaining_ms: int = Field(ge=0)
    running: bool = False
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class LeaseRequest(SQLModel):
    device_id: str = Field(min_length=1, max_length=100)
    # El administrador puede sacarle la carga a otro dispositivo (pasar la carga).
    take_over: bool = False


class LeasePublic(SQLModel):
    epoch: int
    device_id: str
    holder_name: str | None
    expires_at: datetime


class GameLeasePublic(SQLModel):
    lease: LeasePublic | None


class GameClockUpdate(SQLModel):
    device_id: str = Field(min_length=1, max_length=100)
    lease_epoch: int = Field(ge=1)
    period: int = Field(ge=1, le=20)
    remaining_ms: int = Field(ge=0, le=20 * 60 * 1000)
    running: bool


class GameClockPublic(SQLModel):
    period: int
    remaining_ms: int
    running: bool
    updated_at: datetime


# --- Lotes (E8.3) ---------------------------------------------------------------------


class PlayBatch(SQLModel):
    """Lo que manda la cola de salida de la mesa: las jugadas en orden de carga."""

    plays: list[PlayCreate] = Field(max_length=200)


class PlayBatchResult(SQLModel):
    id: uuid.UUID
    # created: nueva; duplicate: ya estaba (reenvío); rejected: no entra (ver `detail`).
    status: str
    seq: int | None = None
    stale_lease: bool = False
    detail: str | None = None


class PlayBatchPublic(SQLModel):
    results: list[PlayBatchResult]
