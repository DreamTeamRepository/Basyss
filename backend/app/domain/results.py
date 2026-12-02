"""Resultado de un partido (E4.2): validación, W.O., derrota por default y puntos.

Es puro: no sabe de la base ni de HTTP. Reglas (FIBA, art. 20 y 21):
- En el básquet no hay empate: un partido jugado termina con un ganador.
- Los parciales son opcionales. Si se cargan, son uno por cuarto del reglamento y uno
  por suplementario, suman el resultado, y si hubo suplementarios el tiempo regular
  terminó empatado (y cada suplementario, salvo el último, también).
- W.O. (no se presentó o se negó a jugar): el rival gana 20 a 0 y el ausente suma los
  puntos de W.O. del reglamento (0 en FIBA). No lleva parciales.
- Derrota por default (se quedó con menos de dos jugadores en cancha): si el ganador iba
  arriba, queda el resultado de ese momento; si no, 2 a 0. El que pierde suma lo mismo
  que cualquier derrota.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.ruleset import Ruleset
from app.errors import DomainError

FORFEIT_SCORE = 20
DEFAULT_SCORE = 2


class Outcome(StrEnum):
    PLAYED = "played"
    FORFEIT = "forfeit"
    DEFAULT_LOSS = "default_loss"


class Side(StrEnum):
    HOME = "home"
    AWAY = "away"


@dataclass(frozen=True)
class Result:
    """Un resultado ya validado y con el marcador que corresponde."""

    home_score: int
    away_score: int
    periods: tuple[tuple[int, int], ...] | None
    outcome: Outcome
    winner: Side

    @property
    def loser(self) -> Side:
        return Side.AWAY if self.winner == Side.HOME else Side.HOME


def _check_periods(
    home_score: int,
    away_score: int,
    periods: list[tuple[int, int]],
    period_count: int,
) -> None:
    if len(periods) < period_count:
        raise DomainError(
            f"Faltan parciales: el reglamento tiene {period_count} cuartos"
        )
    if any(h < 0 or a < 0 for h, a in periods):
        raise DomainError("Un parcial no puede ser negativo")
    if (sum(h for h, _ in periods), sum(a for _, a in periods)) != (
        home_score,
        away_score,
    ):
        raise DomainError("Los parciales no suman el resultado")
    # Antes de cada suplementario, el partido estaba empatado.
    home = sum(h for h, _ in periods[:period_count])
    away = sum(a for _, a in periods[:period_count])
    for h, a in periods[period_count:]:
        if home != away:
            raise DomainError(
                "Hay un suplementario de más: el partido ya no estaba empatado"
            )
        home, away = home + h, away + a


def build_result(
    *,
    outcome: Outcome,
    home_score: int | None,
    away_score: int | None,
    periods: list[tuple[int, int]] | None,
    loser: Side | None,
    ruleset: Ruleset,
) -> Result:
    """Valida lo cargado y devuelve el resultado que vale."""
    if outcome == Outcome.FORFEIT:
        if loser is None:
            raise DomainError("Elegí qué equipo perdió por W.O.")
        if periods:
            raise DomainError("Un W.O. no lleva parciales")
        winner = Side.AWAY if loser == Side.HOME else Side.HOME
        scores = {winner: FORFEIT_SCORE, loser: 0}
        return Result(scores[Side.HOME], scores[Side.AWAY], None, outcome, winner)

    if home_score is None or away_score is None:
        raise DomainError("Cargá los tantos de los dos equipos")
    if home_score < 0 or away_score < 0:
        raise DomainError("Los tantos no pueden ser negativos")
    if periods:
        _check_periods(home_score, away_score, periods, ruleset.period_count)
    frozen = tuple((h, a) for h, a in periods) if periods else None

    if outcome == Outcome.DEFAULT_LOSS:
        if loser is None:
            raise DomainError("Elegí qué equipo perdió por default")
        winner = Side.AWAY if loser == Side.HOME else Side.HOME
        scores = {Side.HOME: home_score, Side.AWAY: away_score}
        if scores[winner] <= scores[loser]:
            # El ganador no iba arriba: 2 a 0, y los parciales ya no corresponden.
            scores = {winner: DEFAULT_SCORE, loser: 0}
            frozen = None
        return Result(scores[Side.HOME], scores[Side.AWAY], frozen, outcome, winner)

    if loser is not None:
        raise DomainError(
            "Un partido jugado no lleva equipo perdedor: sale del resultado"
        )
    if home_score == away_score:
        raise DomainError("En el básquet no hay empate: falta el suplementario")
    winner = Side.HOME if home_score > away_score else Side.AWAY
    return Result(home_score, away_score, frozen, outcome, winner)


def classification_points(result: Result, side: Side, ruleset: Ruleset) -> int:
    """Los puntos de la tabla que suma `side` con este resultado."""
    if side == result.winner:
        return ruleset.points_win
    if result.outcome == Outcome.FORFEIT:
        return ruleset.points_forfeit
    return ruleset.points_loss


def stored_result(
    home_score: int, away_score: int, outcome: Outcome, loser_side: Side | None
) -> Result:
    """Un resultado ya guardado (validado al cargarlo), para la tabla y las llaves."""
    if outcome == Outcome.PLAYED or loser_side is None:
        winner = Side.HOME if home_score > away_score else Side.AWAY
    else:
        winner = Side.AWAY if loser_side == Side.HOME else Side.HOME
    return Result(home_score, away_score, None, outcome, winner)
