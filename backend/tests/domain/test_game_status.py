"""Estados del partido (E4.1): todas las combinaciones de estado, destino y actor."""

from itertools import product

import pytest

from app.domain.game_status import (
    Actor,
    GameStatus,
    allowed_targets,
    check_transition,
    is_correction,
)
from app.errors import ConflictError, ForbiddenError

S, L, F, C = (
    GameStatus.SCHEDULED,
    GameStatus.LIVE,
    GameStatus.FINAL,
    GameStatus.CLOSED,
)
A, K, X = Actor.ADMIN, Actor.SCOREKEEPER, Actor.OTHER

ALLOWED = {
    (S, L): {A, K},
    (L, F): {A, K},
    (S, F): {A},
    (F, C): {A},
    (C, F): {A},
}


@pytest.mark.parametrize(
    ("current", "target", "actor"), list(product(GameStatus, GameStatus, Actor))
)
def test_every_combination(
    current: GameStatus, target: GameStatus, actor: Actor
) -> None:
    actors = ALLOWED.get((current, target))
    if actors is None:
        with pytest.raises(ConflictError):
            check_transition(current, target, actor)
    elif actor in actors:
        check_transition(current, target, actor)
    else:
        with pytest.raises(ForbiddenError):
            check_transition(current, target, actor)


def test_no_way_back_to_scheduled() -> None:
    for current in (L, F, C):
        with pytest.raises(ConflictError, match="no puede pasar a programado"):
            check_transition(current, S, A)


def test_messages() -> None:
    with pytest.raises(ForbiddenError, match="le toca al administrador"):
        check_transition(F, C, K)
    with pytest.raises(ForbiddenError, match="Solo el planillero del partido"):
        check_transition(S, L, X)


def test_allowed_targets() -> None:
    assert allowed_targets(S, A) == [L, F]
    assert allowed_targets(S, K) == [L]
    assert allowed_targets(L, K) == [F]
    assert allowed_targets(F, K) == []
    assert allowed_targets(F, A) == [C]
    assert allowed_targets(C, A) == [F]
    assert all(allowed_targets(state, X) == [] for state in GameStatus)


def test_only_closed_games_are_corrections() -> None:
    assert [state for state in GameStatus if is_correction(state)] == [C]
