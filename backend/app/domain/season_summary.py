"""Resumen de temporada (E12.7): las decisiones del resumen de un jugador en un torneo.

Es pura: no sabe de la base ni de HTTP. El servicio (`app/services/season_summary.py`)
arma los partidos del torneo, los de la persona y sus otros torneos; acá se decide si el
torneo terminó, cuál fue su mejor partido y contra qué torneo se compara. Es una
proyección (ADR 0002): se calcula siempre desde cero, al leer.

**El torneo terminó** cuando cada una de sus fases tiene cuadros, cada cuadro tiene su
fixture y cada fecha (o ronda) de cada cuadro está completa (`round_complete`: terminó
cada partido, salvo el de una serie que ya tiene ganador). Un torneo sin fases no
terminó, ni uno con una fase de playoffs que todavía no tiene su cuadro armado.

**El mejor partido** de la persona en el torneo es el de mayor valoración (como el MVP,
E6.4); empatados, el de más puntos y después el más viejo (fecha y hora del partido). Si
todavía empatan, la clave del partido, para que no dependa del orden de carga.

**El torneo anterior** es, entre los otros torneos de la persona (de cualquiera de sus
organizaciones de la carrera), el último que terminó para ella (su último partido) antes
del último partido de este. Empatados, la clave del torneo. Sin ninguno, no hay
comparación: es su primer torneo en Basyss.
"""

from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from app.domain.box_score import StatLine
from app.domain.efficiency import efficiency
from app.domain.round_awards import RoundGame, round_complete


def tournament_finished(
    stages: Sequence[Sequence[Sequence[Sequence[RoundGame]]]],
) -> bool:
    """Si terminó el torneo: `stages` son sus fases, cada una con sus cuadros, cada
    cuadro con sus fechas (o rondas) y cada fecha con sus partidos."""
    return bool(stages) and all(
        bool(groups)
        and all(
            bool(rounds) and all(round_complete(games) for games in rounds)
            for rounds in groups
        )
        for groups in stages
    )


@dataclass(frozen=True)
class SummaryGame:
    """Un partido de la persona en el torneo, con su línea de planilla."""

    game: Hashable
    played_at: datetime
    line: StatLine


def _best_key(g: SummaryGame) -> tuple[int, int, datetime, str]:
    return (-efficiency(g.line), -g.line.points, g.played_at, str(g.game))


def best_game(games: Iterable[SummaryGame]) -> SummaryGame | None:
    """El mejor partido (None si no jugó ninguno con planilla)."""
    return min(games, key=_best_key, default=None)


@dataclass(frozen=True)
class PlayedTournament:
    """Un torneo de la persona y cuándo jugó en él su último partido."""

    tournament: Hashable
    last_played_at: datetime


def previous_tournament(
    current: PlayedTournament, others: Iterable[PlayedTournament]
) -> Hashable | None:
    """El torneo con el que se compara (None si no hay uno anterior)."""
    earlier = [
        t
        for t in others
        if t.tournament != current.tournament
        and t.last_played_at < current.last_played_at
    ]
    if not earlier:
        return None
    best = max(earlier, key=lambda t: (t.last_played_at, str(t.tournament)))
    return best.tournament
