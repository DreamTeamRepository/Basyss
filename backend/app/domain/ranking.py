"""Ranking de jugadores (E13.3): el orden de los jugadores de una categoría de ranking
en una ciudad o una provincia por su valoración promedio.

Es puro: no sabe de la base ni de HTTP. Qué partidos y qué jugadores entran (mayores,
organizaciones reales que publican, categorías asociadas, la zona) lo decide el servicio
(`app/services/rankings.py`); acá se decide la ventana, el mínimo y el orden.

Reglas:
- Ventana: los últimos 12 meses (`WINDOW_MONTHS`) contados por la fecha del partido, en
  la hora de Argentina. Cuenta desde el día siguiente al mismo día de hace 12 meses
  (`window_start`): el 9/12/2026 cuentan los partidos del 10/12/2025 en adelante, y uno
  del 9/12/2025 ya no. Un 29 de febrero se toma como 28. Un partido con fecha futura
  (finalizado, pero con la fecha mal cargada) cuenta: ya se jugó.
- Mínimo: aparece quien jugó al menos `MIN_GAMES` partidos dentro de la ventana.
- Orden: mayor valoración promedio; empatados, más partidos; después apellido y nombre
  (sin distinguir tildes ni mayúsculas), y por último la persona (dos personas con el mismo nombre), para que el orden no
  dependa del orden de carga.
- Posiciones: de 1 en adelante, sin compartir. El desempate es total (llega hasta la
  persona), así que dos jugadores nunca empatan del todo; quien queda abajo por
  partidos o por apellido va un puesto más abajo, como en los líderes.
- Una persona con dos líneas en el mismo partido (no debería pasar) suma las dos y
  cuenta el partido una vez.
"""

import unicodedata
from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction

WINDOW_MONTHS = 12
MIN_GAMES = 5


@dataclass(frozen=True)
class RankingLine:
    """La planilla de una persona en un partido."""

    person: Hashable
    game: Hashable
    played_on: date
    efficiency: int
    # "Apellido Nombre", para el desempate.
    sort_name: str
    # Lo que se muestra del partido más reciente (equipo, organización); no ordena.
    where: Hashable = None


@dataclass(frozen=True)
class RankingEntry:
    position: int
    person: Hashable
    sort_name: str
    games: int
    total_efficiency: int
    # El `where` de su partido más reciente dentro de la ventana.
    latest: Hashable

    @property
    def average(self) -> float:
        return self.total_efficiency / self.games


def _months_before(day: date, months: int) -> date:
    month = day.month - 1 - months
    year, month = day.year + month // 12, month % 12 + 1
    for last in (day.day, 30, 29, 28):
        try:
            return day.replace(year=year, month=month, day=min(day.day, last))
        except ValueError:
            continue
    raise AssertionError("unreachable")  # pragma: no cover


def window_start(today: date, months: int = WINDOW_MONTHS) -> date:
    """El primer día que cuenta: el siguiente al mismo día de hace `months` meses."""
    return _months_before(today, months) + timedelta(days=1)


def counts(played_on: date, today: date, months: int = WINDOW_MONTHS) -> bool:
    return played_on >= window_start(today, months)


def collation_key(name: str) -> str:
    """El nombre para ordenar: sin tildes ni mayúsculas (Álvarez va con la A)."""
    decomposed = unicodedata.normalize("NFKD", name.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


@dataclass
class _Totals:
    sort_name: str
    games: set[Hashable]
    efficiency: int = 0
    latest: tuple[date, str] | None = None
    latest_where: Hashable = None


def rank(
    lines: Iterable[RankingLine],
    today: date,
    min_games: int = MIN_GAMES,
    months: int = WINDOW_MONTHS,
) -> list[RankingEntry]:
    """El ranking de esas líneas, del primero al último."""
    totals: dict[Hashable, _Totals] = {}
    for line in lines:
        if not counts(line.played_on, today, months):
            continue
        t = totals.get(line.person)
        if t is None:
            t = totals[line.person] = _Totals(sort_name=line.sort_name, games=set())
        t.games.add(line.game)
        t.efficiency += line.efficiency
        # El más reciente; el mismo día, cualquiera pero siempre el mismo.
        key = (line.played_on, str(line.game))
        if t.latest is None or key > t.latest:
            t.latest, t.latest_where = key, line.where
    eligible = [
        (person, t) for person, t in totals.items() if len(t.games) >= min_games
    ]
    eligible.sort(
        key=lambda item: (
            -Fraction(item[1].efficiency, len(item[1].games)),
            -len(item[1].games),
            collation_key(item[1].sort_name),
            str(item[0]),
        )
    )
    return [
        RankingEntry(
            position=index,
            person=person,
            sort_name=t.sort_name,
            games=len(t.games),
            total_efficiency=t.efficiency,
            latest=t.latest_where,
        )
        for index, (person, t) in enumerate(eligible, start=1)
    ]
