"""Tabla de posiciones de un cuadro todos contra todos (E4.3).

Es pura: no sabe de la base ni de HTTP. Se calcula siempre desde cero con los partidos
terminados del cuadro (ADR 0002): reconstruirla da lo mismo que la guardada.

- Cuentan los partidos finalizados o cerrados con resultado. Un partido en juego no.
- PJ, PG, PP, tantos a favor y en contra, diferencia y puntos según el reglamento
  (`classification_points`: un W.O. le da al ausente los puntos de W.O.).
- El orden es por puntos; el desempate del Apéndice D de FIBA llega en E4.4. Mientras
  tanto, los empatados quedan en el orden de los cupos.
"""

from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass, field

from app.domain.results import Result, Side, classification_points
from app.domain.ruleset import Ruleset

# Sube cuando cambia cómo se calcula: las filas guardadas dicen con qué versión salieron.
STANDINGS_VERSION = 1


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
    ordered = sorted(rows.values(), key=lambda row: (-row.points, seed[row.slot]))
    for position, row in enumerate(ordered, start=1):
        row.position = position
    return ordered
