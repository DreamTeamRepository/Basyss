"""Fechas de alta y de baja en un plantel (dominio puro)."""

from datetime import date

import pytest

from app.domain.roster import (
    LEFT_BEFORE_JOINED,
    LEFT_IN_THE_FUTURE,
    MAX_ASSISTANT_COACHES,
    STAFF_WITHOUT_JERSEY,
    RosterRole,
    Stint,
    check_jersey_allowed,
    check_joined_before,
    check_roster_open,
    check_staff_room,
    check_stint,
    closes_with_playoffs,
    first_overlap,
    roster_closed,
    short_date,
)
from app.errors import ConflictError, UnprocessableError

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


# --- Altas hasta los playoffs -----------------------------------------------------------


def test_short_date() -> None:
    assert short_date(date(2026, 3, 7)) == "07/03"


@pytest.mark.parametrize(
    ("today", "closes_on", "closed"),
    [
        # Sin playoffs programados, las altas siguen abiertas.
        (JUNE_1, None, False),
        # Hasta el día anterior, abiertas.
        (MAY_10, MAY_20, False),
        (date(2026, 5, 19), MAY_20, False),
        # El mismo día del primer partido de playoffs, y después, cerradas.
        (MAY_20, MAY_20, True),
        (JUNE_1, MAY_20, True),
    ],
)
def test_roster_closed(today: date, closes_on: date | None, closed: bool) -> None:
    assert roster_closed(today, closes_on) is closed


def test_check_roster_open() -> None:
    check_roster_open(MAY_1, today=JUNE_1, closes_on=None)
    check_roster_open(MAY_1, today=MAY_10, closes_on=MAY_20)
    with pytest.raises(
        ConflictError, match="Las altas cerraron: la fase de playoffs empezó el 20/05"
    ):
        check_roster_open(MAY_1, today=MAY_20, closes_on=MAY_20)
    with pytest.raises(ConflictError, match="Las altas cerraron"):
        check_roster_open(MAY_1, today=JUNE_1, closes_on=MAY_20)
    # Con las altas abiertas, la fecha de alta tampoco puede caer en los playoffs.
    with pytest.raises(
        ConflictError,
        match="La fecha de alta tiene que ser anterior al 20/05, cuando empiezan",
    ):
        check_roster_open(MAY_20, today=MAY_10, closes_on=MAY_20)


def test_check_joined_before() -> None:
    check_joined_before(JUNE_1, None)
    check_joined_before(MAY_10, MAY_20)
    with pytest.raises(ConflictError):
        check_joined_before(JUNE_1, MAY_20)


# --- Cuerpo técnico (E3.16) ----------------------------------------------------------------


def test_roles() -> None:
    assert not RosterRole.PLAYER.is_staff
    assert RosterRole.HEAD_COACH.is_staff
    assert RosterRole.ASSISTANT_COACH.is_staff
    # Las altas de jugadores cierran con los playoffs; el cuerpo técnico, nunca.
    assert closes_with_playoffs(RosterRole.PLAYER)
    assert not closes_with_playoffs(RosterRole.HEAD_COACH)
    assert not closes_with_playoffs(RosterRole.ASSISTANT_COACH)


def test_only_players_wear_a_jersey() -> None:
    check_jersey_allowed(RosterRole.PLAYER, 7)
    check_jersey_allowed(RosterRole.HEAD_COACH, None)
    for role in (RosterRole.HEAD_COACH, RosterRole.ASSISTANT_COACH):
        with pytest.raises(UnprocessableError, match=STAFF_WITHOUT_JERSEY):
            check_jersey_allowed(role, 0)


def test_staff_room() -> None:
    head, assistant = RosterRole.HEAD_COACH, RosterRole.ASSISTANT_COACH
    # Un DT.
    check_staff_room(head, [])
    check_staff_room(head, [assistant, assistant])
    with pytest.raises(ConflictError, match="ya tiene DT"):
        check_staff_room(head, [head])
    with pytest.raises(ConflictError, match="un solo DT"):
        check_staff_room(head, [], adding=2)
    # Hasta dos asistentes.
    check_staff_room(assistant, [head, assistant])
    check_staff_room(assistant, [], adding=MAX_ASSISTANT_COACHES)
    with pytest.raises(ConflictError, match="da de baja a uno"):
        check_staff_room(assistant, [assistant, assistant])
    with pytest.raises(ConflictError, match="hasta 2 asistentes$"):
        check_staff_room(assistant, [], adding=3)
    # Los jugadores no tienen tope acá.
    check_staff_room(RosterRole.PLAYER, [], adding=40)
