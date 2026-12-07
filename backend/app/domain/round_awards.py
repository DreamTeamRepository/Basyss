"""MVP de la fecha y equipo ideal de la fecha (E12.3).

Es pura: no sabe de la base ni de HTTP. El servicio (`app/services/round_awards.py`) arma
los partidos de una fecha (o ronda, en eliminación) y las líneas de planilla de sus
jugadores; acá se decide si la fecha está completa, quiénes son el equipo ideal y cuál
fue el partido más parejo. Es una proyección (ADR 0002): se calcula siempre desde cero.

**La fecha está completa** cuando terminó (finalizado o cerrado) cada uno de sus
partidos. Un W.O. o un partido de solo resultado terminado no bloquea, pero tampoco
suma: no tiene planilla. En eliminación, un partido de la serie que se juega solo si
hace falta (al mejor de 3, el 3) no bloquea si la serie ya tiene ganador. Antes de eso
no hay premios: un partido que falta podría cambiarlos.

**Equipo ideal de la fecha**: los `IDEAL_TEAM_SIZE` jugadores de mayor valoración entre
las líneas de planilla de todos los partidos de la fecha. Desempate, el mismo del MVP del
partido (E6.4, `efficiency.mvp_key`): mayor valoración, el del equipo ganador de su
partido, más puntos y el orden alfabético (apellido y nombre); si todavía empatan, la
clave de la persona y la del partido, para que el resultado no dependa del orden de
carga. Cada persona aparece una vez: si jugó más de un partido en la fecha (una serie),
cuenta su mejor partido. El primero es el **MVP de la fecha**.

**Partido más parejo** (para la placa de la fecha, E12.5): el partido jugado y terminado
con menor diferencia de puntos; empatados, el de más puntos entre los dos y después el
orden de la fecha. Un W.O. o una derrota por default no cuentan.
"""

from collections import Counter
from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass

from app.domain.efficiency import Candidate, mvp_key

IDEAL_TEAM_SIZE = 5


@dataclass(frozen=True)
class RoundGame:
    """Un partido de la fecha, con lo que importa para saber si terminó."""

    game: Hashable
    finished: bool
    # Eliminación: el cruce, quién ganó (si terminó) y las victorias que definen la
    # serie (al mejor de 3, 2). En todos contra todos, sin cruce.
    matchup: Hashable | None = None
    winner: Hashable | None = None
    wins_needed: int = 1
    # Para el partido más parejo: si se jugó (no es W.O. ni derrota por default) y el
    # resultado.
    played: bool = True
    home_score: int | None = None
    away_score: int | None = None


@dataclass(frozen=True)
class RoundLine:
    """La línea de planilla de una persona en un partido de la fecha. En `candidate`,
    `player` es la clave de la persona."""

    game: Hashable
    candidate: Candidate


def round_complete(games: Sequence[RoundGame]) -> bool:
    """Si terminaron todos los partidos de la fecha (sin contar los de una serie que ya
    tiene ganador). Una fecha sin partidos no está completa."""
    wins = Counter(
        (g.matchup, g.winner)
        for g in games
        if g.finished and g.matchup is not None and g.winner is not None
    )
    needed = {g.matchup: g.wins_needed for g in games}
    decided = {
        matchup for (matchup, _), count in wins.items() if count >= needed[matchup]
    }
    return bool(games) and all(
        g.finished or (g.matchup is not None and g.matchup in decided) for g in games
    )


def _rank(line: RoundLine) -> tuple[tuple[int, bool, int, str], str, str]:
    return (mvp_key(line.candidate), str(line.candidate.player), str(line.game))


def ideal_team(
    lines: Iterable[RoundLine], size: int = IDEAL_TEAM_SIZE
) -> list[RoundLine]:
    """El equipo ideal de la fecha, del primero (el MVP de la fecha) al último. Con
    menos jugadores que `size`, los que haya."""
    best: dict[Hashable, RoundLine] = {}
    for line in sorted(lines, key=_rank):
        best.setdefault(line.candidate.player, line)
    return list(best.values())[:size]


def closest_game(games: Sequence[RoundGame]) -> Hashable | None:
    """El partido más parejo de la fecha (None si no hay partidos jugados con
    resultado). `games` va en el orden de la fecha, que es el último desempate."""
    played = [
        (index, g)
        for index, g in enumerate(games)
        if g.finished
        and g.played
        and g.home_score is not None
        and g.away_score is not None
    ]
    if not played:
        return None
    _, best = min(
        played,
        key=lambda item: (
            abs((item[1].home_score or 0) - (item[1].away_score or 0)),
            -((item[1].home_score or 0) + (item[1].away_score or 0)),
            item[0],
        ),
    )
    return best.game
