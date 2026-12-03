"""Estados del partido y registro de correcciones (E4.1).

Reglas que sostiene este módulo (las transiciones están en `app/domain/game_status.py`):
- El partido se busca dentro de la organización y del torneo del contexto (404 si no).
- Quién pide el cambio se decide acá: el administrador (o el de la plataforma), el
  planillero asignado a ese partido, o nadie más.
- Todo cambio a un partido cerrado (incluido reabrirlo) deja una `GameCorrection` con
  quién, cuándo y el valor anterior y el nuevo. E4.2 usa `record_correction` para los
  cambios de resultado.
"""

from typing import Any

from sqlmodel import Session, col, select

from app.domain.game_status import Actor, check_transition, is_correction
from app.errors import ConflictError
from app.models import (
    DetailLevel,
    Game,
    GameCorrection,
    GameCorrectionPublic,
    GameStatus,
    OrgRole,
    User,
    get_datetime_utc,
)
from app.services import player_stats, standings


def actor_for(
    game: Game, user: User, roles: frozenset[OrgRole], *, is_admin: bool
) -> Actor:
    """Quién es `user` para este partido. `is_admin`: administrador de la organización o
    de la plataforma (lo resuelve el contexto de la ruta)."""
    if is_admin:
        return Actor.ADMIN
    if OrgRole.SCOREKEEPER in roles and game.scorekeeper_user_id == user.id:
        return Actor.SCOREKEEPER
    return Actor.OTHER


def record_correction(
    session: Session,
    game: Game,
    user: User,
    field: str,
    before: Any,
    after: Any,
) -> GameCorrection:
    """Registra un cambio a un partido cerrado. No hace commit: va en la transacción del
    cambio."""
    correction = GameCorrection(
        game_id=game.id, user_id=user.id, field=field, before=before, after=after
    )
    session.add(correction)
    return correction


def _result_from_plays(session: Session, game: Game) -> None:
    """Un partido cargado jugada a jugada termina con el resultado que suman sus
    jugadas (E7.6), con las mismas reglas que uno cargado a mano (no hay empates)."""
    from app.domain.results import Outcome, build_result
    from app.domain.ruleset import effective_ruleset
    from app.models import Tournament
    from app.services import plays

    home, away, periods = plays.result_from_plays(session, game)
    tournament = session.get(Tournament, player_stats.tournament_of_game(session, game))
    ruleset = effective_ruleset(tournament.ruleset if tournament else None)
    result = build_result(
        outcome=Outcome.PLAYED,
        home_score=home,
        away_score=away,
        # Los parciales, si las jugadas cubren todos los períodos del reglamento.
        periods=periods if len(periods) >= ruleset.period_count else None,
        loser=None,
        ruleset=ruleset,
    )
    game.outcome = result.outcome
    game.home_score = result.home_score
    game.away_score = result.away_score
    game.periods = [list(p) for p in result.periods] if result.periods else None


def change_status(
    session: Session, game: Game, user: User, actor: Actor, target: GameStatus
) -> Game:
    current = GameStatus(game.status)
    check_transition(current, target, actor)
    if (
        target == GameStatus.FINAL
        and game.outcome is None
        and game.detail_level == DetailLevel.PLAY_BY_PLAY
    ):
        _result_from_plays(session, game)
    if target == GameStatus.FINAL and game.outcome is None:
        raise ConflictError("Cargá el resultado antes de finalizar el partido")
    if is_correction(current):
        record_correction(session, game, user, "status", current, target)
    game.status = target
    game.updated_at = get_datetime_utc()
    session.add(game)
    session.flush()
    standings.refresh_group(session, game.group_id)
    player_stats.refresh_tournament(
        session, player_stats.tournament_of_game(session, game)
    )
    session.commit()
    session.refresh(game)
    return game


def list_corrections(session: Session, game: Game) -> list[GameCorrectionPublic]:
    """Las correcciones del partido, de la más nueva a la más vieja."""
    rows = session.exec(
        select(GameCorrection, User)
        .join(User, col(User.id) == col(GameCorrection.user_id), isouter=True)
        .where(GameCorrection.game_id == game.id)
        .order_by(col(GameCorrection.created_at).desc(), col(GameCorrection.id))
    ).all()
    return [
        GameCorrectionPublic(
            id=correction.id,
            field=correction.field,
            before=correction.before,
            after=correction.after,
            created_at=correction.created_at,
            user_id=correction.user_id,
            user_name=(user.full_name or user.email) if user else None,
        )
        for correction, user in rows
    ]
