"""Fixture de un cuadro todos contra todos con el método del círculo.

Los cupos se identifican por su índice (0..n-1, es decir, `seed - 1`). Reglas:
- Cada par de cupos se cruza una vez por rueda.
- Con una cantidad impar se suma un cupo ficticio: quien lo enfrenta tiene fecha libre, una sola por rueda.
- La localía alterna: en una rueda, cada cupo juega de local a lo sumo un partido más que de visitante
  (con cantidad impar, exactamente la mitad), con la menor cantidad posible de repeticiones seguidas.
- La segunda rueda repite el orden de las fechas con la localía invertida.
- El resultado es determinístico: los mismos parámetros dan siempre el mismo fixture.
"""

from dataclasses import dataclass
from typing import NamedTuple

from app.errors import DomainError

MIN_SLOTS = 2
ALLOWED_LEGS = (1, 2)


class Pairing(NamedTuple):
    """Un partido de la fecha: índices de cupo local y visitante."""

    home: int
    away: int


@dataclass(frozen=True)
class RoundSpec:
    """Una fecha del cuadro."""

    number: int
    """Número de fecha, correlativo entre ruedas (1..)."""
    leg: int
    """Rueda a la que pertenece (1 o 2)."""
    games: tuple[Pairing, ...]
    bye: int | None
    """Índice del cupo con fecha libre, o None si la cantidad de cupos es par."""

    @property
    def name(self) -> str:
        return f"Fecha {self.number}"


def round_robin(n: int, legs: int = 1) -> list[RoundSpec]:
    """Arma las fechas de un todos contra todos de `n` cupos a `legs` ruedas."""
    if n < MIN_SLOTS:
        raise DomainError("Un cuadro todos contra todos necesita al menos 2 cupos")
    if legs not in ALLOWED_LEGS:
        raise DomainError("Un cuadro todos contra todos se juega a una o dos ruedas")

    first_leg = _first_leg(n)
    rounds = list(first_leg)
    if legs == 2:
        offset = len(first_leg)
        rounds += [
            RoundSpec(
                number=offset + r.number,
                leg=2,
                games=tuple(Pairing(g.away, g.home) for g in r.games),
                bye=r.bye,
            )
            for r in first_leg
        ]
    return rounds


def _first_leg(n: int) -> list[RoundSpec]:
    """Primera rueda con el método del círculo y la localía de de Werra.

    Con m cupos (n, o n + 1 si es impar), el cupo m-1 queda fijo y el resto rota. En la fecha r
    se cruzan r con m-1 y, para k = 1..m/2-1, (r + k) con (r - k) módulo m-1. La localía alterna
    según la paridad de r (cruce con el fijo) y de k (los demás), lo que deja m-2 repeticiones de
    localía en total, el mínimo posible.
    """
    m = n + n % 2
    ghost = m - 1 if n % 2 else None
    rotating = m - 1
    rounds: list[RoundSpec] = []
    for r in range(rotating):
        pairs = [Pairing(r, m - 1) if r % 2 == 0 else Pairing(m - 1, r)]
        for k in range(1, m // 2):
            up, down = (r + k) % rotating, (r - k) % rotating
            pairs.append(Pairing(up, down) if k % 2 == 1 else Pairing(down, up))
        bye: int | None = None
        games: list[Pairing] = []
        for pair in pairs:
            if ghost in pair:
                bye = pair.away if pair.home == ghost else pair.home
            else:
                games.append(pair)
        rounds.append(RoundSpec(number=r + 1, leg=1, games=tuple(games), bye=bye))
    return rounds
