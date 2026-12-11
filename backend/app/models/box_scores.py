"""Planilla posterior (E6.2): los totales de cada jugador de la alineación en un partido.
Es la fuente de verdad del nivel de detalle "planilla posterior" (ADR 0002)."""

import uuid
from datetime import datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc


class BoxScoreStats(SQLModel):
    two_made: int = Field(default=0, ge=0, le=99)
    two_attempted: int = Field(default=0, ge=0, le=99)
    three_made: int = Field(default=0, ge=0, le=99)
    three_attempted: int = Field(default=0, ge=0, le=99)
    free_made: int = Field(default=0, ge=0, le=99)
    free_attempted: int = Field(default=0, ge=0, le=99)
    offensive_rebounds: int = Field(default=0, ge=0, le=99)
    defensive_rebounds: int = Field(default=0, ge=0, le=99)
    assists: int = Field(default=0, ge=0, le=99)
    steals: int = Field(default=0, ge=0, le=99)
    turnovers: int = Field(default=0, ge=0, le=99)
    blocks: int = Field(default=0, ge=0, le=99)
    fouls: int = Field(default=0, ge=0, le=10)
    fouls_drawn: int = Field(default=0, ge=0, le=99)
    minutes: int | None = Field(default=None, ge=0, le=70)


class BoxScoreLine(BoxScoreStats, table=True):
    __tablename__ = "box_score_line"
    __table_args__ = (
        UniqueConstraint("game_id", "roster_entry_id", name="uq_box_score_line"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    game_id: uuid.UUID = Field(
        foreign_key="game.id", nullable=False, ondelete="CASCADE", index=True
    )
    registration_id: uuid.UUID = Field(
        foreign_key="registration.id", nullable=False, ondelete="CASCADE"
    )
    roster_entry_id: uuid.UUID = Field(
        foreign_key="roster_entry.id", nullable=False, ondelete="CASCADE"
    )
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class BoxScoreLineIn(BoxScoreStats):
    roster_entry_id: uuid.UUID


class BoxScoreUpdate(SQLModel):
    lines: list[BoxScoreLineIn] = Field(max_length=30)


class BoxScoreLinePublic(BoxScoreStats):
    roster_entry_id: uuid.UUID
    person_id: uuid.UUID
    first_name: str
    last_name: str
    jersey_number: int | None
    starter: bool
    points: int
    rebounds: int
    # Valoración FIBA (E6.4).
    efficiency: int = 0
    # En la planilla pública: un menor va con nombre e inicial y sin placa individual
    # (E11.6).
    is_minor: bool = False
    # Ocultó su perfil de carrera (E13.4): la línea sigue igual, pero sin link a su
    # página ni a su perfil y sin placa individual.
    profile_hidden: bool = False


class TeamBoxScorePublic(SQLModel):
    registration_id: uuid.UUID
    team_name: str
    lines: list[BoxScoreLinePublic]
    points: int
    # "La planilla de MKT suma 68 puntos y el resultado dice 70" (no bloquea).
    warning: str | None


class GameBoxScorePublic(SQLModel):
    game_id: uuid.UUID
    detail_level: str
    home: TeamBoxScorePublic | None
    away: TeamBoxScorePublic | None
    # Mayor valoración; empatados, el del ganador, más puntos y orden alfabético (E6.4).
    mvp: BoxScoreLinePublic | None = None
