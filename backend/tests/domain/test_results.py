"""Resultado de un partido (E4.2): jugado, parciales, W.O., derrota por default y puntos
de la tabla, con los casos de FIBA y propiedades para cualquier marcador."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.results import (
    Outcome,
    Result,
    Side,
    build_result,
    classification_points,
)
from app.domain.ruleset import FIBA_RULESET, Ruleset
from app.errors import DomainError

H, A = Side.HOME, Side.AWAY


def played(
    home: int | None, away: int | None, periods: list[tuple[int, int]] | None = None
) -> Result:
    return build_result(
        outcome=Outcome.PLAYED,
        home_score=home,
        away_score=away,
        periods=periods,
        loser=None,
        ruleset=FIBA_RULESET,
    )


def test_played() -> None:
    result = build_result(
        outcome=Outcome.PLAYED,
        home_score=78,
        away_score=71,
        periods=[(20, 18), (19, 17), (20, 20), (19, 16)],
        loser=None,
        ruleset=FIBA_RULESET,
    )
    assert (result.home_score, result.away_score) == (78, 71)
    assert result.winner == H and result.loser == A
    assert result.periods == ((20, 18), (19, 17), (20, 20), (19, 16))


def test_no_ties_and_no_negatives() -> None:
    with pytest.raises(DomainError, match="no hay empate"):
        played(70, 70)
    with pytest.raises(DomainError, match="negativos"):
        played(-1, 3)
    with pytest.raises(DomainError, match="Cargá los tantos"):
        played(None, 3)
    with pytest.raises(DomainError, match="no lleva equipo perdedor"):
        build_result(
            outcome=Outcome.PLAYED,
            home_score=70,
            away_score=60,
            periods=None,
            loser=A,
            ruleset=FIBA_RULESET,
        )


def test_periods() -> None:
    with pytest.raises(DomainError, match="no suman"):
        played(78, 71, [(20, 18), (19, 17), (20, 20), (18, 16)])
    with pytest.raises(DomainError, match="Faltan parciales"):
        played(39, 35, [(20, 18), (19, 17)])
    with pytest.raises(DomainError, match="negativo"):
        played(10, 5, [(11, 5), (-1, 0), (0, 0), (0, 0)])
    # Un suplementario: el tiempo regular terminó empatado.
    result = played(85, 80, [(20, 20), (20, 20), (20, 20), (10, 10), (15, 10)])
    assert result.winner == H
    # Dos suplementarios: el primero también terminó empatado.
    played(90, 87, [(20, 20)] * 4 + [(5, 5), (5, 2)])
    with pytest.raises(DomainError, match="suplementario de más"):
        played(85, 75, [(20, 20), (20, 20), (20, 20), (10, 5), (15, 10)])
    with pytest.raises(DomainError, match="suplementario de más"):
        played(92, 87, [(20, 20)] * 4 + [(7, 5), (5, 2)])


def test_periods_follow_the_ruleset() -> None:
    six = Ruleset(period_count=6)
    result = build_result(
        outcome=Outcome.PLAYED,
        home_score=60,
        away_score=54,
        periods=[(10, 9)] * 6,
        loser=None,
        ruleset=six,
    )
    assert len(result.periods or ()) == 6


def test_forfeit_is_20_to_0() -> None:
    result = build_result(
        outcome=Outcome.FORFEIT,
        home_score=None,
        away_score=None,
        periods=None,
        loser=H,
        ruleset=FIBA_RULESET,
    )
    assert (result.home_score, result.away_score) == (0, 20)
    assert result.winner == A and result.periods is None
    # Lo que se mande como marcador no cuenta.
    other = build_result(
        outcome=Outcome.FORFEIT,
        home_score=50,
        away_score=10,
        periods=None,
        loser=A,
        ruleset=FIBA_RULESET,
    )
    assert (other.home_score, other.away_score) == (20, 0)
    with pytest.raises(DomainError, match="perdió por W.O."):
        build_result(
            outcome=Outcome.FORFEIT,
            home_score=None,
            away_score=None,
            periods=None,
            loser=None,
            ruleset=FIBA_RULESET,
        )
    with pytest.raises(DomainError, match="no lleva parciales"):
        build_result(
            outcome=Outcome.FORFEIT,
            home_score=None,
            away_score=None,
            periods=[(0, 20), (0, 0), (0, 0), (0, 0)],
            loser=H,
            ruleset=FIBA_RULESET,
        )


def default_loss(home: int, away: int, loser: Side) -> Result:
    return build_result(
        outcome=Outcome.DEFAULT_LOSS,
        home_score=home,
        away_score=away,
        periods=None,
        loser=loser,
        ruleset=FIBA_RULESET,
    )


def test_default_keeps_the_score_if_the_winner_was_ahead() -> None:
    result = default_loss(48, 30, A)
    assert (result.home_score, result.away_score, result.winner) == (48, 30, H)


def test_default_is_2_to_0_otherwise() -> None:
    """FIBA art. 21: si el ganador no iba arriba, 2 a 0."""
    result = default_loss(48, 30, H)
    assert (result.home_score, result.away_score, result.winner) == (0, 2, A)
    tied = default_loss(30, 30, A)
    assert (tied.home_score, tied.away_score) == (2, 0)
    with pytest.raises(DomainError, match="perdió por default"):
        build_result(
            outcome=Outcome.DEFAULT_LOSS,
            home_score=10,
            away_score=0,
            periods=None,
            loser=None,
            ruleset=FIBA_RULESET,
        )


def test_classification_points() -> None:
    rules = Ruleset(points_win=3, points_loss=1, points_forfeit=0)
    win = played(70, 60)
    assert classification_points(win, H, rules) == 3
    assert classification_points(win, A, rules) == 1
    wo = build_result(
        outcome=Outcome.FORFEIT,
        home_score=None,
        away_score=None,
        periods=None,
        loser=A,
        ruleset=rules,
    )
    assert classification_points(wo, H, rules) == 3
    assert classification_points(wo, A, rules) == 0
    # La derrota por default suma como cualquier derrota.
    default = default_loss(40, 20, A)
    assert classification_points(default, A, rules) == 1


# --- Propiedades ----------------------------------------------------------------------

period = st.tuples(st.integers(0, 40), st.integers(0, 40))


@given(st.lists(period, min_size=4, max_size=4))
def test_any_untied_regulation_game_is_valid(periods: list[tuple[int, int]]) -> None:
    home, away = sum(h for h, _ in periods), sum(a for _, a in periods)
    if home == away:
        with pytest.raises(DomainError):
            played(home, away, periods)
        return
    result = played(home, away, periods)
    assert result.winner == (H if home > away else A)
    assert result.loser != result.winner


@given(st.integers(0, 150), st.integers(0, 150), st.sampled_from([H, A]))
def test_default_loss_always_has_the_winner_ahead(
    home: int, away: int, loser: Side
) -> None:
    result = default_loss(home, away, loser)
    scores = {H: result.home_score, A: result.away_score}
    assert result.winner != loser
    assert scores[result.winner] > scores[loser]
    loaded = {H: home, A: away}
    if loaded[result.winner] > loaded[loser]:
        assert scores == loaded
    else:
        assert (scores[result.winner], scores[loser]) == (2, 0)
