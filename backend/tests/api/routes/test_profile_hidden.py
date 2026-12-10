"""Ocultar el perfil de carrera (E13.4): solo la cuenta que reclamó a la persona lo
cambia. Oculto, su link propio (y los viejos), su página en cada torneo, su carrera, sus
logros, su resumen de temporada, su lugar en el ranking y su placa del MVP del público
no están, y no entra en los sitemaps; la planilla, los líderes, el equipo ideal y el plantel siguen igual, con
`profile_hidden` para no enlazar a una página que no existe."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import OrgRole, Person
from app.services import organizations as org_service
from tests.api.routes.test_public_mvp import Partido
from tests.api.routes.test_round_awards import Torneo
from tests.utils.liga import Liga
from tests.utils.organization import create_member
from tests.utils.ranking import (
    ROSARIO,
    SANTA_FE,
    LigaDeZona,
    adults,
    ranking_category_id,
)

API = settings.API_V1_STR
WHATSAPP = "WhatsApp/2.23.20.0 A"
VISIBILITY = f"{API}/users/me/person/profile-visibility"


def claim(client: TestClient, db: Session, liga: Liga, person_id: str) -> Any:
    """Una cuenta nueva reclama a la persona por invitación (E2.7): sus headers."""
    member = create_member(db, client, liga.organization, OrgRole.PLAYER)
    _, token = org_service.invite(
        db,
        organization=liga.organization,
        email=member.user.email,
        role=OrgRole.PLAYER,
        invited_by=liga.admin.user,
        person_id=uuid.UUID(person_id),
    )
    r = client.post(
        f"{API}/invitations/{token}/accept", json={}, headers=member.headers
    )
    assert r.status_code == 200, r.text
    return member.headers


def hide(client: TestClient, headers: dict[str, str], hidden: bool = True) -> Any:
    r = client.put(VISIBILITY, headers=headers, json={"hidden": hidden})
    assert r.status_code == 200, r.text
    return r.json()


def link_of(db: Session, person_id: str) -> str | None:
    person = db.get(Person, uuid.UUID(person_id))
    assert person
    db.refresh(person)
    return person.profile_link


class Oculto:
    """Un partido terminado (con votación del MVP del público) cuyo goleador reclamó su
    persona."""

    def __init__(self, client: TestClient, db: Session) -> None:
        self.client = client
        self.p = Partido(client, db)
        self.liga = self.p.liga
        # El de 14 puntos: el de más valoración del partido.
        self.entry = self.p.home[6]
        self.person_id: str = self.entry["person_id"]
        self.headers = claim(client, db, self.liga, self.person_id)
        link = link_of(db, self.person_id)
        assert link
        self.link = link
        org = f"{API}/public/orgs/{self.liga.organization.slug}"
        self.tournament = f"{org}/tournaments/{self.liga.tournament}"
        self.org = org
        self.player = f"{self.tournament}/players/{self.person_id}"

    def get(self, url: str, **kwargs: Any) -> Any:
        return self.client.get(url, **kwargs)

    def box_line(self) -> dict[str, Any]:
        r = self.get(f"{self.tournament}/games/{self.p.id}/box-score")
        assert r.status_code == 200, r.text
        box = r.json()
        [line] = [
            line
            for team in (box["home"], box["away"])
            for line in team["lines"]
            if line["person_id"] == self.person_id
        ]
        assert box["mvp"]["person_id"] == self.person_id
        assert box["mvp"]["profile_hidden"] == line["profile_hidden"]
        found: dict[str, Any] = line
        return found

    def leaders(self) -> list[dict[str, Any]]:
        r = self.get(f"{self.tournament}/leaders")
        assert r.status_code == 200, r.text
        return [
            leader
            for stat in r.json()["stats"]
            for leader in stat["leaders"]
            if leader["person_id"] == self.person_id
        ]

    def roster(self) -> dict[str, Any]:
        r = self.get(f"{self.tournament}/teams/{self.p.a.home}")
        assert r.status_code == 200, r.text
        players: list[dict[str, Any]] = r.json()["players"]
        [player] = [p for p in players if p["person_id"] == self.person_id]
        return player

    def sitemaps(self) -> tuple[str, str]:
        profiles = self.get(f"{API}/public/profiles/sitemap.xml").text
        org = self.get(f"{self.org}/sitemap.xml").text
        return profiles, org


def test_only_the_claimer_changes_it(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    o = Oculto(client, db)
    # Nadie más: ni otra cuenta, ni el administrador de la organización, ni el de la
    # plataforma (no tienen esta persona, y no hay otro camino para cambiarlo).
    other = create_member(db, client, o.liga.organization, OrgRole.PLAYER)
    for headers in (other.headers, o.liga.admin.headers, superuser_token_headers):
        r = client.put(VISIBILITY, headers=headers, json={"hidden": True})
        assert r.status_code == 404, r.text
    assert client.put(VISIBILITY, json={"hidden": True}).status_code == 401
    r = client.patch(
        f"{API}/platform/people/{o.person_id}",
        headers=superuser_token_headers,
        json={"profile_hidden": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["profile_hidden"] is False
    assert o.get(f"{API}/public/profiles/{o.link}").status_code == 200

    # La cuenta que la reclamó, sí; ve su link propio y el estado.
    mine = client.get(f"{API}/users/me/person", headers=o.headers).json()
    assert mine["profile_hidden"] is False and mine["profile_link"] == o.link
    data = hide(client, o.headers)
    assert data["id"] == o.person_id
    assert data["profile_hidden"] is True and data["profile_link"] == o.link
    assert client.get(f"{API}/users/me/person", headers=o.headers).json()[
        "profile_hidden"
    ]
    assert o.get(f"{API}/public/profiles/{o.link}").status_code == 404
    # El administrador de la plataforma tampoco lo vuelve a mostrar.
    r = client.patch(
        f"{API}/platform/people/{o.person_id}",
        headers=superuser_token_headers,
        json={"first_name": "Otro", "profile_hidden": False},
    )
    assert r.status_code == 200, r.text
    assert r.json()["profile_hidden"] is True

    assert hide(client, o.headers, hidden=False)["profile_hidden"] is False
    r = client.put(VISIBILITY, headers=o.headers, json={})
    assert r.status_code == 422


def test_hidden_profile_is_gone_but_the_game_stays(
    client: TestClient, db: Session
) -> None:
    o = Oculto(client, db)
    # Gana el MVP del público: un logro suyo en el partido.
    assert o.p.vote(o.person_id).status_code == 200
    o.p.close()
    assert [a["person_id"] for a in o.p.achievements()] == [o.person_id]
    # Antes de ocultarlo, todo está y enlaza.
    assert o.get(f"{API}/public/profiles/{o.link}").status_code == 200
    assert o.get(o.player).json()["link"] == o.link
    assert o.box_line()["profile_hidden"] is False
    assert o.leaders() and not any(leader["profile_hidden"] for leader in o.leaders())
    assert o.roster()["profile_hidden"] is False
    assert o.p.ok_poll()["winner"]["profile_hidden"] is False
    profiles, org = o.sitemaps()
    assert f"/j/{o.link}<" in profiles and f"/jugadores/{o.person_id}<" in org
    preview = o.get(f"/j/{o.link}", headers={"user-agent": WHATSAPP, "accept": "*/*"})
    assert "Perfil de carrera" in preview.text
    box_before = o.get(f"{o.tournament}/games/{o.p.id}/box-score").json()

    # Un link viejo (cambió su nombre): también se oculta.
    r = client.patch(
        f"{API}/users/me/person", headers=o.headers, json={"first_name": "Renombrado"}
    )
    assert r.status_code == 200, r.text
    new_link = link_of(db, o.person_id)
    assert new_link and new_link != o.link
    assert o.get(f"{API}/public/profiles/{o.link}").json()["link"] == new_link

    hide(client, o.headers)
    for link in (o.link, new_link):
        assert o.get(f"{API}/public/profiles/{link}").status_code == 404
        preview = o.get(f"/j/{link}", headers={"user-agent": WHATSAPP, "accept": "*/*"})
        assert preview.status_code == 200
        assert "Perfil de carrera" not in preview.text
        assert "Renombrado" not in preview.text
    # Su página en el torneo y lo que usa, su carrera y sus logros: 404.
    for url in (
        o.player,
        f"{o.player}/shots",
        f"{o.player}/season-summary",
        f"{API}/public/people/{o.person_id}/career",
        f"{API}/public/people/{o.person_id}/achievements",
    ):
        assert o.get(url).status_code == 404, url
    # Fuera de los sitemaps.
    profiles, org = o.sitemaps()
    assert new_link not in profiles and o.person_id not in org
    assert f"/partidos/{o.p.id}<" in org
    # En el partido no aparecen sus logros.
    assert o.p.achievements() == []

    # La planilla sigue igual (nombre y números), sin link a su página.
    line = o.box_line()
    assert line["profile_hidden"] is True
    assert (line["first_name"], line["points"]) == ("Renombrado", 14)
    box_after = o.get(f"{o.tournament}/games/{o.p.id}/box-score").json()
    for side in ("home", "away"):
        before = [
            {k: v for k, v in line.items() if k not in ("profile_hidden", "first_name")}
            for line in box_before[side]["lines"]
        ]
        after = [
            {k: v for k, v in line.items() if k not in ("profile_hidden", "first_name")}
            for line in box_after[side]["lines"]
        ]
        assert before == after
        others = [
            line["profile_hidden"]
            for line in box_after[side]["lines"]
            if line["person_id"] != o.person_id
        ]
        assert others and not any(others)
    # Los líderes, el plantel y la votación del MVP del público, también.
    leaders = o.leaders()
    assert leaders and all(leader["profile_hidden"] for leader in leaders)
    assert o.roster()["profile_hidden"] is True
    winner = o.p.ok_poll()["winner"]
    assert winner["person_id"] == o.person_id and winner["profile_hidden"] is True

    # Volver a mostrar: todo vuelve.
    hide(client, o.headers, hidden=False)
    assert o.get(f"{API}/public/profiles/{new_link}").status_code == 200
    assert o.get(o.player).json()["link"] == new_link
    assert o.get(f"{o.player}/season-summary").status_code == 200
    assert [a["person_id"] for a in o.p.achievements()] == [o.person_id]
    profiles, org = o.sitemaps()
    assert f"/j/{new_link}<" in profiles and f"/jugadores/{o.person_id}<" in org


def test_the_ideal_team_stays(client: TestClient, db: Session) -> None:
    t = Torneo(client, db)
    first, second = t.round_robin()[0]["games"]
    star = t.entry(first, "home", 0)
    t.play(first, {star["id"]: {"points": 30}}, 80, 70)
    t.play(second, {t.entry(second, "home", 0)["id"]: {"points": 10}}, 60, 50)
    headers = claim(client, db, t.liga, star["person_id"])
    hide(client, headers)
    [fecha] = t.awards()
    assert fecha["mvp"]["person_id"] == star["person_id"]
    assert fecha["mvp"]["profile_hidden"] is True
    assert fecha["mvp"]["name"] == f"{star['first_name']} {star['last_name']}"
    assert not any(p["profile_hidden"] for p in fecha["ideal_team"][1:])


def test_merge_keeps_it_hidden(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    """Si cualquiera de las dos personas de una fusión lo había ocultado, queda oculto."""
    o = Oculto(client, db)
    hide(client, o.headers)
    target = o.p.home[5]["person_id"]
    r = client.post(
        f"{API}/platform/people/merge",
        headers=superuser_token_headers,
        json={"source_person_id": o.person_id, "target_person_id": target},
    )
    assert r.status_code == 200, r.text
    assert r.json()["profile_hidden"] is True and r.json()["claimed"] is True
    assert client.get(f"{API}/public/profiles/{o.link}").status_code == 404


def test_hidden_player_leaves_the_ranking(client: TestClient, db: Session) -> None:
    """Oculto, no aparece en el ranking ni ocupa lugar: los de abajo suben uno. Su
    lugar en el ranking (el del perfil) tampoco está; al volver a mostrarlo, vuelve."""
    last = f"Oculto{uuid.uuid4().hex[:6]}"
    liga = LigaDeZona(
        client,
        db,
        adults(*(f"{name} {last}" for name in ("Ana", "Bea", "Ceci", "Dora", "Eva"))),
        province=SANTA_FE,
        city=ROSARIO,
        ranking="Maxi +45",
    )
    liga.season([6, 5, 4, 3, 2])
    ana, bea, ceci = (liga.person_id(n) for n in range(3))

    def entries() -> list[dict[str, Any]]:
        r = client.get(
            f"{API}/public/rankings",
            params={
                "ranking_category_id": ranking_category_id(client, "Maxi +45"),
                "zone": "city",
                "code": ROSARIO,
            },
        )
        assert r.status_code == 200, r.text
        found: list[dict[str, Any]] = r.json()["entries"]
        return found

    def positions() -> dict[str, int]:
        return {
            e["person_id"]: e["position"]
            for e in entries()
            if e["person_id"] in (ana, bea, ceci)
        }

    def places(person_id: str) -> list[Any]:
        r = client.get(f"{API}/public/rankings/people/{person_id}")
        assert r.status_code == 200, r.text
        found: list[Any] = r.json()["places"]
        return found

    before = positions()
    total = len(entries())
    assert before[ana] < before[bea] < before[ceci]
    assert places(ana)

    headers = claim(client, db, liga.liga, ana)
    hide(client, headers)
    after = positions()
    assert ana not in after
    assert after == {bea: before[bea] - 1, ceci: before[ceci] - 1}
    assert len(entries()) == total - 1
    assert places(ana) == []
    assert {p["total"] for p in places(bea) if p["zone"]["kind"] == "city"} == {
        total - 1
    }

    hide(client, headers, hidden=False)
    assert positions() == before
    assert places(ana)
