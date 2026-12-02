"""Alineaciones por la API (E6.1): carga desde el plantel, reglas, permisos y acceso
cruzado."""

import random
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.models import OrgRole
from tests.utils.liga import Liga, regular_season
from tests.utils.organization import Member, create_member


class Alineacion:
    def __init__(self, client: TestClient, db: Session) -> None:
        self.client = client
        self.liga = liga = Liga(client, db)
        _, group = regular_season(liga)
        fixture = liga.ok("post", liga.t(f"groups/{group['id']}/fixture/round-robin"))
        self.game = fixture["rounds"][0]["games"][0]
        self.home = self.game["home"]["registration_id"]
        self.away = self.game["away"]["registration_id"]
        self.roster = {reg: self.load_roster(reg, 13) for reg in (self.home, self.away)}
        self.coach = self.person("Pepe", "Sánchez", ["coach"])

    def person(self, first: str, last: str, roles: list[str]) -> dict[str, Any]:
        person: dict[str, Any] = self.liga.ok(
            "post",
            "people",
            {
                "first_name": first,
                "last_name": last,
                "birth_date": "1980-01-01",
                "document_type": "dni",
                "document_number": str(random.randint(10_000_000, 99_999_999)),
                "roles": roles,
            },
        )
        return person

    def load_roster(self, registration: str, count: int) -> list[dict[str, Any]]:
        path = self.liga.t(f"registrations/{registration}/roster/new-player")
        return [
            self.liga.ok(
                "post",
                path,
                {
                    "first_name": f"Jugador {n}",
                    "last_name": "Prueba",
                    "birth_date": "1995-01-01",
                    "document_type": "dni",
                    "document_number": str(random.randint(10_000_000, 99_999_999)),
                    "jersey_number": n,
                },
            )
            for n in range(1, count + 1)
        ]

    def body(self, registration: str, count: int = 10, **extra: Any) -> dict[str, Any]:
        players = [
            {"roster_entry_id": e["id"], "starter": i < 5, "captain": i == 0}
            for i, e in enumerate(self.roster[registration][:count])
        ]
        return {"players": players, **extra}

    def save(
        self, registration: str, body: dict[str, Any], member: Member | None = None
    ) -> Any:
        return self.liga.call(
            "put",
            self.liga.t(f"games/{self.game['id']}/lineups/{registration}"),
            body,
            member=member,
        )


@pytest.fixture
def a(client: TestClient, db: Session) -> Alineacion:
    return Alineacion(client, db)


def test_load_a_lineup(a: Alineacion) -> None:
    empty = a.liga.ok("get", a.liga.t(f"games/{a.game['id']}/lineups"))
    assert empty["max_players"] == 12
    assert empty["home"]["players"] == [] and empty["away"]["players"] == []
    r = a.save(a.home, a.body(a.home, coach_person_id=a.coach["person_id"]))
    assert r.status_code == 200, r.text
    home = r.json()["home"]
    assert len(home["players"]) == 10
    assert sum(p["starter"] for p in home["players"]) == 5
    assert [p for p in home["players"] if p["captain"]][0]["jersey_number"] == 1
    assert home["coach_name"] == "Pepe Sánchez"
    # Guardar de nuevo reemplaza.
    r = a.save(a.home, a.body(a.home, count=6))
    assert len(r.json()["home"]["players"]) == 6
    assert r.json()["home"]["coach_person_id"] is None


def test_rules(a: Alineacion) -> None:
    r = a.save(a.home, a.body(a.home, count=13))
    assert r.status_code == 400
    assert "hasta 12" in r.json()["detail"]
    # El reglamento del torneo sube el máximo.
    a.liga.ok(
        "patch",
        f"tournaments/{a.liga.tournament}",
        {"ruleset": {"lineup_max_players": 13}},
    )
    assert a.save(a.home, a.body(a.home, count=13)).status_code == 200
    # Un jugador de otro equipo no entra.
    body = a.body(a.home, count=5)
    body["players"].append({"roster_entry_id": a.roster[a.away][0]["id"]})
    r = a.save(a.home, body)
    assert r.status_code == 422
    assert "plantel" in r.json()["detail"]
    # Un entrenador que no tiene el rol, tampoco.
    player = a.person("Juan", "Jugador", ["player"])
    r = a.save(a.home, a.body(a.home, coach_person_id=player["person_id"]))
    assert r.status_code == 422
    # Un equipo que no juega el partido.
    other = next(
        r["id"] for r in a.liga.registrations if r["id"] not in (a.home, a.away)
    )
    assert a.save(other, a.body(a.home)).status_code == 404


def test_players_who_left_the_roster(a: Alineacion) -> None:
    gone = a.roster[a.home][0]
    path = a.liga.t(f"registrations/{a.home}/roster/{gone['id']}/leave")
    a.liga.ok("post", path, {})
    r = a.save(a.home, a.body(a.home))
    assert r.status_code == 422


def test_who_loads(client: TestClient, db: Session, a: Alineacion) -> None:
    delegate = create_member(db, client, a.liga.organization, OrgRole.DELEGATE)
    team = next(r["team"]["id"] for r in a.liga.registrations if r["id"] == a.home)
    assert a.save(a.home, a.body(a.home), delegate).status_code == 403
    a.liga.ok("post", f"teams/{team}/delegates", {"user_id": str(delegate.user.id)})
    assert a.save(a.home, a.body(a.home), delegate).status_code == 200
    # Del otro equipo no.
    assert a.save(a.away, a.body(a.away), delegate).status_code == 403
    scorekeeper = create_member(db, client, a.liga.organization, OrgRole.SCOREKEEPER)
    a.liga.ok(
        "patch",
        a.liga.t(f"games/{a.game['id']}"),
        {"scorekeeper_user_id": str(scorekeeper.user.id)},
    )
    assert a.save(a.away, a.body(a.away), scorekeeper).status_code == 200
    # Cerrado, solo el administrador.
    a.liga.ok(
        "put",
        a.liga.t(f"games/{a.game['id']}/result"),
        {"home_score": 70, "away_score": 60},
    )
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "closed"})
    assert a.save(a.away, a.body(a.away), scorekeeper).status_code == 403
    assert a.save(a.away, a.body(a.away)).status_code == 200


def test_cross_access(client: TestClient, db: Session, a: Alineacion) -> None:
    other = Liga(client, db)
    path = f"tournaments/{a.liga.tournament}/games/{a.game['id']}/lineups"
    assert other.call("get", path).status_code == 404
    assert other.call("put", f"{path}/{a.home}", a.body(a.home)).status_code == 404
    r = client.put(
        a.liga.url(f"{path}/{a.home}"),
        headers=other.admin.headers,
        json=a.body(a.home),
    )
    assert r.status_code == 404


def test_the_staff_does_not_play(a: Alineacion) -> None:
    """El cuerpo técnico del plantel (E3.16) no entra en la alineación como jugador;
    el DT sí puede ser el entrenador del partido."""
    roster = a.liga.t(f"registrations/{a.home}/roster")
    dt = a.liga.ok(
        "post",
        roster,
        {"players": [{"person_id": a.coach["person_id"]}], "role": "head_coach"},
    )["data"][0]
    assistant = a.liga.ok(
        "post",
        f"{roster}/new-player",
        {
            "role": "assistant_coach",
            "first_name": "Ana",
            "last_name": "Asistente",
            "birth_date": "1980-01-01",
            "document_type": "dni",
            "document_number": str(random.randint(10_000_000, 99_999_999)),
        },
    )
    for entry in (dt, assistant):
        body = a.body(a.home, count=5)
        body["players"].append({"roster_entry_id": entry["id"], "jersey_number": 50})
        r = a.save(a.home, body)
        assert r.status_code == 422
        assert "plantel" in r.json()["detail"]
    # El plantel tiene 13 jugadores activos: el cuerpo técnico no cuenta.
    assert a.liga.ok("get", roster)["active_count"] == 13
    r = a.save(a.home, a.body(a.home, coach_person_id=dt["person_id"]))
    assert r.status_code == 200, r.text
    assert r.json()["home"]["coach_name"] == "Pepe Sánchez"
    assert all(p["roster_entry_id"] != dt["id"] for p in r.json()["home"]["players"])
