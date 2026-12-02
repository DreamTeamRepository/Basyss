"""Tabla de posiciones (E4.3): columnas, puntos del reglamento y W.O."""

from hypothesis import given
from hypothesis import strategies as st

from app.domain.results import Outcome, Side, stored_result
from app.domain.ruleset import FIBA_RULESET, Ruleset
from app.domain.standings import FinishedGame, compute_standings


def game(home: str, away: str, hs: int, as_: int) -> FinishedGame[str]:
    return FinishedGame(home, away, stored_result(hs, as_, Outcome.PLAYED, None))


def test_columns_and_order() -> None:
    rows = compute_standings(
        ["A", "B", "C"],
        [game("A", "B", 70, 60), game("C", "A", 50, 55), game("B", "C", 61, 59)],
        FIBA_RULESET,
    )
    a, b, c = rows
    assert [r.slot for r in rows] == ["A", "B", "C"]
    assert (a.played, a.won, a.lost, a.points_for, a.points_against, a.points) == (
        2,
        2,
        0,
        125,
        110,
        4,
    )
    assert a.diff == 15
    assert (b.won, b.lost, b.points) == (1, 1, 3)
    assert (c.won, c.lost, c.points) == (0, 2, 2)
    assert [r.position for r in rows] == [1, 2, 3]


def test_no_games_keeps_the_seed_order() -> None:
    rows = compute_standings(["C", "A", "B"], [], FIBA_RULESET)
    assert [r.slot for r in rows] == ["C", "A", "B"]
    assert all(r.played == 0 and r.points == 0 for r in rows)


def test_forfeit_points_follow_the_ruleset() -> None:
    rules = Ruleset(points_win=3, points_loss=1, points_forfeit=0)
    wo = FinishedGame("A", "B", stored_result(20, 0, Outcome.FORFEIT, Side.AWAY))
    default = FinishedGame(
        "C", "A", stored_result(2, 0, Outcome.DEFAULT_LOSS, Side.AWAY)
    )
    rows = {r.slot: r for r in compute_standings(["A", "B", "C"], [wo, default], rules)}
    assert rows["A"].points == 3 + 1
    assert rows["B"].points == 0 and rows["B"].forfeits == 1
    assert rows["C"].points == 3


@given(
    st.lists(
        st.tuples(
            st.sampled_from("ABCDEF"),
            st.sampled_from("ABCDEF"),
            st.integers(0, 120),
            st.integers(0, 120),
        ).filter(lambda t: t[0] != t[1] and t[2] != t[3]),
        max_size=30,
    )
)
def test_totals_always_add_up(games: list[tuple[str, str, int, int]]) -> None:
    rows = compute_standings(list("ABCDEF"), [game(*g) for g in games], FIBA_RULESET)
    assert sum(r.played for r in rows) == 2 * len(games)
    assert sum(r.won for r in rows) == len(games) == sum(r.lost for r in rows)
    assert sum(r.diff for r in rows) == 0
    assert sum(r.points for r in rows) == 3 * len(games)
    assert [r.points for r in rows] == sorted((r.points for r in rows), reverse=True)
