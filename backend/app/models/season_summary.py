"""Resumen de temporada (E12.7): lo que se publica del resumen de un jugador en un
torneo terminado, para la serie de placas de su página.

No hay tabla: se calcula al leer (`app/services/season_summary.py`, decisiones en
`app/domain/season_summary.py`), como los logros."""

import uuid
from datetime import datetime

from sqlmodel import Field, SQLModel

from app.models.achievements import AchievementLine, PublicAchievement
from app.models.teams import TeamBrand
from app.models.tournaments import SponsorPublic


class SeasonTotals(SQLModel):
    """Los números de la persona en un torneo: totales y promedios por partido."""

    games: int
    points: int
    rebounds: int
    assists: int
    steals: int
    blocks: int
    efficiency: int
    three_made: int
    three_attempted: int
    field_goals_made: int
    field_goals_attempted: int
    points_average: float
    rebounds_average: float
    assists_average: float
    efficiency_average: float
    # Porcentajes de 0 a 100 con un decimal; null sin intentos.
    three_percent: float | None = None
    field_goal_percent: float | None = None


class SeasonLeaderPlace(SQLModel):
    """Su lugar entre los líderes del torneo en una estadística (por promedio, entre
    los que alcanzan el mínimo de partidos del reglamento)."""

    # "points", "rebounds", "assists", "steals", "blocks" o "efficiency".
    stat: str
    position: int
    # Cuántos jugadores entran en ese ranking.
    ranked: int
    total: int
    average: float


class SeasonBestGame(SQLModel):
    """Su mejor partido del torneo (el de mayor valoración)."""

    game_id: uuid.UUID
    played_at: datetime | None
    round_name: str
    opponent_name: str | None
    opponent_short_name: str | None = None
    team_score: int | None = None
    opponent_score: int | None = None
    line: AchievementLine


class SeasonPrevious(SQLModel):
    """El torneo anterior de la persona, aunque sea de otra organización de su
    carrera, con sus números para comparar."""

    tournament_id: uuid.UUID
    tournament_name: str
    season_name: str
    organization_slug: str
    organization_name: str
    totals: SeasonTotals


class SeasonAwards(SQLModel):
    """Cuántas veces ganó cada premio en el torneo (E12.3 y E12.6)."""

    game_mvp: int = 0
    round_mvp: int = 0
    round_ideal_team: int = 0
    public_mvp: int = 0


class PublicSeasonSummary(SQLModel):
    """El resumen de temporada de un jugador mayor en un torneo terminado."""

    person_id: uuid.UUID
    name: str
    organization_slug: str
    organization_name: str
    tournament_id: uuid.UUID
    tournament_name: str
    season_name: str
    category_name: str
    registration_id: uuid.UUID
    team_name: str
    team_short_name: str | None = None
    team_brand: TeamBrand | None = None
    # El sponsor del torneo, solo si el plan lo incluye (como en la página del torneo).
    sponsor: SponsorPublic | None = None
    totals: SeasonTotals
    # Sus lugares entre los líderes, del mejor al peor (vacío si no alcanzó el mínimo
    # de partidos). Sin las estadísticas en las que no tiene nada (0 asistencias).
    leaders: list[SeasonLeaderPlace] = Field(default_factory=list)
    best_game: SeasonBestGame
    previous: SeasonPrevious | None = None
    awards: SeasonAwards = Field(default_factory=SeasonAwards)
    # Sus logros de este torneo que no son premios (récords, primeros doble-doble y
    # triple-doble, hitos, rachas), del más viejo al más nuevo.
    achievements: list[PublicAchievement] = Field(default_factory=list)
