"""Tabla de posiciones de un cuadro todos contra todos (E4.3).

Es pura: no sabe de la base ni de HTTP. Se calcula siempre desde cero con los partidos
terminados del cuadro (ADR 0002): reconstruirla da lo mismo que la guardada.

- Cuentan los partidos finalizados o cerrados con resultado. Un partido en juego no.
- PJ, PG, PP, tantos a favor y en contra, diferencia y puntos según el reglamento
  (`classification_points`: un W.O. le da al ausente los puntos de W.O.).
- El orden es por puntos y, entre los empatados, el Apéndice D de FIBA (D.1.2 y D.1.3,
  E4.4), en este orden:
  1. Puntos en los partidos entre los empatados.
  2. Diferencia de tantos en esos partidos.
  3. Tantos a favor en esos partidos.
  4. Diferencia de tantos en todos los partidos del cuadro.
  5. Tantos a favor en todos los partidos del cuadro.
  Cada vez que un criterio ubica a uno o más equipos, los que siguen empatados vuelven a
  empezar desde el criterio 1, solo entre ellos. Si nada los separa, FIBA sortea; acá
  quedan en el orden de los cupos y el criterio es "sorteo" (lo decide la organización).
- Cada fila dice qué criterio definió su posición (`criterion`).
"""

from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.results import Result, Side, classification_points
from app.domain.ruleset import Ruleset

# Sube cuando cambia cómo se calcula: las filas guardadas dicen con qué versión salieron.
STANDINGS_VERSION = 2


class Criterion(StrEnum):
    POINTS = "points"
    HEAD_TO_HEAD_POINTS = "head_to_head_points"
    HEAD_TO_HEAD_DIFF = "head_to_head_diff"
    HEAD_TO_HEAD_POINTS_FOR = "head_to_head_points_for"
    DIFF = "diff"
    POINTS_FOR = "points_for"
    DRAW = "draw"


CRITERION_NAMES = {
    Criterion.POINTS: "Puntos",
    Criterion.HEAD_TO_HEAD_POINTS: "Puntos entre los empatados",
    Criterion.HEAD_TO_HEAD_DIFF: "Diferencia entre los empatados",
    Criterion.HEAD_TO_HEAD_POINTS_FOR: "Tantos a favor entre los empatados",
    Criterion.DIFF: "Diferencia general",
    Criterion.POINTS_FOR: "Tantos a favor generales",
    Criterion.DRAW: "Sorteo (orden de los cupos)",
}


@dataclass(frozen=True)
class FinishedGame[S: Hashable]:
    home: S
    away: S
    result: Result


@dataclass
class Row[S: Hashable]:
    slot: S
    played: int = 0
    won: int = 0
    lost: int = 0
    points_for: int = 0
    points_against: int = 0
    points: int = 0
    position: int = 0
    criterion: Criterion = Criterion.POINTS
    forfeits: int = 0
    games: list[FinishedGame[S]] = field(default_factory=list, repr=False)

    @property
    def diff(self) -> int:
        return self.points_for - self.points_against


def compute_standings[S: Hashable](
    slots: Sequence[S], games: Iterable[FinishedGame[S]], ruleset: Ruleset
) -> list[Row[S]]:
    """Las filas de la tabla en orden. `slots`: los cupos del cuadro en orden de siembra."""
    rows = {slot: Row(slot) for slot in slots}
    for game in games:
        for side, slot in ((Side.HOME, game.home), (Side.AWAY, game.away)):
            row = rows[slot]
            scored, conceded = (
                (game.result.home_score, game.result.away_score)
                if side == Side.HOME
                else (game.result.away_score, game.result.home_score)
            )
            row.played += 1
            row.points_for += scored
            row.points_against += conceded
            row.points += classification_points(game.result, side, ruleset)
            row.games.append(game)
            if side == game.result.winner:
                row.won += 1
            else:
                row.lost += 1
                row.forfeits += game.result.outcome == "forfeit"
    seed = {slot: index for index, slot in enumerate(slots)}
    ordered: list[Row[S]] = []
    by_points = sorted(rows.values(), key=lambda row: (-row.points, seed[row.slot]))
    for points in sorted({row.points for row in by_points}, reverse=True):
        tied = [row for row in by_points if row.points == points]
        if len(tied) == 1:
            tied[0].criterion = Criterion.POINTS
            ordered.extend(tied)
        else:
            ordered.extend(_break_tie(tied, ruleset, seed))
    for position, row in enumerate(ordered, start=1):
        row.position = position
    return ordered


def _head_to_head[S: Hashable](
    row: Row[S], tied: set[S], ruleset: Ruleset
) -> tuple[int, int, int]:
    """Puntos, diferencia y tantos a favor de `row` en sus partidos contra `tied`."""
    points = diff = scored_total = 0
    for game in row.games:
        if game.home == row.slot and game.away in tied:
            side, scored, conceded = (
                Side.HOME,
                game.result.home_score,
                game.result.away_score,
            )
        elif game.away == row.slot and game.home in tied:
            side, scored, conceded = (
                Side.AWAY,
                game.result.away_score,
                game.result.home_score,
            )
        else:
            continue
        points += classification_points(game.result, side, ruleset)
        diff += scored - conceded
        scored_total += scored
    return points, diff, scored_total


def _break_tie[S: Hashable](
    tied: list[Row[S]], ruleset: Ruleset, seed: dict[S, int]
) -> list[Row[S]]:
    """Ordena equipos empatados en puntos con el Apéndice D, reiniciando desde el
    criterio 1 con los que siguen empatados cada vez que alguno queda ubicado."""
    slots = {row.slot for row in tied}
    h2h = {row.slot: _head_to_head(row, slots, ruleset) for row in tied}
    criteria: list[tuple[Criterion, Callable[[Row[S]], int]]] = [
        (Criterion.HEAD_TO_HEAD_POINTS, lambda r: h2h[r.slot][0]),
        (Criterion.HEAD_TO_HEAD_DIFF, lambda r: h2h[r.slot][1]),
        (Criterion.HEAD_TO_HEAD_POINTS_FOR, lambda r: h2h[r.slot][2]),
        (Criterion.DIFF, lambda r: r.diff),
        (Criterion.POINTS_FOR, lambda r: r.points_for),
    ]
    for criterion, value in criteria:
        values = sorted({value(row) for row in tied}, reverse=True)
        if len(values) == 1:
            continue
        ordered: list[Row[S]] = []
        for v in values:
            subgroup = [row for row in tied if value(row) == v]
            if len(subgroup) == 1:
                subgroup[0].criterion = criterion
                ordered.extend(subgroup)
            else:
                # D.1.3: los que siguen empatados empiezan de nuevo, solo entre ellos.
                ordered.extend(_break_tie(subgroup, ruleset, seed))
        return ordered
    for row in tied:
        row.criterion = Criterion.DRAW
    return sorted(tied, key=lambda row: seed[row.slot])
