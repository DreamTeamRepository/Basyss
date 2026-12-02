"""Desempate del Apéndice D de FIBA (E4.4): D.1.2 (los cinco criterios) y D.1.3 (cada
vez que alguien queda ubicado, los que siguen empatados empiezan de nuevo entre ellos)."""

from hypothesis import given
from hypothesis import strategies as st

from app.domain.results import Outcome, Side, stored_result
from app.domain.ruleset import FIBA_RULESET
from app.domain.standings import Criterion, FinishedGame, Row, compute_standings


def g(home: str, away: str, hs: int, as_: int) -> FinishedGame[str]:
    return FinishedGame(home, away, stored_result(hs, as_, Outcome.PLAYED, None))


def table(slots: str, games: list[FinishedGame[str]]) -> list[Row[str]]:
    return compute_standings(list(slots), games, FIBA_RULESET)


def order(rows: list[Row[str]]) -> str:
    return "".join(str(r.slot) for r in rows)


def criteria(rows: list[Row[str]]) -> dict[str, Criterion]:
    return {str(r.slot): r.criterion for r in rows}


def test_two_teams_head_to_head() -> None:
    """B y C con los mismos puntos: B le ganó a C."""
    rows = table(
        "ABCD",
        [
            g("A", "B", 70, 60),
            g("B", "C", 61, 60),
            g("C", "D", 70, 60),
            g("A", "D", 70, 60),
        ],
    )
    assert order(rows) == "ABCD"
    assert criteria(rows) == {
        "A": Criterion.POINTS,
        "B": Criterion.HEAD_TO_HEAD_POINTS,
        "C": Criterion.HEAD_TO_HEAD_POINTS,
        "D": Criterion.POINTS,
    }


def test_three_way_circle_by_head_to_head_difference() -> None:
    """A le gana a B, B a C y C a A: los tres con los mismos puntos entre sí. Decide la
    diferencia en esos partidos (C +8, A +3, B -11)."""
    rows = table(
        "ABC",
        [g("A", "B", 70, 60), g("B", "C", 61, 60), g("C", "A", 80, 62)],
    )
    # Diferencias entre sí: A +10 -18 = -8; B -10 +1 = -9; C -1 +18 = +17.
    assert order(rows) == "CAB"
    assert set(criteria(rows).values()) == {Criterion.HEAD_TO_HEAD_DIFF}


def test_restart_with_the_teams_still_tied() -> None:
    """D.1.3: A, B, C y D empatados. Entre sí, A y B suman 5 y C y D 4: cada par queda
    empatado y empieza de nuevo solo entre ellos (A le ganó a B, C a D)."""
    games = [
        g("A", "B", 70, 60),
        g("A", "C", 70, 60),
        g("D", "A", 70, 60),
        g("B", "C", 70, 60),
        g("B", "D", 70, 60),
        g("C", "D", 70, 60),
        # E y F, para que los cuatro terminen con los mismos puntos.
        g("E", "A", 70, 60),
        g("E", "B", 70, 60),
        g("C", "F", 70, 60),
        g("D", "F", 70, 60),
    ]
    rows = table("ABCDEF", games)
    assert {r.points for r in rows if r.slot in "ABCD"} == {6}
    assert order(rows) == "ABCDEF"
    assert criteria(rows) == {
        "A": Criterion.HEAD_TO_HEAD_POINTS,
        "B": Criterion.HEAD_TO_HEAD_POINTS,
        "C": Criterion.HEAD_TO_HEAD_POINTS,
        "D": Criterion.HEAD_TO_HEAD_POINTS,
        "E": Criterion.POINTS,
        "F": Criterion.POINTS,
    }


def test_head_to_head_points_for() -> None:
    """Mismos puntos y diferencia entre sí: decide quién convirtió más entre sí."""
    rows = table(
        "ABC",
        [g("A", "B", 80, 70), g("B", "C", 80, 70), g("C", "A", 70, 60)],
    )
    # Entre sí: A +10 -10 = 0 con 140 a favor; B -10 +10 = 0 con 150; C 0 con 140.
    assert order(rows)[0] == "B"
    assert criteria(rows)["B"] == Criterion.HEAD_TO_HEAD_POINTS_FOR
    # A y C siguen empatados y empiezan de nuevo: C le ganó a A.
    assert order(rows) == "BCA"
    assert criteria(rows)["C"] == Criterion.HEAD_TO_HEAD_POINTS


def test_overall_difference_when_they_did_not_play_each_other() -> None:
    """Empatados que todavía no se enfrentaron: decide la diferencia general."""
    rows = table(
        "ABCD",
        [g("A", "C", 90, 60), g("B", "D", 70, 60)],
    )
    assert order(rows) == "ABDC"
    assert criteria(rows)["A"] == Criterion.DIFF
    assert criteria(rows)["B"] == Criterion.DIFF


def test_overall_points_for_then_draw() -> None:
    rows = table("ABCD", [g("A", "C", 90, 80), g("B", "D", 70, 60)])
    assert order(rows)[:2] == "AB"
    assert criteria(rows)["A"] == Criterion.POINTS_FOR
    # Nada separa: quedan en el orden de los cupos.
    empty = table("CAB", [])
    assert order(empty) == "CAB"
    assert set(criteria(empty).values()) == {Criterion.DRAW}


def test_forfeit_counts_as_20_to_0_between_them() -> None:
    wo = FinishedGame("A", "B", stored_result(0, 20, Outcome.FORFEIT, Side.HOME))
    rows = table("AB", [wo])
    assert order(rows) == "BA"
    assert criteria(rows) == {"B": Criterion.POINTS, "A": Criterion.POINTS}


@given(
    st.lists(
        st.tuples(
            st.sampled_from("ABCDEF"),
            st.sampled_from("ABCDEF"),
            st.integers(50, 60),
            st.integers(50, 60),
        ).filter(lambda t: t[0] != t[1] and t[2] != t[3]),
        max_size=25,
    )
)
def test_always_a_full_order_by_points(games: list[tuple[str, str, int, int]]) -> None:
    rows = table("ABCDEF", [g(*x) for x in games])
    assert sorted(order(rows)) == list("ABCDEF")
    assert [r.position for r in rows] == list(range(1, 7))
    points = [r.points for r in rows]
    assert points == sorted(points, reverse=True)
    for row in rows:
        unique = sum(1 for other in rows if other.points == row.points) == 1
        assert (row.criterion == Criterion.POINTS) == unique
