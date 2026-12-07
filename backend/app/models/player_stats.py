"""Estadísticas acumuladas de cada jugador en un torneo (E6.3): una proyección de las
planillas de los partidos terminados. Se reescribe en la misma transacción que cada
planilla o cambio de estado y se puede reconstruir desde cero (ADR 0002). Las del equipo
y las de la organización se suman al leer desde estas."""

import uuid
from datetime import datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc
from app.models.teams import TeamBrand


class StatTotals(SQLModel):
    games: int = 0
    two_made: int = 0
    two_attempted: int = 0
    three_made: int = 0
    three_attempted: int = 0
    free_made: int = 0
    free_attempted: int = 0
    offensive_rebounds: int = 0
    defensive_rebounds: int = 0
    assists: int = 0
    steals: int = 0
    turnovers: int = 0
    blocks: int = 0
    fouls: int = 0
    fouls_drawn: int = 0
    minutes: int = 0


class PlayerTournamentStats(StatTotals, table=True):
    __tablename__ = "player_tournament_stats"
    __table_args__ = (
        UniqueConstraint(
            "tournament_id", "registration_id", "org_person_id", name="uq_player_stats"
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tournament_id: uuid.UUID = Field(
        foreign_key="tournament.id", nullable=False, ondelete="CASCADE", index=True
    )
    registration_id: uuid.UUID = Field(
        foreign_key="registration.id", nullable=False, ondelete="CASCADE"
    )
    org_person_id: uuid.UUID = Field(
        foreign_key="org_person.id", nullable=False, ondelete="CASCADE", index=True
    )
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class PlayerStatsPublic(StatTotals):
    person_id: uuid.UUID
    first_name: str
    last_name: str
    registration_id: uuid.UUID
    team_name: str
    points: int
    rebounds: int
    efficiency: int = 0
    # Promedio de valoración por partido.
    efficiency_average: float = 0.0


class TeamStatsPublic(StatTotals):
    registration_id: uuid.UUID
    team_name: str
    points: int
    rebounds: int


class RoundMvpPublic(SQLModel):
    round_id: uuid.UUID
    round_name: str
    group_name: str
    person_id: uuid.UUID
    name: str
    team_name: str
    efficiency: int


class TournamentStatsPublic(SQLModel):
    tournament_id: uuid.UUID
    players: list[PlayerStatsPublic]
    teams: list[TeamStatsPublic]
    # E6.4: el MVP del torneo (entre los que alcanzan el mínimo de partidos) y el de
    # cada fecha o ronda con planillas.
    mvp: PlayerStatsPublic | None = None
    round_mvps: list[RoundMvpPublic] = Field(default_factory=list)


class LeaderPublic(SQLModel):
    position: int
    person_id: uuid.UUID
    name: str
    team_name: str
    games: int
    total: int
    average: float
    # E11.8: para la placa de líderes, la sigla y cómo se ve el equipo (colores y escudo).
    registration_id: uuid.UUID | None = None
    team_short_name: str | None = None
    team_brand: TeamBrand | None = None


class StatLeadersPublic(SQLModel):
    # "points", "rebounds", "assists", "steals", "blocks", "efficiency".
    stat: str
    leaders: list[LeaderPublic]


class TournamentLeadersPublic(SQLModel):
    tournament_id: uuid.UUID
    min_games_percent: int
    stats: list[StatLeadersPublic]
