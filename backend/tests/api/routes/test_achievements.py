"""Logros por la API pública (E12.1): el récord personal cruza organizaciones en orden
cronológico, una corrección de la planilla que baja el récord lo saca, los menores no
tienen logros públicos, la demo no se mezcla con lo real y acceso cruzado."""

import uuid
from collections.abc import Collection
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Person, Plan
from tests.api.routes.test_career import mark_demo
from tests.api.routes.test_lineups import Alineacion
from tests.utils.liga import Liga
from tests.utils.utils import unique_document

API = settings.API_V1_STR
# Los tipos de E12.1. Las pruebas de este archivo miran solo esos: los que suman las
# tareas siguientes (hitos y rachas de E12.2, premios de E12.3, MVP del público de
# E12.6) tienen sus propias pruebas, que piden los suyos con `kinds`.
E12_1_KINDS = frozenset(
    {"personal_record", "first_double_double", "first_triple_double"}
)


class Equipo:
    """El equipo local de una liga de prueba y sus partidos, para jugar varios con la
    misma persona."""

    def __init__(self, client: TestClient, db: Session) -> None:
        self.a = Alineacion(client, db)
        self.liga = self.a.liga
        self.registration = self.a.home
        games = self.liga.ok("get", self.liga.t("games"))["data"]
        self.games = [
            g
            for g in games
            if self.registration
            in (g["home"]["registration_id"], g["away"]["registration_id"])
        ]

    def entry(self, index: int = 0) -> dict[str, Any]:
        entry: dict[str, Any] = self.a.roster[self.registration][index]
        return entry

    def add_player(self, person: Person) -> dict[str, Any]:
        """La misma persona (por su documento) en el plantel de este equipo."""
        entry: dict[str, Any] = self.liga.ok(
            "post",
            self.liga.t(f"registrations/{self.registration}/roster/new-player"),
            {
                "first_name": person.first_name,
                "last_name": person.last_name,
                "birth_date": person.birth_date.isoformat(),
                "document_type": person.document_type,
                "document_number": person.document_number,
                "jersey_number": 99,
            },
        )
        self.a.roster[self.registration].append(entry)
        return entry

    def play(
        self, number: int, when: str, entry: dict[str, Any], **stats: int
    ) -> dict[str, Any]:
        """Juega el partido `number` del equipo el día `when` y carga la planilla de
        `entry` con esos números (`points` se carga como dobles y un libre)."""
        game: dict[str, Any] = self.games[number]
        g = f"games/{game['id']}"
        teammates = [
            e for e in self.a.roster[self.registration] if e["id"] != entry["id"]
        ]
        self.liga.ok("patch", self.liga.t(g), {"scheduled_at": f"{when}T21:00:00"})
        self.liga.ok(
            "put",
            self.liga.t(f"{g}/lineups/{self.registration}"),
            {
                "players": [
                    {"roster_entry_id": e["id"], "starter": True}
                    for e in [entry, *teammates[:4]]
                ]
            },
        )
        self.liga.ok("post", self.liga.t(f"{g}/status"), {"status": "live"})
        self.liga.ok(
            "put", self.liga.t(f"{g}/result"), {"home_score": 80, "away_score": 70}
        )
        self.liga.ok("post", self.liga.t(f"{g}/status"), {"status": "final"})
        self.box(number, entry, **stats)
        return game

    def box(self, number: int, entry: dict[str, Any], **stats: int) -> None:
        points = stats.pop("points", 0)
        line = {
            "roster_entry_id": entry["id"],
            "two_made": points // 2,
            "two_attempted": points // 2,
            "free_made": points % 2,
            "free_attempted": points % 2,
            **stats,
        }
        self.liga.ok(
            "put",
            self.liga.t(
                f"games/{self.games[number]['id']}/box-score/{self.registration}"
            ),
            {"lines": [line]},
        )

    def game_achievements(
        self, number: int, kinds: Collection[str] | None = E12_1_KINDS
    ) -> list[dict[str, Any]]:
        r = self.liga.client.get(
            f"{API}/public/orgs/{self.liga.organization.slug}/tournaments/"
            f"{self.liga.tournament}/games/{self.games[number]['id']}/achievements"
        )
        assert r.status_code == 200, r.text
        data: list[dict[str, Any]] = r.json()["achievements"]
        return [a for a in data if kinds is None or a["kind"] in kinds]


def person_achievements(
    client: TestClient, person_id: str, kinds: Collection[str] | None = E12_1_KINDS
) -> list[dict[str, Any]]:
    r = client.get(f"{API}/public/people/{person_id}/achievements")
    assert r.status_code == 200, r.text
    data: list[dict[str, Any]] = r.json()["achievements"]
    return [a for a in data if kinds is None or a["kind"] in kinds]


def records(found: list[dict[str, Any]], stat: str = "points") -> list[Any]:
    return [
        (a["value"], a["previous"], a["current"])
        for a in found
        if a["kind"] == "personal_record" and a["stat"] == stat
    ]


def test_record_across_two_organizations_and_a_correction(
    client: TestClient, db: Session
) -> None:
    a = Equipo(client, db)
    player = a.entry()
    person_id = player["person_id"]
    a.play(0, "2027-03-01", player, points=12)
    a.play(1, "2027-03-08", player, points=25)
    a.play(2, "2027-03-15", player, points=14)
    # Tres partidos: todavía no hay récord (el primero solo fija la marca).
    assert records(person_achievements(client, person_id)) == []

    # La misma persona juega en otra organización: el récord es el de las dos.
    b = Equipo(client, db)
    person = db.get(Person, uuid.UUID(person_id))
    assert person
    in_b = b.add_player(person)
    assert in_b["person_id"] == person_id
    # Se carga después pero se jugó antes: cuenta por la fecha del partido.
    a.play(3, "2027-03-29", player, points=27)
    b.play(0, "2027-03-22", in_b, points=24)  # no supera los 25 de la otra liga
    b.play(1, "2027-04-05", in_b, points=31)

    assert b.game_achievements(0) == []
    found = person_achievements(client, person_id)
    assert records(found) == [(31, 27, True), (27, 25, False)]
    # Sin tiros errados, la valoración también es récord: una línea por cada uno.
    latest, efficiency = b.game_achievements(1)
    assert latest["kind"] == "personal_record" and latest["value"] == 31
    assert (latest["stat"], efficiency["stat"]) == ("points", "efficiency")
    assert latest["organization_slug"] == b.liga.organization.slug
    assert latest["name"] == f"{person.first_name} {person.last_name}"
    assert latest["line"]["points"] == 31 and latest["round_name"]
    assert latest["opponent_name"]
    assert a.game_achievements(3)[0]["value"] == 27

    # Una corrección de la planilla que baja el récord lo saca.
    b.box(1, in_b, points=20)
    assert b.game_achievements(1) == []
    assert records(person_achievements(client, person_id)) == [(27, 25, True)]


def test_first_double_and_triple_double(client: TestClient, db: Session) -> None:
    a = Equipo(client, db)
    player = a.entry()
    a.play(0, "2027-03-01", player, points=12, defensive_rebounds=10)
    a.play(1, "2027-03-08", player, points=10, defensive_rebounds=10, assists=10)
    a.play(2, "2027-03-15", player, points=20, defensive_rebounds=12)
    [double] = a.game_achievements(0)
    assert double["kind"] == "first_double_double"
    assert double["stats"] == ["points", "rebounds"]
    assert [x["kind"] for x in a.game_achievements(1)] == ["first_triple_double"]
    assert a.game_achievements(2) == []
    found = person_achievements(client, player["person_id"])
    # Del más nuevo al más viejo.
    assert [x["kind"] for x in found] == ["first_triple_double", "first_double_double"]


def test_keys_are_unique_in_the_game(client: TestClient, db: Session) -> None:
    """Dos jugadores con el mismo logro en el mismo partido: cada uno con su clave (la
    página del partido las usa para identificar cada línea)."""
    a = Equipo(client, db)
    first, second = a.entry(0), a.entry(1)
    a.play(0, "2027-03-01", first)
    double = {"two_made": 5, "two_attempted": 5, "defensive_rebounds": 10}
    a.liga.ok(
        "put",
        a.liga.t(f"games/{a.games[0]['id']}/box-score/{a.registration}"),
        {
            "lines": [
                {"roster_entry_id": first["id"], **double},
                {"roster_entry_id": second["id"], **double},
            ]
        },
    )
    found = a.game_achievements(0)
    assert [x["kind"] for x in found] == ["first_double_double"] * 2
    assert len({x["key"] for x in found}) == 2
    # Y la de cada uno es la misma en su página.
    mine = person_achievements(client, first["person_id"])
    assert mine[0]["key"] in {x["key"] for x in found}


def test_a_minor_has_no_public_achievements(client: TestClient, db: Session) -> None:
    a = Equipo(client, db)
    minor = a.liga.ok(
        "post",
        a.liga.t(f"registrations/{a.registration}/roster/new-player"),
        {
            "first_name": "Tomás",
            "last_name": "Pequeño",
            "birth_date": "2012-05-01",
            "document_type": "dni",
            "document_number": unique_document(),
            "jersey_number": 77,
        },
    )
    a.play(0, "2027-03-01", minor, points=12, defensive_rebounds=10, assists=10)
    for number, points in ((1, 12), (2, 14), (3, 30)):
        a.play(number, f"2027-03-0{number + 1}", minor, points=points)
    assert person_achievements(client, minor["person_id"]) == []
    assert all(a.game_achievements(n) == [] for n in range(4))
    r = client.get(f"{API}/public/people/{uuid.uuid4()}/achievements")
    assert r.status_code == 404


def test_demo_does_not_mix_with_real(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    real = Equipo(client, db)
    player = real.entry()
    person = db.get(Person, uuid.UUID(player["person_id"]))
    assert person
    for number, points in enumerate((12, 14, 16)):
        real.play(number, f"2027-03-0{number + 1}", player, points=points)
    demo = Equipo(client, db)
    mark_demo(client, superuser_token_headers, demo.liga.organization)
    in_demo = demo.add_player(person)
    demo.play(0, "2027-03-20", in_demo, points=40, defensive_rebounds=10)
    # En la demo no hay logros de quien juega en una real (ni récord ni doble-doble).
    assert demo.game_achievements(0) == []
    assert person_achievements(client, player["person_id"]) == []

    # Quien juega solo en organizaciones de demo tiene sus logros entre ellas.
    only_demo = demo.entry(1)
    demo.play(1, "2027-03-27", only_demo, points=10, defensive_rebounds=10)
    assert [x["kind"] for x in demo.game_achievements(1)] == ["first_double_double"]


def test_cross_access_and_plan(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    a = Equipo(client, db)
    player = a.entry()
    a.play(0, "2027-03-01", player, points=12, defensive_rebounds=10)
    game = a.games[0]["id"]
    other = Liga(client, db)
    slug = a.liga.organization.slug
    # El partido con el torneo de otra organización, o desde otra organización: 404.
    for path in (
        f"{slug}/tournaments/{other.tournament}/games/{game}",
        f"{other.organization.slug}/tournaments/{a.liga.tournament}/games/{game}",
        f"no-existe/tournaments/{a.liga.tournament}/games/{game}",
    ):
        r = client.get(f"{API}/public/orgs/{path}/achievements")
        assert r.status_code == 404, path
    assert len(a.game_achievements(0)) == 1

    # Una organización que no publica estadísticas por jugador no suma logros.
    plan = Plan(
        code=f"publico-{uuid.uuid4().hex[:8]}", name="Público", features=["public_site"]
    )
    db.add(plan)
    db.commit()
    r = client.patch(
        f"{API}/organizations/{a.liga.organization.id}",
        headers=superuser_token_headers,
        json={"plan_code": plan.code},
    )
    assert r.status_code == 200, r.text
    assert a.game_achievements(0) == []
    assert person_achievements(client, player["person_id"]) == []


def test_unfinished_game_has_no_achievements(client: TestClient, db: Session) -> None:
    a = Equipo(client, db)
    assert a.game_achievements(0) == []


def test_the_achievement_brings_its_tournament_sponsor(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    """Para la placa del logro (E12.4): el sponsor del torneo donde pasó, solo si el
    plan de su organización lo incluye."""
    a = Equipo(client, db)
    player = a.entry()
    a.play(0, "2027-03-01", player, points=12, defensive_rebounds=10)
    [double] = a.game_achievements(0)
    assert double["sponsor"] is None

    a.liga.ok("put", a.liga.t("sponsor"), {"name": "La Espiga"})
    [double] = a.game_achievements(0)
    assert double["sponsor"] == {"name": "La Espiga", "logo_url": None}
    [mine] = person_achievements(client, player["person_id"])
    assert mine["sponsor"] == {"name": "La Espiga", "logo_url": None}

    # Sin la función en el plan, la placa sale sin sponsor (y el logro sigue).
    plan = Plan(
        code=f"sin-sponsor-{uuid.uuid4().hex[:8]}",
        name="Sin sponsor",
        features=["public_site", "player_stats"],
    )
    db.add(plan)
    db.commit()
    r = client.patch(
        f"{API}/organizations/{a.liga.organization.id}",
        headers=superuser_token_headers,
        json={"plan_code": plan.code},
    )
    assert r.status_code == 200, r.text
    [double] = a.game_achievements(0)
    assert double["sponsor"] is None
