"""Ranking de jugadores (E13.3): ventana de 12 meses, mínimo de partidos y orden
estable (ADR 0011). Las reglas están en `app/domain/ranking.py`."""

from datetime import date, timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.domain.ranking import (
    MIN_GAMES,
    RankingLine,
    counts,
    rank,
    window_start,
)

TODAY = date(2026, 12, 9)


def line(
    person: str,
    game: int,
    efficiency: int,
    played_on: date = TODAY,
    where: str | None = None,
) -> RankingLine:
    return RankingLine(
        person=person,
        game=game,
        played_on=played_on,
        efficiency=efficiency,
        sort_name=person,
        where=where,
    )


def games(
    person: str, efficiencies: list[int], first_game: int = 0
) -> list[RankingLine]:
    return [
        line(person, first_game + n, value, TODAY - timedelta(days=n))
        for n, value in enumerate(efficiencies)
    ]


# --- Ventana --------------------------------------------------------------------------


def test_the_window_starts_the_day_after_twelve_months_ago() -> None:
    assert window_start(TODAY) == date(2025, 12, 10)
    assert counts(date(2025, 12, 10), TODAY)
    assert not counts(date(2025, 12, 9), TODAY)
    # Un partido con la fecha mal cargada (en el futuro) ya se jugó: cuenta.
    assert counts(TODAY + timedelta(days=3), TODAY)


def test_february_29() -> None:
    assert window_start(date(2028, 2, 29)) == date(2027, 3, 1)
    assert window_start(date(2027, 3, 1)) == date(2026, 3, 2)
    assert window_start(date(2026, 3, 31), months=1) == date(2026, 3, 1)


def test_a_game_from_thirteen_months_ago_does_not_count() -> None:
    old = line("Pérez Juan", 99, 50, date(2025, 11, 9))
    ranked = rank([*games("Pérez Juan", [10] * MIN_GAMES), old], TODAY)
    assert [(e.games, e.total_efficiency) for e in ranked] == [(MIN_GAMES, 50)]


def test_with_less_than_the_minimum_it_does_not_appear() -> None:
    ranked = rank(
        [*games("A", [30] * (MIN_GAMES - 1)), *games("B", [1] * MIN_GAMES, 100)],
        TODAY,
    )
    assert [e.person for e in ranked] == ["B"]


def test_the_old_game_does_not_reach_the_minimum() -> None:
    lines = [
        *games("A", [10] * (MIN_GAMES - 1)),
        line("A", 99, 10, window_start(TODAY) - timedelta(days=1)),
    ]
    assert rank(lines, TODAY) == []


# --- Orden y posiciones ---------------------------------------------------------------


def test_order_average_then_games_then_name() -> None:
    lines = [
        *games("Zapata Ana", [12] * 6, 0),
        *games("Álvarez Bea", [12] * 6, 100),
        *games("Gómez Ceci", [12] * 5, 200),
        *games("Díaz Dora", [20] * 5, 300),
    ]
    ranked = rank(lines, TODAY)
    # Díaz promedia más; entre los de 12, más partidos primero y después el apellido
    # (Álvarez va con la A, no después de la Z).
    assert [(e.position, e.person) for e in ranked] == [
        (1, "Díaz Dora"),
        (2, "Álvarez Bea"),
        (3, "Zapata Ana"),
        (4, "Gómez Ceci"),
    ]
    assert ranked[0].average == 20


def test_positions_are_not_shared() -> None:
    lines = [*games("A", [10] * 5, 0), *games("B", [10] * 5, 100)]
    assert [(e.position, e.person) for e in rank(lines, TODAY)] == [(1, "A"), (2, "B")]


def test_the_latest_game_says_where_they_play() -> None:
    lines = [
        line("A", n, 10, TODAY - timedelta(days=10 * n), where=f"equipo {n}")
        for n in range(5)
    ]
    assert rank(lines, TODAY)[0].latest == "equipo 0"


def test_two_lines_in_the_same_game_count_one_game() -> None:
    lines = [*games("A", [10] * 5), line("A", 0, 5)]
    [entry] = rank(lines, TODAY)
    assert (entry.games, entry.total_efficiency) == (5, 55)


# --- Propiedades ----------------------------------------------------------------------

people = st.sampled_from(["Ana", "Bea", "Ceci", "Dora", "Eva", "Flor"])
lines_strategy = st.lists(
    st.builds(
        RankingLine,
        person=people,
        game=st.integers(min_value=0, max_value=30),
        played_on=st.dates(
            min_value=TODAY - timedelta(days=500), max_value=TODAY + timedelta(days=5)
        ),
        efficiency=st.integers(min_value=-20, max_value=60),
        sort_name=st.just(""),
    ),
    max_size=80,
).map(
    # El nombre es de la persona, no de la línea.
    lambda found: [
        RankingLine(
            person=x.person,
            game=x.game,
            played_on=x.played_on,
            efficiency=x.efficiency,
            sort_name=f"{x.person} Apellido",
            where=(x.played_on, x.game),
        )
        for x in found
    ]
)


@given(lines=lines_strategy, data=st.data())
def test_the_order_does_not_depend_on_the_loading_order(
    lines: list[RankingLine], data: st.DataObject
) -> None:
    shuffled = data.draw(st.permutations(lines))
    assert rank(shuffled, TODAY) == rank(lines, TODAY)


@given(lines=lines_strategy)
def test_only_games_in_the_window_count(lines: list[RankingLine]) -> None:
    inside = [x for x in lines if x.played_on >= window_start(TODAY)]
    # Sacar los partidos viejos no cambia nada: no contaban.
    assert rank(lines, TODAY) == rank(inside, TODAY)
    for entry in rank(lines, TODAY):
        mine = {x.game for x in inside if x.person == entry.person}
        assert entry.games == len(mine) >= MIN_GAMES


@given(lines=lines_strategy)
def test_sorted_by_average_then_games(lines: list[RankingLine]) -> None:
    ranked = rank(lines, TODAY)
    assert [e.position for e in ranked] == list(range(1, len(ranked) + 1))
    for upper, lower in zip(ranked, ranked[1:], strict=False):
        assert (upper.average, upper.games) >= (lower.average, lower.games)
