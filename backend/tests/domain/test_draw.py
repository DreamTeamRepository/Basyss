"""Sorteo de un orden."""

import random
from collections import Counter
from itertools import permutations

from app.domain import draw
from app.domain.draw import draw_order


def test_keeps_the_same_items() -> None:
    items = list(range(1, 11))
    drawn = draw_order(items)
    assert sorted(drawn) == items
    # No toca la lista original.
    assert items == list(range(1, 11))


def test_with_a_seed_the_order_is_fixed_and_different() -> None:
    items = list(range(1, 9))
    drawn = draw_order(items, random.Random(1))
    assert drawn == draw_order(items, random.Random(1))
    assert drawn != items


def test_uses_the_system_generator_by_default() -> None:
    assert isinstance(draw._system_random, random.SystemRandom)


def test_every_order_can_come_out() -> None:
    rng = random.Random(3)
    seen = Counter(tuple(draw_order("abc", rng)) for _ in range(600))
    assert set(seen) == set(permutations("abc"))


def test_empty_and_single() -> None:
    assert draw_order([]) == []
    assert draw_order(["a"]) == ["a"]
