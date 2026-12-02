"""Estados del partido por la API (E4.1): quién los cambia, lo que no se puede, el
registro de correcciones y el acceso cruzado entre organizaciones."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import OrgRole
from tests.utils.liga import Liga, regular_season
from tests.utils.organization import Member, create_member, platform_admin
from tests.utils.user import user_authentication_headers


class Partido:
    """La Liga Empresarial con la fase regular generada y un planillero asignado al
    primer partido."""

    def __init__(self, client: TestClient, db: Session) -> None:
        self.client = client
        self.liga = liga = Liga(client, db)
        _, self.group = regular_season(liga)
        self.fixture = liga.ok(
            "post", liga.t(f"groups/{self.group['id']}/fixture/round-robin")
        )
        self.game = self.fixture["rounds"][0]["games"][0]
        self.scorekeeper = create_member(
            db, client, liga.organization, OrgRole.SCOREKEEPER
        )
        self.other_scorekeeper = create_member(
            db, client, liga.organization, OrgRole.SCOREKEEPER
        )
        liga.ok(
            "patch",
            liga.t(f"games/{self.game['id']}"),
            {"scorekeeper_user_id": str(self.scorekeeper.user.id)},
        )

    def status(self, status: str, member: Member | None = None) -> Any:
        return self.liga.call(
            "post",
            self.liga.t(f"games/{self.game['id']}/status"),
            {"status": status},
            member=member,
        )

    def result(self, body: dict[str, Any], member: Member | None = None) -> Any:
        return self.liga.call(
            "put", self.liga.t(f"games/{self.game['id']}/result"), body, member=member
        )

    def corrections(self, member: Member | None = None) -> Any:
        return self.liga.call(
            "get", self.liga.t(f"games/{self.game['id']}/corrections"), member=member
        )


@pytest.fixture
def p(client: TestClient, db: Session) -> Partido:
    return Partido(client, db)


def test_scorekeeper_starts_and_finishes_admin_closes(p: Partido) -> None:
    r = p.status("live", p.scorekeeper)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "live"
    assert r.json()["id"] == p.game["id"]
    # Sin resultado no se finaliza.
    r = p.status("final", p.scorekeeper)
    assert r.status_code == 409
    assert r.json()["detail"] == "Cargá el resultado antes de finalizar el partido"
    r = p.result({"home_score": 70, "away_score": 61}, p.scorekeeper)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "live"
    r = p.status("final", p.scorekeeper)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "final"
    # Cerrar le toca al administrador.
    r = p.status("closed", p.scorekeeper)
    assert r.status_code == 403
    assert "administrador" in r.json()["detail"]
    r = p.status("closed")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "closed"
    # Lo mismo en la lectura del partido y del fixture.
    shown = p.liga.ok("get", p.liga.t(f"games/{p.game['id']}"))
    assert shown["status"] == "closed"
    # Nada de esto es una corrección: el partido no estaba cerrado.
    assert p.corrections().json() == {"data": [], "count": 0}


def test_invalid_transitions(p: Partido) -> None:
    for target in ("scheduled", "closed"):
        r = p.status(target)
        assert r.status_code == 409, r.text
    assert p.status("live").status_code == 200
    r = p.status("scheduled")
    assert r.status_code == 409
    assert r.json()["detail"] == "Un partido en juego no puede pasar a programado"
    r = p.status("other")
    assert r.status_code == 422


def test_admin_finishes_without_playing(p: Partido) -> None:
    """Un resultado que llega después o un W.O.: el administrador lo carga en un partido
    programado y queda finalizado; el planillero no."""
    assert p.status("final", p.scorekeeper).status_code == 403
    r = p.result({"home_score": 70, "away_score": 61}, p.scorekeeper)
    assert r.status_code == 409
    assert "en juego" in r.json()["detail"]
    r = p.result({"home_score": 70, "away_score": 61})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "final"


def test_only_the_assigned_scorekeeper(
    client: TestClient, db: Session, p: Partido
) -> None:
    r = p.status("live", p.other_scorekeeper)
    assert r.status_code == 403
    assert "planillero del partido" in r.json()["detail"]
    for role in (OrgRole.PLAYER, OrgRole.DELEGATE, OrgRole.REFEREE):
        member = create_member(db, client, p.liga.organization, role)
        assert p.status("live", member).status_code == 403
    # Si le sacan el partido, deja de poder.
    p.liga.ok("patch", p.liga.t(f"games/{p.game['id']}"), {"scorekeeper_user_id": None})
    assert p.status("live", p.scorekeeper).status_code == 403


def test_reopening_a_closed_game_is_recorded(p: Partido) -> None:
    assert p.result({"home_score": 70, "away_score": 61}).status_code == 200
    assert p.status("closed").status_code == 200
    # El planillero no lo reabre.
    assert p.status("final", p.scorekeeper).status_code == 403
    r = p.status("final")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "final"
    r = p.corrections()
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["count"] == 1
    [correction] = data["data"]
    assert correction["field"] == "status"
    assert (correction["before"], correction["after"]) == ("closed", "final")
    assert correction["user_id"] == str(p.liga.admin.user.id)
    assert correction["user_name"] == p.liga.admin.user.email
    assert correction["created_at"]
    # Se vuelve a cerrar (no es corrección) y a reabrir (sí): la más nueva primero.
    assert p.status("closed").status_code == 200
    assert p.status("final").status_code == 200
    data = p.corrections().json()
    assert data["count"] == 2
    assert data["data"][0]["created_at"] >= data["data"][1]["created_at"]
    # Solo el administrador ve las correcciones.
    assert p.corrections(p.scorekeeper).status_code == 403


def test_platform_admin(client: TestClient, db: Session, p: Partido) -> None:
    admin = platform_admin(db)
    headers = user_authentication_headers(
        client=client, email=admin.email, password=settings.FIRST_SUPERUSER_PASSWORD
    )
    game = p.liga.url(p.liga.t(f"games/{p.game['id']}"))
    r = client.put(
        f"{game}/result", headers=headers, json={"home_score": 1, "away_score": 0}
    )
    assert r.status_code == 200, r.text
    r = client.post(f"{game}/status", headers=headers, json={"status": "closed"})
    assert r.status_code == 200, r.text


def test_cross_access(client: TestClient, db: Session, p: Partido) -> None:
    """El administrador de otra organización no ve ni cambia el partido: con su slug da
    404, y con el de la otra organización también (no es miembro)."""
    other = Liga(client, db)
    path = f"tournaments/{p.liga.tournament}/games/{p.game['id']}"
    r = other.call("post", f"{path}/status", {"status": "live"})
    assert r.status_code == 404
    r = other.call("get", f"{path}/corrections")
    assert r.status_code == 404
    r = client.post(
        p.liga.url(f"{path}/status"),
        headers=other.admin.headers,
        json={"status": "live"},
    )
    assert r.status_code == 404
    # Un partido de otro torneo de la misma organización: 404.
    tournament = p.liga.new_tournament("Clausura 2026")
    r = p.liga.call(
        "post",
        f"tournaments/{tournament}/games/{p.game['id']}/status",
        {"status": "live"},
    )
    assert r.status_code == 404
    assert p.liga.ok("get", p.liga.t(f"games/{p.game['id']}"))["status"] == "scheduled"


def test_played_games_protect_the_fixture(p: Partido) -> None:
    """Con un partido jugado, el fixture no se borra ni se regenera."""
    assert p.status("live").status_code == 200
    fixture = p.liga.t(f"groups/{p.group['id']}/fixture")
    r = p.liga.call("delete", fixture)
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "No se puede borrar el fixture de Fase regular: tiene 1 partido jugado"
    )
    r = p.liga.call("post", f"{fixture}/round-robin?regenerate=true")
    assert r.status_code == 409


def test_played_games_protect_the_bracket(client: TestClient, db: Session) -> None:
    liga = Liga(client, db)
    stage = liga.stage("Fase final")
    copa = liga.group(
        stage,
        name="Copa",
        format="knockout",
        slots={"registration_ids": [r["id"] for r in liga.registrations[:4]]},
    )
    fixture = liga.ok("post", liga.t(f"groups/{copa['id']}/fixture/knockout"))
    game = fixture["rounds"][0]["games"][0]
    liga.ok(
        "put",
        liga.t(f"games/{game['id']}/result"),
        {"outcome": "forfeit", "loser_side": "away"},
    )
    r = liga.call(
        "post", liga.t(f"groups/{copa['id']}/fixture/knockout?regenerate=true")
    )
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "No se puede regenerar la llave de Copa: tiene 1 partido jugado"
    )
