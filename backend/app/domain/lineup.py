"""Alineación de un equipo para un partido (E6.1).

Es pura: no sabe de la base ni de HTTP. Reglas (FIBA, con el máximo del reglamento):
- Hasta `lineup_max_players` jugadores (12 en FIBA), sin repetir jugador ni camiseta.
- Cinco titulares: un partido empieza con cinco por equipo.
- A lo sumo un capitán, y tiene que estar en la alineación.
- Los jugadores salen del plantel vigente el día del partido (lo chequea el servicio con
  `is_active_on`).
"""

from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from datetime import date

from app.errors import DomainError

STARTERS = 5


@dataclass(frozen=True)
class LineupEntry:
    player: Hashable
    jersey_number: int | None
    starter: bool
    captain: bool


def check_lineup(entries: Sequence[LineupEntry], max_players: int) -> None:
    if len(entries) > max_players:
        raise DomainError(
            f"La alineación lleva hasta {max_players} jugadores según el reglamento"
        )
    if len({e.player for e in entries}) != len(entries):
        raise DomainError("Hay un jugador repetido en la alineación")
    numbers = [e.jersey_number for e in entries if e.jersey_number is not None]
    if len(set(numbers)) != len(numbers):
        raise DomainError("Hay una camiseta repetida en la alineación")
    starters = sum(e.starter for e in entries)
    if starters != STARTERS:
        raise DomainError(f"Marcá {STARTERS} titulares (hay {starters})")
    if sum(e.captain for e in entries) > 1:
        raise DomainError("Elegí un solo capitán")


def is_active_on(joined_on: date, left_on: date | None, day: date) -> bool:
    """Si un paso por el plantel (de `joined_on` a `left_on`, sin incluir) cubre `day`."""
    return joined_on <= day and (left_on is None or day < left_on)
