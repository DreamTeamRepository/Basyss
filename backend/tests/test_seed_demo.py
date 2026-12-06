"""La semilla de desarrollo (`app/seed_demo.py`): arma la Liga Empresarial DEMO entera."""

import uuid
from collections.abc import Generator
from datetime import date
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from app import seed_demo
from app.core.config import settings
from app.models import Membership, Organization, Person, User

API = settings.API_V1_STR
# Miércoles 2 de diciembre de 2026.
TODAY = date(2026, 12, 2)


def test_fecha_7_tuesday() -> None:
    # Un miércoles: la fecha 7 empezó ayer (martes) y sigue mañana (jueves).
    assert seed_demo.fecha_7_tuesday(date(2026, 12, 2)) == date(2026, 12, 1)
    # Un jueves: la fecha 7 es hoy (el último jueves anterior es el de la semana pasada).
    assert seed_demo.fecha_7_tuesday(date(2026, 12, 3)) == date(2026, 12, 1)
    # Un viernes: ya pasó el jueves, la fecha 7 es la semana siguiente.
    assert seed_demo.fecha_7_tuesday(date(2026, 12, 4)) == date(2026, 12, 8)
    # Un lunes: la fecha 7 empieza mañana.
    assert seed_demo.fecha_7_tuesday(date(2026, 12, 7)) == date(2026, 12, 8)


def test_only_in_development() -> None:
    with patch.object(settings, "FASTAPI_ENV", None):
        with pytest.raises(SystemExit, match="solo corre en desarrollo"):
            seed_demo.main([])


@pytest.fixture(scope="module")
def liga(client: TestClient, db: Session) -> Generator[Organization]:
    seed_demo.remove(db)
    organization = seed_demo.seed(db, client, TODAY)
    yield organization
    seed_demo.remove(db)


def login(client: TestClient, email: str, password: str) -> dict[str, str]:
    r = client.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def get(client: TestClient, headers: dict[str, str], path: str) -> object:
    r = client.get(f"{API}/orgs/{seed_demo.SLUG}/{path}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_seed(client: TestClient, db: Session, liga: Organization) -> None:
    assert liga.name == "Asociación de Ligas Comerciales"
    # Marcada como organización de demo (E11.1), y así se ve en lo público.
    assert liga.is_demo
    r = client.get(f"{API}/public/orgs/{seed_demo.SLUG}")
    assert r.status_code == 200 and r.json()["is_demo"] is True
    admin = login(client, settings.FIRST_SUPERUSER, settings.FIRST_SUPERUSER_PASSWORD)
    tournaments = get(client, admin, "tournaments")
    assert isinstance(tournaments, dict)
    [tournament] = tournaments["data"]
    assert tournament["name"] == "Liga Empresarial DEMO"
    t = f"tournaments/{tournament['id']}"

    # Los 21 partidos de la Fase regular, con los cruces reales y el día de cada fecha.
    games = get(client, admin, f"{t}/games")
    assert isinstance(games, dict)
    regular = [g for g in games["data"] if g["group_name"] == "Fase regular"]
    assert len(regular) == 21
    first = regular[0]
    assert (first["home"]["label"], first["away"]["label"]) == (
        "Río Uruguay Seguros",
        "Aberturas Martoglio",
    )
    assert first["scheduled_at"].startswith("2026-10-21T00:45")  # Martes 20, 21:45.
    last = regular[-1]
    assert (last["home"]["label"], last["away"]["label"]) == (
        "MSCar",
        "Aberturas Martoglio",
    )
    assert last["scheduled_at"].startswith("2026-12-04T02:00")  # Jueves 3, 23:00.
    # En el fixture, cada fecha muestra sus partidos en el orden del cronograma.
    fixture = get(client, admin, f"{t}/groups/{first['group_id']}/fixture")
    assert isinstance(fixture, dict)
    for round_ in fixture["rounds"]:
        times = [g["scheduled_at"] for g in round_["games"]]
        assert times == sorted(times), round_["name"]
    # Un partido por hora con cuartos de 8: sin avisos.
    assert all(g["warnings"] == [] for g in games["data"])
    # Y la Fase final programada en las semanas siguientes.
    assert len(games["data"]) == 21 + 4 + 3
    # Las fechas 1 a 6 con sus resultados reales, cerradas; la 7, abierta.
    assert [g["status"] for g in regular] == ["closed"] * 18 + ["scheduled"] * 3
    group_id = regular[0]["group_id"]
    standings = get(client, admin, f"{t}/groups/{group_id}/standings")
    assert isinstance(standings, dict)
    assert sum(row["played"] for row in standings["rows"]) == 36
    # Cada partido jugado tiene planilla y sus puntos son los del resultado (E6.7).
    for game in regular[:18]:
        box = get(client, admin, f"{t}/games/{game['id']}/box-score")
        assert isinstance(box, dict)
        assert (box["home"]["points"], box["away"]["points"]) == (
            game["home_score"],
            game["away_score"],
        )
        assert box["home"]["warning"] is None and box["away"]["warning"] is None

    # El plantel real de Tiro y Gimnasia y el de ejemplo de MKT.
    registrations = get(client, admin, f"{t}/registrations")
    assert isinstance(registrations, dict)
    by_team = {r["team"]["short_name"]: r["id"] for r in registrations["data"]}
    tyg = get(client, admin, f"{t}/registrations/{by_team['TyG']}/roster")
    mkt = get(client, admin, f"{t}/registrations/{by_team['MKT']}/roster")
    assert isinstance(tyg, dict) and isinstance(mkt, dict)
    assert tyg["active_count"] == 15 and mkt["active_count"] == 12
    assert {e["jersey_number"] for e in tyg["data"]} >= {12, 47, 99}
    # Y su DT, en el cuerpo técnico.
    [coach] = [e for e in tyg["data"] if e["role"] != "player"]
    assert (coach["role"], coach["first_name"], coach["last_name"]) == (
        "head_coach",
        'Julieta "Pochi"',
        "Novaretto",
    )
    assert coach["jersey_number"] is None
    assert len(tyg["data"]) == 16 and len(mkt["data"]) == 12

    # El delegado de TyG es su jugador 12 y entra con su usuario.
    guido = db.exec(select(User).where(User.email == "delegado.tyg@example.com")).one()
    person = db.exec(select(Person).where(Person.user_id == guido.id)).one()
    assert (person.first_name, person.last_name) == ("Guido", "Mainardi")
    delegate = login(client, "delegado.tyg@example.com", seed_demo.PASSWORD)
    get(client, delegate, f"{t}/registrations/{by_team['TyG']}/roster")

    # El árbitro y la planillera ven sus partidos.
    for email in ("arbitro@example.com", "planillero@example.com"):
        mine = get(client, login(client, email, seed_demo.PASSWORD), "games/mine")
        assert isinstance(mine, dict) and len(mine["data"]) >= 21


def test_main_creates_once_and_resets(
    client: TestClient,  # noqa: ARG001 (la app ya levantada por el fixture)
    db: Session,
    liga: Organization,  # noqa: ARG001
) -> None:
    def current() -> list[uuid.UUID]:
        db.expire_all()
        return list(
            db.exec(select(Organization.id).where(Organization.slug == seed_demo.SLUG))
        )

    [before] = current()
    # Si ya existe, no la toca.
    seed_demo.main([])
    assert current() == [before]
    # Con --reset, la borra y la vuelve a crear.
    seed_demo.main(["--reset"])
    [after] = current()
    assert after != before


def test_production_with_chosen_users(
    client: TestClient,
    db: Session,
    liga: Organization,  # noqa: ARG001
) -> None:
    """En producción (E5.7): con --produccion, solo los usuarios elegidos, con sus
    emails y la contraseña de SEED_PASSWORD."""
    delegate = f"prueba+delegado-{uuid.uuid4().hex[:6]}@example.com"
    scorekeeper = f"prueba+planillero-{uuid.uuid4().hex[:6]}@example.com"
    args = [
        "--reset",
        "--produccion",
        f"--usuario=delegado.mkt={delegate}",
        f"--usuario=planillero={scorekeeper}",
        "--sin=delegado.tyg",
        "--sin=arbitro",
    ]
    with (
        patch.object(settings, "FASTAPI_ENV", None),
        patch.dict("os.environ", {"SEED_PASSWORD": "Hola12345!"}),
    ):
        seed_demo.main(args)
    for email in (delegate, scorekeeper):
        r = client.post(
            f"{API}/login/access-token",
            data={"username": email, "password": "Hola12345!"},
        )
        assert r.status_code == 200, r.text
    db.expire_all()
    org = db.exec(select(Organization).where(Organization.slug == seed_demo.SLUG)).one()
    emails = {
        u.email
        for u in db.exec(
            select(User).where(col(User.email).in_([delegate, scorekeeper]))
        )
    }
    assert emails == {delegate, scorekeeper}
    members = db.exec(
        select(User.email)
        .join(Membership, col(Membership.user_id) == col(User.id))
        .where(Membership.organization_id == org.id)
    ).all()
    assert set(members) == {settings.FIRST_SUPERUSER, delegate, scorekeeper}
    # También en producción queda marcada como organización de demo (E11.1).
    assert org.is_demo
    with pytest.raises(SystemExit):
        seed_demo.main(["--usuario=nadie=x@example.com"])
    seed_demo.main(["--reset"])
