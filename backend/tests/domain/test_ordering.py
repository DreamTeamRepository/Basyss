"""Clave fraccional del orden de juego (E7.2): entre dos claves siempre hay otra."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.ordering import OrderingError, key_between, play_order


def test_simple_keys() -> None:
    first = key_between(None, None)
    after = key_between(first, None)
    before = key_between(None, first)
    middle = key_between(before, first)
    assert before < middle < first < after
    with pytest.raises(OrderingError):
        key_between(after, first)
    with pytest.raises(OrderingError):
        key_between("a0", None)  # termina en el dígito más chico: no tiene "antes"


@given(st.lists(st.booleans(), min_size=1, max_size=60))
def test_always_room_between(choices: list[bool]) -> None:
    """Insertar siempre al final o siempre entre las dos últimas: nunca se queda sin
    lugar y el orden de texto es el de inserción."""
    keys = [key_between(None, None)]
    for between in choices:
        if between and len(keys) > 1:
            keys.insert(-1, key_between(keys[-2], keys[-1]))
        else:
            keys.append(key_between(keys[-1], None))
    assert keys == sorted(keys)
    assert len(set(keys)) == len(keys)


def test_play_order() -> None:
    plays = [(2, 600_000, "V"), (1, 10_000, "V"), (1, 600_000, "W"), (1, 600_000, "U")]
    assert sorted(plays, key=lambda p: play_order(*p)) == [
        (1, 600_000, "U"),
        (1, 600_000, "W"),
        (1, 10_000, "V"),
        (2, 600_000, "V"),
    ]
