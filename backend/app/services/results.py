"""Carga del resultado de un partido (E4.2).

Reglas que sostiene este módulo (la validación está en `app/domain/results.py`):
- El planillero del partido carga el resultado mientras está en juego o finalizado.
- El administrador además lo carga en un partido programado (un resultado que llega
  después, un W.O.): el partido pasa a finalizado. Y en uno cerrado: es una corrección y
  queda registrada.
- Los tantos y `loser_side` son del local y del visitante tal como se muestran (en una
  serie al mejor de N, el local de cada partido según `top_side_hosts`).
"""

from typing import Any

from sqlmodel import Session

from app.domain.game_status import Actor
from app.domain.results import Outcome, Result, build_result
from app.domain.ruleset import effective_ruleset
from app.errors import ConflictError, ForbiddenError
from app.models import (
    Game,
    GameResultUpdate,
    GameStatus,
    Tournament,
    User,
    get_datetime_utc,
)
from app.services import standings
from app.services.game_status import record_correction


def _snapshot(game: Game) -> dict[str, Any] | None:
    if game.outcome is None:
        return None
    return {
        "outcome": game.outcome,
        "home_score": game.home_score,
        "away_score": game.away_score,
        "periods": game.periods,
        "loser_side": game.loser_side,
    }


def _check_can_load(game: Game, actor: Actor) -> None:
    if actor == Actor.OTHER:
        raise ForbiddenError(
            "Solo el planillero del partido o el administrador cargan el resultado"
        )
    status = GameStatus(game.status)
    if actor == Actor.SCOREKEEPER and status == GameStatus.SCHEDULED:
        raise ConflictError("Poné el partido en juego antes de cargar el resultado")
    if actor == Actor.SCOREKEEPER and status == GameStatus.CLOSED:
        raise ForbiddenError("El partido está cerrado: lo corrige el administrador")


def save_result(
    session: Session,
    tournament: Tournament,
    game: Game,
    user: User,
    actor: Actor,
    data: GameResultUpdate,
) -> Game:
    _check_can_load(game, actor)
    result: Result = build_result(
        outcome=data.outcome,
        home_score=data.home_score,
        away_score=data.away_score,
        periods=[(h, a) for h, a in data.periods] if data.periods else None,
        loser=data.loser_side,
        ruleset=effective_ruleset(tournament.ruleset),
    )
    before = _snapshot(game)
    game.outcome = result.outcome
    game.home_score = result.home_score
    game.away_score = result.away_score
    game.periods = [list(p) for p in result.periods] if result.periods else None
    game.loser_side = None if result.outcome == Outcome.PLAYED else result.loser
    if game.status == GameStatus.CLOSED:
        record_correction(session, game, user, "result", before, _snapshot(game))
    if game.status == GameStatus.SCHEDULED:
        game.status = GameStatus.FINAL
    game.updated_at = get_datetime_utc()
    session.add(game)
    session.flush()
    standings.refresh_group(session, game.group_id)
    session.commit()
    session.refresh(game)
    return game
