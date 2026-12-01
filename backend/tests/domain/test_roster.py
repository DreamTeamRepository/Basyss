"""Fechas de alta y de baja en un plantel (dominio puro)."""

from datetime import date

import pytest

from app.domain.roster import (
    LEFT_BEFORE_JOINED,
    LEFT_IN_THE_FUTURE,
    Stint,
    check_stint,
    first_overlap,
)
from app.errors import UnprocessableError

MAY_1 = date(2026, 5, 1)
MAY_10 = date(2026, 5, 10)
MAY_20 = date(2026, 5, 20)
JUNE_1 = date(2026, 6, 1)


def test_active_while_without_leaving_date() -> None:
    assert Stint(MAY_1).active
    assert not Stint(MAY_1, MAY_10).active


@pytest.mark.parametrize(
    ("one", "other", "overlaps"),
    [
        # Dos activos siempre se pisan.
        (Stint(MAY_1), Stint(JUNE_1), True),
        # Se va el 10 y entra en otro el 10: no se pisan.
        (Stint(MAY_1, MAY_10), Stint(MAY_10), False),
        (Stint(MAY_1, MAY_10), Stint(MAY_10, MAY_20), False),
        # Entra antes de irse.
        (Stint(MAY_1, MAY_20), Stint(MAY_10), True),
        (Stint(MAY_1, MAY_20), Stint(MAY_10, JUNE_1), True),
        # Uno dentro del otro.
        (Stint(MAY_1, JUNE_1), Stint(MAY_10, MAY_20), True),
        # Uno que terminó antes de que empiece el otro.
        (Stint(MAY_20, JUNE_1), Stint(MAY_1, MAY_10), False),
        # Un activo que empezó después de que el otro se fue.
        (Stint(MAY_20), Stint(MAY_1, MAY_10), False),
        # Un activo que empezó antes de que el otro se vaya.
        (Stint(MAY_1), Stint(MAY_10, MAY_20), True),
        # Un paso de cero días (alta y baja el mismo día) no se pisa con nada.
        (Stint(MAY_10, MAY_10), Stint(MAY_1), False),
    ],
)
def test_overlaps(one: Stint, other: Stint, overlaps: bool) -> None:
    assert one.overlaps(other) is overlaps
    assert other.overlaps(one) is overlaps


def test_check_stint() -> None:
    check_stint(Stint(MAY_1), today=MAY_1)
    check_stint(Stint(MAY_1, MAY_1), today=MAY_1)
    check_stint(Stint(MAY_1, MAY_10), today=MAY_20)
    with pytest.raises(UnprocessableError, match=LEFT_BEFORE_JOINED):
        check_stint(Stint(MAY_10, MAY_1), today=MAY_20)
    with pytest.raises(UnprocessableError, match=LEFT_IN_THE_FUTURE):
        check_stint(Stint(MAY_1, MAY_20), today=MAY_10)


def test_first_overlap() -> None:
    others = [("viejo", Stint(MAY_1, MAY_10)), ("actual", Stint(MAY_20))]
    assert first_overlap(Stint(MAY_10, MAY_20), others) is None
    assert first_overlap(Stint(MAY_10), others) == "actual"
    assert first_overlap(Stint(MAY_1, MAY_20), others) == "viejo"
    assert first_overlap(Stint(MAY_1), []) is None
