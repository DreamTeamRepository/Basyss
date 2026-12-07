"""MVP del público (E12.6): cierre, candidatos y ganador.

Propiedad (ADR 0011): el ganador no depende del orden en que llegan los jugadores ni los
votos."""

from datetime import UTC, datetime, timedelta
from random import Random

from hypothesis import given
from hypothesis import strategies as st

from app.domain.achievements import AchievementKind, PersonGame, detect
from app.domain.box_score import StatLine
from app.domain.public_mvp import (
    MAX_OPEN_DELAY,
    Player,
    can_open,
    closes_at,
    ranked,
    winner,
)


def test_closes_next_day_at_noon_in_argentina() -> None:
    # Sábado 21:30 de Argentina (00:30 UTC del domingo): cierra el domingo a las 12:00.
    opened = datetime(2026, 3, 8, 0, 30, tzinfo=UTC)
    assert closes_at(opened) == datetime(2026, 3, 8, 15, 0, tzinfo=UTC)
    # Domingo 00:30 de Argentina: cierra el lunes.
    opened = datetime(2026, 3, 8, 3, 30, tzinfo=UTC)
    assert closes_at(opened) == datetime(2026, 3, 9, 15, 0, tzinfo=UTC)


def test_old_games_do_not_open() -> None:
    now = datetime(2026, 3, 20, tzinfo=UTC)
    assert can_open(now - MAX_OPEN_DELAY, now)
    assert not can_open(now - MAX_OPEN_DELAY - timedelta(minutes=1), now)
    assert can_open(now + timedelta(days=3), now)


def test_ranking_and_tiebreaks() -> None:
    a = Player("a", "Ferreyra Lucas", efficiency=20, points=10)
    b = Player("b", "Barrera Nicolás", efficiency=20, points=12)
    c = Player("c", "Acosta Juan", efficiency=20, points=12)
    d = Player("d", "Ortiz Franco", efficiency=25, points=4)
    assert [p.player for p in ranked([a, b, c, d])] == ["d", "c", "b", "a"]
    # Más votos gana; empatados, la valoración, los puntos y el orden alfabético.
    assert winner([a, b, c, d], {"a": 3, "d": 1}) == (a, 3)
    assert winner([a, b, c, d], {"a": 2, "d": 2}) == (d, 2)
    assert winner([a, b, c, d], {"a": 2, "b": 2}) == (b, 2)
    assert winner([a, b, c, d], {"b": 2, "c": 2}) == (c, 2)
    # Sin votos, o votos a alguien que ya no está en la planilla: sin ganador.
    assert winner([a, b], {}) is None
    assert winner([a, b], {"z": 5}) is None


players = st.lists(
    st.builds(
        Player,
        player=st.integers(0, 20),
        sort_name=st.sampled_from(["Acosta", "Barrera", "Ortiz"]),
        efficiency=st.integers(-5, 40),
        points=st.integers(0, 40),
    ),
    unique_by=lambda p: p.player,
    max_size=12,
)


@given(players, st.dictionaries(st.integers(0, 20), st.integers(0, 30)), st.randoms())
def test_winner_does_not_depend_on_order(
    roster: list[Player], votes: dict[int, int], rnd: Random
) -> None:
    shuffled = list(roster)
    rnd.shuffle(shuffled)
    reordered = dict(sorted(votes.items(), key=lambda _: rnd.random()))
    assert winner(roster, votes) == winner(shuffled, reordered)
    assert ranked(roster) == ranked(shuffled)
    won = winner(roster, votes)
    if won:
        assert won[1] == max(votes.get(p.player, 0) for p in roster)


def test_public_mvp_is_an_achievement() -> None:
    line = StatLine(two_made=1, two_attempted=1)
    start = datetime(2026, 3, 1, tzinfo=UTC)
    found = detect(
        [
            PersonGame("g2", start + timedelta(days=7), line, public_mvp_votes=12),
            PersonGame("g1", start, line),
        ]
    )
    assert [(a.kind, a.game, a.value) for a in found] == [
        (AchievementKind.PUBLIC_MVP, "g2", 12)
    ]
