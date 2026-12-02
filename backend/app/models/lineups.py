"""Alineación de cada equipo para un partido (E6.1): jugadores del plantel con camiseta,
titulares y capitán, y el entrenador."""

import uuid
from datetime import datetime

from pydantic import field_validator
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc


class Lineup(SQLModel, table=True):
    __tablename__ = "game_lineup"
    __table_args__ = (
        UniqueConstraint("game_id", "registration_id", name="uq_game_lineup"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    game_id: uuid.UUID = Field(
        foreign_key="game.id", nullable=False, ondelete="CASCADE", index=True
    )
    registration_id: uuid.UUID = Field(
        foreign_key="registration.id", nullable=False, ondelete="CASCADE"
    )
    # Una persona con rol entrenador en la organización.
    coach_org_person_id: uuid.UUID | None = Field(
        default=None, foreign_key="org_person.id", ondelete="SET NULL"
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class LineupPlayer(SQLModel, table=True):
    __tablename__ = "game_lineup_player"
    __table_args__ = (
        UniqueConstraint("lineup_id", "roster_entry_id", name="uq_lineup_player"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    lineup_id: uuid.UUID = Field(
        foreign_key="game_lineup.id", nullable=False, ondelete="CASCADE", index=True
    )
    roster_entry_id: uuid.UUID = Field(
        foreign_key="roster_entry.id", nullable=False, ondelete="CASCADE"
    )
    jersey_number: int | None = None
    starter: bool = False
    captain: bool = False


# --- Esquemas de la API ---------------------------------------------------------------


class LineupPlayerIn(SQLModel):
    roster_entry_id: uuid.UUID
    # Si no se manda, la del plantel.
    jersey_number: int | None = Field(default=None, ge=0, le=99)
    starter: bool = False
    captain: bool = False


class LineupUpdate(SQLModel):
    players: list[LineupPlayerIn] = Field(max_length=30)
    # `person_id` de una persona con rol entrenador.
    coach_person_id: uuid.UUID | None = None

    @field_validator("players")
    @classmethod
    def _not_empty(cls, value: list[LineupPlayerIn]) -> list[LineupPlayerIn]:
        if not value:
            raise ValueError("Elegí los jugadores de la alineación")
        return value


class LineupPlayerPublic(SQLModel):
    roster_entry_id: uuid.UUID
    person_id: uuid.UUID
    first_name: str
    last_name: str
    jersey_number: int | None
    starter: bool
    captain: bool


class LineupPublic(SQLModel):
    registration_id: uuid.UUID
    team_name: str
    # Vacía si todavía no se cargó.
    players: list[LineupPlayerPublic]
    coach_person_id: uuid.UUID | None
    coach_name: str | None


class GameLineupsPublic(SQLModel):
    game_id: uuid.UUID
    max_players: int
    home: LineupPublic | None
    away: LineupPublic | None
