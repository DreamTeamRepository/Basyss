"""Propiedades del fixture todos contra todos para cualquier cantidad de equipos (ADR 0011).

Los tests de ejemplo cubren tamaños puntuales; acá Hypothesis prueba de 2 a 40 equipos.
"""

from collections import Counter
from itertools import combinations

from hypothesis import given
from hypothesis import strategies as st

from app.domain.round_robin import round_robin

teams = st.integers(min_value=2, max_value=40)
legs = st.sampled_from([1, 2])


@given(n=teams, legs=legs)
def test_every_pair_meets_exactly_once_per_leg(n: int, legs: int) -> None:
    rounds = round_robin(n, legs)
    everyone = {frozenset(p) for p in combinations(range(n), 2)}
    for leg in range(1, legs + 1):
        pairs = Counter(
            frozenset(game) for r in rounds if r.leg == leg for game in r.games
        )
        assert set(pairs) == everyone
        assert set(pairs.values()) == {1}


@given(n=teams, legs=legs)
def test_each_round_uses_every_team_once(n: int, legs: int) -> None:
    for r in round_robin(n, legs):
        slots = [slot for game in r.games for slot in game]
        if r.bye is not None:
            slots.append(r.bye)
        assert sorted(slots) == list(range(n))


@given(n=teams, legs=legs)
def test_one_bye_per_team_and_leg_only_when_odd(n: int, legs: int) -> None:
    rounds = round_robin(n, legs)
    for leg in range(1, legs + 1):
        byes = [r.bye for r in rounds if r.leg == leg]
        if n % 2 == 0:
            assert set(byes) == {None}
        else:
            assert sorted(b for b in byes if b is not None) == list(range(n))
            assert None not in byes


@given(n=teams, legs=legs)
def test_rounds_are_numbered_in_order(n: int, legs: int) -> None:
    rounds = round_robin(n, legs)
    assert [r.number for r in rounds] == list(range(1, len(rounds) + 1))
