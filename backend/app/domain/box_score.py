"""Planilla posterior de un partido (E6.2): los totales de cada jugador.

Es pura: no sabe de la base ni de HTTP. Reglas:
- Nada negativo y los convertidos no pasan los intentados (tiros de 2, de 3 y libres).
- Los puntos de un jugador salen de sus tiros: 2 × dobles + 3 × triples + libres.
- Si la suma de puntos de un equipo no coincide con el resultado, se avisa pero no se
  bloquea (la planilla en papel puede tener un error que se corrige después).
- Un W.O. no lleva planilla (no hubo partido).
"""

from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass

from app.errors import DomainError

MAX_MINUTES = 70


@dataclass(frozen=True)
class StatLine:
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
    minutes: int | None = None

    @property
    def points(self) -> int:
        return 2 * self.two_made + 3 * self.three_made + self.free_made

    @property
    def rebounds(self) -> int:
        return self.offensive_rebounds + self.defensive_rebounds


SHOTS = (
    ("two_made", "two_attempted", "tiros de 2"),
    ("three_made", "three_attempted", "tiros de 3"),
    ("free_made", "free_attempted", "libres"),
)


def check_line(line: StatLine, personal_foul_limit: int) -> None:
    values = {k: v for k, v in vars(line).items() if v is not None}
    if any(v < 0 for v in values.values()):
        raise DomainError("Los números de la planilla no pueden ser negativos")
    for made, attempted, name in SHOTS:
        if getattr(line, made) > getattr(line, attempted):
            raise DomainError(
                f"En {name}, los convertidos no pueden pasar los intentados"
            )
    if line.fouls > personal_foul_limit:
        raise DomainError(
            f"Un jugador no puede tener más de {personal_foul_limit} faltas"
        )
    if line.minutes is not None and line.minutes > MAX_MINUTES:
        raise DomainError(f"Los minutos no pueden pasar de {MAX_MINUTES}")


def team_points(lines: Sequence[StatLine]) -> int:
    return sum(line.points for line in lines)


def points_warning(
    team: str, lines: Sequence[StatLine], score: int | None
) -> str | None:
    """El aviso si la planilla de un equipo no suma su resultado (o None)."""
    total = team_points(lines)
    if score is None or not lines or total == score:
        return None
    return f"La planilla de {team} suma {total} puntos y el resultado dice {score}"


@dataclass
class Totals:
    """Lo acumulado de un jugador (o equipo) en varios partidos (E6.3)."""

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

    def add(self, line: StatLine) -> None:
        self.games += 1
        for name in COUNTED:
            setattr(self, name, getattr(self, name) + (getattr(line, name) or 0))

    @property
    def points(self) -> int:
        return 2 * self.two_made + 3 * self.three_made + self.free_made

    @property
    def rebounds(self) -> int:
        return self.offensive_rebounds + self.defensive_rebounds


COUNTED = (
    "two_made",
    "two_attempted",
    "three_made",
    "three_attempted",
    "free_made",
    "free_attempted",
    "offensive_rebounds",
    "defensive_rebounds",
    "assists",
    "steals",
    "turnovers",
    "blocks",
    "fouls",
    "fouls_drawn",
    "minutes",
)


def aggregate[K: Hashable](lines: Iterable[tuple[K, StatLine]]) -> dict[K, Totals]:
    """Suma las líneas por clave (jugador, equipo): siempre desde cero."""
    totals: dict[K, Totals] = {}
    for key, line in lines:
        totals.setdefault(key, Totals()).add(line)
    return totals
