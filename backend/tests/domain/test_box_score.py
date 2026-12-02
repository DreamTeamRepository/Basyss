"""Planilla posterior (E6.2): validación de cada línea, puntos y aviso de la suma."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.box_score import StatLine, check_line, points_warning, team_points
from app.errors import DomainError


def test_points_and_rebounds() -> None:
    line = StatLine(
        two_made=5,
        two_attempted=9,
        three_made=2,
        three_attempted=6,
        free_made=3,
        free_attempted=4,
        offensive_rebounds=2,
        defensive_rebounds=5,
    )
    assert line.points == 10 + 6 + 3
    assert line.rebounds == 7
    check_line(line, 5)


def test_invalid_lines() -> None:
    with pytest.raises(DomainError, match="tiros de 2"):
        check_line(StatLine(two_made=3, two_attempted=2), 5)
    with pytest.raises(DomainError, match="libres"):
        check_line(StatLine(free_made=1), 5)
    with pytest.raises(DomainError, match="negativos"):
        check_line(StatLine(assists=-1), 5)
    with pytest.raises(DomainError, match="más de 5 faltas"):
        check_line(StatLine(fouls=6), 5)
    check_line(StatLine(fouls=6), 6)
    with pytest.raises(DomainError, match="minutos"):
        check_line(StatLine(minutes=71), 5)


def test_points_warning() -> None:
    lines = [
        StatLine(two_made=10, two_attempted=10),
        StatLine(free_made=1, free_attempted=1),
    ]
    assert team_points(lines) == 21
    assert points_warning("MKT", lines, 21) is None
    assert points_warning("MKT", lines, 23) == (
        "La planilla de MKT suma 21 puntos y el resultado dice 23"
    )
    assert points_warning("MKT", [], 23) is None
    assert points_warning("MKT", lines, None) is None


@given(st.integers(0, 20), st.integers(0, 20), st.integers(0, 20))
def test_points_always_from_the_shots(two: int, three: int, free: int) -> None:
    line = StatLine(
        two_made=two,
        two_attempted=two,
        three_made=three,
        three_attempted=three,
        free_made=free,
        free_attempted=free,
    )
    check_line(line, 5)
    assert line.points == 2 * two + 3 * three + free
