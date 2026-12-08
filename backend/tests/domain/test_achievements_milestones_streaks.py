"""Logros de una persona (E12.2): hitos de puntos de la carrera y rachas de partidos
seguidos con 10 puntos o más.

Propiedades (ADR 0011): el hito cae en el partido exacto en que se cruza el número, la
racha se corta con un partido de menos de 10, y da lo mismo en cualquier orden de carga."""

from datetime import timedelta
from random import Random

from hypothesis import given
from hypothesis import strategies as st

from app.domain.achievements import (
    POINTS_MILESTONES,
    STREAK_MINIMUM,
    STREAK_POINTS,
    Achievement,
    AchievementKind,
    PersonGame,
    detect,
    timeline,
)
from tests.domain.test_achievements import START, games, points


def milestones(found: list[Achievement]) -> list[tuple[object, int | None, int | None]]:
    return [
        (a.game, a.value, a.previous)
        for a in found
        if a.kind == AchievementKind.POINTS_MILESTONE
    ]


def streaks(found: list[Achievement]) -> list[tuple[object, int | None, bool, bool]]:
    return [
        (a.game, a.value, a.current, a.best)
        for a in found
        if a.kind == AchievementKind.SCORING_STREAK
    ]


def test_milestone_in_the_game_that_crosses_it() -> None:
    found = detect(games(points(40), points(59), points(1), points(30)))
    # 40, 99, 100 (llega justo), 130.
    assert milestones(found) == [("g2", 100, 99)]


def test_one_game_can_cross_two_milestones() -> None:
    found = detect(games(points(90), points(170), points(240), points(500)))
    # 90, 260 (100 y 250), 500 (500 justo), 1000 (1.000 justo).
    assert milestones(found) == [
        ("g1", 100, 90),
        ("g1", 250, 90),
        ("g2", 500, 260),
        ("g3", 1000, 500),
    ]


def test_streak_from_the_third_game_and_cut_by_less_than_ten() -> None:
    found = detect(
        games(
            points(10),
            points(12),
            points(15),  # tercero seguido: racha de 3
            points(20),  # 4
            points(9),  # la corta
            points(11),
            points(14),
        )
    )
    assert streaks(found) == [("g2", 3, False, False), ("g3", 4, False, True)]


def test_current_streak_and_the_best_one() -> None:
    found = detect(
        games(
            *(points(10) for _ in range(3)),
            points(0),
            *(points(18) for _ in range(3)),
        )
    )
    # Dos rachas de 3: la mejor es la primera (empatar no es superar); la segunda
    # sigue vigente.
    assert streaks(found) == [
        ("g2", 3, False, True),
        ("g6", 3, True, False),
    ]
    found = detect(games(*(points(12) for _ in range(5))))
    assert streaks(found)[-1] == ("g4", 5, True, True)
    assert detect(games(points(30), points(30))) == []


def test_chronological_across_load_order() -> None:
    late = PersonGame(game="z", played_at=START + timedelta(days=30), line=points(4))
    found = detect([late, *games(points(10), points(10), points(10))])
    # El partido de menos de 10 se jugó después: la racha de 3 ya no está vigente.
    assert streaks(found) == [("g2", 3, False, True)]


# --- Propiedades ----------------------------------------------------------------------


@st.composite
def scoring_careers(draw: st.DrawFn) -> list[PersonGame]:
    """Carreras largas de goleadores (para llegar a los 1.000), con partidos a la misma
    hora (desempata la clave) y muchos cerca de los 10 puntos."""
    count = draw(st.integers(0, 45))
    return [
        PersonGame(
            game=f"partido-{index}",
            played_at=START + timedelta(days=draw(st.integers(0, 30))),
            line=points(draw(st.one_of(st.integers(0, 60), st.integers(8, 12)))),
        )
        for index in range(count)
    ]


@given(scoring_careers(), st.randoms())
def test_same_in_any_load_order(career: list[PersonGame], random: Random) -> None:
    shuffled = list(career)
    random.shuffle(shuffled)
    assert detect(shuffled) == detect(career)


@given(scoring_careers())
def test_each_milestone_in_the_exact_game(career: list[PersonGame]) -> None:
    ordered = timeline(career)
    expected = []
    for milestone in POINTS_MILESTONES:
        for index, game in enumerate(ordered):
            before = sum(g.line.points for g in ordered[:index])
            if before < milestone <= before + game.line.points:
                expected.append((game.game, milestone, before))
                break
    found = milestones(detect(career))
    assert sorted(found, key=lambda m: (str(m[0]), m[1])) == sorted(
        expected, key=lambda m: (str(m[0]), m[1])
    )
    # Y en el orden de los partidos.
    position = {g.game: i for i, g in enumerate(ordered)}
    assert found == sorted(found, key=lambda m: (position[m[0]], m[1]))


@given(scoring_careers())
def test_streaks_match_a_count_from_scratch(career: list[PersonGame]) -> None:
    ordered = timeline(career)
    expected = []
    for index, game in enumerate(ordered):
        # El largo: los partidos seguidos hasta este (inclusive) con 10 o más.
        length = 0
        for previous in reversed(ordered[: index + 1]):
            if previous.line.points < STREAK_POINTS:
                break
            length += 1
        if length >= STREAK_MINIMUM:
            expected.append((game.game, length))
    got = streaks(detect(career))
    assert [(g, v) for g, v, _, _ in got] == expected
    # Un partido de menos de 10 nunca es parte de una racha, y el siguiente que suma
    # vuelve a empezar desde uno.
    low = {g.game for g in ordered if g.line.points < STREAK_POINTS}
    assert not low & {g for g, *_ in got}
    # Vigente: solo el último partido, si es parte de una racha.
    current = [g for g, _, is_current, _ in got if is_current]
    assert current == (
        [ordered[-1].game] if got and got[-1][0] == ordered[-1].game else []
    )
    # La mejor: una sola, la primera con el largo más grande.
    best = [(g, v) for g, v, _, is_best in got if is_best]
    if got:
        top = max(v for _, v, _, _ in got if v is not None)
        assert best == [next((g, v) for g, v, _, _ in got if v == top)]
    else:
        assert best == []
