"""MVP de la fecha y equipo ideal de la fecha (E12.3), y los premios como logros.

Propiedades (ADR 0011): el equipo ideal y la fecha completa dan lo mismo en cualquier
orden de carga; cada persona aparece una vez, con su mejor partido; el MVP de la fecha es
el mismo que daría el MVP de E6.4 entre las mejores líneas."""

from datetime import datetime, timedelta
from random import Random

from hypothesis import given
from hypothesis import strategies as st

from app.domain.achievements import AchievementKind, PersonGame, detect
from app.domain.box_score import StatLine
from app.domain.efficiency import Candidate, game_mvp, mvp_key
from app.domain.round_awards import (
    IDEAL_TEAM_SIZE,
    RoundGame,
    RoundLine,
    closest_game,
    ideal_team,
    round_complete,
)

START = datetime(2026, 3, 1, 21, 0)


def line(person: str, game: str, eff: int, points: int = 0, won: bool = False):
    return RoundLine(
        game=game,
        candidate=Candidate(
            player=person,
            sort_name=person,
            efficiency=eff,
            points=points,
            won=won,
        ),
    )


def test_the_round_needs_every_game() -> None:
    assert not round_complete([])
    assert not round_complete(
        [RoundGame(game="a", finished=True), RoundGame(game="b", finished=False)]
    )
    assert round_complete(
        [RoundGame(game="a", finished=True), RoundGame(game="b", finished=True)]
    )


def test_a_decided_series_does_not_wait_for_the_game_if_needed() -> None:
    series = [
        RoundGame(game="1", finished=True, matchup="m", winner="A", wins_needed=2),
        RoundGame(game="2", finished=True, matchup="m", winner="A", wins_needed=2),
        RoundGame(game="3", finished=False, matchup="m", wins_needed=2),
    ]
    assert round_complete(series)
    tied = [*series[:1], RoundGame("2", True, "m", "B", 2), series[2]]
    assert not round_complete(tied)
    # Otro cruce de la misma ronda que todavía se juega bloquea.
    assert not round_complete([*series, RoundGame("4", False, "n", None, 2)])


def test_tiebreak_is_the_mvp_one() -> None:
    team = ideal_team(
        [
            line("Zárate", "g1", 20, points=20, won=True),
            line("Acosta", "g1", 20, points=20, won=True),
            line("Benítez", "g1", 20, points=10, won=True),
            line("Aguirre", "g2", 20, points=20, won=False),
            line("Castro", "g2", 25),
            line("Díaz", "g2", 5),
        ]
    )
    assert [x.candidate.player for x in team] == [
        "Castro",
        "Acosta",
        "Zárate",
        "Benítez",
        "Aguirre",
    ]


def test_closest_game_skips_forfeits() -> None:
    games = [
        RoundGame("wo", True, played=False, home_score=20, away_score=0),
        RoundGame("a", True, home_score=80, away_score=70),
        RoundGame("b", True, home_score=60, away_score=58),
        RoundGame("c", True, home_score=90, away_score=88),
        RoundGame("d", False, home_score=None, away_score=None),
    ]
    # Empatados en diferencia, el de más puntos.
    assert closest_game(games) == "c"
    assert closest_game(games[:1]) is None


lines_strategy = st.lists(
    st.tuples(
        st.sampled_from("ABCDEFGH"),
        st.sampled_from(("g1", "g2", "g3")),
        st.integers(-5, 40),
        st.integers(0, 40),
        st.booleans(),
    ),
    max_size=24,
)


@given(lines_strategy, st.integers(0, 1000))
def test_ideal_team_in_any_order(raw, seed) -> None:
    lines = [line(p, g, e, pts, w) for p, g, e, pts, w in raw]
    shuffled = lines[:]
    Random(seed).shuffle(shuffled)
    team = ideal_team(lines)
    assert team == ideal_team(shuffled)
    people = [x.candidate.player for x in team]
    assert len(people) == len(set(people)) == min(IDEAL_TEAM_SIZE, len(set(people)))
    assert len(team) == min(IDEAL_TEAM_SIZE, len({x.candidate.player for x in lines}))
    # Cada uno con su mejor línea, y en el orden del MVP.
    for x in team:
        mine = [y for y in lines if y.candidate.player == x.candidate.player]
        assert mvp_key(x.candidate) == min(mvp_key(y.candidate) for y in mine)
    keys = [mvp_key(x.candidate) for x in team]
    assert keys == sorted(keys)
    if team:
        mvp = game_mvp([x.candidate for x in lines])
        assert mvp is not None and mvp_key(mvp) == mvp_key(team[0].candidate)


@given(
    st.lists(
        st.tuples(
            st.booleans(), st.sampled_from((None, "m", "n")), st.sampled_from("AB")
        ),
        max_size=8,
    ),
    st.integers(0, 1000),
)
def test_round_complete_in_any_order(raw, seed) -> None:
    games = [
        RoundGame(
            game=str(i),
            finished=finished,
            matchup=matchup,
            winner=winner if finished else None,
            wins_needed=2,
        )
        for i, (finished, matchup, winner) in enumerate(raw)
    ]
    shuffled = games[:]
    Random(seed).shuffle(shuffled)
    assert round_complete(games) == round_complete(shuffled)
    if all(g.finished for g in games):
        assert round_complete(games) == bool(games)


def test_awards_as_achievements_count_the_times() -> None:
    plain = StatLine()
    games = [
        PersonGame(
            game=f"g{i}",
            played_at=START + timedelta(days=i),
            line=plain,
            game_mvp=i != 1,
            round_mvp=i == 2,
            round_ideal_team=i in (0, 2),
        )
        for i in range(3)
    ]
    found = detect(reversed(games))
    summary = [(a.kind, a.game, a.value, a.current) for a in found]
    assert summary == [
        (AchievementKind.GAME_MVP, "g0", 1, False),
        (AchievementKind.ROUND_IDEAL_TEAM, "g0", 1, False),
        (AchievementKind.GAME_MVP, "g2", 2, True),
        (AchievementKind.ROUND_MVP, "g2", 1, True),
        (AchievementKind.ROUND_IDEAL_TEAM, "g2", 2, True),
    ]
