"""La semilla de demo (`app/seed_demo.py`): las tres organizaciones de demo (E11.4), con
la Liga Empresarial DEMO entera, el Maxi +35 y el Torneo de Verano, sus personas
compartidas, colores, escudos, sponsors, planillas y partidos jugada a jugada."""

import uuid
from collections.abc import Generator
from datetime import date
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from app import seed_demo
from app.core.config import settings
from app.demo import leagues
from app.models import Category, Membership, Organization, OrgPerson, Person, Plan, User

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
def demo(client: TestClient, db: Session) -> Generator[list[Organization]]:
    seed_demo.remove(db)
    organizations = seed_demo.seed_all(db, client, TODAY)
    yield organizations
    seed_demo.remove(db)


@pytest.fixture(scope="module")
def liga(demo: list[Organization]) -> Organization:
    return demo[0]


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


def public(client: TestClient, path: str) -> Any:
    r = client.get(f"{API}/public/{path}")
    assert r.status_code == 200, r.text
    return r.json()


def public_tournament(client: TestClient, slug: str) -> dict[str, Any]:
    [tournament] = public(client, f"orgs/{slug}")["tournaments"]
    detail: dict[str, Any] = public(
        client, f"orgs/{slug}/tournaments/{tournament['id']}"
    )
    return detail


def demo_people(db: Session) -> dict[uuid.UUID, set[uuid.UUID]]:
    """Las personas de las organizaciones de demo y en cuáles está cada una."""
    rows = db.exec(
        select(OrgPerson.person_id, Organization.id)
        .join(Organization, col(Organization.id) == col(OrgPerson.organization_id))
        .where(col(Organization.slug).in_(seed_demo.SLUGS))
    ).all()
    people: dict[uuid.UUID, set[uuid.UUID]] = {}
    for person_id, organization_id in rows:
        people.setdefault(person_id, set()).add(organization_id)
    return people


def test_three_demo_organizations(client: TestClient, demo: list[Organization]) -> None:
    assert [o.slug for o in demo] == [
        "asociacion-ligas-comerciales",
        "maxi-basquet-villa-maria",
        "liga-de-verano-villa-maria",
    ]
    assert all(o.is_demo for o in demo)
    for organization in demo:
        assert public(client, f"orgs/{organization.slug}")["is_demo"] is True
    maxi = public_tournament(client, leagues.MAXI.slug)
    assert maxi["name"] == "Maxi +35" and maxi["category_name"] == "Maxi +35"
    verano = public_tournament(client, leagues.VERANO.slug)
    assert verano["name"] == "Torneo de Verano 5×5"


def test_demo_in_villa_maria_with_ranking_categories(
    client: TestClient, db: Session, demo: list[Organization]
) -> None:
    """E13.1: las tres en Villa María, Córdoba; Masters y Libre cuentan como Libre
    masculino y el Maxi +35, como Maxi +35 masculino."""
    catalog = {
        c["id"]: (c["name"], c["gender"])
        for c in client.get(f"{API}/ranking-categories").json()["data"]
    }
    expected = {
        "asociacion-ligas-comerciales": ("Masters", "Libre"),
        leagues.MAXI.slug: ("Maxi +35", "Maxi +35"),
        leagues.VERANO.slug: ("Libre", "Libre"),
    }
    for organization in demo:
        body = public(client, f"orgs/{organization.slug}")
        assert (body["city_name"], body["province_name"]) == ("Villa María", "Córdoba")
        assert body["city_code"] == "14042170"
        [category] = db.exec(
            select(Category).where(Category.organization_id == organization.id)
        ).all()
        name, ranking = expected[organization.slug]
        assert category.name == name
        assert catalog[str(category.ranking_category_id)] == (ranking, "male")


def test_teams_with_colors_and_crest_and_tournaments_with_sponsor(
    client: TestClient, demo: list[Organization]
) -> None:
    admin = login(client, settings.FIRST_SUPERUSER, settings.FIRST_SUPERUSER_PASSWORD)
    for organization in demo:
        r = client.get(f"{API}/orgs/{organization.slug}/teams", headers=admin)
        assert r.status_code == 200, r.text
        teams = r.json()["data"]
        assert (
            len(teams)
            == {
                seed_demo.SLUG: 7,
                leagues.MAXI.slug: 8,
                leagues.VERANO.slug: 6,
            }[organization.slug]
        )
        for team in teams:
            # Los colores cargados (no el par por defecto) y un escudo PNG.
            assert team["primary_color"] and team["secondary_color"], team["name"]
            assert team["brand"]["primary_color"] == team["primary_color"]
            crest = team["brand"]["crest_url"]
            assert crest and client.get(crest).content.startswith(b"\x89PNG")
        # El sponsor del torneo, con su logo, en la respuesta pública.
        detail = public_tournament(client, organization.slug)
        sponsor = detail["sponsor"]
        assert sponsor and sponsor["name"] and sponsor["logo_url"]
        assert client.get(sponsor["logo_url"]).content.startswith(b"\x89PNG")
        # Y los escudos en los partidos públicos.
        played = [g for g in detail["games"] if g["home_brand"]]
        assert played and all(g["home_brand"]["crest_url"] for g in played)


@pytest.mark.parametrize("league", leagues.LEAGUES, ids=lambda league: league.slug)
def test_new_tournaments_have_box_scores_and_play_by_play(
    client: TestClient,
    demo: list[Organization],  # noqa: ARG001
    league: leagues.DemoLeague,
) -> None:
    detail = public_tournament(client, league.slug)
    t = f"orgs/{league.slug}/tournaments/{detail['id']}"
    games = detail["games"]
    rounds = len(league.teams) - 1
    per_round = len(league.teams) // 2
    assert len(games) == rounds * per_round
    played = [g for g in games if g["status"] == "closed"]
    assert len(played) == league.played_rounds * per_round
    assert all(g["status"] == "scheduled" for g in games if g not in played)
    # Las jugadas antes de hoy; las programadas, después.
    assert all(g["scheduled_at"] < TODAY.isoformat() for g in played)
    assert all(g["scheduled_at"] > TODAY.isoformat() for g in games if g not in played)
    detail_levels = []
    for game in played:
        box = public(client, f"{t}/games/{game['id']}/box-score")
        detail_levels.append(box["detail_level"])
        # Todos con planilla, y sus puntos son los del resultado.
        assert box["home"]["lines"] and box["away"]["lines"]
        assert (box["home"]["points"], box["away"]["points"]) == (
            game["home_score"],
            game["away_score"],
        )
        assert box["home"]["warning"] is None and box["away"]["warning"] is None
        assert game["home_score"] != game["away_score"]
        if box["detail_level"] == "play_by_play":
            plays = public(client, f"{t}/games/{game['id']}/plays")
            assert len(plays["plays"]) > 100
            assert (plays["home_score"], plays["away_score"]) == (
                game["home_score"],
                game["away_score"],
            )
            # Los cuatro cuartos, con sus parciales.
            assert game["periods"] and len(game["periods"]) == 4
    assert detail_levels.count("play_by_play") == len(league.play_by_play) >= 2
    assert detail_levels.count("box_score") == len(played) - len(league.play_by_play)


def test_shared_people_have_a_career_in_several_organizations(
    client: TestClient, db: Session, demo: list[Organization]
) -> None:
    people = demo_people(db)
    shared = {pid for pid, orgs in people.items() if len(orgs) > 1}
    # 16 del Maxi y 10 del Verano (cuatro en las tres): 22 personas distintas.
    assert len(shared) == 22
    in_all = {pid for pid in shared if len(people[pid]) == 3}
    assert len(in_all) == 4
    # Una de cada cinco del Maxi y del Verano juega en otra organización de la demo.
    for organization in demo[1:]:
        mine = {pid for pid, orgs in people.items() if organization.id in orgs}
        assert len(mine & shared) / len(mine) >= 0.2
    # Ningún menor: todas mayores.
    for person in db.exec(select(Person).where(col(Person.id).in_(shared))):
        assert person.birth_date.year <= TODAY.year - 18
    # Su perfil de carrera suma las tres organizaciones de demo.
    person_id = sorted(in_all)[0]
    career = public(client, f"people/{person_id}/career")
    assert career["is_demo"] is True
    assert {t["organization_slug"] for t in career["tournaments"]} == set(
        seed_demo.SLUGS
    )
    assert career["games"] == sum(t["games"] for t in career["tournaments"])
    # Una de dos organizaciones, también.
    two = next(pid for pid in shared if len(people[pid]) == 2)
    career = public(client, f"people/{two}/career")
    assert len({t["organization_slug"] for t in career["tournaments"]}) == 2


def test_main_creates_once_and_resets_in_production(
    client: TestClient,
    db: Session,
    demo: list[Organization],  # noqa: ARG001
) -> None:
    """Sin opciones, si ya existen no las toca. Con --reset las borra y las vuelve a
    crear sin duplicar personas; en producción (E5.7), con --produccion, solo los
    usuarios elegidos, con sus emails y la contraseña de SEED_PASSWORD."""

    def current() -> list[uuid.UUID]:
        db.expire_all()
        return list(
            db.exec(
                select(Organization.id)
                .where(col(Organization.slug).in_(seed_demo.SLUGS))
                .order_by(col(Organization.slug))
            )
        )

    before = current()
    assert len(before) == 3
    people_before = demo_people(db)
    documents_before = set(
        db.exec(
            select(Person.document_number).where(
                col(Person.id).in_(list(people_before))
            )
        )
    )
    admin = login(client, settings.FIRST_SUPERUSER, settings.FIRST_SUPERUSER_PASSWORD)
    old_crest = client.get(f"{API}/orgs/{seed_demo.SLUG}/teams", headers=admin).json()[
        "data"
    ][0]["brand"]["crest_url"]
    # Si ya existen, no las toca.
    seed_demo.main([])
    assert current() == before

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
    after = current()
    assert len(after) == 3 and not set(after) & set(before)
    # Las mismas personas (por documento), sin duplicar ninguna.
    people_after = demo_people(db)
    documents_after = list(
        db.exec(
            select(Person.document_number).where(col(Person.id).in_(list(people_after)))
        )
    )
    assert len(documents_after) == len(set(documents_after))
    assert set(documents_after) == documents_before
    assert len(people_after) == len(people_before)
    # Los escudos de antes, borrados del almacenamiento.
    assert client.get(old_crest).status_code == 404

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
    # También en producción quedan marcadas como organizaciones de demo (E11.1).
    for organization in db.exec(
        select(Organization).where(col(Organization.slug).in_(seed_demo.SLUGS))
    ):
        assert organization.is_demo
    with pytest.raises(SystemExit):
        seed_demo.main(["--usuario=nadie=x@example.com"])


def test_without_the_sponsor_in_the_plan() -> None:
    """Si el plan de la organización no incluye el sponsor, el torneo queda sin él (no
    frena la semilla)."""
    session = MagicMock()
    session.get.return_value = Plan(code="sin-sponsor", name="Sin sponsor", features=[])
    api = MagicMock()
    organization = Organization(
        name="Sin sponsor", slug="sin-sponsor", plan_id=uuid.uuid4()
    )
    seed_demo.add_sponsor(
        session, organization, api, "tournaments/x", leagues.VERANO.sponsor
    )
    api.assert_not_called()


def test_last_weekday() -> None:
    # Miércoles 2: el último sábado es el 28 y el último viernes, el 27.
    assert seed_demo.last_weekday(TODAY, 5) == date(2026, 11, 28)
    assert seed_demo.last_weekday(TODAY, 4) == date(2026, 11, 27)
    # Un sábado: el anterior, no el de hoy.
    assert seed_demo.last_weekday(date(2026, 11, 28), 5) == date(2026, 11, 21)
