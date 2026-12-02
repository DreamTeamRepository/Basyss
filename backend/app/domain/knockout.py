"""Llave de un cuadro de eliminación a partir de sus cupos sembrados.

Reglas:
- Siembra estándar: la llave se completa hasta la potencia de 2 siguiente (p) y el cupo s enfrenta
  al p + 1 - s, ordenados para que 1 y 2 solo puedan cruzarse en la final (con 8: 1-8, 4-5, 2-7, 3-6).
- Si n no es potencia de 2, los p - n mejores sembrados pasan la primera ronda sin jugar (su rival
  sería un cupo inexistente) y entran directo en la segunda. Por eso la primera ronda tiene menos cruces.
- Cada ronda se nombra por la cantidad de equipos que caben en ella: "Final" (2), "Semifinal" (4),
  "Cuartos de final" (8), "Octavos de final" (16) y "16avos de final" (32), etc.
- Los cruces se numeran de 1 en adelante, ronda por ronda y de arriba hacia abajo: ese número es la
  referencia estable de "ganador/perdedor del cruce k". El local es el lado que viene de la mitad
  de arriba de la llave (la del mejor sembrado).
- Reacomodo fijo: cada ronda sale de los ganadores de la anterior según la llave.
  Mejor contra peor: la primera ronda es la misma, pero los cruces de las rondas intermedias quedan
  a definir (lados en None) y se arman al avanzar con `reseed_next_round`. La final y el tercer
  puesto sí se conocen de antemano (ganadores y perdedores de las semifinales).
- El partido por el tercer puesto enfrenta a los perdedores de las semifinales (necesita 4 cupos o más)
  y va como una ronda aparte después de la final.
- Cada cruce es una serie a 1, 3, 5 o 7 partidos (`BEST_OF_OPTIONS`, la misma para toda la
  llave): gana quien llega primero a `best_of // 2 + 1` victorias. Los partidos que siguen a
  esa cantidad se juegan solo si hacen falta (`if_needed`).
- Localía dentro de una serie (`top_side_hosts`), decidida por la liga: el lado de arriba del
  cruce (el mejor ubicado) es local a un partido y, en las series, como en la NBA: al mejor de 3,
  1-1-1 (local en el 1 y el 3); al mejor de 5, 2-2-1 (en el 1, el 2 y el 5); al mejor de 7,
  2-2-1-1-1 (en el 1, el 2, el 5 y el 7).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.errors import DomainError

MIN_SLOTS = 2
# Partidos por cruce que se pueden elegir: a 1 partido o al mejor de 3, 5 o 7.
BEST_OF_OPTIONS = (1, 3, 5, 7)
BEST_OF_MESSAGE = "Los cruces se juegan a 1 partido o al mejor de 3, 5 o 7"
# Partidos de la serie en los que el lado de arriba del cruce es local (formato NBA).
_TOP_SIDE_HOME_GAMES = {1: {1}, 3: {1, 3}, 5: {1, 2, 5}, 7: {1, 2, 5, 7}}
THIRD_PLACE_MIN_SLOTS = 4
FINAL = "Final"
SEMIFINAL = "Semifinal"
THIRD_PLACE = "Tercer puesto"
_ROUND_NAMES = {2: FINAL, 4: SEMIFINAL, 8: "Cuartos de final", 16: "Octavos de final"}


class Reseeding(StrEnum):
    """Reacomodo: cómo se arman los cruces de la ronda siguiente."""

    FIXED = "fixed"
    BEST_VS_WORST = "best_vs_worst"


class MatchupResult(StrEnum):
    WINNER = "winner"
    LOSER = "loser"


@dataclass(frozen=True)
class SeedSide:
    """Lado de un cruce ocupado por un cupo sembrado (1..n)."""

    seed: int


@dataclass(frozen=True)
class FromMatchup:
    """Lado de un cruce ocupado por el ganador o el perdedor de otro cruce."""

    matchup: int
    result: MatchupResult


type Side = SeedSide | FromMatchup


@dataclass(frozen=True)
class MatchupSpec:
    """Un cruce: una serie al mejor de `best_of` partidos.

    Los lados en None quedan a definir por el reacomodo mejor contra peor.
    """

    number: int
    home: Side | None
    away: Side | None
    best_of: int

    @property
    def max_games(self) -> int:
        """Cantidad máxima de partidos de la serie."""
        return self.best_of

    @property
    def wins_needed(self) -> int:
        """Victorias que hacen falta para ganar la serie."""
        return self.best_of // 2 + 1


@dataclass(frozen=True)
class KnockoutRound:
    number: int
    name: str
    matchups: tuple[MatchupSpec, ...]


@dataclass(frozen=True)
class KnockoutBracket:
    rounds: tuple[KnockoutRound, ...]
    bye_seeds: tuple[int, ...]
    """Cupos que pasan la primera ronda sin jugar."""
    reseeding: Reseeding
    third_place: bool
    best_of: int


def bracket_order(size: int) -> list[int]:
    """Orden de los cupos en una llave de `size` (potencia de 2): con 8, [1, 8, 4, 5, 2, 7, 3, 6]."""
    order = [1]
    while len(order) < size:
        span = 2 * len(order) + 1
        order = [seed for top in order for seed in (top, span - top)]
    return order


def round_name(size: int) -> str:
    """Nombre de la ronda en la que caben `size` equipos (potencia de 2)."""
    return _ROUND_NAMES.get(size, f"{size // 2}avos de final")


def build_knockout(
    n: int,
    reseeding: Reseeding = Reseeding.FIXED,
    third_place: bool = False,
    best_of: int = 1,
) -> KnockoutBracket:
    """Arma la llave de eliminación de `n` cupos sembrados."""
    if n < MIN_SLOTS:
        raise DomainError("Un cuadro de eliminación necesita al menos 2 cupos")
    if best_of not in BEST_OF_OPTIONS:
        raise DomainError(BEST_OF_MESSAGE)
    if third_place and n < THIRD_PLACE_MIN_SLOTS:
        raise DomainError("El partido por el tercer puesto necesita al menos 4 cupos")

    size = 1 << (n - 1).bit_length()
    order = bracket_order(size)
    counter = 0

    def new_matchup(home: Side | None, away: Side | None) -> MatchupSpec:
        nonlocal counter
        counter += 1
        return MatchupSpec(number=counter, home=home, away=away, best_of=best_of)

    rounds: list[KnockoutRound] = []
    # Quién ocupa cada lugar de la llave al empezar la ronda: un cupo, un ganador o algo a definir.
    entrants: list[Side | None] = []
    first: list[MatchupSpec] = []
    for top, bottom in zip(order[::2], order[1::2], strict=True):
        if bottom > n:
            entrants.append(SeedSide(top))
        else:
            matchup = new_matchup(SeedSide(top), SeedSide(bottom))
            first.append(matchup)
            entrants.append(FromMatchup(matchup.number, MatchupResult.WINNER))
    rounds.append(KnockoutRound(1, round_name(size), tuple(first)))

    semifinals: list[MatchupSpec] = []
    current = size // 2
    while current >= 2:
        pending = reseeding == Reseeding.BEST_VS_WORST and current > 2
        matchups: list[MatchupSpec] = []
        for home, away in zip(entrants[::2], entrants[1::2], strict=True):
            matchups.append(
                new_matchup(None, None) if pending else new_matchup(home, away)
            )
        entrants = [FromMatchup(m.number, MatchupResult.WINNER) for m in matchups]
        if current == 4:
            semifinals = matchups
        rounds.append(
            KnockoutRound(len(rounds) + 1, round_name(current), tuple(matchups))
        )
        current //= 2
    if size == 4:
        semifinals = first

    if third_place:
        losers = [FromMatchup(m.number, MatchupResult.LOSER) for m in semifinals]
        third = new_matchup(losers[0], losers[1])
        rounds.append(KnockoutRound(len(rounds) + 1, THIRD_PLACE, (third,)))

    return KnockoutBracket(
        rounds=tuple(rounds),
        bye_seeds=tuple(range(1, size - n + 1)),
        reseeding=reseeding,
        third_place=third_place,
        best_of=best_of,
    )


def if_needed(game_number: int, best_of: int) -> bool:
    """Si el partido `game_number` (desde 1) de una serie al mejor de `best_of` se juega solo
    si hace falta: los que siguen a las victorias necesarias (en una al mejor de 3, el 3)."""
    return game_number > best_of // 2 + 1


def top_side_hosts(game_number: int, best_of: int) -> bool:
    """Si el lado de arriba del cruce (`home`, el mejor ubicado) es local en el partido
    `game_number` (desde 1) de una serie al mejor de `best_of`.

    A un partido, siempre local. En las series, como en la NBA: 1-1-1 al mejor de 3
    (local en el 1 y el 3), 2-2-1 al mejor de 5 (en el 1, el 2 y el 5) y 2-2-1-1-1 al
    mejor de 7 (en el 1, el 2, el 5 y el 7).
    """
    if best_of not in BEST_OF_OPTIONS:
        raise DomainError(BEST_OF_MESSAGE)
    if not 1 <= game_number <= best_of:
        raise DomainError(
            f"Una serie al mejor de {best_of} tiene los partidos 1 a {best_of}"
        )
    return game_number in _TOP_SIDE_HOME_GAMES[best_of]


def reseed_next_round(winners_seeds: Sequence[int]) -> list[tuple[int, int]]:
    """Cruces de la ronda siguiente con mejor contra peor: el mejor sembrado en pie contra el peor.

    Recibe los cupos que siguen en pie (incluidos los que pasaron sin jugar) y devuelve pares
    (local, visitante) ordenados por el mejor sembrado: [1, 2, 3, 5] da [(1, 5), (2, 3)].
    """
    seeds = sorted(winners_seeds)
    if len(seeds) < 2 or len(seeds) % 2:
        raise DomainError(
            "Para armar la ronda siguiente hace falta una cantidad par de cupos"
        )
    if len(set(seeds)) != len(seeds) or seeds[0] < 1:
        raise DomainError(
            "Los cupos de la ronda siguiente tienen que ser distintos y desde 1"
        )
    half = len(seeds) // 2
    return [(seeds[i], seeds[-1 - i]) for i in range(half)]
