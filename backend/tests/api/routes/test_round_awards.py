"""MVP de la fecha y equipo ideal de la fecha por la API pública (E12.3): salen solo con
la fecha completa, los W.O. no cuentan ni bloquean, el desempate, el menor con inicial,
la serie que ya tiene ganador, los logros de la persona (cuántas veces fue MVP del
partido) y acceso cruzado."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Plan
from tests.api.routes.test_knockout_fixtures import build, knockout
from tests.utils.liga import LIGA_EMPRESARIAL, Liga
from tests.utils.utils import unique_document

API = settings.API_V1_STR


class Torneo:
    """Una liga de cuatro equipos (dos partidos por fecha) con cinco jugadores en cada
    plantel, para jugar partidos con la planilla que haga falta."""

    def __init__(self, client: TestClient, db: Session, teams: int = 4) -> None:
        self.client = client
        self.liga = Liga(client, db, LIGA_EMPRESARIAL[:teams])
        self.roster: dict[str, list[dict[str, Any]]] = {}
        self.jerseys = 0
        self.names = {r["id"]: r["team"]["name"] for r in self.liga.registrations}
        for registration in self.liga.registrations:
            short = registration["team"]["short_name"]
            self.roster[registration["id"]] = [
                self.player(registration["id"], f"Jugador {n}", short)
                for n in range(1, 6)
            ]

    def round_robin(self, legs: int = 1) -> list[dict[str, Any]]:
        stage = self.liga.stage("Fase regular")
        group = self.liga.group(
            stage,
            name="Fase regular",
            format="round_robin",
            legs=legs,
            slots=self.liga.all_registrations(),
        )
        fixture = self.liga.ok(
            "post", self.liga.t(f"groups/{group['id']}/fixture/round-robin")
        )
        rounds: list[dict[str, Any]] = fixture["rounds"]
        return rounds

    def player(
        self,
        registration: str,
        first: str,
        last: str,
        birth_date: str = "1995-01-01",
        replace: int | None = None,
    ) -> dict[str, Any]:
        """Un jugador nuevo en el plantel (en lugar del número `replace` del quinteto, si
        se pide, para que juegue)."""
        self.jerseys += 1
        entry: dict[str, Any] = self.liga.ok(
            "post",
            self.liga.t(f"registrations/{registration}/roster/new-player"),
            {
                "first_name": first,
                "last_name": last,
                "birth_date": birth_date,
                "document_type": "dni",
                "document_number": unique_document(),
                "jersey_number": self.jerseys,
            },
        )
        if replace is not None:
            self.roster[registration][replace] = entry
        return entry

    def play(
        self,
        game: dict[str, Any],
        lines: dict[str, dict[str, int]],
        home_score: int = 80,
        away_score: int = 70,
    ) -> None:
        """Juega el partido y carga la planilla de cada equipo con las líneas de `lines`
        (id de la entrada del plantel -> números; `points` va como dobles y un libre)."""
        g = f"games/{game['id']}"
        sides = (game["home"]["registration_id"], game["away"]["registration_id"])
        for registration in sides:
            self.liga.ok(
                "put",
                self.liga.t(f"{g}/lineups/{registration}"),
                {
                    "players": [
                        {"roster_entry_id": e["id"], "starter": True}
                        for e in self.roster[registration]
                    ]
                },
            )
        self.liga.ok("post", self.liga.t(f"{g}/status"), {"status": "live"})
        self.liga.ok(
            "put",
            self.liga.t(f"{g}/result"),
            {"home_score": home_score, "away_score": away_score},
        )
        self.liga.ok("post", self.liga.t(f"{g}/status"), {"status": "final"})
        self.box(game, lines)

    def box(self, game: dict[str, Any], lines: dict[str, dict[str, int]]) -> None:
        """Carga (o corrige) la planilla de los dos equipos."""
        g = f"games/{game['id']}"
        sides = (game["home"]["registration_id"], game["away"]["registration_id"])
        for registration in sides:
            box = []
            for entry in self.roster[registration]:
                stats = dict(lines.get(entry["id"], {}))
                points = stats.pop("points", 0)
                box.append(
                    {
                        "roster_entry_id": entry["id"],
                        "two_made": points // 2,
                        "two_attempted": points // 2,
                        "free_made": points % 2,
                        "free_attempted": points % 2,
                        **stats,
                    }
                )
            self.liga.ok(
                "put", self.liga.t(f"{g}/box-score/{registration}"), {"lines": box}
            )

    def forfeit(self, game: dict[str, Any]) -> None:
        self.liga.ok(
            "put",
            self.liga.t(f"games/{game['id']}/result"),
            {"outcome": "forfeit", "loser_side": "away"},
        )

    def result_only(self, game: dict[str, Any], home: int, away: int) -> None:
        self.liga.ok(
            "put",
            self.liga.t(f"games/{game['id']}/result"),
            {"home_score": home, "away_score": away},
        )

    def awards(self) -> list[dict[str, Any]]:
        r = self.client.get(
            f"{API}/public/orgs/{self.liga.organization.slug}/tournaments/"
            f"{self.liga.tournament}/round-awards"
        )
        assert r.status_code == 200, r.text
        rounds: list[dict[str, Any]] = r.json()["rounds"]
        return rounds

    def entry(self, game: dict[str, Any], side: str, n: int) -> dict[str, Any]:
        return self.roster[game[side]["registration_id"]][n]


def person_achievements(client: TestClient, person_id: str) -> list[dict[str, Any]]:
    r = client.get(f"{API}/public/people/{person_id}/achievements")
    assert r.status_code == 200, r.text
    data: list[dict[str, Any]] = r.json()["achievements"]
    return data


def kinds(found: list[dict[str, Any]], *names: str) -> list[Any]:
    return [(a["kind"], a["value"], a["current"]) for a in found if a["kind"] in names]


def ideal(round_: dict[str, Any]) -> list[tuple[int, str, int]]:
    return [
        (p["position"], p["name"], p["line"]["efficiency"])
        for p in round_["ideal_team"]
    ]


def test_awards_need_the_whole_round(client: TestClient, db: Session) -> None:
    t = Torneo(client, db)
    rounds = t.round_robin()
    first, second = rounds[0]["games"]
    star = t.entry(first, "home", 0)
    t.play(
        first,
        {
            star["id"]: {"points": 30, "defensive_rebounds": 5},
            t.entry(first, "home", 1)["id"]: {"points": 12},
            t.entry(first, "away", 0)["id"]: {"points": 20},
        },
        home_score=86,
        away_score=60,
    )
    # Falta un partido de la fecha: todavía no hay premios, pero sí el MVP del partido.
    assert t.awards() == []
    found = person_achievements(client, star["person_id"])
    assert kinds(found, "game_mvp", "round_mvp", "round_ideal_team") == [
        ("game_mvp", 1, True)
    ]

    t.play(
        second,
        {
            t.entry(second, "home", 0)["id"]: {"points": 25},
            t.entry(second, "away", 0)["id"]: {"points": 18, "assists": 2},
            t.entry(second, "away", 1)["id"]: {"points": 4},
        },
        home_score=70,
        away_score=68,
    )
    [fecha] = t.awards()
    home_short = t.liga.registrations[0]["team"]["short_name"]
    assert fecha["round_name"] == rounds[0]["name"]
    assert fecha["group_name"] == "Fase regular"
    assert fecha["group_format"] == "round_robin"
    assert fecha["mvp"]["person_id"] == star["person_id"]
    assert fecha["mvp"]["line"] == {
        "points": 30,
        "rebounds": 5,
        "assists": 0,
        "steals": 0,
        "blocks": 0,
        "efficiency": 35,
    }
    assert fecha["mvp"]["game_id"] == first["id"]
    assert fecha["mvp"]["team_name"] == t.names[first["home"]["registration_id"]]
    assert fecha["mvp"]["team_brand"]["primary_color"]
    assert [p["line"]["efficiency"] for p in fecha["ideal_team"]] == [
        35,
        25,
        20,
        20,
        12,
    ]
    assert [p["position"] for p in fecha["ideal_team"]] == [1, 2, 3, 4, 5]
    assert {p["team_short_name"] for p in fecha["ideal_team"]} >= {home_short}
    # El partido más parejo: el de dos puntos de diferencia.
    assert fecha["closest_game"]["id"] == second["id"]
    assert fecha["closest_game"]["home_brand"]

    # La persona: MVP del partido, MVP de la fecha y equipo ideal (en el partido de su
    # mejor línea de la fecha, también en la página del partido).
    found = person_achievements(client, star["person_id"])
    assert kinds(found, "round_mvp", "round_ideal_team") == [
        ("round_mvp", 1, True),
        ("round_ideal_team", 1, True),
    ]
    mvp = next(a for a in found if a["kind"] == "round_mvp")
    assert mvp["round_name"] == rounds[0]["name"]
    assert mvp["line"]["efficiency"] == 35
    r = client.get(
        f"{API}/public/orgs/{t.liga.organization.slug}/tournaments/"
        f"{t.liga.tournament}/games/{first['id']}/achievements"
    )
    in_game = [
        (a["kind"], a["person_id"])
        for a in r.json()["achievements"]
        if a["kind"] in ("game_mvp", "round_mvp")
    ]
    assert in_game == [
        ("game_mvp", star["person_id"]),
        ("round_mvp", star["person_id"]),
    ]

    # Una corrección de la planilla cambia el MVP de la fecha.
    t.box(second, {t.entry(second, "home", 0)["id"]: {"points": 40}})
    [fecha] = t.awards()
    assert fecha["mvp"]["person_id"] == t.entry(second, "home", 0)["person_id"]
    found = person_achievements(client, star["person_id"])
    assert kinds(found, "round_mvp") == []


def test_forfeit_and_result_only_neither_count_nor_block(
    client: TestClient, db: Session
) -> None:
    t = Torneo(client, db)
    rounds = t.round_robin()
    wo, played = rounds[0]["games"]
    t.play(played, {t.entry(played, "home", 0)["id"]: {"points": 10}}, 50, 40)
    assert t.awards() == []  # El W.O. todavía no se cargó: puede ser un partido.
    t.forfeit(wo)
    [fecha] = t.awards()
    assert {p["game_id"] for p in fecha["ideal_team"]} == {played["id"]}
    # El W.O. (20 a 0) no es el partido más parejo.
    assert fecha["closest_game"]["id"] == played["id"]

    # Un partido de solo resultado no suma, pero puede ser el más parejo.
    only_result, other = rounds[1]["games"]
    t.result_only(only_result, 61, 60)
    t.play(other, {t.entry(other, "away", 2)["id"]: {"points": 8}}, 40, 60)
    fecha_1, fecha_2 = t.awards()
    assert fecha_1["round_id"] == rounds[0]["id"]
    assert {p["game_id"] for p in fecha_2["ideal_team"]} == {other["id"]}
    assert fecha_2["closest_game"]["id"] == only_result["id"]

    # Una fecha solo con W.O. y partidos de solo resultado no tiene premios.
    a, b = rounds[2]["games"]
    t.forfeit(a)
    t.result_only(b, 70, 50)
    assert [r["round_id"] for r in t.awards()] == [rounds[0]["id"], rounds[1]["id"]]


def test_tiebreak(client: TestClient, db: Session) -> None:
    t = Torneo(client, db)
    rounds = t.round_robin()
    first, second = rounds[0]["games"]
    home, away = first["home"]["registration_id"], first["away"]["registration_id"]
    zarate = t.player(home, "Juan", "Zárate", replace=0)
    acosta = t.player(home, "Pedro", "Acosta", replace=1)
    rebotes = t.player(home, "Luis", "Benítez", replace=2)
    loser = t.player(away, "Ariel", "Aguirre", replace=0)
    # Todos con 20 de valoración: primero los del ganador; entre ellos, más puntos;
    # con los mismos números, el orden alfabético (apellido).
    t.play(
        first,
        {
            zarate["id"]: {"points": 20},
            acosta["id"]: {"points": 20},
            rebotes["id"]: {"points": 10, "defensive_rebounds": 10},
            loser["id"]: {"points": 20},
        },
        home_score=80,
        away_score=70,
    )
    t.play(second, {}, 60, 50)
    [fecha] = t.awards()
    assert [p["name"] for p in fecha["ideal_team"][:4]] == [
        "Pedro Acosta",
        "Juan Zárate",
        "Luis Benítez",
        "Ariel Aguirre",
    ]
    assert fecha["mvp"]["name"] == "Pedro Acosta"


def test_a_minor_shows_with_initial(client: TestClient, db: Session) -> None:
    t = Torneo(client, db)
    rounds = t.round_robin()
    first, second = rounds[0]["games"]
    minor = t.player(
        first["home"]["registration_id"],
        "Tomás",
        "Pequeño",
        birth_date="2012-05-01",
        replace=0,
    )
    t.play(first, {minor["id"]: {"points": 30}}, 80, 70)
    t.play(second, {t.entry(second, "home", 0)["id"]: {"points": 10}}, 60, 50)
    [fecha] = t.awards()
    assert fecha["mvp"]["name"] == "Tomás P."
    assert fecha["mvp"]["is_minor"] is True
    assert fecha["ideal_team"][1]["is_minor"] is False
    # En su perfil no tiene logros públicos.
    assert person_achievements(client, minor["person_id"]) == []


def test_how_many_times_game_mvp(client: TestClient, db: Session) -> None:
    t = Torneo(client, db, teams=2)
    rounds = t.round_robin(legs=2)
    assert len(rounds) == 2
    star = t.roster[t.liga.registrations[0]["id"]][0]
    for number, game in enumerate(g for r in rounds for g in r["games"]):
        t.liga.ok(
            "patch",
            t.liga.t(f"games/{game['id']}"),
            {"scheduled_at": f"2027-03-0{number + 1}T21:00:00"},
        )
        t.play(game, {star["id"]: {"points": 20 + number}})
    found = person_achievements(client, star["person_id"])
    # Del más nuevo al más viejo; el último dice cuántas veces van.
    assert kinds(found, "game_mvp") == [
        ("game_mvp", n, n == len(rounds)) for n in range(len(rounds), 0, -1)
    ]


def test_series_game_if_needed_does_not_block(client: TestClient, db: Session) -> None:
    t = Torneo(client, db, teams=2)
    group = knockout(t.liga, 2, best_of=3)
    [final] = build(t.liga, group).json()["rounds"]
    one, two, three = final["games"]
    assert three["if_needed"]
    t.play(one, {t.entry(one, "home", 0)["id"]: {"points": 20}}, 80, 70)
    assert t.awards() == []
    # Gana la serie el mismo equipo (en el segundo partido es visitante).
    t.play(two, {t.entry(two, "away", 0)["id"]: {"points": 24}}, 70, 80)
    [ronda] = t.awards()
    assert ronda["group_format"] == "knockout"
    assert ronda["round_name"] == final["name"]
    # La misma persona en los dos partidos: una vez, con su mejor partido.
    team = ronda["ideal_team"]
    assert (team[0]["person_id"], team[0]["game_id"]) == (
        t.entry(two, "away", 0)["person_id"],
        two["id"],
    )
    assert t.entry(one, "home", 0)["person_id"] == team[0]["person_id"]
    assert len({p["person_id"] for p in team}) == len(team) == 5


def test_cross_access_and_plan(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    t = Torneo(client, db)
    rounds = t.round_robin()
    for game in rounds[0]["games"]:
        t.play(game, {t.entry(game, "home", 0)["id"]: {"points": 10}})
    assert len(t.awards()) == 1
    other = Liga(client, db)
    slug = t.liga.organization.slug
    for path in (
        f"{slug}/tournaments/{other.tournament}",
        f"{other.organization.slug}/tournaments/{t.liga.tournament}",
        f"no-existe/tournaments/{t.liga.tournament}",
        f"{slug}/tournaments/{uuid.uuid4()}",
    ):
        r = client.get(f"{API}/public/orgs/{path}/round-awards")
        assert r.status_code == 404, path

    # Una organización que no publica estadísticas por jugador no tiene premios.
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
        f"{API}/public/orgs/{slug}/tournaments/{t.liga.tournament}/round-awards"
    )
    assert r.status_code == 404
