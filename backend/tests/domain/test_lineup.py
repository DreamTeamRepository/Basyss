"""Alineación (E6.1): máximo del reglamento, titulares, capitán y camisetas."""

from datetime import date

import pytest

from app.domain.lineup import LineupEntry, check_lineup, is_active_on
from app.errors import DomainError


def lineup(n: int, starters: int = 5, captains: int = 1) -> list[LineupEntry]:
    return [
        LineupEntry(
            player=i, jersey_number=i, starter=i < starters, captain=i < captains
        )
        for i in range(n)
    ]


def test_valid() -> None:
    check_lineup(lineup(12), 12)
    check_lineup(lineup(5), 12)
    check_lineup(lineup(7, captains=0), 12)


def test_max_players_from_the_ruleset() -> None:
    with pytest.raises(DomainError, match="hasta 12"):
        check_lineup(lineup(13), 12)
    check_lineup(lineup(15), 15)


def test_five_starters() -> None:
    with pytest.raises(DomainError, match="5 titulares \\(hay 4\\)"):
        check_lineup(lineup(8, starters=4), 12)
    with pytest.raises(DomainError, match="hay 6"):
        check_lineup(lineup(8, starters=6), 12)


def test_one_captain_and_no_repeats() -> None:
    with pytest.raises(DomainError, match="un solo capitán"):
        check_lineup(lineup(8, captains=2), 12)
    repeated = [*lineup(6), LineupEntry(0, 40, False, False)]
    with pytest.raises(DomainError, match="jugador repetido"):
        check_lineup(repeated, 12)
    shirts = [*lineup(6), LineupEntry(99, 3, False, False)]
    with pytest.raises(DomainError, match="camiseta repetida"):
        check_lineup(shirts, 12)


def test_active_on() -> None:
    joined, left = date(2026, 3, 1), date(2026, 3, 20)
    assert is_active_on(joined, None, date(2026, 3, 1))
    assert not is_active_on(joined, None, date(2026, 2, 28))
    assert is_active_on(joined, left, date(2026, 3, 19))
    assert not is_active_on(joined, left, date(2026, 3, 20))
