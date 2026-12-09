"""Cuántas consultas hacen las páginas de logros (#262, ADR 0013): como mucho
`MAX_QUERIES` por pedido, y las mismas con un torneo que con cuatro por persona. Los
premios guardados hacen que leer los logros no vuelva a armar el fixture de cada torneo
de cada jugador (antes, unas 20 consultas más por torneo). Los tiempos se miden aparte,
en `.github/workflows/perf-logros.yml` (`scripts/perf_logros.py`)."""

import random
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlmodel import Session

from app.core.config import settings
from app.core.db import engine
from tests.utils.liga import LIGA_EMPRESARIAL, Liga

API = settings.API_V1_STR
MAX_QUERIES = 20
PLAYERS = 5


@contextmanager
def counting() -> Iterator[list[str]]:
    """Las consultas a la base mientras dura el bloque."""
    statements: list[str] = []

    def count(*args: Any) -> None:
        statements.append(args[2])

    event.listen(engine, "before_cursor_execute", count)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", count)


class Historia:
    """Dos equipos con los mismos jugadores (mayores) en `tournaments` torneos de una
    organización: en cada uno, un partido jugado con planilla y cerrado (así cada torneo
    terminó). Los puntos suben de torneo en torneo, para que haya récords."""

    def __init__(self, client: TestClient, db: Session, tournaments: int) -> None:
        self.client = client
        self.liga = Liga(client, db, LIGA_EMPRESARIAL[:2])
        teams = [r["team"]["id"] for r in self.liga.registrations]
        people = {
            team: [str(random.randint(10_000_000, 99_999_999)) for _ in range(PLAYERS)]
            for team in teams
        }
        self.played: list[tuple[str, dict[str, Any], dict[str, list[Any]]]] = []
        for n in range(tournaments):
            if n == 0:
                tournament = self.liga.tournament
                registrations = self.liga.registrations
            else:
                tournament = self.liga.new_tournament(f"Torneo {n}")
                registrations = self.liga.ok(
                    "post",
                    f"tournaments/{tournament}/registrations",
                    {"team_ids": teams},
                )["data"]
            t = f"tournaments/{tournament}"
            roster = {
                r["id"]: [
                    self.liga.ok(
                        "post",
                        f"{t}/registrations/{r['id']}/roster/new-player",
                        {
                            "first_name": f"Jugador {index}",
                            "last_name": r["team"]["short_name"],
                            "birth_date": "1990-05-05",
                            "document_type": "dni",
                            "document_number": document,
                            "jersey_number": index + 1,
                        },
                    )
                    for index, document in enumerate(people[r["team"]["id"]])
                ]
                for r in registrations
            }
            stage = self.liga.ok("post", f"{t}/stages", {"name": "Fase regular"})
            group = self.liga.ok(
                "post",
                f"{t}/stages/{stage['id']}/groups",
                {
                    "name": "Fase regular",
                    "format": "round_robin",
                    "slots": {"registration_ids": [r["id"] for r in registrations]},
                },
            )
            [round_] = self.liga.ok(
                "post", f"{t}/groups/{group['id']}/fixture/round-robin"
            )["rounds"]
            [game] = round_["games"]
            self.play(t, game, roster, points=10 + 4 * n)
            self.played.append((tournament, game, roster))

    def play(
        self,
        t: str,
        game: dict[str, Any],
        roster: dict[str, list[Any]],
        points: int,
    ) -> None:
        g = f"{t}/games/{game['id']}"
        for registration, entries in roster.items():
            self.liga.ok(
                "put",
                f"{g}/lineups/{registration}",
                {
                    "players": [
                        {"roster_entry_id": e["id"], "starter": True} for e in entries
                    ]
                },
            )
        self.liga.ok("post", f"{g}/status", {"status": "live"})
        self.liga.ok(
            "put",
            f"{g}/result",
            {"home_score": PLAYERS * points + 1, "away_score": PLAYERS * points},
        )
        self.liga.ok("post", f"{g}/status", {"status": "final"})
        for registration, entries in roster.items():
            home = registration == game["home"]["registration_id"]
            self.liga.ok(
                "put",
                f"{g}/box-score/{registration}",
                {
                    "lines": [
                        {
                            "roster_entry_id": e["id"],
                            "two_made": points // 2,
                            "two_attempted": points // 2 + 2,
                            "free_made": points % 2 + (1 if home and i == 0 else 0),
                            "free_attempted": 2,
                            # El primero de cada equipo, el mejor; el local, MVP.
                            "defensive_rebounds": 5 + PLAYERS - i,
                            "assists": PLAYERS - i,
                        }
                        for i, e in enumerate(entries)
                    ]
                },
            )
        self.liga.ok("post", f"{g}/status", {"status": "closed"})

    def urls(self) -> dict[str, str]:
        tournament, game, roster = self.played[-1]
        person = roster[game["home"]["registration_id"]][0]["person_id"]
        org = f"{API}/public/orgs/{self.liga.organization.slug}"
        # El perfil por link propio (E13.2): el link sale de su carrera.
        link = self.client.get(f"{API}/public/people/{person}/career").json()["link"]
        return {
            "perfil": f"{API}/public/profiles/{link}",
            "partido": f"{org}/tournaments/{tournament}/games/{game['id']}/achievements",
            "persona": f"{API}/public/people/{person}/achievements",
            "resumen": f"{org}/tournaments/{tournament}/players/{person}/season-summary",
        }

    def queries(self) -> dict[str, int]:
        counts = {}
        urls = self.urls()
        for name, url in urls.items():
            with counting() as statements:
                r = self.client.get(url)
            assert r.status_code == 200, r.text
            assert r.json(), (name, url)
            counts[name] = len(statements)
        return counts


def test_queries_do_not_grow_with_tournaments(client: TestClient, db: Session) -> None:
    one = Historia(client, db, tournaments=1).queries()
    four = Historia(client, db, tournaments=4)
    counts = four.queries()
    # Con cuatro torneos la persona tiene logros de todos (récords incluidos).
    achievements = client.get(four.urls()["persona"]).json()["achievements"]
    assert {a["tournament_id"] for a in achievements} == {
        tournament for tournament, *_ in four.played
    }
    assert any(a["kind"] == "personal_record" for a in achievements)
    assert all(count <= MAX_QUERIES for count in counts.values()), counts
    # Lo mismo con uno que con cuatro; el resumen, una más: con un torneo anterior,
    # busca cuál fue (con uno solo no hay con qué comparar).
    assert counts == {**one, "resumen": one["resumen"] + 1}, (one, counts)
