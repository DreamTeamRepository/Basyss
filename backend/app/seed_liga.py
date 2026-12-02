"""Semilla de desarrollo de la Liga Empresarial (E4.7).

Uso, desde backend/: `FASTAPI_ENV=development uv run python -m app.seed_liga`.

Borra y recrea la organización piloto (`liga-empresarial`): la sede SSD, los 7 equipos,
el Apertura con su formato (fase regular, Copa de Oro con tercer puesto y Copa de Plata
triangular), planteles inventados y la fase regular jugada con resultados al azar que
siempre dejan los puestos reales (1 MKT, 2 TyG, 3 RUS, 4 Aberturas Martoglio, 5 MSCar,
6 Balcap, 7 RN19). La fase final queda armada y sin jugar.

Nunca corre en producción: exige `FASTAPI_ENV=development`. Va por la API (como el
administrador de la plataforma), así respeta las mismas reglas que la pantalla.
"""

import logging
import random
import sys
from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.core.db import engine
from app.models import Organization, Tournament

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SLUG = "liga-empresarial"
# En el orden de los puestos finales reales.
TEAMS = [
    ("Maxikiosco Tato", "MKT"),
    ("Tiro y Gimnasia", "TyG"),
    ("Río Uruguay Seguros", "RUS"),
    ("Aberturas Martoglio", "AM"),
    ("MSCar", "MSC"),
    ("Balcap", "BAL"),
    ("RN19", "RN19"),
]
PLAYERS_PER_TEAM = 10
FIRST_NAMES = ["Facundo", "Mateo", "Bruno", "Tomás", "Lautaro", "Nicolás", "Joaquín"]
LAST_NAMES = ["Pérez", "Gómez", "Ferreyra", "Sosa", "Bustos", "Ledesma", "Quiroga"]
# Documentos inventados y fijos: al volver a sembrar se vinculan las mismas personas.
FIRST_DOCUMENT = 90_000_000
FIRST_SATURDAY = date(2026, 3, 7)


class Api:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        r = client.post(
            f"{settings.API_V1_STR}/login/access-token",
            data={
                "username": settings.FIRST_SUPERUSER,
                "password": settings.FIRST_SUPERUSER_PASSWORD,
            },
        )
        r.raise_for_status()
        self.headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    def __call__(self, method: str, path: str, body: Any = None) -> Any:
        r = self.client.request(
            method, f"{settings.API_V1_STR}{path}", headers=self.headers, json=body
        )
        if r.status_code != 200:
            raise RuntimeError(f"{method.upper()} {path}: {r.status_code} {r.text}")
        return r.json()


def delete_pilot() -> None:
    with Session(engine) as session:
        organization = session.exec(
            select(Organization).where(Organization.slug == SLUG)
        ).first()
        if organization:
            # Primero los torneos: sus planteles apuntan a personas de la organización
            # sin cascada (una persona en un plantel no sale de la organización).
            for tournament in session.exec(
                select(Tournament).where(Tournament.organization_id == organization.id)
            ).all():
                session.delete(tournament)
            session.flush()
            session.delete(organization)
            session.commit()


def seed(api: Api, rng: random.Random) -> str:
    api("post", "/organizations/", {"name": "Liga Empresarial", "slug": SLUG})
    o = f"/orgs/{SLUG}"
    season = api("post", f"{o}/seasons", {"name": "2026"})
    category = api("post", f"{o}/categories", {"name": "Primera", "gender": "male"})
    tournament = api(
        "post",
        f"{o}/tournaments",
        {
            "name": "Apertura 2026",
            "season_id": season["id"],
            "category_id": category["id"],
            "ruleset": {"period_minutes": 8, "lineup_max_players": 15},
        },
    )
    t = f"{o}/tournaments/{tournament['id']}"
    venue = api(
        "post",
        f"{o}/venues",
        {
            "name": "Sociedad Sportiva Devoto (SSD)",
            "address": "Bv. 25 de Mayo 450",
            "city": "Devoto",
            "province": "Córdoba",
        },
    )
    team_ids = [
        api("post", f"{o}/teams", {"name": name, "short_name": short})["id"]
        for name, short in TEAMS
    ]
    registrations = api("post", f"{t}/registrations", {"team_ids": team_ids})["data"]
    by_team = {r["team"]["id"]: r["id"] for r in registrations}
    document = FIRST_DOCUMENT
    for team_id in team_ids:
        for jersey in range(4, 4 + PLAYERS_PER_TEAM):
            api(
                "post",
                f"{t}/registrations/{by_team[team_id]}/roster/new-player",
                {
                    "first_name": rng.choice(FIRST_NAMES),
                    "last_name": rng.choice(LAST_NAMES),
                    "birth_date": f"{rng.randint(1985, 2004)}-0{rng.randint(1, 9)}-1{rng.randint(0, 9)}",
                    "document_type": "dni",
                    "document_number": str(document),
                    "jersey_number": jersey,
                },
            )
            document += 1

    stage = api("post", f"{t}/stages", {"name": "Fase regular"})
    regular = api(
        "post",
        f"{t}/stages/{stage['id']}/groups",
        {
            "name": "Fase regular",
            "format": "round_robin",
            "slots": {"registration_ids": [by_team[i] for i in team_ids]},
        },
    )
    fixture = api("post", f"{t}/groups/{regular['id']}/fixture/round-robin")
    final = api("post", f"{t}/stages", {"name": "Fase final"})

    def positions(first: int, last: int) -> dict[str, Any]:
        return {
            "source_group_id": regular["id"],
            "from_position": first,
            "to_position": last,
        }

    oro = api(
        "post",
        f"{t}/stages/{final['id']}/groups",
        {
            "name": "Copa de Oro",
            "format": "knockout",
            "third_place": True,
            "slots": positions(1, 4),
        },
    )
    plata = api(
        "post",
        f"{t}/stages/{final['id']}/groups",
        {"name": "Copa de Plata", "format": "round_robin", "slots": positions(5, 7)},
    )
    api("post", f"{t}/groups/{oro['id']}/fixture/knockout")
    api("post", f"{t}/groups/{plata['id']}/fixture/round-robin")

    # La fase regular, un sábado por fecha desde marzo. El mejor puesto real gana
    # siempre, por un margen al azar: la tabla queda en el orden real.
    seed_of = {slot["id"]: slot["seed"] for slot in regular["slots"]}
    for number, round_ in enumerate(fixture["rounds"]):
        api(
            "post",
            f"{t}/groups/{regular['id']}/rounds/{round_['id']}/schedule",
            {
                "day": (FIRST_SATURDAY + timedelta(weeks=number)).isoformat(),
                "start_time": "19:00",
                "interval_minutes": 90,
                "venue_id": venue["id"],
            },
        )
        for game in round_["games"]:
            winner = rng.randint(55, 95)
            loser = winner - rng.randint(1, 25)
            home_wins = (
                seed_of[game["home"]["slot_id"]] < seed_of[game["away"]["slot_id"]]
            )
            api(
                "put",
                f"{t}/games/{game['id']}/result",
                {
                    "home_score": winner if home_wins else loser,
                    "away_score": loser if home_wins else winner,
                },
            )
            api("post", f"{t}/games/{game['id']}/status", {"status": "closed"})
    return f"{settings.FRONTEND_HOST}/{SLUG}/torneos/{tournament['id']}"


def main() -> None:
    if settings.FASTAPI_ENV != "development":
        logger.error("La semilla es solo para desarrollo: FASTAPI_ENV=development")
        sys.exit(1)
    from app.main import app

    delete_pilot()
    with TestClient(app) as client:
        url = seed(Api(client), random.Random())
    logger.info("Liga Empresarial sembrada: %s", url)


if __name__ == "__main__":
    main()
