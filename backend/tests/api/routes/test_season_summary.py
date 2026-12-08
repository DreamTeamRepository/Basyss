"""Resumen de temporada por la API pública (E12.7): existe solo con el torneo terminado,
compara con el torneo anterior de la persona aunque sea de otra organización, un menor
no tiene resumen, la demo no se compara con lo real y acceso cruzado."""

import random
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Person, Plan
from tests.api.routes.test_career import mark_demo
from tests.utils.liga import Liga, regular_season

API = settings.API_V1_STR
# Cuatro equipos: seis partidos en tres fechas, tres de cada equipo.
CUATRO = [
    ("Maxikiosco Tato", "MKT"),
    ("Tiro y Gimnasia", "TyG"),
    ("Río Uruguay Seguros", "RUS"),
    ("Balcap", "BAL"),
]


class Torneo:
    """Un torneo todos contra todos de cuatro equipos con sus planteles, para jugar los
    partidos de un equipo con planilla y terminar el resto."""

    def __init__(self, client: TestClient, db: Session) -> None:
        self.client = client
        self.db = db
        self.liga = Liga(client, db, teams=CUATRO)
        _, group = regular_season(self.liga)
        self.liga.ok("post", self.liga.t(f"groups/{group['id']}/fixture/round-robin"))
        self.home = self.liga.registrations[0]["id"]
        self.roster: dict[str, list[dict[str, Any]]] = {self.home: []}
        for n in range(1, 7):
            self.new_player(f"Jugador {n}")
        self.all_games = self.liga.ok("get", self.liga.t("games"))["data"]
        self.games = [
            g
            for g in self.all_games
            if self.home in (g["home"]["registration_id"], g["away"]["registration_id"])
        ]

    @property
    def slug(self) -> str:
        return self.liga.organization.slug

    def new_player(
        self,
        first_name: str,
        last_name: str = "Prueba",
        birth_date: str = "1995-01-01",
        document_number: str | None = None,
    ) -> dict[str, Any]:
        entry: dict[str, Any] = self.liga.ok(
            "post",
            self.liga.t(f"registrations/{self.home}/roster/new-player"),
            {
                "first_name": first_name,
                "last_name": last_name,
                "birth_date": birth_date,
                "document_type": "dni",
                "document_number": document_number
                or str(random.randint(10_000_000, 99_999_999)),
                "jersey_number": len(self.roster[self.home]) + 1,
            },
        )
        self.roster[self.home].append(entry)
        return entry

    def add_person(self, person: Person) -> dict[str, Any]:
        """La misma persona (por su documento) en el plantel de este equipo."""
        return self.new_player(
            person.first_name,
            person.last_name,
            person.birth_date.isoformat(),
            person.document_number,
        )

    def play(
        self, number: int, when: str, lines: dict[str, dict[str, int]]
    ) -> dict[str, Any]:
        """Juega el partido `number` del equipo el día `when` (gana 80-70) con la
        planilla de cada entrada (`points` se carga como dobles y un libre; `threes`,
        como triples)."""
        game: dict[str, Any] = self.games[number]
        g = f"games/{game['id']}"
        players = [e for e in self.roster[self.home] if e["id"] in lines]
        others = [e for e in self.roster[self.home] if e["id"] not in lines]
        self.liga.ok("patch", self.liga.t(g), {"scheduled_at": f"{when}T21:00:00"})
        self.liga.ok(
            "put",
            self.liga.t(f"{g}/lineups/{self.home}"),
            {
                "players": [
                    {"roster_entry_id": e["id"], "starter": True}
                    for e in [*players, *others][:5]
                ]
            },
        )
        self.liga.ok("post", self.liga.t(f"{g}/status"), {"status": "live"})
        home = game["home"]["registration_id"] == self.home
        self.liga.ok(
            "put",
            self.liga.t(f"{g}/result"),
            {"home_score": 80 if home else 70, "away_score": 70 if home else 80},
        )
        self.liga.ok("post", self.liga.t(f"{g}/status"), {"status": "final"})
        self.liga.ok(
            "put",
            self.liga.t(f"{g}/box-score/{self.home}"),
            {"lines": [box_line(entry, **stats) for entry, stats in lines.items()]},
        )
        return game

    def finish_the_rest(self) -> None:
        """Termina los partidos que faltan con su resultado (sin planilla)."""
        mine = {g["id"] for g in self.games}
        for game in self.all_games:
            if game["id"] in mine:
                continue
            g = f"games/{game['id']}"
            # Cargar el resultado de un partido programado lo finaliza.
            done = self.liga.ok(
                "put", self.liga.t(f"{g}/result"), {"home_score": 60, "away_score": 50}
            )
            assert done["status"] == "final"

    def summary(self, person_id: str) -> Any:
        r = self.client.get(
            f"{API}/public/orgs/{self.slug}/tournaments/{self.liga.tournament}"
            f"/players/{person_id}/season-summary"
        )
        assert r.status_code == 200, r.text
        return r.json()


def box_line(entry_id: str, points: int = 0, threes: int = 0, **stats: int) -> Any:
    return {
        "roster_entry_id": entry_id,
        "two_made": points // 2,
        "two_attempted": points // 2 + 1,
        "free_made": points % 2,
        "free_attempted": points % 2,
        "three_made": threes,
        "three_attempted": 2 * threes,
        **stats,
    }


def test_the_summary_waits_for_the_tournament_and_compares_with_the_previous(
    client: TestClient, db: Session
) -> None:
    # Su torneo anterior, en otra organización y antes.
    before = Torneo(client, db)
    first = before.roster[before.home][0]
    person = db.get(Person, uuid.UUID(first["person_id"]))
    assert person
    before.play(0, "2027-02-01", {first["id"]: {"points": 10}})
    before.play(1, "2027-02-08", {first["id"]: {"points": 6, "threes": 1}})

    t = Torneo(client, db)
    player = t.add_person(person)
    assert player["person_id"] == first["person_id"]
    star = t.roster[t.home][0]
    t.play(0, "2027-03-01", {player["id"]: {"points": 12}, star["id"]: {"points": 30}})
    t.play(
        1,
        "2027-03-08",
        {
            player["id"]: {"points": 20, "threes": 2, "defensive_rebounds": 10},
            star["id"]: {"points": 30},
        },
    )
    t.play(2, "2027-03-15", {player["id"]: {"points": 16}, star["id"]: {"points": 30}})
    # Jugó todos sus partidos, pero el torneo todavía no terminó: no hay resumen.
    assert t.summary(player["person_id"]) is None

    t.finish_the_rest()
    summary = t.summary(player["person_id"])
    assert summary["name"] == f"{person.first_name} {person.last_name}"
    assert summary["tournament_name"] == "Apertura 2026"
    assert summary["team_name"] == "Maxikiosco Tato"
    assert summary["team_short_name"] == "MKT"
    totals = summary["totals"]
    # 12 + 26 (20 + dos triples) + 16 puntos en tres partidos.
    assert (totals["games"], totals["points"]) == (3, 54)
    assert totals["points_average"] == 18.0
    assert (totals["three_made"], totals["three_attempted"]) == (2, 4)
    assert totals["three_percent"] == 50.0
    # Segundo goleador detrás del compañero de 30 por partido.
    points = next(p for p in summary["leaders"] if p["stat"] == "points")
    assert (points["position"], points["ranked"], points["average"]) == (2, 2, 18.0)
    # Primero en rebotes; en asistencias ninguno tiene, así que no es un lugar.
    assert summary["leaders"][0]["position"] == 1
    assert "assists" not in {p["stat"] for p in summary["leaders"]}
    # El mejor partido: el del doble-doble, con el rival y el resultado.
    best = summary["best_game"]
    assert best["game_id"] == t.games[1]["id"]
    assert (best["line"]["points"], best["line"]["rebounds"]) == (26, 10)
    assert (best["team_score"], best["opponent_score"]) == (80, 70)
    assert best["opponent_name"] and best["opponent_short_name"]
    # Compara con su torneo anterior, de la otra organización.
    previous = summary["previous"]
    assert previous["organization_slug"] == before.slug
    assert previous["tournament_id"] == before.liga.tournament
    assert (previous["totals"]["games"], previous["totals"]["points"]) == (2, 19)
    assert previous["totals"]["points_average"] == 9.5
    # Sus logros del torneo: el primer doble-doble (en la otra liga no tuvo).
    kinds = [a["kind"] for a in summary["achievements"]]
    assert "first_double_double" in kinds
    assert all(a["tournament_id"] == t.liga.tournament for a in summary["achievements"])
    # MVP del partido solo en el del doble-doble: en los otros, el compañero.
    assert summary["awards"]["game_mvp"] == 1

    # El torneo anterior no tiene uno anterior a él (y todavía no terminó).
    assert before.summary(first["person_id"]) is None
    # Quien no jugó en el torneo no tiene resumen.
    assert t.summary(t.roster[t.home][1]["person_id"]) is None
    assert t.summary(str(uuid.uuid4())) is None


def test_the_first_tournament_has_no_comparison(
    client: TestClient, db: Session
) -> None:
    t = Torneo(client, db)
    player = t.roster[t.home][0]
    for number in range(3):
        t.play(number, f"2027-03-0{number + 1}", {player["id"]: {"points": 10}})
    t.finish_the_rest()
    summary = t.summary(player["person_id"])
    assert summary["previous"] is None
    assert summary["totals"]["games"] == 3
    assert summary["sponsor"] is None


def test_a_minor_has_no_summary(client: TestClient, db: Session) -> None:
    t = Torneo(client, db)
    minor = t.new_player("Tomás", "Pequeño", birth_date="2012-05-01")
    for number in range(3):
        t.play(number, f"2027-03-0{number + 1}", {minor["id"]: {"points": 20}})
    t.finish_the_rest()
    assert t.summary(minor["person_id"]) is None


def test_demo_never_compares_with_real(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    real = Torneo(client, db)
    first = real.roster[real.home][0]
    person = db.get(Person, uuid.UUID(first["person_id"]))
    assert person
    real.play(0, "2027-02-01", {first["id"]: {"points": 10}})

    demo = Torneo(client, db)
    mark_demo(client, superuser_token_headers, demo.liga.organization)
    in_demo = demo.add_person(person)
    for number in range(3):
        demo.play(number, f"2027-03-0{number + 1}", {in_demo["id"]: {"points": 14}})
    demo.finish_the_rest()
    # En la demo hay resumen, pero sin compararlo con su torneo real.
    summary = demo.summary(in_demo["person_id"])
    assert summary["totals"]["points"] == 42
    assert summary["previous"] is None

    # Y una real nunca compara con un torneo de demo.
    later = Torneo(client, db)
    in_later = later.add_person(person)
    for number in range(3):
        later.play(number, f"2027-04-0{number + 1}", {in_later["id"]: {"points": 8}})
    later.finish_the_rest()
    previous = later.summary(in_later["person_id"])["previous"]
    assert previous["organization_slug"] == real.slug


def test_cross_access_and_plan(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    t = Torneo(client, db)
    player = t.roster[t.home][0]
    for number in range(3):
        t.play(number, f"2027-03-0{number + 1}", {player["id"]: {"points": 10}})
    t.finish_the_rest()
    t.liga.ok("put", t.liga.t("sponsor"), {"name": "La Espiga"})
    assert t.summary(player["person_id"])["sponsor"]["name"] == "La Espiga"

    other = Torneo(client, db)
    person = player["person_id"]
    # El torneo de otra organización, o desde otra organización: 404.
    for path in (
        f"{t.slug}/tournaments/{other.liga.tournament}",
        f"{other.slug}/tournaments/{t.liga.tournament}",
        f"no-existe/tournaments/{t.liga.tournament}",
    ):
        r = client.get(f"{API}/public/orgs/{path}/players/{person}/season-summary")
        assert r.status_code == 404, path
    # Una persona de otra organización no tiene resumen en este torneo.
    assert t.summary(other.roster[other.home][0]["person_id"]) is None

    # Sin estadísticas por jugador en el plan, no hay resumen (404).
    plan = Plan(
        code=f"publico-{uuid.uuid4().hex[:8]}", name="Público", features=["public_site"]
    )
    db.add(plan)
    db.commit()
    r = client.patch(
        f"{API}/organizations/{t.liga.organization.id}",
        headers=superuser_token_headers,
        json={"plan_code": plan.code},
    )
    assert r.status_code == 200, r.text
    r = client.get(
        f"{API}/public/orgs/{t.slug}/tournaments/{t.liga.tournament}"
        f"/players/{person}/season-summary"
    )
    assert r.status_code == 404
