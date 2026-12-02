"""Llave de un cuadro de eliminación."""

from collections.abc import Callable

import pytest

from app.domain.knockout import (
    THIRD_PLACE,
    FromMatchup,
    KnockoutBracket,
    MatchupResult,
    MatchupSpec,
    Reseeding,
    SeedSide,
    Side,
    bracket_order,
    build_knockout,
    if_needed,
    reseed_next_round,
    round_name,
    top_side_hosts,
)
from app.errors import DomainError

W, L = MatchupResult.WINNER, MatchupResult.LOSER
SIZES = [2, 3, 4, 5, 6, 8]
SIZES_WITH_THIRD = [4, 5, 6, 8]
BOTH = [Reseeding.FIXED, Reseeding.BEST_VS_WORST]

Pick = Callable[[int, int], int]


def s(seed: int) -> SeedSide:
    return SeedSide(seed)


def w(matchup: int) -> FromMatchup:
    return FromMatchup(matchup, W)


def lo(matchup: int) -> FromMatchup:
    return FromMatchup(matchup, L)


def sides(bracket: KnockoutBracket) -> list[tuple[str, list[tuple[Side | None, ...]]]]:
    """La llave resumida: nombre de cada ronda y los lados de sus cruces."""
    return [(r.name, [(m.home, m.away) for m in r.matchups]) for r in bracket.rounds]


def all_matchups(bracket: KnockoutBracket) -> list[MatchupSpec]:
    return [m for r in bracket.rounds for m in r.matchups]


def better(home: int, away: int) -> int:
    return min(home, away)


def simulate(bracket: KnockoutBracket, pick: Pick) -> dict[int, tuple[int, int]]:
    """Juega la llave: devuelve (ganador, perdedor) de cada cruce."""
    results: dict[int, tuple[int, int]] = {}
    alive = set(bracket.bye_seeds)

    def resolve(side: Side | None) -> int:
        if isinstance(side, SeedSide):
            return side.seed
        assert isinstance(side, FromMatchup)
        winner, loser = results[side.matchup]
        return winner if side.result == W else loser

    for rnd in bracket.rounds:
        pending = rnd.matchups[0].home is None
        pairs = reseed_next_round(sorted(alive)) if pending else None
        winners: set[int] = set()
        for i, m in enumerate(rnd.matchups):
            home, away = pairs[i] if pairs else (resolve(m.home), resolve(m.away))
            winner = pick(home, away)
            results[m.number] = (winner, away if winner == home else home)
            winners.add(winner)
        if rnd.name != THIRD_PLACE:
            alive = winners | (alive if rnd.number == 1 else set())
    return results


def test_bracket_order() -> None:
    assert bracket_order(1) == [1]
    assert bracket_order(2) == [1, 2]
    assert bracket_order(4) == [1, 4, 2, 3]
    assert bracket_order(8) == [1, 8, 4, 5, 2, 7, 3, 6]
    assert bracket_order(16) == [1, 16, 8, 9, 4, 13, 5, 12, 2, 15, 7, 10, 3, 14, 6, 11]


def test_round_names() -> None:
    assert [round_name(size) for size in (2, 4, 8, 16, 32, 64)] == [
        "Final",
        "Semifinal",
        "Cuartos de final",
        "Octavos de final",
        "16avos de final",
        "32avos de final",
    ]


@pytest.mark.parametrize("reseeding", BOTH)
def test_two_slots_play_the_final(reseeding: Reseeding) -> None:
    bracket = build_knockout(2, reseeding)
    assert sides(bracket) == [("Final", [(s(1), s(2))])]
    assert bracket.bye_seeds == ()


@pytest.mark.parametrize("reseeding", BOTH)
def test_three_slots_top_seed_waits_in_the_final(reseeding: Reseeding) -> None:
    bracket = build_knockout(3, reseeding)
    assert sides(bracket) == [
        ("Semifinal", [(s(2), s(3))]),
        ("Final", [(s(1), w(1))]),
    ]
    assert bracket.bye_seeds == (1,)


@pytest.mark.parametrize("reseeding", BOTH)
def test_four_slots_semis_one_four_and_two_three(reseeding: Reseeding) -> None:
    bracket = build_knockout(4, reseeding, third_place=True)
    assert sides(bracket) == [
        ("Semifinal", [(s(1), s(4)), (s(2), s(3))]),
        ("Final", [(w(1), w(2))]),
        ("Tercer puesto", [(lo(1), lo(2))]),
    ]
    assert [r.number for r in bracket.rounds] == [1, 2, 3]
    assert [m.number for m in all_matchups(bracket)] == [1, 2, 3, 4]


def test_four_slots_without_third_place() -> None:
    bracket = build_knockout(4)
    assert [r.name for r in bracket.rounds] == ["Semifinal", "Final"]
    assert bracket.third_place is False


def test_five_slots_fixed() -> None:
    bracket = build_knockout(5, third_place=True)
    assert sides(bracket) == [
        ("Cuartos de final", [(s(4), s(5))]),
        ("Semifinal", [(s(1), w(1)), (s(2), s(3))]),
        ("Final", [(w(2), w(3))]),
        ("Tercer puesto", [(lo(2), lo(3))]),
    ]
    assert bracket.bye_seeds == (1, 2, 3)


def test_six_slots_fixed() -> None:
    bracket = build_knockout(6)
    assert sides(bracket) == [
        ("Cuartos de final", [(s(4), s(5)), (s(3), s(6))]),
        ("Semifinal", [(s(1), w(1)), (s(2), w(2))]),
        ("Final", [(w(3), w(4))]),
    ]
    assert bracket.bye_seeds == (1, 2)


def test_eight_slots_fixed() -> None:
    bracket = build_knockout(8, third_place=True)
    assert sides(bracket) == [
        (
            "Cuartos de final",
            [(s(1), s(8)), (s(4), s(5)), (s(2), s(7)), (s(3), s(6))],
        ),
        ("Semifinal", [(w(1), w(2)), (w(3), w(4))]),
        ("Final", [(w(5), w(6))]),
        ("Tercer puesto", [(lo(5), lo(6))]),
    ]


def test_eight_slots_best_vs_worst_leaves_semis_pending() -> None:
    bracket = build_knockout(8, Reseeding.BEST_VS_WORST, third_place=True)
    assert sides(bracket) == [
        (
            "Cuartos de final",
            [(s(1), s(8)), (s(4), s(5)), (s(2), s(7)), (s(3), s(6))],
        ),
        ("Semifinal", [(None, None), (None, None)]),
        ("Final", [(w(5), w(6))]),
        ("Tercer puesto", [(lo(5), lo(6))]),
    ]


def test_six_slots_best_vs_worst() -> None:
    bracket = build_knockout(6, Reseeding.BEST_VS_WORST)
    assert sides(bracket) == [
        ("Cuartos de final", [(s(4), s(5)), (s(3), s(6))]),
        ("Semifinal", [(None, None), (None, None)]),
        ("Final", [(w(3), w(4))]),
    ]


def test_sixteen_slots_names() -> None:
    bracket = build_knockout(16)
    assert [r.name for r in bracket.rounds] == [
        "Octavos de final",
        "Cuartos de final",
        "Semifinal",
        "Final",
    ]
    assert [len(r.matchups) for r in bracket.rounds] == [8, 4, 2, 1]


@pytest.mark.parametrize("n", SIZES)
@pytest.mark.parametrize("reseeding", BOTH)
def test_first_round_is_the_same_for_both_reseedings(
    n: int, reseeding: Reseeding
) -> None:
    fixed = build_knockout(n).rounds[0]
    assert build_knockout(n, reseeding).rounds[0] == fixed


@pytest.mark.parametrize("n", SIZES)
@pytest.mark.parametrize("reseeding", BOTH)
def test_every_seed_enters_once_and_best_seeds_get_the_byes(
    n: int, reseeding: Reseeding
) -> None:
    bracket = build_knockout(n, reseeding)
    first = [
        side.seed
        for m in bracket.rounds[0].matchups
        for side in (m.home, m.away)
        if isinstance(side, SeedSide)
    ]
    second = [
        side.seed
        for r in bracket.rounds[1:]
        for m in r.matchups
        for side in (m.home, m.away)
        if isinstance(side, SeedSide)
    ]
    assert sorted(first + list(bracket.bye_seeds)) == list(range(1, n + 1))
    assert bracket.bye_seeds == tuple(range(1, len(bracket.bye_seeds) + 1))
    if reseeding == Reseeding.FIXED:
        assert sorted(second) == list(bracket.bye_seeds)


@pytest.mark.parametrize("n", SIZES)
@pytest.mark.parametrize("reseeding", BOTH)
@pytest.mark.parametrize("third_place", [False, True])
def test_references_point_to_earlier_matchups(
    n: int, reseeding: Reseeding, third_place: bool
) -> None:
    if third_place and n < 4:
        pytest.skip("Sin tercer puesto con menos de 4 cupos")
    bracket = build_knockout(n, reseeding, third_place)
    matchups = all_matchups(bracket)
    assert [m.number for m in matchups] == list(range(1, len(matchups) + 1))
    used: list[FromMatchup] = []
    for m in matchups:
        for side in (m.home, m.away):
            if isinstance(side, FromMatchup):
                assert side.matchup < m.number
                used.append(side)
    winners = [ref.matchup for ref in used if ref.result == W]
    assert len(winners) == len(set(winners))
    assert winners == sorted(winners)
    final = bracket.rounds[-2 if third_place else -1]
    assert final.name == "Final"
    assert len(final.matchups) == 1
    assert len(matchups) == n - 1 + int(third_place)


@pytest.mark.parametrize("n", SIZES)
@pytest.mark.parametrize("reseeding", BOTH)
def test_favourites_meet_in_the_final(n: int, reseeding: Reseeding) -> None:
    third_place = n >= 4
    bracket = build_knockout(n, reseeding, third_place)
    results = simulate(bracket, better)
    final = bracket.rounds[-2 if third_place else -1].matchups[0]
    assert results[final.number] == (1, 2)
    if third_place:
        third = bracket.rounds[-1].matchups[0]
        assert results[third.number] == (3, 4)


def test_fixed_keeps_the_bracket_after_an_upset() -> None:
    """Si el 8 le gana al 1, en reacomodo fijo enfrenta al ganador de 4-5."""
    bracket = build_knockout(8)
    results = simulate(bracket, lambda h, a: 8 if (h, a) == (1, 8) else min(h, a))
    semis = bracket.rounds[1].matchups
    assert results[semis[0].number] == (4, 8)
    assert results[semis[1].number] == (2, 3)


def test_best_vs_worst_reseeds_after_an_upset() -> None:
    """Si el 8 le gana al 1, con mejor contra peor el 2 enfrenta al 8 y el 3 al 4."""
    bracket = build_knockout(8, Reseeding.BEST_VS_WORST)
    results = simulate(bracket, lambda h, a: 8 if (h, a) == (1, 8) else min(h, a))
    semis = bracket.rounds[1].matchups
    assert results[semis[0].number] == (2, 8)
    assert results[semis[1].number] == (3, 4)


@pytest.mark.parametrize("best_of", [1, 3, 5, 7])
def test_series_best_of(best_of: int) -> None:
    bracket = build_knockout(4, third_place=True, best_of=best_of)
    assert bracket.best_of == best_of
    for m in all_matchups(bracket):
        assert m.best_of == best_of
        assert m.max_games == best_of
        assert m.wins_needed == best_of // 2 + 1


def test_best_of_three_needs_two_wins() -> None:
    matchup = build_knockout(2, best_of=3).rounds[0].matchups[0]
    assert (matchup.max_games, matchup.wins_needed) == (3, 2)


@pytest.mark.parametrize(
    ("n", "third_place", "best_of"),
    [
        (1, False, 1),
        (0, False, 1),
        (4, False, 0),
        (4, False, 2),
        (4, False, -1),
        (4, False, 9),
        (2, True, 1),
        (3, True, 1),
    ],
)
def test_rejects_invalid_parameters(n: int, third_place: bool, best_of: int) -> None:
    with pytest.raises(DomainError):
        build_knockout(n, third_place=third_place, best_of=best_of)


def test_reseed_next_round() -> None:
    assert reseed_next_round([1, 2, 3, 4]) == [(1, 4), (2, 3)]
    assert reseed_next_round([5, 2, 1, 3]) == [(1, 5), (2, 3)]
    assert reseed_next_round([8, 3]) == [(3, 8)]
    assert reseed_next_round((1, 2, 3, 4, 5, 6, 7, 8)) == [
        (1, 8),
        (2, 7),
        (3, 6),
        (4, 5),
    ]


@pytest.mark.parametrize("seeds", [[], [1], [1, 2, 3], [1, 1], [0, 2]])
def test_reseed_next_round_rejects_invalid_seeds(seeds: list[int]) -> None:
    with pytest.raises(DomainError):
        reseed_next_round(seeds)


def test_games_after_the_wins_needed_are_if_needed() -> None:
    assert not if_needed(1, 1)
    assert [if_needed(game, 3) for game in (1, 2, 3)] == [False, False, True]
    assert [if_needed(game, 5) for game in range(1, 6)] == [
        False,
        False,
        False,
        True,
        True,
    ]


def hosts(best_of: int) -> list[bool]:
    return [top_side_hosts(game, best_of) for game in range(1, best_of + 1)]


def test_the_better_placed_side_hosts_a_single_game() -> None:
    assert hosts(1) == [True]


def test_best_of_three_alternates_one_one_one() -> None:
    assert hosts(3) == [True, False, True]


def test_best_of_five_is_two_two_one() -> None:
    assert hosts(5) == [True, True, False, False, True]


def test_best_of_seven_is_two_two_one_one_one() -> None:
    assert hosts(7) == [True, True, False, False, True, False, True]


@pytest.mark.parametrize("best_of", [1, 3, 5, 7])
def test_the_top_side_hosts_the_majority_and_the_decider(best_of: int) -> None:
    home = hosts(best_of)
    assert sum(home) == best_of // 2 + 1
    assert home[0] and home[-1]


@pytest.mark.parametrize(
    ("game_number", "best_of"), [(0, 1), (2, 1), (4, 3), (8, 7), (1, 9), (1, 2)]
)
def test_top_side_hosts_rejects_invalid_games(game_number: int, best_of: int) -> None:
    with pytest.raises(DomainError):
        top_side_hosts(game_number, best_of)
