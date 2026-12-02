"""Programación de partidos (E3.9), por la API: día y hora, sede, árbitros y
planillero, el atajo para programar una fecha, los avisos, la vista por fecha y mis
partidos."""

import random
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import Game, GameStatus, OrgRole, Person
from app.services import organizations as org_service
from tests.utils.liga import Liga, regular_season
from tests.utils.organization import Member, create_member, platform_admin
from tests.utils.user import user_authentication_headers

API = settings.API_V1_STR
# Sábado 7 de marzo de 2026 en Argentina (UTC−3).
DAY = "2026-03-07"


class Programacion:
    """La Liga Empresarial con la fase regular generada, una sede, un planillero y dos
    árbitros."""

    def __init__(self, client: TestClient, db: Session) -> None:
        self.db = db
        self.liga = liga = Liga(client, db)
        _, self.group = regular_season(liga)
        self.fixture = liga.ok(
            "post", liga.t(f"groups/{self.group['id']}/fixture/round-robin")
        )
        self.venue = self.new_venue("Sociedad Sportiva Devoto (SSD)")
        self.scorekeeper = create_member(
            db, client, liga.organization, OrgRole.SCOREKEEPER
        )
        self.referee = self.person("Juan", "Silbato", ["referee"])
        self.referee2 = self.person("Laura", "Pito", ["referee"])

    def new_venue(self, name: str) -> dict[str, Any]:
        venue: dict[str, Any] = self.liga.ok(
            "post",
            "venues",
            {
                "name": name,
                "address": "Av. Siempreviva 742",
                "city": "Devoto",
                "province": "Córdoba",
            },
        )
        return venue

    def person(
        self, first_name: str, last_name: str, roles: list[str]
    ) -> dict[str, Any]:
        person: dict[str, Any] = self.liga.ok(
            "post",
            "people",
            {
                "first_name": first_name,
                "last_name": last_name,
                "birth_date": "1990-01-01",
                "document_type": "dni",
                "document_number": str(random.randint(10_000_000, 99_999_999)),
                "roles": roles,
            },
        )
        return person

    def games(self, round_index: int = 0) -> list[dict[str, Any]]:
        games: list[dict[str, Any]] = self.fixture["rounds"][round_index]["games"]
        return games

    def patch(
        self, game: dict[str, Any], body: dict[str, Any], member: Member | None = None
    ) -> Any:
        return self.liga.call(
            "patch", self.liga.t(f"games/{game['id']}"), body, member=member
        )

    def schedule_round(self, round_index: int, body: dict[str, Any]) -> Any:
        round_id = self.fixture["rounds"][round_index]["id"]
        return self.liga.call(
            "post",
            self.liga.t(f"groups/{self.group['id']}/rounds/{round_id}/schedule"),
            body,
        )

    def read_fixture(self) -> dict[str, Any]:
        fixture: dict[str, Any] = self.liga.ok(
            "get", self.liga.t(f"groups/{self.group['id']}/fixture")
        )
        return fixture


@pytest.fixture
def p(client: TestClient, db: Session) -> Programacion:
    return Programacion(client, db)


def kinds(game: dict[str, Any]) -> list[str]:
    return [warning["kind"] for warning in game["warnings"]]


# --- Programar un partido --------------------------------------------------------------


def test_schedule_a_game(p: Programacion) -> None:
    game = p.games()[0]
    r = p.patch(
        game,
        {
            # Sin zona: hora de Argentina.
            "scheduled_at": f"{DAY}T19:00:00",
            "venue_id": p.venue["id"],
            "scorekeeper_user_id": str(p.scorekeeper.user.id),
            "referee_ids": [p.referee2["person_id"], p.referee["person_id"]],
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["id"] == game["id"]
    assert data["home"] == game["home"] and data["away"] == game["away"]
    # Se guarda en UTC.
    assert data["scheduled_at"].startswith("2026-03-07T22:00:00")
    assert data["venue_id"] == p.venue["id"]
    assert data["venue_name"] == "Sociedad Sportiva Devoto (SSD)"
    assert data["scorekeeper_user_id"] == str(p.scorekeeper.user.id)
    assert data["scorekeeper_name"] == p.scorekeeper.user.email
    # Los árbitros, en el orden en que se eligieron.
    assert data["referee_ids"] == [p.referee2["person_id"], p.referee["person_id"]]
    assert [r["name"] for r in data["referees"]] == ["Laura Pito", "Juan Silbato"]
    assert data["warnings"] == []

    # Lo mismo en el fixture y en el partido.
    shown = p.read_fixture()["rounds"][0]["games"][0]
    assert shown == data
    assert p.liga.ok("get", p.liga.t(f"games/{game['id']}")) == data

    # Con zona horaria también se entiende.
    r = p.patch(game, {"scheduled_at": "2026-03-07T20:30:00-03:00"})
    assert r.json()["scheduled_at"].startswith("2026-03-07T23:30:00")


def test_partial_update_and_clear(p: Programacion) -> None:
    game = p.games()[0]
    p.patch(
        game,
        {
            "scheduled_at": f"{DAY}T19:00:00",
            "venue_id": p.venue["id"],
            "scorekeeper_user_id": str(p.scorekeeper.user.id),
            "referee_ids": [p.referee["person_id"]],
        },
    )
    # Solo cambia lo que se manda.
    data = p.patch(game, {"referee_ids": [p.referee2["person_id"]]}).json()
    assert data["referee_ids"] == [p.referee2["person_id"]]
    assert data["venue_id"] == p.venue["id"]
    assert data["scheduled_at"] is not None
    assert data["scorekeeper_user_id"] == str(p.scorekeeper.user.id)

    # Null (y la lista vacía) lo borran.
    data = p.patch(
        game,
        {
            "scheduled_at": None,
            "venue_id": None,
            "scorekeeper_user_id": None,
            "referee_ids": [],
        },
    ).json()
    assert data["scheduled_at"] is None
    assert data["venue_id"] is None and data["venue_name"] is None
    assert data["scorekeeper_user_id"] is None and data["scorekeeper_name"] is None
    assert data["referee_ids"] == [] and data["referees"] == []
    assert p.patch(game, {"referee_ids": None}).json()["referee_ids"] == []


def test_validations(client: TestClient, db: Session, p: Programacion) -> None:
    game = p.games()[0]
    other = Liga(client, db)
    other_venue = other.ok(
        "post",
        "venues",
        {"name": "Ajena", "address": "Calle 1", "city": "Rosario", "province": "SF"},
    )
    player = p.person("Pedro", "Jugador", ["player"])
    delegate = create_member(db, client, p.liga.organization, OrgRole.DELEGATE)
    foreign_scorekeeper = create_member(
        db, client, other.organization, OrgRole.SCOREKEEPER
    )
    foreign_referee = other.ok(
        "post",
        "people",
        {
            "first_name": "Árbitro",
            "last_name": "Ajeno",
            "birth_date": "1990-01-01",
            "document_type": "dni",
            "document_number": str(random.randint(10_000_000, 99_999_999)),
            "roles": ["referee"],
        },
    )

    def detail(body: dict[str, Any]) -> str:
        r = p.patch(game, body)
        assert r.status_code == 422, r.text
        return str(r.json()["detail"])

    # Una sede de otra organización.
    assert "sede" in detail({"venue_id": other_venue["id"]})
    assert "sede" in detail({"venue_id": str(uuid.uuid4())})
    # Un planillero sin la membresía en esta organización.
    for user_id in (
        delegate.user.id,
        foreign_scorekeeper.user.id,
        p.liga.admin.user.id,
    ):
        assert "planillero" in detail({"scorekeeper_user_id": str(user_id)})
    # Árbitros sin el rol árbitro en la organización.
    for person_id in (player["person_id"], foreign_referee["person_id"]):
        assert "árbitro" in detail({"referee_ids": [person_id]})
    assert "árbitro" in detail({"referee_ids": [p.referee["person_id"], person_id]})
    # Repetidos o de más.
    assert "dos veces" in detail(
        {"referee_ids": [p.referee["person_id"], p.referee["person_id"]]}
    )
    extra = [p.person("Otro", f"Árbitro {n}", ["referee"]) for n in range(3)]
    assert "hasta 3" in detail(
        {"referee_ids": [x["person_id"] for x in [p.referee, *extra]]}
    )
    # Nada cambió.
    unchanged = p.read_fixture()["rounds"][0]["games"][0]
    assert unchanged["venue_id"] is None and unchanged["referee_ids"] == []


def test_finished_games_are_not_rescheduled(db: Session, p: Programacion) -> None:
    game = p.games()[0]
    row = db.get(Game, uuid.UUID(game["id"]))
    assert row
    row.status = GameStatus.FINAL
    db.add(row)
    db.commit()
    r = p.patch(game, {"venue_id": p.venue["id"]})
    assert r.status_code == 409
    assert "ya terminó" in r.json()["detail"]
    r = p.schedule_round(0, {"day": DAY, "start_time": "19:00", "interval_minutes": 90})
    assert r.status_code == 409


def test_only_the_admin_schedules(
    client: TestClient, db: Session, p: Programacion
) -> None:
    game = p.games()[0]
    for role in (OrgRole.SCOREKEEPER, OrgRole.DELEGATE, OrgRole.REFEREE, OrgRole.COACH):
        member = create_member(db, client, p.liga.organization, role)
        r = p.patch(game, {"venue_id": p.venue["id"]}, member=member)
        assert r.status_code == 403
        r = p.liga.call(
            "post",
            p.liga.t(
                f"groups/{p.group['id']}/rounds/{p.fixture['rounds'][0]['id']}/schedule"
            ),
            {"day": DAY, "start_time": "19:00", "interval_minutes": 90},
            member=member,
        )
        assert r.status_code == 403
        # Pero lo ve.
        r = p.liga.call("get", p.liga.t("games"), member=member)
        assert r.status_code == 200
        assert r.json()["count"] == 21


def test_platform_admin_schedules(
    client: TestClient, db: Session, p: Programacion
) -> None:
    admin = platform_admin(db)
    headers = user_authentication_headers(
        client=client, email=admin.email, password=settings.FIRST_SUPERUSER_PASSWORD
    )
    r = client.patch(
        p.liga.url(p.liga.t(f"games/{p.games()[0]['id']}")),
        headers=headers,
        json={"venue_id": p.venue["id"]},
    )
    assert r.status_code == 200, r.text


def test_cross_access(client: TestClient, db: Session, p: Programacion) -> None:
    game = p.games()[0]
    # Otra organización: su administrador no ve el torneo ni el partido.
    other = Liga(client, db)
    url = f"tournaments/{p.liga.tournament}/games/{game['id']}"
    for method, body in (("get", None), ("patch", {"venue_id": None})):
        r = other.call(method, url, body)
        assert r.status_code == 404
    # Su propio torneo, con el partido de esta organización: tampoco.
    r = other.call("patch", other.t(f"games/{game['id']}"), {"venue_id": None})
    assert r.status_code == 404
    assert "partido" in r.json()["detail"]
    # Otro torneo de la misma organización.
    tournament = p.liga.new_tournament("Clausura 2026")
    r = p.liga.call(
        "patch", f"tournaments/{tournament}/games/{game['id']}", {"venue_id": None}
    )
    assert r.status_code == 404
    r = p.liga.call("get", f"tournaments/{tournament}/games", None)
    assert r.json()["count"] == 0
    r = p.liga.call(
        "get", f"tournaments/{tournament}/games?group_id={p.group['id']}", None
    )
    assert r.status_code == 404
    # Una fecha de otro cuadro, o que no existe.
    for round_id in (str(uuid.uuid4()),):
        r = p.liga.call(
            "post",
            p.liga.t(f"groups/{p.group['id']}/rounds/{round_id}/schedule"),
            {"day": DAY, "start_time": "19:00", "interval_minutes": 90},
        )
        assert r.status_code == 404
        assert "fecha" in r.json()["detail"]
    # Mis partidos de otra organización: no existe.
    r = client.get(
        f"{API}/orgs/{p.liga.organization.slug}/games/mine",
        headers=other.admin.headers,
    )
    assert r.status_code == 404


# --- Programar una fecha ------------------------------------------------------------------


def test_schedule_a_round(p: Programacion) -> None:
    r = p.schedule_round(
        0,
        {
            "day": DAY,
            "start_time": "19:00",
            "interval_minutes": 90,
            "venue_id": p.venue["id"],
        },
    )
    assert r.status_code == 200, r.text
    games = r.json()["rounds"][0]["games"]
    # En el orden en que se muestran: 19:00, 20:30 y 22:00 (hora de Argentina).
    assert [g["id"] for g in games] == [g["id"] for g in p.games()]
    assert [g["scheduled_at"][:16] for g in games] == [
        "2026-03-07T22:00",
        "2026-03-07T23:30",
        "2026-03-08T01:00",
    ]
    assert {g["venue_name"] for g in games} == {"Sociedad Sportiva Devoto (SSD)"}
    assert all(g["warnings"] == [] for g in games)
    # Las otras fechas, sin tocar.
    assert all(g["scheduled_at"] is None for g in r.json()["rounds"][1]["games"])

    # Sin sede, cada partido conserva la suya; con intervalo 0, todos a la misma hora.
    other = p.new_venue("Club Atlético")
    p.patch(games[0], {"venue_id": other["id"]})
    r = p.schedule_round(
        0, {"day": "2026-03-08", "start_time": "10:00", "interval_minutes": 0}
    )
    games = r.json()["rounds"][0]["games"]
    assert [g["venue_name"] for g in games] == [
        "Club Atlético",
        "Sociedad Sportiva Devoto (SSD)",
        "Sociedad Sportiva Devoto (SSD)",
    ]
    assert {g["scheduled_at"][:16] for g in games} == {"2026-03-08T13:00"}
    # Los de la misma sede a la misma hora se pisan.
    assert kinds(games[1]) == ["venue_overlap"] and kinds(games[0]) == []


def test_schedule_round_validations(
    client: TestClient, db: Session, p: Programacion
) -> None:
    other = Liga(client, db)
    other_venue = other.ok(
        "post",
        "venues",
        {"name": "Ajena", "address": "Calle 1", "city": "Rosario", "province": "SF"},
    )
    r = p.schedule_round(
        0,
        {
            "day": DAY,
            "start_time": "19:00",
            "interval_minutes": 90,
            "venue_id": other_venue["id"],
        },
    )
    assert r.status_code == 422
    for interval in (-5, 12 * 60 + 1):
        r = p.schedule_round(
            0, {"day": DAY, "start_time": "19:00", "interval_minutes": interval}
        )
        assert r.status_code == 422
    r = p.schedule_round(
        0, {"day": "7/3/2026", "start_time": "19:00", "interval_minutes": 90}
    )
    assert r.status_code == 422


def test_schedule_a_knockout_round(p: Programacion) -> None:
    """En una llave, los partidos de cada serie en el orden en que se muestran."""
    liga = p.liga
    stage = liga.stage("Fase final")
    semis = liga.group(
        stage,
        name="Copa de Oro",
        format="knockout",
        best_of=3,
        slots={"registration_ids": [r["id"] for r in liga.registrations[:4]]},
    )
    fixture = liga.ok("post", liga.t(f"groups/{semis['id']}/fixture/knockout"))
    first = fixture["rounds"][0]
    r = liga.call(
        "post",
        liga.t(f"groups/{semis['id']}/rounds/{first['id']}/schedule"),
        {"day": DAY, "start_time": "18:00", "interval_minutes": 60},
    )
    assert r.status_code == 200, r.text
    games = r.json()["rounds"][0]["games"]
    assert [g["id"] for g in games] == [g["id"] for g in first["games"]]
    assert [g["scheduled_at"][11:16] for g in games] == [
        "21:00",
        "22:00",
        "23:00",
        "00:00",
        "01:00",
        "02:00",
    ]
    # Cada equipo juega su serie el mismo día: avisa.
    assert "team_same_day" in kinds(games[0])
    # Y el partido sigue mostrando la localía de la serie.
    shown = liga.ok("get", liga.t(f"games/{games[1]['id']}"))
    assert shown["home"] == games[1]["home"]


# --- Avisos ------------------------------------------------------------------------------


def test_warnings(p: Programacion) -> None:
    a, b, c = p.games()
    scorekeeper = str(p.scorekeeper.user.id)
    referee = p.referee["person_id"]
    p.patch(
        a,
        {
            "scheduled_at": f"{DAY}T19:00:00",
            "venue_id": p.venue["id"],
            "scorekeeper_user_id": scorekeeper,
            "referee_ids": [referee],
        },
    )
    # A las 20:00 en la misma sede, con el mismo árbitro y planillero: se pisa.
    data = p.patch(
        b,
        {
            "scheduled_at": f"{DAY}T20:00:00",
            "venue_id": p.venue["id"],
            "scorekeeper_user_id": scorekeeper,
            "referee_ids": [referee],
        },
    ).json()
    assert kinds(data) == ["venue_overlap", "referee_overlap", "scorekeeper_overlap"]
    assert all(w["other_game_id"] == a["id"] for w in data["warnings"])
    messages = [w["message"] for w in data["warnings"]]
    assert messages[0] == (
        "Sociedad Sportiva Devoto (SSD) tiene otro partido a la misma hora: Fecha 1 "
        "de Fase regular, a las 19:00"
    )
    assert messages[1].startswith("Juan Silbato arbitra otro partido")
    assert messages[2].startswith(f"{p.scorekeeper.user.email} es planillero")
    # El otro partido también avisa.
    fixture = p.read_fixture()
    assert kinds(fixture["rounds"][0]["games"][0]) == kinds(data)

    # A las 20:30 ya no se pisan (85 minutos con el reglamento FIBA).
    data = p.patch(b, {"scheduled_at": f"{DAY}T20:30:00"}).json()
    assert data["warnings"] == []

    # Con cuartos de 12 minutos (4 × 12 + 45 = 93), a las 20:30 sí.
    p.liga.ok("patch", p.liga.t(), {"ruleset": {"period_minutes": 12}})
    data = p.liga.ok("get", p.liga.t(f"games/{b['id']}"))
    assert "venue_overlap" in kinds(data)
    # Con cuartos de 8 y el margen del reglamento en 25 (57 minutos), un partido por
    # hora no se pisa: 19:00 y 20:00 en la misma sede.
    p.liga.ok(
        "patch",
        p.liga.t(),
        {"ruleset": {"period_minutes": 8, "schedule_margin_minutes": 25}},
    )
    data = p.patch(b, {"scheduled_at": f"{DAY}T20:00:00"}).json()
    assert data["warnings"] == []
    p.liga.ok(
        "patch",
        p.liga.t(),
        {"ruleset": {"period_minutes": None, "schedule_margin_minutes": None}},
    )

    # Un equipo con dos partidos el mismo día (aunque no se pisen): Fecha 2 a la mañana.
    home = c["home"]["label"]
    other_round = p.fixture["rounds"][1]["games"]
    same_team = next(
        g for g in other_round if home in (g["home"]["label"], g["away"]["label"])
    )
    p.patch(a, {"scheduled_at": None})
    p.patch(b, {"scheduled_at": None})
    p.patch(c, {"scheduled_at": f"{DAY}T22:00:00"})
    data = p.patch(same_team, {"scheduled_at": f"{DAY}T10:00:00"}).json()
    assert kinds(data) == ["team_same_day"]
    assert data["warnings"][0]["message"] == (
        f"{home} juega otro partido el mismo día: Fecha 1 de Fase regular, a las 22:00"
    )
    # Al otro día, no.
    assert (
        p.patch(same_team, {"scheduled_at": "2026-03-08T10:00:00"}).json()["warnings"]
        == []
    )


def test_warnings_across_tournaments(p: Programacion) -> None:
    """La sede y los árbitros se comparten entre los torneos de la organización."""
    liga = p.liga
    p.patch(
        p.games()[0], {"scheduled_at": f"{DAY}T19:00:00", "venue_id": p.venue["id"]}
    )
    clausura = liga.new_tournament("Clausura 2026")
    teams = [r["team"]["id"] for r in liga.registrations[:2]]
    registrations = liga.ok(
        "post", f"tournaments/{clausura}/registrations", {"team_ids": teams}
    )["data"]
    stage = liga.ok("post", f"tournaments/{clausura}/stages", {"name": "Final"})
    group = liga.ok(
        "post",
        f"tournaments/{clausura}/stages/{stage['id']}/groups",
        {
            "name": "Final",
            "format": "round_robin",
            "slots": {"registration_ids": [r["id"] for r in registrations]},
        },
    )
    fixture = liga.ok(
        "post", f"tournaments/{clausura}/groups/{group['id']}/fixture/round-robin"
    )
    game = fixture["rounds"][0]["games"][0]
    r = liga.call(
        "patch",
        f"tournaments/{clausura}/games/{game['id']}",
        {"scheduled_at": f"{DAY}T19:30:00", "venue_id": p.venue["id"]},
    )
    assert r.status_code == 200, r.text
    assert r.json()["warnings"][0]["message"].endswith(
        "Fecha 1 de Fase regular (Apertura 2026), a las 19:00"
    )


# --- Vista por fecha y mis partidos -------------------------------------------------------


def test_tournament_games_by_date(p: Programacion) -> None:
    p.schedule_round(0, {"day": DAY, "start_time": "19:00", "interval_minutes": 90})
    p.schedule_round(
        1, {"day": "2026-03-14", "start_time": "19:00", "interval_minutes": 90}
    )
    data = p.liga.ok("get", p.liga.t("games"))
    assert data["count"] == 21
    games = data["data"]
    # Por día y hora; los que no tienen, al final, en el orden del fixture.
    assert [g["round_name"] for g in games[:6]] == ["Fecha 1"] * 3 + ["Fecha 2"] * 3
    assert all(g["scheduled_at"] is None for g in games[6:])
    assert [g["round_name"] for g in games[6:9]] == ["Fecha 3"] * 3
    first = games[0]
    assert first["tournament_name"] == "Apertura 2026"
    assert first["stage_name"] == "Fase regular"
    assert first["group_name"] == "Fase regular"
    assert first["my_roles"] == []

    # Un rango de días (hora de Argentina, ambos incluidos): las 22:00 del 7 son el 8
    # en UTC, pero cuentan para el 7.
    day = p.liga.ok("get", p.liga.t(f"games?date_from={DAY}&date_to={DAY}"))
    assert day["count"] == 3
    assert [g["round_name"] for g in day["data"]] == ["Fecha 1"] * 3
    since = p.liga.ok("get", p.liga.t("games?date_from=2026-03-08"))
    assert [g["round_name"] for g in since["data"]] == ["Fecha 2"] * 3
    until = p.liga.ok("get", p.liga.t("games?date_to=2026-03-07"))
    assert until["count"] == 3

    # Por cuadro.
    stage = p.liga.stage("Fase final")
    plata = p.liga.group(
        stage,
        name="Copa de Plata",
        format="round_robin",
        slots={"registration_ids": [r["id"] for r in p.liga.registrations[:3]]},
    )
    p.liga.ok("post", p.liga.t(f"groups/{plata['id']}/fixture/round-robin"))
    assert p.liga.ok("get", p.liga.t("games"))["count"] == 24
    only = p.liga.ok("get", p.liga.t(f"games?group_id={plata['id']}"))
    assert only["count"] == 3
    assert {g["group_name"] for g in only["data"]} == {"Copa de Plata"}


def test_my_games(client: TestClient, db: Session, p: Programacion) -> None:
    a, b, c = p.games()
    scorekeeper = str(p.scorekeeper.user.id)
    p.patch(b, {"scheduled_at": f"{DAY}T19:00:00", "scorekeeper_user_id": scorekeeper})
    p.patch(
        a, {"scheduled_at": f"{DAY}T22:00:00", "referee_ids": [p.referee["person_id"]]}
    )
    p.patch(
        c, {"scorekeeper_user_id": scorekeeper, "referee_ids": [p.referee["person_id"]]}
    )

    def mine(member: Member) -> list[dict[str, Any]]:
        r = client.get(
            f"{API}/orgs/{p.liga.organization.slug}/games/mine", headers=member.headers
        )
        assert r.status_code == 200, r.text
        assert r.json()["count"] == len(r.json()["data"])
        data: list[dict[str, Any]] = r.json()["data"]
        return data

    # El planillero: por fecha, los que no tienen al final.
    games = mine(p.scorekeeper)
    assert [g["id"] for g in games] == [b["id"], c["id"]]
    assert all(g["my_roles"] == ["scorekeeper"] for g in games)
    assert games[0]["tournament_name"] == "Apertura 2026"
    assert games[0]["round_name"] == "Fecha 1"

    # El árbitro, por la persona que reclamó.
    referee = create_member(db, client, p.liga.organization, OrgRole.REFEREE)
    assert mine(referee) == []
    person = db.get(Person, uuid.UUID(p.referee["person_id"]))
    assert person
    person.user_id = referee.user.id
    db.add(person)
    db.commit()
    games = mine(referee)
    assert [g["id"] for g in games] == [a["id"], c["id"]]
    assert all(g["my_roles"] == ["referee"] for g in games)
    assert games[0]["referees"][0]["name"] == "Juan Silbato"

    # Planillero y árbitro del mismo partido.
    org_service.add_membership(
        db,
        organization=p.liga.organization,
        user=referee.user,
        role=OrgRole.SCOREKEEPER,
    )
    p.patch(c, {"scorekeeper_user_id": str(referee.user.id)})
    both = next(g for g in mine(referee) if g["id"] == c["id"])
    assert both["my_roles"] == ["scorekeeper", "referee"]

    # Un miembro sin partidos.
    assert mine(p.liga.admin) == []


# --- Lo que no se borra con partidos asignados ---------------------------------------------


def test_venue_with_games_is_not_deleted(db: Session, p: Programacion) -> None:
    a, b, _ = p.games()
    p.patch(a, {"venue_id": p.venue["id"]})
    p.patch(b, {"venue_id": p.venue["id"]})
    r = p.liga.call("delete", f"venues/{p.venue['id']}")
    assert r.status_code == 409
    assert "2 partidos sin terminar" in r.json()["detail"]

    # Los partidos que terminaron no frenan el borrado (quedan sin sede).
    row = db.get(Game, uuid.UUID(a["id"]))
    assert row
    row.status = GameStatus.FINAL
    db.add(row)
    db.commit()
    r = p.liga.call("delete", f"venues/{p.venue['id']}")
    assert "1 partido sin terminar" in r.json()["detail"]
    p.patch(b, {"venue_id": None})
    r = p.liga.call("delete", f"venues/{p.venue['id']}")
    assert r.status_code == 200, r.text
    db.refresh(row)
    assert row.venue_id is None


def test_scorekeeper_with_games_keeps_the_role(p: Programacion) -> None:
    game = p.games()[0]
    p.patch(game, {"scorekeeper_user_id": str(p.scorekeeper.user.id)})
    members = p.liga.ok("get", "members")["data"]
    membership = next(m for m in members if m["user_id"] == str(p.scorekeeper.user.id))
    r = p.liga.call("delete", f"members/{membership['membership_id']}")
    assert r.status_code == 409
    assert "es planillero de 1 partido sin terminar" in r.json()["detail"]
    p.patch(game, {"scorekeeper_user_id": None})
    r = p.liga.call("delete", f"members/{membership['membership_id']}")
    assert r.status_code == 200, r.text


def test_referee_with_games_keeps_the_role(p: Programacion) -> None:
    game = p.games()[0]
    referee = p.referee["person_id"]
    p.patch(game, {"referee_ids": [referee]})
    r = p.liga.call("patch", f"people/{referee}", {"roles": ["player"]})
    assert r.status_code == 409
    assert "Juan Silbato es árbitro de 1 partido sin terminar" in r.json()["detail"]
    # Sumarle otro rol sí se puede.
    r = p.liga.call("patch", f"people/{referee}", {"roles": ["referee", "coach"]})
    assert r.status_code == 200, r.text
    # Tampoco se lo quita de la organización.
    r = p.liga.call("delete", f"people/{referee}")
    assert r.status_code == 409
    assert "es árbitro de 1 partido" in r.json()["detail"]

    p.patch(game, {"referee_ids": []})
    r = p.liga.call("patch", f"people/{referee}", {"roles": ["coach"]})
    assert r.status_code == 200, r.text
    r = p.liga.call("delete", f"people/{referee}")
    assert r.status_code == 200, r.text


def test_merge_moves_referee_assignments(
    client: TestClient, db: Session, p: Programacion
) -> None:
    a, b, _ = p.games()
    p.patch(a, {"referee_ids": [p.referee["person_id"]]})
    p.patch(b, {"referee_ids": [p.referee["person_id"], p.referee2["person_id"]]})
    admin = platform_admin(db)
    headers = user_authentication_headers(
        client=client, email=admin.email, password=settings.FIRST_SUPERUSER_PASSWORD
    )
    r = client.post(
        f"{API}/platform/people/merge",
        headers=headers,
        json={
            "source_person_id": p.referee["person_id"],
            "target_person_id": p.referee2["person_id"],
        },
    )
    assert r.status_code == 200, r.text
    games = p.read_fixture()["rounds"][0]["games"]
    assert games[0]["referee_ids"] == [p.referee2["person_id"]]
    # Si los dos arbitraban el mismo partido, queda uno.
    assert games[1]["referee_ids"] == [p.referee2["person_id"]]
    assert (
        db.exec(
            select(Person).where(Person.id == uuid.UUID(p.referee["person_id"]))
        ).first()
        is None
    )
