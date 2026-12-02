"""Catálogo de jugadas y jugadas vinculadas (E7.1, ADR 0009), como funciones puras."""

import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.plays import (
    FoulOn,
    FoulType,
    PlayError,
    PlayFacts,
    PlayKind,
    ReboundType,
    Side,
    check_link,
    check_play,
    points,
)

A, B, C = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
H, V = Side.HOME, Side.AWAY


def play(
    kind: PlayKind, side: Side | None = H, player: uuid.UUID | None = A, **kw: object
) -> PlayFacts:
    return PlayFacts(id=uuid.uuid4(), kind=kind, side=side, player=player, **kw)  # type: ignore[arg-type]


def shot(
    side: Side = H, player: uuid.UUID = A, *, made: bool, value: int = 2
) -> PlayFacts:
    return play(PlayKind.SHOT, side, player, points=value, made=made)


def foul(
    side: Side = V, on: FoulOn = FoulOn.PLAYER, player: uuid.UUID | None = C
) -> PlayFacts:
    return play(PlayKind.FOUL, side, player, foul=FoulType.PERSONAL, foul_on=on)


@pytest.mark.parametrize(
    ("facts", "message"),
    [
        (play(PlayKind.PERIOD_START, side=H, player=None), "del partido"),
        (play(PlayKind.SHOT, side=None), "equipo"),
        (play(PlayKind.ASSIST, player=None), "jugador"),
        (play(PlayKind.SHOT, points=1, made=True), "de 2 o de 3"),
        (play(PlayKind.FREE_THROW, made=True), "n de m"),
        (play(PlayKind.FREE_THROW, made=True, free_throw=(3, 2)), "1, 2 o 3"),
        (play(PlayKind.REBOUND), "ofensivo o defensivo"),
        (play(PlayKind.FOUL, foul=FoulType.PERSONAL), "tipo de falta"),
        (foul(on=FoulOn.COACH, player=C), "entrenador o el banco, no"),
        (
            play(
                PlayKind.FOUL,
                player=None,
                foul=FoulType.UNSPORTSMANLIKE,
                foul_on=FoulOn.BENCH,
            ),
            "antideportiva",
        ),
        (play(PlayKind.SUBSTITUTION, player_in=A), "otro que entra"),
        (play(PlayKind.STARTERS, player=None, starters=(A, B, C)), "cinco"),
    ],
)
def test_check_play_rejects(facts: PlayFacts, message: str) -> None:
    with pytest.raises(PlayError, match=message):
        check_play(facts)


@pytest.mark.parametrize(
    "facts",
    [
        play(PlayKind.PERIOD_START, side=None, player=None),
        shot(made=True, value=3),
        play(PlayKind.FREE_THROW, made=False, free_throw=(2, 2)),
        play(PlayKind.REBOUND, player=None, rebound=ReboundType.DEFENSIVE),
        play(PlayKind.TURNOVER, player=None),
        foul(on=FoulOn.BENCH, player=None),
        play(PlayKind.SUBSTITUTION, player_in=B),
        play(
            PlayKind.STARTERS,
            player=None,
            starters=tuple(uuid.uuid4() for _ in range(5)),
        ),
        play(PlayKind.TIMEOUT, player=None),
    ],
)
def test_check_play_accepts(facts: PlayFacts) -> None:
    check_play(facts)


def test_links() -> None:
    made, missed = shot(made=True), shot(made=False)
    # La asistencia: a un tiro convertido de un compañero.
    check_link(play(PlayKind.ASSIST, player=B), made)
    for linked in (missed, shot(V, C, made=True), made):
        player = A if linked is made else B
        with pytest.raises(PlayError, match="compañero"):
            check_link(play(PlayKind.ASSIST, player=player), linked)
    # La tapa: a un tiro errado del rival.
    check_link(play(PlayKind.BLOCK, V, C), missed)
    with pytest.raises(PlayError, match="tapa"):
        check_link(play(PlayKind.BLOCK, H, B), missed)
    # El rebote: ofensivo si el tiro es propio, defensivo si es del rival.
    check_link(play(PlayKind.REBOUND, H, B, rebound=ReboundType.OFFENSIVE), missed)
    check_link(play(PlayKind.REBOUND, V, C, rebound=ReboundType.DEFENSIVE), missed)
    check_link(play(PlayKind.REBOUND, V, C, rebound=ReboundType.DEFENSIVE), None)
    with pytest.raises(PlayError, match="ofensivo"):
        check_link(play(PlayKind.REBOUND, V, C, rebound=ReboundType.OFFENSIVE), missed)
    with pytest.raises(PlayError, match="errado"):
        check_link(play(PlayKind.REBOUND, H, rebound=ReboundType.OFFENSIVE), made)
    # El robo: a una pérdida del rival.
    check_link(play(PlayKind.STEAL, V, C), play(PlayKind.TURNOVER))
    with pytest.raises(PlayError, match="robo"):
        check_link(play(PlayKind.STEAL, H, B), play(PlayKind.TURNOVER))
    # La falta recibida y el libre: a una falta del rival.
    check_link(play(PlayKind.FOUL_DRAWN), foul())
    with pytest.raises(PlayError, match="recibida"):
        check_link(play(PlayKind.FOUL_DRAWN), foul(on=FoulOn.BENCH, player=None))
    check_link(play(PlayKind.FREE_THROW, made=True, free_throw=(1, 1)), foul())
    with pytest.raises(PlayError, match="libre"):
        check_link(play(PlayKind.FREE_THROW, made=True, free_throw=(1, 1)), foul(H))
    # Las que necesitan vínculo y las que no lo llevan.
    with pytest.raises(PlayError, match="Falta la jugada"):
        check_link(play(PlayKind.ASSIST), None)
    with pytest.raises(PlayError, match="no se vincula"):
        check_link(shot(made=True), made)


@given(
    st.lists(
        st.tuples(
            st.sampled_from([H, V]), st.sampled_from([0, 1, 2, 3]), st.booleans()
        ),
        max_size=40,
    )
)
def test_points_are_the_made_shots(shots: list[tuple[Side, int, bool]]) -> None:
    """El marcador es la suma de los tiros convertidos (1 = libre)."""
    plays = []
    for side, value, made in shots:
        if value == 0:
            plays.append(play(PlayKind.TURNOVER, side, None))
        elif value == 1:
            plays.append(play(PlayKind.FREE_THROW, side, made=made, free_throw=(1, 1)))
        else:
            plays.append(shot(side, made=made, value=value))
    total = sum(points(p) for p in plays)
    assert total == sum(v for _, v, m in shots if m and v > 0)
