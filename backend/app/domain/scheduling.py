"""Programación de partidos: horarios y avisos de superposición (E3.9).

Es puro: no sabe de la base ni de HTTP. Reglas:
- La hora de la organización es la de Argentina, que usa UTC−3 todo el año (no tiene
  horario de verano desde 2009). Se guarda en UTC y se muestra en esa hora.
- La duración de un partido se estima con su reglamento: cuartos × minutos de cada uno,
  más el margen del reglamento (`schedule_margin_minutes`, por defecto
  `GAME_MARGIN_MINUTES`: entretiempo, minutos pedidos, reloj detenido y el cambio
  de cancha). Con FIBA (4 × 10) da 85 minutos: entran tres partidos por noche, cada hora
  y media.
- Dos partidos se pisan si uno empieza antes de que termine el otro (terminar justo
  cuando empieza el siguiente no es pisarse).
- Los avisos no bloquean nada: la misma sede, un árbitro o un planillero en dos
  partidos que se pisan, o un equipo con dos partidos el mismo día (en la hora de
  Argentina).
"""

from collections.abc import Hashable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, timezone
from enum import StrEnum
from itertools import combinations

from app.errors import DomainError

ARGENTINA = timezone(timedelta(hours=-3), "ART")
GAME_MARGIN_MINUTES = 45
MAX_INTERVAL_MINUTES = 12 * 60


def estimated_duration(
    period_count: int, period_minutes: int, margin_minutes: int = GAME_MARGIN_MINUTES
) -> timedelta:
    """Cuánto ocupa un partido la cancha: cuartos × minutos + el margen (el del
    reglamento del torneo; si no, `GAME_MARGIN_MINUTES`)."""
    return timedelta(minutes=period_count * period_minutes + margin_minutes)


def to_utc(value: datetime) -> datetime:
    """Una fecha y hora sin zona se toma como hora de Argentina."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=ARGENTINA)
    return value.astimezone(UTC)


def local_day(value: datetime) -> date:
    """El día de un partido en la hora de Argentina."""
    return to_utc(value).astimezone(ARGENTINA).date()


def day_start(day: date) -> datetime:
    """El comienzo de un día de Argentina, en UTC."""
    return datetime.combine(day, time(), tzinfo=ARGENTINA).astimezone(UTC)


def staggered_times(
    day: date, start: time, interval_minutes: int, count: int
) -> list[datetime]:
    """Los horarios (en UTC) de `count` partidos escalonados: el primero a `start` (hora
    de Argentina) y cada uno `interval_minutes` después del anterior."""
    if not 0 <= interval_minutes <= MAX_INTERVAL_MINUTES:
        raise DomainError(
            f"El intervalo entre partidos va de 0 a {MAX_INTERVAL_MINUTES} minutos"
        )
    first = datetime.combine(day, start, tzinfo=ARGENTINA)
    return [
        (first + timedelta(minutes=interval_minutes * index)).astimezone(UTC)
        for index in range(count)
    ]


class ConflictKind(StrEnum):
    VENUE_OVERLAP = "venue_overlap"
    TEAM_SAME_DAY = "team_same_day"
    REFEREE_OVERLAP = "referee_overlap"
    SCOREKEEPER_OVERLAP = "scorekeeper_overlap"


@dataclass(frozen=True)
class ScheduledGame:
    """Lo que hace falta de un partido con día y hora para buscar superposiciones."""

    id: Hashable
    start: datetime
    duration: timedelta
    venue_id: Hashable | None = None
    team_ids: frozenset[Hashable] = field(default_factory=frozenset)
    referee_ids: frozenset[Hashable] = field(default_factory=frozenset)
    scorekeeper_id: Hashable | None = None

    @property
    def end(self) -> datetime:
        return self.start + self.duration

    def overlaps(self, other: ScheduledGame) -> bool:
        return self.start < other.end and other.start < self.end


@dataclass(frozen=True)
class Conflict:
    """Un aviso para `game_id`: comparte `subject_id` (la sede, el equipo, el árbitro o
    el planillero) con `other_id`."""

    kind: ConflictKind
    game_id: Hashable
    other_id: Hashable
    subject_id: Hashable


def _shared(
    game: ScheduledGame, other: ScheduledGame
) -> Iterable[tuple[ConflictKind, Hashable]]:
    if local_day(game.start) == local_day(other.start):
        for team_id in sorted(game.team_ids & other.team_ids, key=str):
            yield ConflictKind.TEAM_SAME_DAY, team_id
    if not game.overlaps(other):
        return
    if game.venue_id is not None and game.venue_id == other.venue_id:
        yield ConflictKind.VENUE_OVERLAP, game.venue_id
    for referee_id in sorted(game.referee_ids & other.referee_ids, key=str):
        yield ConflictKind.REFEREE_OVERLAP, referee_id
    if game.scorekeeper_id is not None and game.scorekeeper_id == other.scorekeeper_id:
        yield ConflictKind.SCOREKEEPER_OVERLAP, game.scorekeeper_id


def find_conflicts(games: Iterable[ScheduledGame]) -> list[Conflict]:
    """Los avisos de cada partido, en orden de horario: uno por cada otro partido con el
    que comparte algo (los dos partidos reciben el aviso)."""
    ordered = sorted(games, key=lambda game: (game.start, str(game.id)))
    conflicts: list[Conflict] = []
    for game, other in combinations(ordered, 2):
        for kind, subject_id in _shared(game, other):
            conflicts.append(Conflict(kind, game.id, other.id, subject_id))
            conflicts.append(Conflict(kind, other.id, game.id, subject_id))
    return conflicts
