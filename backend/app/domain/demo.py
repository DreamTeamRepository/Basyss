"""Organizaciones de demo (E11.1): qué organizaciones cuentan para lo que cruza
organizaciones (la carrera; después, los logros y el ranking).

Es pura: no sabe de la base ni de HTTP.

Regla: lo de una organización de demo nunca se mezcla con lo de una real. Si la persona
jugó en alguna organización real, solo cuentan las reales; si jugó solo en
organizaciones de demo, cuentan esas (así la demo muestra la carrera entre sus propias
organizaciones, como cualquier liga).
"""

from collections.abc import Callable, Iterable


def without_demo_mix[T](items: Iterable[T], is_demo: Callable[[T], bool]) -> list[T]:
    """Los `items` (líneas de estadísticas, partidos, organizaciones…) que cuentan, según
    si la organización de cada uno es de demo (`is_demo`)."""
    items = list(items)
    real = [item for item in items if not is_demo(item)]
    return real if real else items
