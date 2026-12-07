"""Logros de una persona (E12.1): récord personal y primeros doble-doble y triple-doble.

Propiedades (ADR 0011): da lo mismo en cualquier orden de carga, cada récord supera de
verdad lo anterior (y no se escapa ninguno), y una corrección que baja el número saca el
logro."""

from datetime import datetime, timedelta
from random import Random

from hypothesis import given
from hypothesis import strategies as st

from app.domain.achievements import (
    DOUBLE_STATS,
    MIN_PREVIOUS_GAMES,
    RECORD_MINIMUM,
    RECORD_STATS,
    Achievement,
    AchievementKind,
    PersonGame,
    detect,
    stat_value,
    timeline,
)
from app.domain.box_score import StatLine

START = datetime(2026, 3, 1, 21, 0)


def points(n: int, **extra: int) -> StatLine:
    """Una línea con `n` puntos (dobles y un libre si es impar)."""
    return StatLine(
        two_made=n // 2,
        two_attempted=n // 2,
        free_made=n % 2,
        free_attempted=n % 2,
        **extra,
    )


def games(*lines: StatLine) -> list[PersonGame]:
    return [
        PersonGame(game=f"g{index}", played_at=START + timedelta(days=index), line=line)
        for index, line in enumerate(lines)
    ]


def records(found: list[Achievement], stat: str = "points") -> list[Achievement]:
    return [
        a for a in found if a.kind == AchievementKind.PERSONAL_RECORD and a.stat == stat
    ]


def test_record_needs_previous_games() -> None:
    # El primer partido fija la marca; con menos de tres anteriores no hay récord.
    assert records(detect(games(points(20), points(25), points(30)))) == []
    found = records(detect(games(points(20), points(12), points(14), points(31))))
    assert [(a.game, a.value, a.previous, a.previous_game) for a in found] == [
        ("g3", 31, 20, "g0")
    ]
    assert found[0].current


def test_a_tie_is_not_a_record() -> None:
    found = records(
        detect(games(points(10), points(8), points(9), points(22), points(22)))
    )
    assert [(a.game, a.value) for a in found] == [("g3", 22)]


def test_each_record_and_the_current_one() -> None:
    found = records(
        detect(
            games(points(10), points(8), points(9), points(22), points(15), points(31))
        )
    )
    assert [(a.game, a.value, a.previous, a.current) for a in found] == [
        ("g3", 22, 10, False),
        ("g5", 31, 22, True),
    ]


def test_record_minimum() -> None:
    # Superar la marca con dos asistencias no es noticia, pero la marca sube igual.
    found = detect(
        games(
            StatLine(assists=1),
            StatLine(),
            StatLine(),
            StatLine(assists=4),
            StatLine(assists=4),
            StatLine(assists=5),
        )
    )
    assert [(a.game, a.value, a.previous) for a in records(found, "assists")] == [
        ("g5", 5, 4)
    ]


def test_chronological_not_load_order() -> None:
    late = PersonGame(game="z", played_at=START + timedelta(days=30), line=points(40))
    early = games(points(10), points(8), points(9))
    found = records(detect([late, *early]))
    assert [(a.game, a.value) for a in found] == [("z", 40)]


def test_first_double_and_triple_double() -> None:
    found = detect(
        games(
            points(10, defensive_rebounds=9),
            points(12, defensive_rebounds=10),
            points(14, defensive_rebounds=11),
            points(10, defensive_rebounds=10, assists=10),
            points(20, defensive_rebounds=10, assists=10),
        )
    )
    doubles = [a for a in found if a.kind == AchievementKind.FIRST_DOUBLE_DOUBLE]
    triples = [a for a in found if a.kind == AchievementKind.FIRST_TRIPLE_DOUBLE]
    assert [(a.game, a.stats) for a in doubles] == [("g1", ("points", "rebounds"))]
    assert [(a.game, a.stats) for a in triples] == [
        ("g3", ("points", "rebounds", "assists"))
    ]


def test_first_game_triple_double_is_also_the_first_double_double() -> None:
    found = detect(games(StatLine(steals=10, blocks=10, assists=10)))
    assert [a.kind for a in found] == [
        AchievementKind.FIRST_DOUBLE_DOUBLE,
        AchievementKind.FIRST_TRIPLE_DOUBLE,
    ]
    assert detect([]) == []


# --- Propiedades ----------------------------------------------------------------------


@st.composite
def stat_lines(draw: st.DrawFn) -> StatLine:
    def shot(limit: int) -> tuple[int, int]:
        made = draw(st.integers(0, limit))
        return made, made + draw(st.integers(0, 4))

    two = shot(14)
    three = shot(5)
    free = shot(8)
    small = st.integers(0, 14)
    return StatLine(
        two_made=two[0],
        two_attempted=two[1],
        three_made=three[0],
        three_attempted=three[1],
        free_made=free[0],
        free_attempted=free[1],
        offensive_rebounds=draw(st.integers(0, 6)),
        defensive_rebounds=draw(small),
        assists=draw(small),
        steals=draw(small),
        blocks=draw(small),
        turnovers=draw(st.integers(0, 6)),
        fouls=draw(st.integers(0, 5)),
        fouls_drawn=draw(st.integers(0, 6)),
    )


@st.composite
def careers(draw: st.DrawFn) -> list[PersonGame]:
    """Los partidos de una persona: algunos a la misma hora (desempata la clave)."""
    count = draw(st.integers(0, 12))
    days = draw(st.lists(st.integers(0, 6), min_size=count, max_size=count))
    return [
        PersonGame(
            game=f"partido-{index}",
            played_at=START + timedelta(days=day),
            line=draw(stat_lines()),
        )
        for index, day in enumerate(days)
    ]


@given(careers(), st.randoms())
def test_same_achievements_in_any_load_order(
    career: list[PersonGame], random: Random
) -> None:
    shuffled = list(career)
    random.shuffle(shuffled)
    assert detect(shuffled) == detect(career)


@given(
    careers(),
    st.lists(st.tuples(st.integers(0, 11), stat_lines()), max_size=6),
    st.randoms(),
)
def test_rebuilding_after_corrections_is_the_same(
    career: list[PersonGame], corrections: list[tuple[int, StatLine]], random: Random
) -> None:
    """Cargar las planillas una por una en cualquier orden, con correcciones encima, da
    lo mismo que reconstruir desde cero con lo que quedó."""
    loads = list(career)
    random.shuffle(loads)
    for index, line in corrections:
        if career:
            original = career[index % len(career)]
            loads.append(PersonGame(original.game, original.played_at, line))
    loaded: dict[str, PersonGame] = {}
    for game in loads:
        loaded[str(game.game)] = game
    final = {g.game: loaded[str(g.game)] for g in career}
    assert detect(loaded.values()) == detect(final[g.game] for g in career)


@given(careers())
def test_every_record_beats_everything_before_and_none_is_missing(
    career: list[PersonGame],
) -> None:
    ordered = timeline(career)
    found = detect(career)
    for stat in RECORD_STATS:
        expected = []
        for index, game in enumerate(ordered):
            value = stat_value(game.line, stat)
            before = [stat_value(g.line, stat) for g in ordered[:index]]
            if (
                index >= MIN_PREVIOUS_GAMES
                and value > max(before)
                and value >= RECORD_MINIMUM[stat]
            ):
                expected.append((game.game, value, max(before)))
        got = records(found, stat)
        assert [(a.game, a.value, a.previous) for a in got] == expected
        assert [a.current for a in got] == [i == len(got) - 1 for i in range(len(got))]


@given(careers())
def test_first_doubles_are_the_earliest(career: list[PersonGame]) -> None:
    ordered = timeline(career)
    found = detect(career)
    for kind, count in (
        (AchievementKind.FIRST_DOUBLE_DOUBLE, 2),
        (AchievementKind.FIRST_TRIPLE_DOUBLE, 3),
    ):
        got = [a.game for a in found if a.kind == kind]
        qualifying = [
            g.game
            for g in ordered
            if sum(stat_value(g.line, s) >= 10 for s in DOUBLE_STATS) >= count
        ]
        assert got == qualifying[:1]


@given(careers(), st.data())
def test_a_correction_that_lowers_the_record_takes_it_away(
    career: list[PersonGame], data: st.DataObject
) -> None:
    found = [a for a in detect(career) if a.kind == AchievementKind.PERSONAL_RECORD]
    if not found:
        return
    record = data.draw(st.sampled_from(found))
    assert record.previous is not None
    # La planilla corregida deja ese número por debajo de la marca anterior.
    corrected = [
        PersonGame(g.game, g.played_at, StatLine()) if g.game == record.game else g
        for g in career
    ]
    assert not [
        a
        for a in detect(corrected)
        if a.kind == AchievementKind.PERSONAL_RECORD and a.game == record.game
    ]
