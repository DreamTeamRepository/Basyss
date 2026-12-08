"""Resumen de temporada (E12.7): si terminó el torneo, el mejor partido y el torneo
anterior.

Propiedades (ADR 0011): el mejor partido y el torneo anterior dan lo mismo en cualquier
orden de carga; el anterior siempre terminó antes y es el último de los que terminaron
antes."""

from datetime import datetime, timedelta
from random import Random

from hypothesis import given
from hypothesis import strategies as st

from app.domain.box_score import StatLine
from app.domain.efficiency import efficiency
from app.domain.round_awards import RoundGame
from app.domain.season_summary import (
    PlayedTournament,
    SummaryGame,
    best_game,
    previous_tournament,
    tournament_finished,
)

START = datetime(2027, 3, 1, 21, 0)
DONE = RoundGame(game="a", finished=True)
PENDING = RoundGame(game="b", finished=False)


def test_the_tournament_needs_every_round_of_every_group() -> None:
    assert not tournament_finished([])
    # Una fase sin cuadros, o un cuadro sin fixture, no terminó.
    assert not tournament_finished([[]])
    assert not tournament_finished([[[[DONE]]], [[]]])
    # Una fecha con un partido sin terminar.
    assert not tournament_finished([[[[DONE], [DONE, PENDING]]]])
    # Los playoffs con su cuadro armado pero sin jugar.
    assert not tournament_finished([[[[DONE]]], [[[PENDING]]]])
    assert tournament_finished([[[[DONE], [DONE]]], [[[DONE]], [[DONE]]]])


def test_a_decided_series_does_not_wait_for_the_game_if_needed() -> None:
    final = [
        RoundGame(game="1", finished=True, matchup="m", winner="A", wins_needed=2),
        RoundGame(game="2", finished=True, matchup="m", winner="A", wins_needed=2),
        RoundGame(game="3", finished=False, matchup="m", wins_needed=2),
    ]
    assert tournament_finished([[[[DONE]]], [[final]]])


def game(name: str, day: int, points: int = 0, rebounds: int = 0) -> SummaryGame:
    return SummaryGame(
        game=name,
        played_at=START + timedelta(days=day),
        line=StatLine(
            two_made=points // 2,
            two_attempted=points // 2,
            free_made=points % 2,
            free_attempted=points % 2,
            defensive_rebounds=rebounds,
        ),
    )


def test_the_best_game_is_the_highest_efficiency() -> None:
    assert best_game([]) is None
    games = [game("a", 0, 20), game("b", 7, 14, rebounds=10), game("c", 14, 22)]
    best = best_game(games)
    assert best and best.game == "b"
    # Con la misma valoración, más puntos; con los mismos puntos, el más viejo.
    more_points = best_game([game("a", 0, 10, 4), game("b", 1, 12, 2)])
    assert more_points and more_points.game == "b"
    tied = best_game([game("late", 9, 15), game("early", 2, 15)])
    assert tied and tied.game == "early"


lines = st.lists(
    st.tuples(st.integers(0, 40), st.integers(0, 15), st.integers(0, 30)),
    min_size=1,
    max_size=12,
)


@given(lines, st.randoms())
def test_the_best_game_does_not_depend_on_the_order(
    values: list[tuple[int, int, int]], rnd: Random
) -> None:
    games = [game(f"g{i}", day, p, r) for i, (p, r, day) in enumerate(values)]
    shuffled = games[:]
    rnd.shuffle(shuffled)
    best = best_game(games)
    assert best == best_game(shuffled)
    assert best is not None
    assert efficiency(best.line) == max(efficiency(g.line) for g in games)


def played(name: str, day: int) -> PlayedTournament:
    return PlayedTournament(name, START + timedelta(days=day))


def test_the_previous_tournament_is_the_last_that_ended_before() -> None:
    current = played("clausura", 120)
    assert previous_tournament(current, []) is None
    assert previous_tournament(current, [current]) is None
    others = [played("apertura", 60), played("copa", 90), played("verano", 10)]
    assert previous_tournament(current, others) == "copa"
    # Uno que terminó después (se superpone con este) no es el anterior.
    assert previous_tournament(current, [*others, played("nocturno", 150)]) == "copa"
    assert previous_tournament(played("verano", 10), others) is None


@given(st.lists(st.integers(0, 200), max_size=10), st.integers(0, 200), st.randoms())
def test_the_previous_tournament_does_not_depend_on_the_order(
    days: list[int], current_day: int, rnd: Random
) -> None:
    current = played("este", current_day)
    others = [played(f"t{i}", day) for i, day in enumerate(days)]
    shuffled = others[:]
    rnd.shuffle(shuffled)
    found = previous_tournament(current, others)
    assert found == previous_tournament(current, shuffled)
    earlier = [t for t in others if t.last_played_at < current.last_played_at]
    if not earlier:
        assert found is None
    else:
        [chosen] = [t for t in others if t.tournament == found]
        assert chosen.last_played_at == max(t.last_played_at for t in earlier)
