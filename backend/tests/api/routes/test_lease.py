"""La carga del partido y el reloj de juego (E7.3), con las reglas del modelo TLA+: un
segundo dispositivo sin la carga no carga; una jugada con un permiso viejo se acepta y
se marca; la carga vence y se pasa."""

import uuid
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.domain.lease import Grant, LeaseCheck, can_acquire, check, current
from app.models import OrgRole, ScoringLease
from app.models.common import get_datetime_utc
from tests.api.routes.test_lineups import Alineacion
from tests.api.routes.test_plays import live, shot
from tests.utils.liga import Liga
from tests.utils.organization import Member, create_member


def uuid7_at(at: datetime) -> uuid.UUID:
    """Un UUIDv7 con la hora `at` (la del dispositivo al cargar la jugada)."""
    ms = int(at.timestamp() * 1000)
    rand = uuid.uuid4().int & ((1 << 74) - 1)
    value = (
        (ms << 80)
        | (0x7 << 76)
        | ((rand >> 62) << 64)
        | (0b10 << 62)
        | (rand & ((1 << 62) - 1))
    )
    return uuid.UUID(int=value)


class Mesa:
    def __init__(self, client: TestClient, db: Session) -> None:
        self.a = a = Alineacion(client, db)
        self.db = db
        live(a)
        self.scorekeeper = create_member(
            db, client, a.liga.organization, OrgRole.SCOREKEEPER
        )
        a.liga.ok(
            "patch",
            a.liga.t(f"games/{a.game['id']}"),
            {"scorekeeper_user_id": str(self.scorekeeper.user.id)},
        )

    def url(self, what: str) -> str:
        return self.a.liga.t(f"games/{self.a.game['id']}/{what}")

    def lease(self, device: str, member: Member | None = None, **extra: Any) -> Any:
        return self.a.liga.call(
            "post",
            self.url("lease"),
            {"device_id": device, **extra},
            member=member or self.scorekeeper,
        )

    def play(
        self,
        device: str | None,
        epoch: int | None,
        member: Member | None = None,
        at: datetime | None = None,
    ) -> Any:
        body = {**shot(self.a, made=True), "device_id": device, "lease_epoch": epoch}
        if at is not None:
            body["id"] = str(uuid7_at(at))
        return self.a.liga.call(
            "post", self.url("plays"), body, member=member or self.scorekeeper
        )


@pytest.fixture
def m(client: TestClient, db: Session) -> Mesa:
    return Mesa(client, db)


def test_one_device_loads(m: Mesa) -> None:
    assert m.play(None, None).status_code == 403  # sin la carga, no
    r = m.lease("tablet-a")
    assert r.status_code == 200 and r.json()["lease"]["epoch"] == 1
    assert (
        m.lease("tablet-a").json()["lease"]["epoch"] == 1
    )  # renovar no cambia el número
    r = m.play("tablet-a", 1)
    assert r.status_code == 201 and r.json()["stale_lease"] is False

    # Un segundo dispositivo no la toma ni carga.
    r = m.lease("tablet-b")
    assert r.status_code == 409 and "otro dispositivo" in r.json()["detail"]
    assert m.play("tablet-b", 1).status_code == 403
    assert m.play("tablet-b", None).status_code == 403

    # El administrador le pasa la carga a la otra tablet.
    r = m.lease("tablet-b", member=m.a.liga.admin, take_over=True)
    assert r.status_code == 200 and r.json()["lease"]["epoch"] == 2
    # La primera, sin red, había cargado una jugada antes del traspaso: entra y se marca.
    before = get_datetime_utc() - timedelta(minutes=1)
    r = m.play("tablet-a", 1, at=before)
    assert r.status_code == 201 and r.json()["stale_lease"] is True
    # Lo que carga después del traspaso (más allá del margen del reloj), con el permiso
    # viejo, no entra (E8.5).
    r = m.play("tablet-a", 1, at=get_datetime_utc() + timedelta(minutes=1))
    assert r.status_code == 409 and "ya no tenía la carga" in r.json()["detail"]
    assert m.play("tablet-b", 2).json()["stale_lease"] is False
    # Con un número que nunca fue suyo, no.
    assert m.play("tablet-a", 2).status_code == 403

    # Soltarla: solo quien la tiene.
    assert (
        m.a.liga.call(
            "delete", m.url("lease?device_id=tablet-a"), member=m.scorekeeper
        ).status_code
        == 409
    )
    r = m.a.liga.call("delete", m.url("lease?device_id=tablet-b"), member=m.scorekeeper)
    assert r.status_code == 200 and r.json()["lease"] is None
    assert m.a.liga.ok("get", m.url("lease"))["lease"] is None
    assert m.lease("tablet-a").json()["lease"]["epoch"] == 3


def test_the_lease_expires(m: Mesa) -> None:
    m.lease("tablet-a")
    lease = m.db.exec(
        select(ScoringLease).where(ScoringLease.device_id == "tablet-a")
    ).all()[-1]
    lease.expires_at = get_datetime_utc() - timedelta(seconds=1)
    m.db.add(lease)
    m.db.commit()
    # Vencida, la toma otra tablet sin pedirle nada a nadie.
    assert m.lease("tablet-b").json()["lease"]["epoch"] == 2


def test_game_clock(m: Mesa) -> None:
    assert m.a.liga.ok("get", m.url("clock")) is None
    m.lease("tablet-a")
    body = {
        "device_id": "tablet-a",
        "lease_epoch": 1,
        "period": 1,
        "remaining_ms": 600_000,
        "running": True,
    }
    r = m.a.liga.call("put", m.url("clock"), body, member=m.scorekeeper)
    assert r.status_code == 200 and r.json()["running"] is True
    shown = m.a.liga.ok("get", m.url("clock"))
    assert shown["running"] and shown["remaining_ms"] <= 600_000
    # Con la carga pasada a otra tablet, el reloj no se toca desde la vieja.
    m.lease("tablet-b", member=m.a.liga.admin, take_over=True)
    r = m.a.liga.call(
        "put", m.url("clock"), {**body, "running": False}, member=m.scorekeeper
    )
    assert r.status_code == 409


def test_who_takes_the_lease(client: TestClient, db: Session, m: Mesa) -> None:
    delegate = create_member(db, client, m.a.liga.organization, OrgRole.DELEGATE)
    assert m.lease("tablet-x", member=delegate).status_code == 403
    other = Liga(client, db)
    p = f"tournaments/{m.a.liga.tournament}/games/{m.a.game['id']}/lease"
    assert other.call("get", p).status_code == 404
    assert other.call("post", p, {"device_id": "x"}).status_code == 404


def test_rules() -> None:
    now = get_datetime_utc()
    later = now + timedelta(minutes=5)
    grants = [Grant(1, "a", later, released=True), Grant(2, "b", later)]
    assert current(grants, now) == grants[1]
    assert check(grants, "b", 2, now) == LeaseCheck.CURRENT
    assert check(grants, "a", 1, now) == LeaseCheck.STALE
    assert check(grants, "a", 2, now) == LeaseCheck.FORBIDDEN
    assert check(grants, "a", 9, now) == LeaseCheck.FORBIDDEN
    assert check(grants, None, None, now) == LeaseCheck.FORBIDDEN
    assert can_acquire(grants, "b", now) and not can_acquire(grants, "a", now)
    assert can_acquire(grants, "a", later + timedelta(seconds=1))  # venció
    assert current([], now) is None
    assert str(uuid.uuid4())
