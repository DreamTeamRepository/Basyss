"""Ligas de prueba para el ranking (E13.3), armadas por la API: una organización real
con su ciudad, un torneo de una categoría asociada a una categoría de ranking, seis
equipos en todos contra todos y los partidos del primer equipo con planilla."""

import uuid
from datetime import datetime
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Game
from tests.utils.liga import LIGA_EMPRESARIAL, Liga
from tests.utils.utils import unique_document

API = settings.API_V1_STR
CORDOBA = "14"
VILLA_MARIA = "14042170"
VILLA_NUEVA = "14042180"
SANTA_FE = "82"
ROSARIO = "82084270"


def ranking_category_id(client: TestClient, name: str, gender: str = "male") -> str:
    catalog = client.get(f"{API}/ranking-categories").json()["data"]
    return str(
        next(c["id"] for c in catalog if c["name"] == name and c["gender"] == gender)
    )


def document() -> str:
    return unique_document()


class LigaDeZona:
    """`players`: los del primer equipo, como (nombre, apellido, nacimiento y, si se
    repite una persona de otra liga, su documento)."""

    def __init__(
        self,
        client: TestClient,
        db: Session,
        players: list[tuple[str, str, str, str | None]],
        *,
        province: str = CORDOBA,
        city: str = VILLA_MARIA,
        ranking: str | None = "Maxi +35",
        tournaments: int = 1,
    ) -> None:
        self.client = client
        self.db = db
        self.liga = liga = Liga(client, db, LIGA_EMPRESARIAL[:6])
        r = client.patch(
            f"{API}/orgs/{liga.organization.slug}",
            headers=liga.admin.headers,
            json={"province_code": province, "city_code": city},
        )
        assert r.status_code == 200, r.text
        self.ranking = ranking
        self.players = players
        self.team = liga.registrations[0]["team"]["id"]
        self.documents = [doc or document() for *_, doc in players]
        self.tournaments = [self._tournament(liga.tournament, first=True)]
        for n in range(1, tournaments):
            self.tournaments.append(
                self._tournament(liga.new_tournament(f"Clausura {n}"), first=False)
            )

    @property
    def tournament(self) -> dict[str, Any]:
        return self.tournaments[0]

    def _tournament(self, tournament_id: str, first: bool) -> dict[str, Any]:
        liga = self.liga
        t = f"tournaments/{tournament_id}"
        category = liga.ok("get", t)["category"]["id"]
        if self.ranking:
            liga.ok(
                "patch",
                f"categories/{category}",
                {"ranking_category_id": ranking_category_id(self.client, self.ranking)},
            )
        if first:
            registrations = liga.registrations
        else:
            registrations = liga.ok(
                "post",
                f"{t}/registrations",
                {"team_ids": [r["team"]["id"] for r in liga.registrations]},
            )["data"]
        mine = next(r for r in registrations if r["team"]["id"] == self.team)
        roster = [
            liga.ok(
                "post",
                f"{t}/registrations/{mine['id']}/roster/new-player",
                {
                    "first_name": first_name,
                    "last_name": last_name,
                    "birth_date": birth_date,
                    "document_type": "dni",
                    "document_number": self.documents[n],
                    "jersey_number": n + 1,
                },
            )
            for n, (first_name, last_name, birth_date, _) in enumerate(self.players)
        ]
        stage = liga.ok("post", f"{t}/stages", {"name": "Fase regular"})
        group = liga.ok(
            "post",
            f"{t}/stages/{stage['id']}/groups",
            {
                "name": "Fase regular",
                "format": "round_robin",
                "slots": {"registration_ids": [r["id"] for r in registrations]},
            },
        )
        rounds = liga.ok("post", f"{t}/groups/{group['id']}/fixture/round-robin")[
            "rounds"
        ]
        games = [
            game
            for round_ in rounds
            for game in round_["games"]
            if mine["id"]
            in (game["home"]["registration_id"], game["away"]["registration_id"])
        ]
        return {
            "id": tournament_id,
            "t": t,
            "registration": mine["id"],
            "roster": roster,
            "games": games,
        }

    def play(
        self,
        doubles: list[int | None],
        game: int = 0,
        tournament: int = 0,
        played_at: datetime | None = None,
    ) -> str:
        """Juega un partido del primer equipo con planilla: cada jugador hace esos dobles
        sin errar (su valoración es el doble); None, no juega. Con `played_at`, la fecha
        del partido."""
        info = self.tournaments[tournament]
        t = info["t"]
        g = info["games"][game]
        path = f"{t}/games/{g['id']}"
        playing = [
            (entry, made)
            for entry, made in zip(info["roster"], doubles, strict=False)
            if made is not None
        ]
        self.liga.ok(
            "put",
            f"{path}/lineups/{info['registration']}",
            {
                "players": [
                    {"roster_entry_id": entry["id"], "starter": n < 5}
                    for n, (entry, _) in enumerate(playing)
                ]
            },
        )
        self.liga.ok("post", f"{path}/status", {"status": "live"})
        self.liga.ok("put", f"{path}/result", {"home_score": 80, "away_score": 70})
        self.liga.ok("post", f"{path}/status", {"status": "final"})
        self.liga.ok(
            "put",
            f"{path}/box-score/{info['registration']}",
            {
                "lines": [
                    {
                        "roster_entry_id": e["id"],
                        "two_made": made,
                        "two_attempted": made,
                    }
                    for e, made in playing
                ]
            },
        )
        if played_at is not None:
            game_row = self.db.get(Game, uuid.UUID(g["id"]))
            assert game_row
            game_row.scheduled_at = played_at
            self.db.add(game_row)
            self.db.commit()
        return str(g["id"])

    def season(
        self, doubles: list[int | None], games: int = 5, tournament: int = 0
    ) -> None:
        """Los mismos números en `games` partidos."""
        for n in range(games):
            self.play(doubles, game=n, tournament=tournament)

    def person_id(self, index: int) -> str:
        return str(self.tournament["roster"][index]["person_id"])


def adults(*names: str) -> list[tuple[str, str, str, str | None]]:
    """Jugadores mayores ("Nombre Apellido")."""
    found: list[tuple[str, str, str, str | None]] = []
    for name in names:
        first, last = name.split(" ", 1)
        found.append((first, last, "1985-03-03", None))
    return found
