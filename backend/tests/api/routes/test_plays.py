"""Jugadas por la API (E7.1): append-only, idempotentes por id, vínculos validados por
el servidor, permisos y acceso cruzado."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.models import OrgRole
from tests.api.routes.test_lineups import Alineacion
from tests.utils.liga import Liga
from tests.utils.organization import Member, create_member


@pytest.fixture
def a(client: TestClient, db: Session) -> Alineacion:
    return Alineacion(client, db)


def path(a: Alineacion) -> str:
    return a.liga.t(f"games/{a.game['id']}/plays")


def post(a: Alineacion, body: dict[str, Any], member: Member | None = None) -> Any:
    return a.liga.call("post", path(a), body, member=member)


def player(a: Alineacion, registration: str, n: int = 0) -> str:
    entry: str = a.roster[registration][n]["id"]
    return entry


def shot(
    a: Alineacion, side: str = "home", n: int = 0, *, made: bool
) -> dict[str, Any]:
    reg = a.home if side == "home" else a.away
    return {
        "id": str(uuid.uuid7()),
        "kind": "shot",
        "side": side,
        "roster_entry_id": player(a, reg, n),
        "period": 1,
        "clock_ms": 540_000,
        "points": 2,
        "made": made,
        "x": 0.3,
        "y": 0.6,
        "tags": ["in_paint"],
    }


def live(a: Alineacion) -> None:
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "live"})


def test_plays_are_idempotent_and_ordered(a: Alineacion) -> None:
    body = shot(a, made=True)
    r = post(a, body)
    assert r.status_code == 409  # programado: todavía no
    live(a)
    r = post(a, body)
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["seq"] == 1 and first["points"] == 2 and first["tags"] == ["in_paint"]

    # Mandarla de nuevo no la duplica; con otros datos y el mismo id, 409.
    again = post(a, body)
    assert again.status_code == 200 and again.json()["seq"] == 1
    assert post(a, {**body, "points": 3}).status_code == 409

    # La asistencia de un compañero, vinculada al doble.
    assist = {
        "id": str(uuid.uuid7()),
        "kind": "assist",
        "side": "home",
        "roster_entry_id": player(a, a.home, 1),
        "period": 1,
        "clock_ms": 540_000,
        "linked_play_id": body["id"],
    }
    r = post(a, assist)
    assert r.status_code == 201 and r.json()["seq"] == 2
    # Un errado del rival y su rebote defensivo.
    missed = shot(a, "away", made=False)
    assert post(a, missed).status_code == 201
    rebound = {
        "id": str(uuid.uuid7()),
        "kind": "rebound",
        "side": "home",
        "roster_entry_id": player(a, a.home, 2),
        "rebound": "defensive",
        "period": 1,
        "clock_ms": 520_000,
        "linked_play_id": missed["id"],
    }
    assert post(a, rebound).status_code == 201

    data = a.liga.ok("get", path(a))
    assert data["count"] == 4
    assert [p["seq"] for p in data["data"]] == [1, 2, 3, 4]
    assert [p["kind"] for p in data["data"]] == ["shot", "assist", "shot", "rebound"]
    assert (data["home_score"], data["away_score"]) == (2, 0)


def test_links_and_people_are_validated(a: Alineacion) -> None:
    live(a)
    made = shot(a, made=True)
    assert post(a, made).status_code == 201
    base = {"period": 1, "clock_ms": 500_000}
    # La asistencia del mismo que tiró, o vinculada a un tiro de otro partido.
    own = {
        **base,
        "id": str(uuid.uuid7()),
        "kind": "assist",
        "side": "home",
        "roster_entry_id": player(a, a.home, 0),
        "linked_play_id": made["id"],
    }
    r = post(a, own)
    assert r.status_code == 422 and "compañero" in r.json()["detail"]
    r = post(
        a,
        {
            **own,
            "roster_entry_id": player(a, a.home, 1),
            "linked_play_id": str(uuid.uuid7()),
        },
    )
    assert r.status_code == 422 and "no es de este partido" in r.json()["detail"]
    # Un jugador del otro equipo.
    r = post(a, {**shot(a, made=True), "roster_entry_id": player(a, a.away, 0)})
    assert r.status_code == 422 and "plantel de ese equipo" in r.json()["detail"]
    # Falta del banco, sin jugador; y un libre a esa falta.
    bench = {
        **base,
        "id": str(uuid.uuid7()),
        "kind": "foul",
        "side": "away",
        "foul": "technical",
        "foul_on": "bench",
    }
    assert post(a, bench).status_code == 201
    free = {
        **base,
        "id": str(uuid.uuid7()),
        "kind": "free_throw",
        "side": "home",
        "roster_entry_id": player(a, a.home, 3),
        "made": True,
        "free_throw_number": 1,
        "free_throw_of": 1,
        "linked_play_id": bench["id"],
    }
    assert post(a, free).status_code == 201
    # Los titulares: cinco del plantel.
    starters = {
        **base,
        "id": str(uuid.uuid7()),
        "kind": "starters",
        "side": "away",
        "starters": [player(a, a.away, n) for n in range(5)],
    }
    assert post(a, starters).status_code == 201
    data = a.liga.ok("get", path(a))
    assert (data["home_score"], data["away_score"]) == (3, 0)


def test_who_loads_plays(client: TestClient, db: Session, a: Alineacion) -> None:
    live(a)
    delegate = create_member(db, client, a.liga.organization, OrgRole.DELEGATE)
    assert post(a, shot(a, made=True), member=delegate).status_code == 403
    # El delegado ve las jugadas, pero no las carga.
    r = a.liga.call("get", path(a), member=delegate)
    assert r.status_code == 200 and r.json()["count"] == 0
    assert post(a, shot(a, made=True)).status_code == 201


def test_cross_access(client: TestClient, db: Session, a: Alineacion) -> None:
    live(a)
    other = Liga(client, db)
    p = f"tournaments/{a.liga.tournament}/games/{a.game['id']}/plays"
    assert other.call("get", p).status_code == 404
    assert other.call("post", p, shot(a, made=True)).status_code == 404
    r = client.post(a.liga.url(p), headers=other.admin.headers, json=shot(a, made=True))
    assert r.status_code == 404


def play(_a: Alineacion, kind: str, side: str | None, **extra: Any) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid7()),
        "kind": kind,
        "side": side,
        "period": 1,
        "clock_ms": 300_000,
        **extra,
    }


def test_the_id_is_a_uuidv7(a: Alineacion) -> None:
    live(a)
    r = post(a, {**shot(a, made=True), "id": str(uuid.uuid4())})
    assert r.status_code == 422 and "UUIDv7" in r.json()["detail"]


def test_order_and_insert_between(a: Alineacion) -> None:
    """Orden de juego: período, reloj que baja y, en el mismo instante, la clave; una
    jugada olvidada se inserta entre dos sin tocar las demás."""
    live(a)
    late = {**shot(a, made=True), "clock_ms": 100_000}
    first = {**shot(a, "away", made=True), "clock_ms": 300_000}
    second = {**shot(a, made=False), "clock_ms": 300_000}
    for body in (late, first, second):
        assert post(a, body).status_code == 201
    forgotten = {
        **shot(a, "away", 1, made=True),
        "clock_ms": 300_000,
        "after_play_id": first["id"],
    }
    assert post(a, forgotten).status_code == 201
    # Mal referenciada: otro instante del reloj.
    wrong = {**shot(a, made=True), "clock_ms": 200_000, "after_play_id": first["id"]}
    assert post(a, wrong).status_code == 422
    ids = [p["id"] for p in a.liga.ok("get", path(a))["data"]]
    assert ids == [first["id"], forgotten["id"], second["id"], late["id"]]
    # Reenviar la olvidada (con su referencia) no la duplica.
    assert post(a, forgotten).status_code == 200


def test_void_and_replace(a: Alineacion) -> None:
    """Anular y reemplazar recalculan el marcador; la jugada corregida sigue estando
    (append-only); dos correcciones de la misma jugada son un conflicto."""
    live(a)
    two = shot(a, made=True)
    three = {**shot(a, "away", made=True), "points": 3}
    for body in (two, three):
        assert post(a, body).status_code == 201
    assert (a.liga.ok("get", path(a))["home_score"]) == 2

    # Anular el doble: no suma más, pero sigue en la lista.
    void = play(a, "void", None, corrects_play_id=two["id"])
    assert post(a, void).status_code == 201
    data = a.liga.ok("get", path(a))
    assert (data["home_score"], data["away_score"]) == (0, 3)
    voided = next(p for p in data["data"] if p["id"] == two["id"])
    assert voided["effective"] is False and voided["corrected_by"] == void["id"]
    # No se vincula a una jugada anulada, ni se anula una anulación.
    assist = play(
        a,
        "assist",
        "home",
        roster_entry_id=player(a, a.home, 1),
        linked_play_id=two["id"],
    )
    r = post(a, assist)
    assert r.status_code == 422 and "anulada o reemplazada" in r.json()["detail"]
    assert (
        post(a, play(a, "void", None, corrects_play_id=void["id"])).status_code == 422
    )
    assert post(a, play(a, "void", None)).status_code == 422

    # Reemplazar el triple por un doble: el marcador lo refleja.
    replacement = {
        **three,
        "id": str(uuid.uuid7()),
        "points": 2,
        "corrects_play_id": three["id"],
    }
    r = post(a, replacement)
    assert r.status_code == 201 and r.json()["conflict"] is False
    data = a.liga.ok("get", path(a))
    assert (data["home_score"], data["away_score"]) == (0, 2)

    # Otro dispositivo corrige lo mismo: se acepta y queda marcado como conflicto.
    again = play(a, "void", None, corrects_play_id=three["id"])
    r = post(a, again)
    assert r.status_code == 201 and r.json()["conflict"] is True
    # Corregir una jugada de otro partido, no.
    r = post(a, play(a, "void", None, corrects_play_id=str(uuid.uuid7())))
    assert r.status_code == 422
