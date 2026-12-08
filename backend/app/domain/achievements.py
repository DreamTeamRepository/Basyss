"""Logros de una persona (E12.1): lo que Basyss le reconoce a partir de sus planillas.

Es pura: no sabe de la base ni de HTTP. Recibe los partidos de UNA persona (una línea de
planilla por partido) y devuelve sus logros. Qué partidos entran lo decide el servicio
(`app/services/achievements.py`): finalizados o cerrados, con planilla posterior o
jugada a jugada, de las organizaciones que cuentan para su carrera (sin mezclar demo con
reales, `app/domain/demo.py`).

Es una proyección (ADR 0002): se calcula siempre desde cero, así que una corrección de
la planilla puede hacer aparecer o desaparecer un logro.

El orden es el de la fecha y hora del partido (`played_at`), nunca el de carga. Si dos
partidos tienen la misma hora, decide la clave del partido (`str(game)`): el resultado
no depende del orden en que llegan las líneas.

Tipos (E12.1):
- **Récord personal** de puntos, rebotes, asistencias y valoración: el partido en que la
  persona supera su mejor número anterior en esa estadística. Reglas:
  - Hace falta un historial: el partido tiene que tener al menos `MIN_PREVIOUS_GAMES`
    partidos anteriores. El primer partido (y los que le siguen hasta ese mínimo) solo
    fija la marca, no es récord.
  - Hay que **superar** la marca: igualarla no es récord, y el récord sigue siendo del
    partido donde se llegó primero a ese número.
  - Tiene que llegar a un mínimo que valga la pena (`RECORD_MINIMUM`): un récord de dos
    asistencias no es noticia. Por debajo, la marca se actualiza igual.
  - Cada vez que se supera hay un logro nuevo (con el número anterior); el último de
    cada estadística es el vigente (`current`).
- **Primer doble-doble** y **primer triple-doble**: el primer partido con 10 o más en dos
  (o tres) de puntos, rebotes, asistencias, robos y tapas. El primer partido sí cuenta.
  Un triple-doble también es doble-doble: si el primero de los dos llega en el mismo
  partido, ese partido tiene los dos logros.

Tipos (E12.2):
- **Hito de puntos** (100, 250, 500 y 1.000 puntos en Basyss, `POINTS_MILESTONES`): el
  partido en que la suma de puntos de la carrera (todas las organizaciones que cuentan)
  llega o pasa ese número. Si un partido cruza dos hitos, tiene los dos logros.
  `value` es el hito y `previous`, los puntos que la persona llevaba antes del partido.
- **Racha** de partidos seguidos con 10 puntos o más (`STREAK_POINTS`): cada partido que
  la estira desde el tercero (`STREAK_MINIMUM`) es un logro con el largo a esa altura
  (`value`), como el récord que se supera. Un partido con menos de 10 la corta. Seguidos
  quiere decir entre los partidos que cuentan (con planilla): uno solo con resultado no
  la corta ni la estira, porque no sabemos cuántos puntos hizo.
  - `current`: el último partido de una racha que sigue vigente (es el último partido
    de la persona).
  - `best`: el último partido de la racha más larga (la mejor racha). Si dos rachas
    empatan, la mejor es la primera (igualar no es superar, como en el récord).

Para sumar un tipo (E12.2 en adelante): un valor en `AchievementKind`, una función
`(partidos en orden) -> list[Achievement]` y sumarla a `DETECTORS`. Los premios que no
salen de la línea de la persona sola (MVP del partido, de la fecha, equipo ideal, MVP del
público) necesitan datos de otros: el servicio se los pasa en `PersonGame` (por ejemplo,
si fue el MVP de ese partido) o los suma desde su propia fuente.

Premios (E12.3): el servicio marca en `PersonGame` si la persona fue el MVP del partido,
el MVP de la fecha o parte del equipo ideal de la fecha (`app/domain/round_awards.py`).
Cada vez es un logro, con `value` = cuántas veces lleva (1, 2, 3…) y `current` en la
última. El MVP de la fecha también está en el equipo ideal: tiene los dos logros.
"""

from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from app.domain.box_score import StatLine
from app.domain.efficiency import efficiency


class AchievementKind(StrEnum):
    PERSONAL_RECORD = "personal_record"
    FIRST_DOUBLE_DOUBLE = "first_double_double"
    FIRST_TRIPLE_DOUBLE = "first_triple_double"
    POINTS_MILESTONE = "points_milestone"
    SCORING_STREAK = "scoring_streak"
    # E12.3: premios que salen de comparar con los demás jugadores.
    GAME_MVP = "game_mvp"
    ROUND_MVP = "round_mvp"
    ROUND_IDEAL_TEAM = "round_ideal_team"
    PUBLIC_MVP = "public_mvp"


# Las estadísticas con récord personal, en el orden en que se muestran.
RECORD_STATS = ("points", "rebounds", "assists", "efficiency")
# Partidos anteriores que hacen falta para que un número sea récord.
MIN_PREVIOUS_GAMES = 3
# El número mínimo para que superar la marca sea un logro.
RECORD_MINIMUM = {"points": 10, "rebounds": 5, "assists": 5, "efficiency": 10}
# Las estadísticas que cuentan para el doble-doble y el triple-doble, y desde cuánto.
DOUBLE_STATS = ("points", "rebounds", "assists", "steals", "blocks")
DOUBLE_THRESHOLD = 10
# Los hitos de puntos de la carrera.
POINTS_MILESTONES = (100, 250, 500, 1000)
# La racha: partidos seguidos con al menos estos puntos, y desde qué largo es logro.
STREAK_POINTS = 10
STREAK_MINIMUM = 3


@dataclass(frozen=True)
class PersonGame:
    """Un partido de la persona: su línea de planilla y cuándo se jugó."""

    game: Hashable
    played_at: datetime
    line: StatLine
    # E12.3: los premios del partido y de su fecha (los calcula el servicio).
    game_mvp: bool = False
    round_mvp: bool = False
    round_ideal_team: bool = False
    # MVP del público (E12.6): sus votos, si lo ganó (lo calcula el servicio).
    public_mvp_votes: int | None = None


@dataclass(frozen=True)
class Achievement:
    kind: AchievementKind
    game: Hashable
    # Récord personal: la estadística, el número, el récord anterior y su partido.
    stat: str | None = None
    value: int | None = None
    previous: int | None = None
    previous_game: Hashable | None = None
    # Récord personal: si sigue siendo el récord (o ya lo superó otro partido).
    current: bool = True
    # Doble-doble y triple-doble: las estadísticas con 10 o más, en orden.
    stats: tuple[str, ...] = ()
    # Racha: si es el último partido de la mejor racha de la persona.
    best: bool = False


def stat_value(line: StatLine, stat: str) -> int:
    if stat == "efficiency":
        return efficiency(line)
    value: int = getattr(line, stat)
    return value


def timeline(games: Iterable[PersonGame]) -> list[PersonGame]:
    """Los partidos en orden cronológico (desempate: la clave del partido)."""
    return sorted(games, key=lambda g: (g.played_at, str(g.game)))


def personal_records(games: Sequence[PersonGame]) -> list[Achievement]:
    found: list[Achievement] = []
    for stat in RECORD_STATS:
        best: tuple[int, Hashable] | None = None
        records: list[Achievement] = []
        for index, game in enumerate(games):
            value = stat_value(game.line, stat)
            if (
                best is not None
                and index >= MIN_PREVIOUS_GAMES
                and value > best[0]
                and value >= RECORD_MINIMUM[stat]
            ):
                records.append(
                    Achievement(
                        kind=AchievementKind.PERSONAL_RECORD,
                        game=game.game,
                        stat=stat,
                        value=value,
                        previous=best[0],
                        previous_game=best[1],
                        current=False,
                    )
                )
            if best is None or value > best[0]:
                best = (value, game.game)
        if records:
            records[-1] = replace(records[-1], current=True)
        found.extend(records)
    return found


def _doubles(line: StatLine) -> tuple[str, ...]:
    return tuple(s for s in DOUBLE_STATS if stat_value(line, s) >= DOUBLE_THRESHOLD)


def _first_with(
    games: Sequence[PersonGame], count: int, kind: AchievementKind
) -> list[Achievement]:
    for game in games:
        stats = _doubles(game.line)
        if len(stats) >= count:
            return [Achievement(kind=kind, game=game.game, stats=stats)]
    return []


def first_double_double(games: Sequence[PersonGame]) -> list[Achievement]:
    return _first_with(games, 2, AchievementKind.FIRST_DOUBLE_DOUBLE)


def first_triple_double(games: Sequence[PersonGame]) -> list[Achievement]:
    return _first_with(games, 3, AchievementKind.FIRST_TRIPLE_DOUBLE)


def points_milestones(games: Sequence[PersonGame]) -> list[Achievement]:
    found: list[Achievement] = []
    total = 0
    for game in games:
        before, total = total, total + game.line.points
        found.extend(
            Achievement(
                kind=AchievementKind.POINTS_MILESTONE,
                game=game.game,
                stat="points",
                value=milestone,
                previous=before,
            )
            for milestone in POINTS_MILESTONES
            if before < milestone <= total
        )
    return found


def scoring_streaks(games: Sequence[PersonGame]) -> list[Achievement]:
    found: list[Achievement] = []
    # Por racha (de STREAK_MINIMUM o más): su largo y la posición de su último logro.
    ends: list[tuple[int, int]] = []
    length = 0
    for game in games:
        if game.line.points < STREAK_POINTS:
            length = 0
            continue
        length += 1
        if length < STREAK_MINIMUM:
            continue
        if length > STREAK_MINIMUM:
            ends.pop()
        ends.append((length, len(found)))
        found.append(
            Achievement(
                kind=AchievementKind.SCORING_STREAK,
                game=game.game,
                stat="points",
                value=length,
                current=False,
            )
        )
    if not ends:
        return found
    # La mejor: la más larga y, entre las que empatan, la primera.
    best = max(ends, key=lambda end: (end[0], -end[1]))[1]
    found[best] = replace(found[best], best=True)
    if length >= STREAK_MINIMUM:
        found[-1] = replace(found[-1], current=True)
    return found


def _awards(
    games: Sequence[PersonGame],
    won: Callable[[PersonGame], bool],
    kind: AchievementKind,
) -> list[Achievement]:
    found = [
        Achievement(kind=kind, game=game.game, value=count, current=False)
        for count, game in enumerate((g for g in games if won(g)), start=1)
    ]
    if found:
        found[-1] = replace(found[-1], current=True)
    return found


def game_mvps(games: Sequence[PersonGame]) -> list[Achievement]:
    return _awards(games, lambda g: g.game_mvp, AchievementKind.GAME_MVP)


def round_mvps(games: Sequence[PersonGame]) -> list[Achievement]:
    return _awards(games, lambda g: g.round_mvp, AchievementKind.ROUND_MVP)


def round_ideal_teams(games: Sequence[PersonGame]) -> list[Achievement]:
    return _awards(
        games, lambda g: g.round_ideal_team, AchievementKind.ROUND_IDEAL_TEAM
    )


def public_mvps(games: Sequence[PersonGame]) -> list[Achievement]:
    """MVP del público (E12.6): cada partido en que lo eligió el público, con sus votos
    en `value` (y `stat` = "votes", para que la placa los rotule)."""
    return [
        Achievement(
            kind=AchievementKind.PUBLIC_MVP,
            game=g.game,
            stat="votes",
            value=g.public_mvp_votes,
        )
        for g in games
        if g.public_mvp_votes is not None
    ]


# Cada detector recibe los partidos de la persona en orden cronológico.
Detector = Callable[[Sequence[PersonGame]], list[Achievement]]
DETECTORS: tuple[Detector, ...] = (
    personal_records,
    first_double_double,
    first_triple_double,
    points_milestones,
    scoring_streaks,
    game_mvps,
    round_mvps,
    round_ideal_teams,
    public_mvps,
)
KIND_ORDER = {kind: index for index, kind in enumerate(AchievementKind)}


def detect(games: Iterable[PersonGame]) -> list[Achievement]:
    """Los logros de la persona, del más viejo al más nuevo (en un mismo partido: por
    tipo y por estadística)."""
    ordered = timeline(games)
    position = {game.game: index for index, game in enumerate(ordered)}
    found = [a for detector in DETECTORS for a in detector(ordered)]
    stat_order = {stat: index for index, stat in enumerate(RECORD_STATS)}
    return sorted(
        found,
        key=lambda a: (
            position[a.game],
            KIND_ORDER[a.kind],
            stat_order.get(a.stat or "", 0),
        ),
    )
