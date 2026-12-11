"""MVP del público por la API pública (E12.6): un voto por celular, límite por conexión,
conteo oculto hasta el cierre, ganador con su desempate y su logro, partidos sin
votación, menores, acceso cruzado y organización que no es pública."""

import random
import string
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.domain import public_mvp as rules
from app.domain.scheduling import ARGENTINA
from app.main import app
from app.models import Game, Organization, Person, Plan, PublicMvpVote
from tests.api.routes.test_lineups import Alineacion
from tests.utils.utils import unique_document

API = settings.API_V1_STR
USER_AGENT = "Celular de prueba"


def now_local(days: int = 0) -> str:
    """Una fecha y hora de Argentina (hace una hora, corrida `days` días)."""
    when = datetime.now(ARGENTINA) - timedelta(hours=1) + timedelta(days=days)
    return when.strftime("%Y-%m-%dT%H:%M:00")


class Partido:
    """Un partido terminado con planilla de los dos equipos: en el local, el jugador `i`
    hace 2·(i+1) puntos (el 6 es el de más valoración); en el visitante, tres jugadores
    con 3, 2 y 1 puntos."""

    def __init__(
        self,
        client: TestClient,
        db: Session,
        when: str | None = None,
        detailed: bool = True,
        home_points: list[int] | None = None,
    ) -> None:
        self.client = client
        self.a = Alineacion(client, db)
        self.liga = self.a.liga
        self.id = self.a.game["id"]
        g = f"games/{self.id}"
        self.liga.ok("patch", self.liga.t(g), {"scheduled_at": when or now_local()})
        for reg in (self.a.home, self.a.away):
            assert self.a.save(reg, self.a.body(reg, count=7)).status_code == 200
        self.liga.ok("post", self.liga.t(f"{g}/status"), {"status": "live"})
        self.liga.ok(
            "put", self.liga.t(f"{g}/result"), {"home_score": 80, "away_score": 70}
        )
        self.liga.ok("post", self.liga.t(f"{g}/status"), {"status": "final"})
        self.home = self.a.roster[self.a.home]
        self.away = self.a.roster[self.a.away]
        if detailed:
            points = home_points or [2, 4, 6, 8, 10, 12, 14]
            self.box(self.a.home, list(zip(self.home, points, strict=False)))
            self.box(self.a.away, list(zip(self.away, [3, 2, 1], strict=False)))

    def box(self, registration: str, lines: list[tuple[dict[str, Any], int]]) -> None:
        self.liga.ok(
            "put",
            self.liga.t(f"games/{self.id}/box-score/{registration}"),
            {
                "lines": [
                    {
                        "roster_entry_id": entry["id"],
                        "two_made": points // 2,
                        "two_attempted": points // 2,
                        "free_made": points % 2,
                        "free_attempted": points % 2,
                    }
                    for entry, points in lines
                ]
            },
        )

    def url(self, slug: str | None = None) -> str:
        return (
            f"{API}/public/orgs/{slug or self.liga.organization.slug}/tournaments/"
            f"{self.liga.tournament}/games/{self.id}/public-mvp"
        )

    def poll(self, device: str | None = None, slug: str | None = None) -> Any:
        params = {"device_id": device} if device else None
        return self.client.get(
            self.url(slug), params=params, headers={"user-agent": USER_AGENT}
        )

    def ok_poll(self, device: str | None = None) -> dict[str, Any]:
        r = self.poll(device)
        assert r.status_code == 200, r.text
        data: dict[str, Any] = r.json()
        return data

    def vote(
        self,
        person_id: str,
        device: str | None = None,
        client: TestClient | None = None,
        slug: str | None = None,
        user_agent: str = USER_AGENT,
    ) -> Any:
        return (client or self.client).post(
            f"{self.url(slug)}/votes",
            json={"person_id": person_id, "device_id": device or str(uuid.uuid4())},
            headers={"user-agent": user_agent},
        )

    def close(self) -> None:
        r = self.client.post(f"{API}/private/games/{self.id}/public-mvp/close", json={})
        assert r.status_code == 204, r.text

    def achievements(self) -> list[dict[str, Any]]:
        r = self.client.get(
            f"{API}/public/orgs/{self.liga.organization.slug}/tournaments/"
            f"{self.liga.tournament}/games/{self.id}/achievements"
        )
        assert r.status_code == 200, r.text
        return [a for a in r.json()["achievements"] if a["kind"] == "public_mvp"]


def test_vote_once_per_device_hidden_until_closed_and_winner(
    client: TestClient, db: Session
) -> None:
    p = Partido(client, db)
    poll = p.ok_poll()
    assert poll["status"] == "open"
    # Los cinco de mayor valoración, en orden, y los demás que jugaron como "otro".
    assert [c["points"] for c in poll["candidates"]] == [14, 12, 10, 8, 6]
    assert sorted(o["points"] for o in poll["others"]) == [1, 2, 2, 3, 4]
    assert {o["side"] for o in poll["others"]} == {"home", "away"}
    # Cierra al día siguiente a las 12:00 de Argentina (15:00 UTC).
    closes = datetime.fromisoformat(poll["closes_at"])
    opened = datetime.now(UTC)
    assert closes.astimezone(ARGENTINA).hour == 12
    assert timedelta(hours=12) <= closes - opened <= timedelta(hours=36)
    # Antes del cierre no se ve ningún conteo.
    assert poll["total_votes"] is None and poll["winner"] is None
    assert all(c["votes"] is None for c in poll["candidates"] + poll["others"])

    top, second = poll["candidates"][0], poll["candidates"][1]
    other = poll["others"][0]
    device = str(uuid.uuid4())
    r = p.vote(top["person_id"], device)
    assert r.status_code == 200, r.text
    assert r.json()["voted_person_id"] == top["person_id"]
    assert r.json()["candidates"][0]["votes"] is None
    # El mismo celular no vota dos veces, ni por otro jugador.
    r = p.vote(second["person_id"], device)
    assert r.status_code == 409
    assert r.json()["detail"] == "Ya votaste desde este celular"
    # El celular ve a quién votó; otro, no.
    assert p.ok_poll(device)["voted_person_id"] == top["person_id"]
    assert p.ok_poll(str(uuid.uuid4()))["voted_person_id"] is None
    # Solo se vota a alguien de la planilla.
    outsider = p.home[10]["person_id"]
    assert p.vote(outsider).status_code == 422
    assert p.vote(str(uuid.uuid4())).status_code == 422

    # Empatados en votos con el de más valoración, gana él; "otro" también suma.
    assert p.vote(second["person_id"]).status_code == 200
    assert p.vote(second["person_id"]).status_code == 200
    assert p.vote(top["person_id"]).status_code == 200
    assert p.vote(other["person_id"]).status_code == 200
    assert p.achievements() == []

    p.close()
    poll = p.ok_poll(device)
    assert poll["status"] == "closed"
    assert poll["voted_person_id"] == top["person_id"]
    assert poll["total_votes"] == 5
    votes = {c["person_id"]: c["votes"] for c in poll["candidates"] + poll["others"]}
    assert votes[top["person_id"]] == votes[second["person_id"]] == 2
    assert votes[other["person_id"]] == 1
    assert poll["winner"]["person_id"] == top["person_id"]
    # Cerrada, no se vota.
    r = p.vote(top["person_id"])
    assert r.status_code == 409
    assert r.json()["detail"] == "La votación del MVP del público ya cerró"

    # El ganador suma el logro, con sus votos, en el partido y en su perfil.
    [achievement] = p.achievements()
    assert achievement["person_id"] == top["person_id"]
    assert achievement["value"] == 2
    r = client.get(f"{API}/public/people/{top['person_id']}/achievements")
    # Los premios de E12.3 (MVP del partido, de la fecha, equipo ideal) se prueban en
    # `test_round_awards.py`; acá no se cuentan.
    awards = {"game_mvp", "round_mvp", "round_ideal_team"}
    kinds = [a["kind"] for a in r.json()["achievements"]]
    assert [kind for kind in kinds if kind not in awards] == ["public_mvp"]

    # Si una corrección saca al ganador de la planilla, sus votos no cuentan.
    p.box(p.a.home, [(entry, 2) for entry in p.home[1:5]])
    poll = p.ok_poll()
    assert poll["winner"]["person_id"] == other["person_id"]
    assert poll["total_votes"] == 1


def test_limit_per_connection(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rules, "MAX_VOTES_PER_IP", 2)
    p = Partido(client, db)
    person = p.ok_poll()["candidates"][0]["person_id"]
    assert p.vote(person).status_code == 200
    # El mismo identificador con otro navegador es otra huella.
    device = str(uuid.uuid4())
    assert p.vote(person, device, user_agent="Otro navegador").status_code == 200
    r = p.vote(person)
    assert r.status_code == 429
    # Desde otra conexión, se sigue votando.
    with TestClient(app, client=("10.0.0.2", 50000)) as other:
        assert p.vote(person, client=other).status_code == 200
    p.close()
    assert p.ok_poll()["total_votes"] == 3


def test_games_without_poll(client: TestClient, db: Session) -> None:
    # Solo resultado: sin votación (ni para leer ni para votar).
    # Leerla da null (la página del partido la pide siempre; un 404 ensuciaba la
    # consola) y votarla, 404.
    p = Partido(client, db, detailed=False)
    r = p.poll()
    assert r.status_code == 200 and r.json() is None
    r = p.vote(p.home[0]["person_id"])
    assert r.status_code == 404
    assert r.json()["detail"] == "Este partido no tiene votación del MVP del público"

    # Un partido viejo no abre su votación (la planilla se cargó a tiempo; la fecha se
    # corre a mano porque un partido terminado no se reprograma).
    old = Partido(client, db)
    game = db.get(Game, uuid.UUID(old.id))
    assert game and game.scheduled_at
    game.scheduled_at -= rules.MAX_OPEN_DELAY + timedelta(hours=1)
    db.add(game)
    db.commit()
    assert old.poll().json() is None

    # Una votación abierta que pasa a W.O. ya no existe (ni su ganador).
    wo = Partido(client, db)
    person = wo.ok_poll()["candidates"][0]["person_id"]
    assert wo.vote(person).status_code == 200
    wo.close()
    assert wo.achievements()
    wo.liga.ok(
        "put",
        wo.liga.t(f"games/{wo.id}/result"),
        {"outcome": "forfeit", "loser_side": "away"},
    )
    assert wo.poll().json() is None
    assert wo.achievements() == []


def test_a_minor_can_win_without_achievement(client: TestClient, db: Session) -> None:
    p = Partido(client, db)
    minor = p.liga.ok(
        "post",
        p.liga.t(f"registrations/{p.a.away}/roster/new-player"),
        {
            "first_name": "Tomás",
            "last_name": "Pequeño",
            "birth_date": f"{datetime.now().year - 15}-05-01",
            "document_type": "dni",
            "document_number": unique_document(),
            "jersey_number": 77,
        },
    )
    lineup = p.a.body(p.a.away, count=5)
    lineup["players"].append({"roster_entry_id": minor["id"], "starter": False})
    r = p.a.save(p.a.away, lineup)
    assert r.status_code == 200, r.text
    p.box(p.a.away, [(p.away[0], 3), (minor, 2)])
    [shown] = [o for o in p.ok_poll()["others"] if o["person_id"] == minor["person_id"]]
    assert (shown["first_name"], shown["last_name"]) == ("Tomás", "P.")
    assert shown["is_minor"] is True
    assert p.vote(minor["person_id"]).status_code == 200
    p.close()
    winner = p.ok_poll()["winner"]
    assert (winner["person_id"], winner["last_name"]) == (minor["person_id"], "P.")
    assert p.achievements() == []


def test_cross_organization_and_not_public(client: TestClient, db: Session) -> None:
    p = Partido(client, db)
    other = Alineacion(client, db).liga.organization.slug
    person = p.ok_poll()["candidates"][0]["person_id"]
    assert p.poll(slug=other).status_code == 404
    assert p.vote(person, slug=other).status_code == 404

    # Sin estadísticas por jugador, la planilla no es pública: tampoco la votación.
    plan = Plan(
        code="publico-" + "".join(random.choices(string.ascii_lowercase, k=8)),
        name="Público",
        features=["public_site"],
    )
    db.add(plan)
    db.commit()
    organization = db.get(Organization, p.liga.organization.id)
    assert organization
    organization.plan_id = plan.id
    db.add(organization)
    db.commit()
    assert p.poll().status_code == 404
    assert p.vote(person).status_code == 404
    # Sin páginas públicas, la organización no existe.
    plan.features = []
    db.add(plan)
    db.commit()
    assert p.poll().status_code == 404
    assert p.vote(person).status_code == 404


def test_merge_moves_votes(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    p = Partido(client, db)
    source = p.ok_poll()["candidates"][0]["person_id"]
    assert p.vote(source).status_code == 200
    target = p.a.person("Otra", "Persona", ["player"])["person_id"]
    r = client.post(
        f"{API}/platform/people/merge",
        headers=superuser_token_headers,
        json={"source_person_id": source, "target_person_id": target},
    )
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(Person, uuid.UUID(source)) is None
    [vote] = db.exec(
        select(PublicMvpVote).where(PublicMvpVote.person_id == uuid.UUID(target))
    ).all()
    assert len(vote.device_hash) == 64 and len(vote.ip_hash) == 64


def test_private_close_without_poll(client: TestClient) -> None:
    r = client.post(
        f"{API}/private/games/{uuid.uuid4()}/public-mvp/close",
        json={"closes_at": "2026-03-01T15:00:00Z"},
    )
    assert r.status_code == 404
