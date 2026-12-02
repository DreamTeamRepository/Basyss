"""Sorteo: un orden al azar, independiente del que se tenía.

Usa el generador del sistema operativo (`random.SystemRandom`): no tiene semilla, así que
el resultado no se puede predecir ni repetir, y no depende de ningún sorteo anterior. Los
tests pasan su propio generador (con semilla) para tener un resultado fijo.
"""

import random
from collections.abc import Sequence

_system_random = random.SystemRandom()


def draw_order[T](items: Sequence[T], rng: random.Random | None = None) -> list[T]:
    """Los mismos `items`, en un orden sorteado (todas las permutaciones igual de
    probables)."""
    drawn = list(items)
    (rng or _system_random).shuffle(drawn)
    return drawn
