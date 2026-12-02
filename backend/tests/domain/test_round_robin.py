"""Fixture todos contra todos (método del círculo)."""

from collections import Counter
from itertools import combinations

import pytest

from app.domain.round_robin import Pairing, RoundSpec, round_robin
from app.errors import DomainError

SIZES = [2, 3, 4, 5, 7, 8]


def leg_rounds(rounds: list[RoundSpec], leg: int) -> list[RoundSpec]:
    return [r for r in rounds if r.leg == leg]


@pytest.mark.parametrize("n", SIZES)
@pytest.mark.parametrize("legs", [1, 2])
def test_counts_of_rounds_and_games(n: int, legs: int) -> None:
    rounds = round_robin(n, legs)
    per_leg = n - 1 if n % 2 == 0 else n
    assert len(rounds) == per_leg * legs
    assert [r.number for r in rounds] == list(range(1, per_leg * legs + 1))
    assert rounds[0].name == "Fecha 1"
    assert rounds[-1].name == f"Fecha {len(rounds)}"
    assert all(len(r.games) == n // 2 for r in rounds)
    assert sum(len(r.games) for r in rounds) == n * (n - 1) // 2 * legs


@pytest.mark.parametrize("n", SIZES)
@pytest.mark.parametrize("legs", [1, 2])
def test_nobody_plays_twice_in_a_round(n: int, legs: int) -> None:
    for r in round_robin(n, legs):
        playing = [slot for game in r.games for slot in game]
        if r.bye is not None:
            playing.append(r.bye)
        assert sorted(playing) == list(range(n))


@pytest.mark.parametrize("n", SIZES)
@pytest.mark.parametrize("legs", [1, 2])
def test_every_pair_meets_once_per_leg(n: int, legs: int) -> None:
    rounds = round_robin(n, legs)
    for leg in range(1, legs + 1):
        pairs = Counter(
            frozenset(game) for r in leg_rounds(rounds, leg) for game in r.games
        )
        assert set(pairs) == {frozenset(p) for p in combinations(range(n), 2)}
        assert set(pairs.values()) == {1}


@pytest.mark.parametrize("n", SIZES)
@pytest.mark.parametrize("legs", [1, 2])
def test_byes(n: int, legs: int) -> None:
    rounds = round_robin(n, legs)
    for leg in range(1, legs + 1):
        byes = [r.bye for r in leg_rounds(rounds, leg)]
        if n % 2 == 0:
            assert byes == [None] * len(byes)
        else:
            assert sorted(b for b in byes if b is not None) == list(range(n))


@pytest.mark.parametrize("n", SIZES)
@pytest.mark.parametrize("legs", [1, 2])
def test_home_games_are_balanced_per_leg(n: int, legs: int) -> None:
    rounds = round_robin(n, legs)
    for leg in range(1, legs + 1):
        home = Counter(g.home for r in leg_rounds(rounds, leg) for g in r.games)
        away = Counter(g.away for r in leg_rounds(rounds, leg) for g in r.games)
        for slot in range(n):
            assert abs(home[slot] - away[slot]) <= 1
            if n % 2:
                assert home[slot] == away[slot] == (n - 1) // 2


@pytest.mark.parametrize("n", SIZES)
def test_home_alternates_with_minimum_breaks(n: int) -> None:
    """Sin contar las fechas libres, la localía se repite m-2 veces en total (el mínimo)."""
    sequences: dict[int, list[bool]] = {slot: [] for slot in range(n)}
    for r in round_robin(n):
        for g in r.games:
            sequences[g.home].append(True)
            sequences[g.away].append(False)
    breaks = sum(
        a == b for seq in sequences.values() for a, b in zip(seq, seq[1:], strict=False)
    )
    assert breaks == (n - 2 if n % 2 == 0 else 0)


@pytest.mark.parametrize("n", SIZES)
def test_second_leg_repeats_order_with_home_swapped(n: int) -> None:
    rounds = round_robin(n, 2)
    first, second = leg_rounds(rounds, 1), leg_rounds(rounds, 2)
    assert len(first) == len(second)
    for a, b in zip(first, second, strict=True):
        assert b.number == a.number + len(first)
        assert b.bye == a.bye
        assert b.games == tuple(Pairing(g.away, g.home) for g in a.games)


def test_is_deterministic() -> None:
    assert round_robin(7, 2) == round_robin(7, 2)


def test_examples() -> None:
    assert round_robin(2) == [RoundSpec(1, 1, (Pairing(0, 1),), None)]
    assert round_robin(3) == [
        RoundSpec(1, 1, (Pairing(1, 2),), 0),
        RoundSpec(2, 1, (Pairing(2, 0),), 1),
        RoundSpec(3, 1, (Pairing(0, 1),), 2),
    ]
    assert round_robin(4)[0] == RoundSpec(1, 1, (Pairing(0, 3), Pairing(1, 2)), None)


@pytest.mark.parametrize(("n", "legs"), [(1, 1), (0, 1), (4, 0), (4, 3)])
def test_rejects_invalid_parameters(n: int, legs: int) -> None:
    with pytest.raises(DomainError):
        round_robin(n, legs)
