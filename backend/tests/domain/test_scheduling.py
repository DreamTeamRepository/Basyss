"""Programación de partidos: horarios y avisos (dominio puro)."""

from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.domain.scheduling import (
    ARGENTINA,
    GAME_MARGIN_MINUTES,
    Conflict,
    ConflictKind,
    ScheduledGame,
    day_start,
    estimated_duration,
    find_conflicts,
    local_day,
    staggered_times,
    to_utc,
)
from app.errors import DomainError

FIBA = estimated_duration(4, 10)


def at(hour: int, minute: int = 0, day: int = 7) -> datetime:
    """Una hora de Argentina de marzo de 2026, en UTC."""
    return datetime(2026, 3, day, hour, minute, tzinfo=ARGENTINA).astimezone(UTC)


def game(id: str, start: datetime, **kwargs: object) -> ScheduledGame:
    return ScheduledGame(id=id, start=start, duration=FIBA, **kwargs)  # type: ignore[arg-type]


def test_estimated_duration() -> None:
    assert GAME_MARGIN_MINUTES == 45
    # FIBA: 4 × 10 + 45 = 85 minutos (entran partidos cada hora y media).
    assert FIBA == timedelta(minutes=85)
    assert estimated_duration(4, 8) == timedelta(minutes=77)
    assert estimated_duration(2, 20) == timedelta(minutes=85)
    # Con el margen del reglamento: la Liga Empresarial (4 × 8 + 25) entra en una hora.
    assert estimated_duration(4, 8, 25) == timedelta(minutes=57)


def test_argentina_time() -> None:
    # Sin zona: hora de Argentina (UTC−3, todo el año).
    assert to_utc(datetime(2026, 3, 7, 19, 0)) == datetime(
        2026, 3, 7, 22, 0, tzinfo=UTC
    )
    assert to_utc(datetime(2026, 7, 7, 19, 0)) == datetime(
        2026, 7, 7, 22, 0, tzinfo=UTC
    )
    # Con zona, se respeta.
    assert to_utc(datetime(2026, 3, 7, 22, 0, tzinfo=UTC)) == datetime(
        2026, 3, 7, 22, 0, tzinfo=UTC
    )
    # Las 22:30 de Argentina ya son el día siguiente en UTC, pero es el mismo día.
    late = at(22, 30)
    assert late.date() == date(2026, 3, 8)
    assert local_day(late) == date(2026, 3, 7)
    assert day_start(date(2026, 3, 7)) == datetime(2026, 3, 7, 3, 0, tzinfo=UTC)


def test_staggered_times() -> None:
    times = staggered_times(date(2026, 3, 7), time(19, 0), 90, 3)
    assert times == [at(19), at(20, 30), at(22)]
    assert all(t.tzinfo == UTC for t in times)
    # Sin intervalo, todos a la misma hora (canchas distintas del mismo club).
    assert staggered_times(date(2026, 3, 7), time(10, 0), 0, 2) == [at(10), at(10)]
    assert staggered_times(date(2026, 3, 7), time(10, 0), 60, 0) == []
    # Pasada la medianoche, sigue al otro día.
    assert staggered_times(date(2026, 3, 7), time(23, 0), 90, 2)[1] == at(0, 30, day=8)


@pytest.mark.parametrize("interval", [-1, 12 * 60 + 1])
def test_staggered_times_interval_range(interval: int) -> None:
    with pytest.raises(DomainError):
        staggered_times(date(2026, 3, 7), time(19, 0), interval, 3)


def test_overlap_is_strict() -> None:
    first = game("a", at(19))
    # Termina 20:25: el de las 20:30 no se pisa, el de las 20:00 sí.
    assert not first.overlaps(game("b", at(20, 30)))
    assert first.overlaps(game("b", at(20)))
    assert game("b", at(20)).overlaps(first)
    # Termina justo cuando empieza el otro: no se pisan.
    assert not first.overlaps(game("b", first.end))


def test_no_conflicts_in_a_regular_night() -> None:
    games = [
        game("a", at(19), venue_id="ssd", team_ids=frozenset({"mkt", "tyg"})),
        game("b", at(20, 30), venue_id="ssd", team_ids=frozenset({"rus", "am"})),
        game("c", at(22), venue_id="ssd", team_ids=frozenset({"msc", "bal"})),
    ]
    assert find_conflicts(games) == []


def test_venue_overlap_warns_both_games() -> None:
    games = [
        game("a", at(19), venue_id="ssd"),
        game("b", at(20), venue_id="ssd"),
        game("c", at(20), venue_id="otra"),
    ]
    assert find_conflicts(games) == [
        Conflict(ConflictKind.VENUE_OVERLAP, "a", "b", "ssd"),
        Conflict(ConflictKind.VENUE_OVERLAP, "b", "a", "ssd"),
    ]


def test_team_same_day_without_overlap() -> None:
    games = [
        game("a", at(10), team_ids=frozenset({"mkt", "tyg"})),
        game("b", at(22, 30), team_ids=frozenset({"mkt", "rus"})),
        # Otro día: no avisa.
        game("c", at(10, day=8), team_ids=frozenset({"mkt", "am"})),
    ]
    assert find_conflicts(games) == [
        Conflict(ConflictKind.TEAM_SAME_DAY, "a", "b", "mkt"),
        Conflict(ConflictKind.TEAM_SAME_DAY, "b", "a", "mkt"),
    ]


def test_referee_and_scorekeeper_overlap() -> None:
    games = [
        game(
            "a",
            at(19),
            referee_ids=frozenset({"juez", "otro"}),
            scorekeeper_id="ana",
        ),
        game("b", at(20), referee_ids=frozenset({"juez"}), scorekeeper_id="ana"),
        # Sin superponerse, el mismo árbitro y planillero no avisan.
        game("c", at(22), referee_ids=frozenset({"juez"}), scorekeeper_id="ana"),
    ]
    kinds = {
        (c.kind, c.game_id, c.other_id, c.subject_id) for c in find_conflicts(games)
    }
    assert kinds == {
        (ConflictKind.REFEREE_OVERLAP, "a", "b", "juez"),
        (ConflictKind.REFEREE_OVERLAP, "b", "a", "juez"),
        (ConflictKind.SCOREKEEPER_OVERLAP, "a", "b", "ana"),
        (ConflictKind.SCOREKEEPER_OVERLAP, "b", "a", "ana"),
    }


def test_games_without_venue_or_people_do_not_conflict() -> None:
    assert find_conflicts([game("a", at(19)), game("b", at(19))]) == []
