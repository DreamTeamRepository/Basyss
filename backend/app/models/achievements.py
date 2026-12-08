"""Logros (E12.1): lo que se publica de cada logro de una persona.

No hay tabla: los logros se calculan al leer desde las planillas
(`app/services/achievements.py`, detección en `app/domain/achievements.py`)."""

import uuid
from datetime import datetime

from sqlmodel import Field, SQLModel

from app.domain.achievements import AchievementKind
from app.models.tournaments import SponsorPublic


class AchievementLine(SQLModel):
    """Los números de la persona en el partido del logro (para la tarjeta y la placa)."""

    points: int
    rebounds: int
    assists: int
    steals: int
    blocks: int
    efficiency: int


class PublicAchievement(SQLModel):
    # Estable entre lecturas y única entre los logros de un partido: tipo, estadística,
    # partido y persona (y el número del hito).
    key: str
    kind: AchievementKind
    # Récord personal: "points", "rebounds", "assists" o "efficiency"; el número, el
    # récord anterior y si sigue vigente (o ya lo superó otro partido).
    stat: str | None = None
    value: int | None = None
    previous: int | None = None
    current: bool = True
    # Doble-doble y triple-doble: las estadísticas con 10 o más.
    stats: list[str] = Field(default_factory=list)
    # Hito de puntos (E12.2): `value` es el hito (100, 250, 500 o 1.000) y `previous`,
    # los puntos que llevaba antes del partido. Racha: `value` es el largo a ese
    # partido, `current` si es el último de una racha vigente y `best` si es el último
    # de la mejor racha.
    best: bool = False
    person_id: uuid.UUID
    name: str
    # Dónde pasó.
    game_id: uuid.UUID
    played_at: datetime | None
    organization_slug: str
    organization_name: str
    tournament_id: uuid.UUID
    tournament_name: str
    round_name: str
    team_name: str
    opponent_name: str | None
    line: AchievementLine
    # El sponsor del torneo del logro, para su placa (E12.4): solo si el plan de su
    # organización lo incluye, como en la página del torneo.
    sponsor: SponsorPublic | None = None


class PersonAchievementsPublic(SQLModel):
    """Los logros de una persona en todas sus organizaciones, del más nuevo al más
    viejo. Un menor no tiene logros públicos (lista vacía)."""

    person_id: uuid.UUID
    achievements: list[PublicAchievement]


class GameAchievementsPublic(SQLModel):
    """Los logros que pasaron en un partido, en el orden de la planilla de logros."""

    game_id: uuid.UUID
    achievements: list[PublicAchievement]
