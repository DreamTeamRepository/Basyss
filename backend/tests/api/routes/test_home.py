"""El Inicio de la organización y la búsqueda, por la API: en vivo, próximos, últimos
resultados, avance de los torneos y, para el administrador, lo que falta hacer y los
pasos para arrancar. La búsqueda encuentra solo lo de la organización, y las personas
solo para quien las puede ver."""

import random
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from app.core.config import settings
from app.models import Game, GameStatus, OrgRole, get_datetime_utc
from tests.utils.liga import Liga, regular_season
from tests.utils.organization import create_member, create_organization, platform_admin
from tests.utils.user import user_authentication_headers

API = settings.API_V1_STR


class Temporada:
    """La Liga Empresarial (7 equipos) con la fase regular generada: 7 fechas de 3
    partidos, todos sin día."""

    def __init__(self, client: TestClient, db: Session) -> None:
        self.db = db
        self.liga = liga = Liga(client, db)
        _, self.group = regular_season(liga)
        liga.ok("post", liga.t(f"groups/{self.group['id']}/fixture/round-robin"))
        self.games = list(
            db.exec(
                select(Game)
                .where(Game.organization_id == liga.organization.id)
                .order_by(col(Game.round_id), col(Game.game_number))
            ).all()
        )
        self.rounds = sorted(
            {
                (r["number"], r["id"])
                for r in liga.ok("get", liga.t(f"groups/{self.group['id']}/fixture"))[
                    "rounds"
                ]
            }
        )

    def round_games(self, number: int) -> list[Game]:
        round_id = dict(self.rounds)[number]
        return [g for g in self.games if str(g.round_id) == round_id]

    def set(self, game: Game, **values: Any) -> None:
        for key, value in values.items():
            setattr(game, key, value)
        self.db.add(game)
        self.db.commit()
        self.db.refresh(game)

    def home(self, headers: dict[str, str] | None = None) -> dict[str, Any]:
        r = self.liga.client.get(
            self.liga.url("home"), headers=headers or self.liga.admin.headers
        )
        assert r.status_code == 200, r.text
        data: dict[str, Any] = r.json()
        return data


def ids(games: list[dict[str, Any]]) -> list[str]:
    return [g["id"] for g in games]


def test_new_organization_only_has_setup_steps(client: TestClient, db: Session) -> None:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    r = client.get(f"{API}/orgs/{organization.slug}/home", headers=admin.headers)
    assert r.status_code == 200, r.text
    home = r.json()
    assert home["live"] == home["upcoming"] == home["recent"] == []
    assert home["tournaments"] == []
    assert home["setup"] == {
        "has_season": False,
        "has_venues": False,
        "has_teams": False,
        "has_tournament": False,
        "has_fixture": False,
        "has_members": False,
    }
    assert home["pending"]["rounds_to_schedule"] == []
    assert home["pending"]["invitations_pending"] == 0


def test_fixture_without_days_asks_to_schedule_the_first_round(
    client: TestClient, db: Session
) -> None:
    temporada = Temporada(client, db)
    home = temporada.home()
    setup = home["setup"]
    assert setup["has_season"] and setup["has_teams"] and setup["has_fixture"]
    assert not setup["has_venues"] and not setup["has_members"]
    [to_schedule] = home["pending"]["rounds_to_schedule"]
    assert to_schedule["round_id"] == dict(temporada.rounds)[1]
    assert to_schedule["round_name"] == "Fecha 1"
    assert to_schedule["games"] == len(temporada.round_games(1))
    assert to_schedule["tournament_id"] == temporada.liga.tournament
    [tournament] = home["tournaments"]
    assert tournament == {
        "id": temporada.liga.tournament,
        "name": "Apertura 2026",
        "rounds_played": 0,
        "rounds_total": len(temporada.rounds),
    }

    # Con la fecha 1 programada, pasa a la 2.
    now = get_datetime_utc()
    for game in temporada.round_games(1):
        temporada.set(game, scheduled_at=now + timedelta(days=20))
    [to_schedule] = temporada.home()["pending"]["rounds_to_schedule"]
    assert to_schedule["round_name"] == "Fecha 2"


def test_today_live_upcoming_results_and_pending(
    client: TestClient, db: Session
) -> None:
    temporada = Temporada(client, db)
    now = get_datetime_utc()
    played, late, live, soon, later = (
        temporada.round_games(1) + temporada.round_games(2)[:2]
    )
    # Jugado hace 3 horas sin resultado; uno que arrancó hace 10 minutos (todavía no
    # terminó: 4×10 + 45 de margen); uno en juego; uno mañana; uno en 10 días.
    temporada.set(
        played,
        scheduled_at=now - timedelta(days=2),
        status=GameStatus.FINAL,
        home_score=70,
        away_score=60,
    )
    temporada.set(late, scheduled_at=now - timedelta(hours=3))
    temporada.set(live, scheduled_at=now - timedelta(minutes=10))
    temporada.set(soon, scheduled_at=now + timedelta(days=1))
    temporada.set(later, scheduled_at=now + timedelta(days=10))
    venue = temporada.liga.ok(
        "post",
        "venues",
        {
            "name": "Club Unión",
            "address": "San Martín 1",
            "city": "Devoto",
            "province": "Córdoba",
        },
    )
    temporada.set(later, venue_id=venue["id"])
    started = temporada.round_games(2)[2]
    temporada.set(
        started, scheduled_at=now - timedelta(hours=1), status=GameStatus.LIVE
    )

    home = temporada.home()
    assert ids(home["live"]) == [str(started.id)]
    # El que arrancó hace 10 minutos sigue entre los de hoy; el atrasado, no.
    assert str(live.id) in ids(home["upcoming"])
    assert str(soon.id) in ids(home["upcoming"])
    assert str(late.id) not in ids(home["upcoming"])
    assert str(later.id) not in ids(home["upcoming"])  # Más allá de 7 días.
    assert ids(home["recent"]) == [str(played.id)]
    assert home["recent"][0]["tournament_name"] == "Apertura 2026"
    assert home["recent"][0]["round_name"] == "Fecha 1"

    pending = home["pending"]
    assert ids(pending["results_missing"]) == [str(late.id)]
    assert str(soon.id) in ids(pending["without_scorekeeper"])
    assert str(later.id) in ids(pending["without_scorekeeper"])
    assert str(soon.id) in ids(pending["without_venue"])
    assert str(later.id) not in ids(pending["without_venue"])
    assert home["upcoming"][0]["venue_name"] is None
    assert any(g["venue_name"] == "Club Unión" for g in pending["without_scorekeeper"])

    # La fecha 1 terminada cuenta como jugada.
    for game in temporada.round_games(1):
        temporada.set(game, status=GameStatus.CLOSED, home_score=1, away_score=0)
    [tournament] = temporada.home()["tournaments"]
    assert tournament["rounds_played"] == 1


def test_finished_tournaments_leave_the_progress(
    client: TestClient, db: Session
) -> None:
    temporada = Temporada(client, db)
    for game in temporada.games:
        temporada.set(game, status=GameStatus.FINAL, home_score=1, away_score=0)
    assert temporada.home()["tournaments"] == []


def test_pending_invitations_and_members(client: TestClient, db: Session) -> None:
    temporada = Temporada(client, db)
    temporada.liga.ok(
        "post",
        "invitations",
        {
            "email": f"planillero{random.randint(1, 10**9)}@example.com",
            "role": "scorekeeper",
        },
    )
    home = temporada.home()
    assert home["pending"]["invitations_pending"] == 1
    assert home["setup"]["has_members"]


def test_other_roles_see_the_day_but_not_the_pending(
    client: TestClient, db: Session
) -> None:
    temporada = Temporada(client, db)
    now = get_datetime_utc()
    game = temporada.round_games(1)[0]
    temporada.set(game, scheduled_at=now + timedelta(hours=2))
    for role in (OrgRole.SCOREKEEPER, OrgRole.DELEGATE, OrgRole.PLAYER):
        member = create_member(db, client, temporada.liga.organization, role)
        home = temporada.home(member.headers)
        assert ids(home["upcoming"]) == [str(game.id)]
        assert home["pending"] is None
        assert home["setup"] is None


def test_home_and_search_of_another_organization_are_not_found(
    client: TestClient, db: Session
) -> None:
    temporada = Temporada(client, db)
    other = create_organization(db)
    outsider = create_member(db, client, other, OrgRole.ORG_ADMIN)
    for path in ("home", "search?q=Tato"):
        r = client.get(temporada.liga.url(path), headers=outsider.headers)
        assert r.status_code == 404, path
    superuser = platform_admin(db)
    headers = user_authentication_headers(
        client=client,
        email=superuser.email,
        password=settings.FIRST_SUPERUSER_PASSWORD,
    )
    home = temporada.home(headers)
    assert home["pending"] is not None  # El de la plataforma tiene todos los roles.


def search(
    temporada: Temporada, q: str, headers: dict[str, str] | None = None
) -> dict[str, Any]:
    r = temporada.liga.client.get(
        temporada.liga.url("search"),
        params={"q": q},
        headers=headers or temporada.liga.admin.headers,
    )
    assert r.status_code == 200, r.text
    data: dict[str, Any] = r.json()
    return data


def test_search_finds_tournaments_teams_people_and_venues(
    client: TestClient, db: Session
) -> None:
    temporada = Temporada(client, db)
    liga = temporada.liga
    liga.ok(
        "post",
        "people",
        {
            "first_name": "Juan",
            "last_name": "Silbato",
            "birth_date": "1990-01-01",
            "document_type": "dni",
            "document_number": str(random.randint(10_000_000, 99_999_999)),
            "roles": ["referee"],
        },
    )
    liga.ok(
        "post",
        "venues",
        {
            "name": "Sociedad Sportiva",
            "address": "Av. Siempreviva 742",
            "city": "Devoto",
            "province": "Córdoba",
        },
    )

    [tournament] = search(temporada, "apertura")["tournaments"]
    assert tournament["id"] == liga.tournament
    assert tournament["season_name"].startswith("2026")

    # Por nombre o nombre corto, con sus inscripciones.
    [team] = search(temporada, "tyg")["teams"]
    assert team["name"] == "Tiro y Gimnasia"
    [registration] = team["registrations"]
    assert registration["tournament_id"] == liga.tournament
    assert registration["registration_id"] == liga.registrations[1]["id"]

    # Sin acentos ni mayúsculas.
    assert [t["name"] for t in search(temporada, "RIO uru")["teams"]] == [
        "Río Uruguay Seguros"
    ]
    assert [t["name"] for t in search(temporada, "río")["teams"]] == [
        "Río Uruguay Seguros"
    ]

    [person] = search(temporada, "juan silb")["people"]
    assert person["name"] == "Juan Silbato"
    assert person["roles"] == ["referee"]

    [venue] = search(temporada, "devoto")["venues"]
    assert venue["name"] == "Sociedad Sportiva"

    # Los comodines de SQL se buscan como texto.
    found = search(temporada, "%%")
    assert found["teams"] == found["people"] == found["venues"] == []
    assert found["tournaments"] == []


def test_search_stays_in_the_organization_and_hides_people_from_players(
    client: TestClient, db: Session
) -> None:
    temporada = Temporada(client, db)
    other = Liga(client, db, teams=[("Maxikiosco Tato Norte", "MTN"), ("Otro", "OTR")])
    assert [t["name"] for t in search(temporada, "tato")["teams"]] == [
        "Maxikiosco Tato"
    ]
    r = client.get(
        other.url("search"), params={"q": "tato"}, headers=other.admin.headers
    )
    assert [t["name"] for t in r.json()["teams"]] == ["Maxikiosco Tato Norte"]

    temporada.liga.ok(
        "post",
        "people",
        {
            "first_name": "Laura",
            "last_name": "Pito",
            "birth_date": "1990-01-01",
            "document_type": "dni",
            "document_number": str(random.randint(10_000_000, 99_999_999)),
            "roles": ["referee"],
        },
    )
    player = create_member(db, client, temporada.liga.organization, OrgRole.PLAYER)
    assert search(temporada, "pito", player.headers)["people"] == []
    coach = create_member(db, client, temporada.liga.organization, OrgRole.COACH)
    assert len(search(temporada, "pito", coach.headers)["people"]) == 1

    r = client.get(
        temporada.liga.url("search"),
        params={"q": "a"},
        headers=temporada.liga.admin.headers,
    )
    assert r.status_code == 422
