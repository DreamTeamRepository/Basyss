"""Planteles: jugadores de cada inscripción, con alta y baja."""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.domain.scheduling import local_day
from app.models import Organization, OrgRole, get_datetime_utc
from tests.utils.organization import Member, create_member, create_organization

API = settings.API_V1_STR
_dni_counter = iter(range(50_000_000, 60_000_000))

# El día de hoy en la hora de la organización (Argentina), como lo toma el backend.
TODAY = local_day(get_datetime_utc())


def iso(value: date) -> str:
    return value.isoformat()


def days_ago(days: int) -> str:
    return iso(TODAY - timedelta(days=days))


def post(
    client: TestClient, organization: Organization, member: Member, path: str, body: Any
) -> Any:
    r = client.post(
        f"{API}/orgs/{organization.slug}/{path}", headers=member.headers, json=body
    )
    assert r.status_code == 200, r.text
    return r.json()


def person(
    client: TestClient,
    organization: Organization,
    admin: Member,
    first_name: str,
    last_name: str,
    *,
    roles: list[str] | None = None,
    birth_date: str = "1994-03-11",
) -> dict[str, Any]:
    return post(
        client,
        organization,
        admin,
        "people",
        {
            "first_name": first_name,
            "last_name": last_name,
            "birth_date": birth_date,
            "document_type": "dni",
            "document_number": str(next(_dni_counter)),
            "roles": roles or ["player"],
        },
    )


@dataclass
class League:
    """Una organización con un torneo y dos equipos inscriptos."""

    organization: Organization
    admin: Member
    tournament: dict[str, Any]
    mkt: dict[str, Any]
    tyg: dict[str, Any]

    def url(self, registration: dict[str, Any], item: str = "") -> str:
        path = (
            f"{API}/orgs/{self.organization.slug}/tournaments/"
            f"{registration['tournament_id']}/registrations/{registration['id']}/roster"
        )
        return f"{path}/{item}" if item else path


def tournament(
    client: TestClient, organization: Organization, admin: Member, name: str
) -> dict[str, Any]:
    suffix = uuid.uuid4().hex[:6]
    season = post(client, organization, admin, "seasons", {"name": f"2026 {suffix}"})
    category = post(
        client,
        organization,
        admin,
        "categories",
        {"name": f"Primera {suffix}", "gender": "male"},
    )
    created: dict[str, Any] = post(
        client,
        organization,
        admin,
        "tournaments",
        {"name": name, "season_id": season["id"], "category_id": category["id"]},
    )
    return created


def register(
    client: TestClient,
    organization: Organization,
    admin: Member,
    tournament_id: str,
    team_ids: list[str],
) -> dict[str, dict[str, Any]]:
    created = post(
        client,
        organization,
        admin,
        f"tournaments/{tournament_id}/registrations",
        {"team_ids": team_ids},
    )
    return {reg["team"]["short_name"]: reg for reg in created["data"]}


def make_league(client: TestClient, db: Session) -> tuple[League, dict[str, Any]]:
    organization = create_organization(db)
    admin = create_member(db, client, organization, OrgRole.ORG_ADMIN)
    apertura = tournament(client, organization, admin, "Apertura 2026")
    mkt = post(
        client,
        organization,
        admin,
        "teams",
        {"name": "Maxikiosco Tato", "short_name": "MKT"},
    )
    tyg = post(
        client,
        organization,
        admin,
        "teams",
        {"name": "Tiro y Gimnasia", "short_name": "TyG"},
    )
    registrations = register(
        client, organization, admin, apertura["id"], [mkt["id"], tyg["id"]]
    )
    league = League(
        organization, admin, apertura, registrations["MKT"], registrations["TyG"]
    )
    return league, {"mkt": mkt, "tyg": tyg}


@pytest.fixture
def league(client: TestClient, db: Session) -> League:
    return make_league(client, db)[0]


def add(
    client: TestClient,
    league: League,
    registration: dict[str, Any],
    players: list[dict[str, Any]],
    *,
    member: Member | None = None,
    joined_on: str | None = None,
) -> Any:
    body: dict[str, Any] = {"players": players}
    if joined_on:
        body["joined_on"] = joined_on
    return client.post(
        league.url(registration),
        headers=(member or league.admin).headers,
        json=body,
    )


def add_one(
    client: TestClient,
    league: League,
    registration: dict[str, Any],
    person_id: str,
    **kw: Any,
) -> dict[str, Any]:
    jersey = kw.pop("jersey_number", None)
    r = add(
        client,
        league,
        registration,
        [{"person_id": person_id, "jersey_number": jersey}],
        **kw,
    )
    assert r.status_code == 200, r.text
    entry: dict[str, Any] = r.json()["data"][0]
    return entry


# --- Alta y lectura ----------------------------------------------------------------------


def test_add_players_and_list_them(client: TestClient, league: League) -> None:
    url = league.url(league.mkt)
    r = client.get(url, headers=league.admin.headers)
    assert r.status_code == 200
    body = r.json()
    assert body["data"] == []
    assert body["count"] == 0
    assert body["active_count"] == 0
    assert body["can_manage"] is True
    assert body["registration"]["team"]["name"] == "Maxikiosco Tato"

    zubeldia = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    anchorena = person(client, league.organization, league.admin, "Tomás", "Anchorena")
    r = add(
        client,
        league,
        league.mkt,
        [
            {"person_id": zubeldia["person_id"], "jersey_number": 7},
            {"person_id": anchorena["person_id"], "jersey_number": 0},
            # Repetida en el pedido: cuenta una vez.
            {"person_id": zubeldia["person_id"], "jersey_number": 9},
        ],
    )
    assert r.status_code == 200, r.text
    created = r.json()
    assert created["count"] == 2
    # Por apellido.
    assert [e["last_name"] for e in created["data"]] == ["Anchorena", "Zubeldía"]
    first = created["data"][1]
    assert first["person_id"] == zubeldia["person_id"]
    assert first["jersey_number"] == 7
    assert first["joined_on"] == iso(TODAY)
    assert first["left_on"] is None
    assert first["active"] is True
    assert first["is_minor"] is False
    assert first["needs_consent"] is False
    assert first["registration_id"] == league.mkt["id"]

    body = client.get(url, headers=league.admin.headers).json()
    assert body["count"] == 2
    assert body["active_count"] == 2
    assert [e["jersey_number"] for e in body["data"]] == [0, 7]

    # El otro plantel sigue vacío.
    assert (
        client.get(league.url(league.tyg), headers=league.admin.headers).json()["count"]
        == 0
    )


def test_today_is_the_day_in_argentina(client: TestClient, league: League) -> None:
    """A las 22 del 7 de marzo en Argentina ya es el 8 en UTC: el alta es del 7."""
    player = person(client, league.organization, league.admin, "Nahuel", "Nocturno")
    late_night = datetime(2026, 3, 8, 1, 0, tzinfo=UTC)
    with patch("app.services.rosters.get_datetime_utc", return_value=late_night):
        entry = add_one(client, league, league.mkt, player["person_id"])
    assert entry["joined_on"] == "2026-03-07"


def test_add_with_a_joined_date(client: TestClient, league: League) -> None:
    player = person(client, league.organization, league.admin, "Baltasar", "Irigoyen")
    entry = add_one(
        client, league, league.mkt, player["person_id"], joined_on=days_ago(30)
    )
    assert entry["joined_on"] == days_ago(30)
    assert entry["jersey_number"] is None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"players": []},
        {"players": [{"person_id": "no-es-un-id"}]},
        {"players": [{"person_id": str(uuid.uuid4()), "jersey_number": 100}]},
        {"players": [{"person_id": str(uuid.uuid4()), "jersey_number": -1}]},
    ],
)
def test_add_validations(client: TestClient, league: League, body: Any) -> None:
    r = client.post(league.url(league.mkt), headers=league.admin.headers, json=body)
    assert r.status_code == 422


def test_a_player_is_active_once_per_roster(client: TestClient, league: League) -> None:
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    add_one(client, league, league.mkt, player["person_id"], joined_on=days_ago(3))
    r = add(client, league, league.mkt, [{"person_id": player["person_id"]}])
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Ramiro Zubeldía ya está en el plantel de Maxikiosco Tato "
        f"(desde el {(TODAY - timedelta(days=3)).strftime('%d/%m/%Y')})"
    )


def test_a_player_is_in_one_team_per_tournament(
    client: TestClient, db: Session
) -> None:
    league, teams = make_league(client, db)
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    other = person(client, league.organization, league.admin, "Tomás", "Anchorena")
    add_one(client, league, league.mkt, player["person_id"])

    # Todo o nada: el otro jugador tampoco entra.
    r = add(
        client,
        league,
        league.tyg,
        [{"person_id": other["person_id"]}, {"person_id": player["person_id"]}],
    )
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Ramiro Zubeldía ya está en el plantel de Maxikiosco Tato en este torneo: "
        "no se permiten pases a mitad de torneo"
    )
    assert (
        client.get(league.url(league.tyg), headers=league.admin.headers).json()["count"]
        == 0
    )

    # En otro torneo, el mismo jugador puede estar en otro equipo.
    clausura = tournament(client, league.organization, league.admin, "Clausura 2026")
    in_clausura = register(
        client, league.organization, league.admin, clausura["id"], [teams["tyg"]["id"]]
    )
    add_one(client, league, in_clausura["TyG"], player["person_id"])


def test_the_person_must_be_a_player_of_the_organization(
    client: TestClient, db: Session, league: League
) -> None:
    coach = person(
        client, league.organization, league.admin, "Elvio", "Sarmiento", roles=["coach"]
    )
    r = add(client, league, league.mkt, [{"person_id": coach["person_id"]}])
    assert r.status_code == 422
    assert (
        r.json()["detail"]
        == "Elvio Sarmiento no tiene el rol de jugador en la organización"
    )

    r = add(client, league, league.mkt, [{"person_id": str(uuid.uuid4())}])
    assert r.status_code == 422
    assert r.json()["detail"] == "Esa persona no está en la organización"

    # Un jugador de otra organización no existe en esta.
    other_org = create_organization(db)
    other_admin = create_member(db, client, other_org, OrgRole.ORG_ADMIN)
    outsider = person(client, other_org, other_admin, "Ulises", "Ferrán")
    r = add(client, league, league.mkt, [{"person_id": outsider["person_id"]}])
    assert r.status_code == 422
    assert r.json()["detail"] == "Esa persona no está en la organización"


def test_a_minor_without_consent_is_a_warning(
    client: TestClient, league: League
) -> None:
    minor = person(
        client,
        league.organization,
        league.admin,
        "Benjamín",
        "Quiroga",
        birth_date=iso(TODAY.replace(year=TODAY.year - 16) - timedelta(days=1)),
    )
    entry = add_one(client, league, league.mkt, minor["person_id"])
    assert entry["is_minor"] is True
    assert entry["needs_consent"] is True

    post(
        client,
        league.organization,
        league.admin,
        f"people/{minor['person_id']}/consent",
        {"guardian_name": "Adela Quiroga"},
    )
    listed = client.get(league.url(league.mkt), headers=league.admin.headers).json()
    assert listed["data"][0]["needs_consent"] is False


# --- Camisetas ----------------------------------------------------------------------------


def test_jersey_numbers(client: TestClient, league: League) -> None:
    one = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    two = person(client, league.organization, league.admin, "Tomás", "Anchorena")
    three = person(client, league.organization, league.admin, "Baltasar", "Irigoyen")

    r = add(
        client,
        league,
        league.mkt,
        [
            {"person_id": one["person_id"], "jersey_number": 4},
            {"person_id": two["person_id"], "jersey_number": 4},
        ],
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "Elegiste la camiseta 4 para dos jugadores"

    first = add_one(
        client,
        league,
        league.mkt,
        one["person_id"],
        jersey_number=4,
        joined_on=days_ago(5),
    )
    r = add(
        client,
        league,
        league.mkt,
        [{"person_id": two["person_id"], "jersey_number": 4}],
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "La camiseta 4 ya la tiene Ramiro Zubeldía"

    # En otro plantel, la misma camiseta está libre.
    add_one(client, league, league.tyg, three["person_id"], jersey_number=4)

    second = add_one(client, league, league.mkt, two["person_id"], jersey_number=5)
    r = client.patch(
        league.url(league.mkt, second["id"]),
        headers=league.admin.headers,
        json={"jersey_number": 4},
    )
    assert r.status_code == 409
    # La misma camiseta que ya tiene, o ninguna.
    r = client.patch(
        league.url(league.mkt, second["id"]),
        headers=league.admin.headers,
        json={"jersey_number": 5},
    )
    assert r.status_code == 200
    r = client.patch(
        league.url(league.mkt, second["id"]),
        headers=league.admin.headers,
        json={"jersey_number": None},
    )
    assert r.status_code == 200
    assert r.json()["jersey_number"] is None
    r = client.patch(
        league.url(league.mkt, second["id"]),
        headers=league.admin.headers,
        json={"jersey_number": 100},
    )
    assert r.status_code == 422

    # Cuando el que la tenía se va, la camiseta queda libre.
    r = client.post(
        league.url(league.mkt, f"{first['id']}/leave"),
        headers=league.admin.headers,
        json={},
    )
    assert r.status_code == 200
    r = client.patch(
        league.url(league.mkt, second["id"]),
        headers=league.admin.headers,
        json={"jersey_number": 4},
    )
    assert r.status_code == 200
    assert r.json()["jersey_number"] == 4
    # Y al de baja se le puede corregir sin chocar con los activos.
    r = client.patch(
        league.url(league.mkt, first["id"]),
        headers=league.admin.headers,
        json={"jersey_number": 4},
    )
    assert r.status_code == 200


# --- Baja, re-alta y fechas ------------------------------------------------------------------


def test_leave_keeps_the_history_and_rejoining_creates_a_new_entry(
    client: TestClient, league: League
) -> None:
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    entry = add_one(
        client,
        league,
        league.mkt,
        player["person_id"],
        jersey_number=7,
        joined_on=days_ago(40),
    )
    url = league.url(league.mkt)

    r = client.post(
        league.url(league.mkt, f"{entry['id']}/leave"),
        headers=league.admin.headers,
        json={"left_on": days_ago(10)},
    )
    assert r.status_code == 200, r.text
    left = r.json()
    assert left["left_on"] == days_ago(10)
    assert left["active"] is False

    # Sin el parámetro, solo los activos; con él, también los de baja.
    assert client.get(url, headers=league.admin.headers).json()["count"] == 0
    body = client.get(
        url, headers=league.admin.headers, params={"include_inactive": True}
    ).json()
    assert body["count"] == 1
    assert body["active_count"] == 0
    assert body["data"][0]["id"] == entry["id"]

    r = client.post(
        league.url(league.mkt, f"{entry['id']}/leave"),
        headers=league.admin.headers,
        json={},
    )
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Ramiro Zubeldía ya está de baja desde el "
        f"{(TODAY - timedelta(days=10)).strftime('%d/%m/%Y')}"
    )

    # Volver con una fecha que se pisa con su paso anterior, no.
    r = add(
        client,
        league,
        league.mkt,
        [{"person_id": player["person_id"]}],
        joined_on=days_ago(20),
    )
    assert r.status_code == 409
    assert "estuvo en el plantel de Maxikiosco Tato" in r.json()["detail"]
    assert r.json()["detail"].endswith("las fechas se pisan")

    # Desde el día de la baja, sí: es otra entrada.
    again = add_one(
        client, league, league.mkt, player["person_id"], joined_on=days_ago(10)
    )
    assert again["id"] != entry["id"]
    body = client.get(
        url, headers=league.admin.headers, params={"include_inactive": True}
    ).json()
    assert body["count"] == 2
    assert body["active_count"] == 1
    # Primero los activos.
    assert [e["active"] for e in body["data"]] == [True, False]


def test_no_transfers_even_after_leaving(client: TestClient, db: Session) -> None:
    """Sin pases a mitad de torneo: dado de baja en un equipo, no entra en otro del
    mismo torneo, ni eligiéndolo ni cargándolo de nuevo con su documento. Al mismo
    equipo sí puede volver."""
    league, _ = make_league(client, db)
    delegate = create_member(db, client, league.organization, OrgRole.DELEGATE)
    post(
        client,
        league.organization,
        league.admin,
        f"teams/{league.tyg['team']['id']}/delegates",
        {"user_id": str(delegate.user.id)},
    )
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    entry = add_one(
        client, league, league.mkt, player["person_id"], joined_on=days_ago(40)
    )
    client.post(
        league.url(league.mkt, f"{entry['id']}/leave"),
        headers=league.admin.headers,
        json={"left_on": days_ago(20)},
    )
    transfer = (
        "Ramiro Zubeldía ya estuvo en el plantel de Maxikiosco Tato en este torneo: "
        "no se permiten pases a mitad de torneo"
    )
    for member in (league.admin, delegate):
        r = add(
            client,
            league,
            league.tyg,
            [{"person_id": player["person_id"]}],
            member=member,
        )
        assert r.status_code == 409
        assert r.json()["detail"] == transfer

    document = client.get(
        f"{API}/orgs/{league.organization.slug}/people/{player['person_id']}",
        headers=league.admin.headers,
    ).json()["document_number"]
    r = client.post(
        league.url(league.tyg, "new-player"),
        headers=delegate.headers,
        json=new_player(document_number=document),
    )
    assert r.status_code == 409
    assert r.json()["detail"] == transfer
    assert (
        client.get(
            league.url(league.tyg),
            headers=league.admin.headers,
            params={"include_inactive": True},
        ).json()["count"]
        == 0
    )

    # Al mismo equipo vuelve.
    joined = add_one(client, league, league.mkt, player["person_id"])
    assert joined["joined_on"] == iso(TODAY)


def test_leave_date_validations(client: TestClient, league: League) -> None:
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    entry = add_one(
        client, league, league.mkt, player["person_id"], joined_on=days_ago(5)
    )
    leave_url = league.url(league.mkt, f"{entry['id']}/leave")
    r = client.post(
        leave_url, headers=league.admin.headers, json={"left_on": days_ago(6)}
    )
    assert r.status_code == 422
    assert r.json()["detail"] == "La fecha de baja no puede ser anterior a la de alta"
    r = client.post(
        leave_url,
        headers=league.admin.headers,
        json={"left_on": iso(TODAY + timedelta(days=1))},
    )
    assert r.status_code == 422
    assert r.json()["detail"] == "La fecha de baja no puede ser posterior a hoy"

    r = client.post(
        league.url(league.mkt, f"{uuid.uuid4()}/leave"),
        headers=league.admin.headers,
        json={},
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Ese jugador no está en el plantel"


def test_edit_dates(client: TestClient, league: League) -> None:
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    first = add_one(
        client, league, league.mkt, player["person_id"], joined_on=days_ago(60)
    )
    client.post(
        league.url(league.mkt, f"{first['id']}/leave"),
        headers=league.admin.headers,
        json={"left_on": days_ago(30)},
    )
    second = add_one(
        client, league, league.mkt, player["person_id"], joined_on=days_ago(20)
    )

    # Corregir el alta.
    r = client.patch(
        league.url(league.mkt, second["id"]),
        headers=league.admin.headers,
        json={"joined_on": days_ago(25)},
    )
    assert r.status_code == 200
    assert r.json()["joined_on"] == days_ago(25)
    # No puede empezar antes de su baja anterior.
    r = client.patch(
        league.url(league.mkt, second["id"]),
        headers=league.admin.headers,
        json={"joined_on": days_ago(35)},
    )
    assert r.status_code == 409
    assert "Maxikiosco Tato" in r.json()["detail"]

    # Corregir la baja del primero: no puede pasarse del alta del segundo.
    r = client.patch(
        league.url(league.mkt, first["id"]),
        headers=league.admin.headers,
        json={"left_on": days_ago(24)},
    )
    assert r.status_code == 409
    assert r.json()["detail"].startswith(
        "Ramiro Zubeldía ya está en el plantel de Maxikiosco Tato"
    )
    r = client.patch(
        league.url(league.mkt, first["id"]),
        headers=league.admin.headers,
        json={"left_on": days_ago(26), "joined_on": days_ago(50)},
    )
    assert r.status_code == 200
    assert (r.json()["joined_on"], r.json()["left_on"]) == (
        days_ago(50),
        days_ago(26),
    )
    r = client.patch(
        league.url(league.mkt, first["id"]),
        headers=league.admin.headers,
        json={"joined_on": days_ago(20)},
    )
    assert r.status_code == 422

    # Una fecha en null no cambia nada.
    r = client.patch(
        league.url(league.mkt, first["id"]),
        headers=league.admin.headers,
        json={"left_on": None},
    )
    assert r.status_code == 200
    assert r.json()["left_on"] == days_ago(26)


def test_delete_an_entry_loaded_by_mistake(client: TestClient, league: League) -> None:
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    entry = add_one(client, league, league.mkt, player["person_id"])
    url = league.url(league.mkt, entry["id"])
    r = client.delete(url, headers=league.admin.headers)
    assert r.status_code == 200
    assert r.json()["message"] == "Borraste a Ramiro Zubeldía del plantel"
    assert client.delete(url, headers=league.admin.headers).status_code == 404
    body = client.get(
        league.url(league.mkt),
        headers=league.admin.headers,
        params={"include_inactive": True},
    ).json()
    assert body["count"] == 0


# --- Persona nueva desde el plantel --------------------------------------------------------


def new_player(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "first_name": "Faustino",
        "last_name": "Echeverry",
        "birth_date": "2001-08-19",
        "document_type": "dni",
        "document_number": str(next(_dni_counter)),
        "jersey_number": 11,
    }
    data.update(overrides)
    return data


def test_new_player_from_the_roster(
    client: TestClient, db: Session, league: League
) -> None:
    r = client.post(
        league.url(league.mkt, "new-player"),
        headers=league.admin.headers,
        json=new_player(contact_phone="3534 000000"),
    )
    assert r.status_code == 200, r.text
    entry = r.json()
    assert entry["first_name"] == "Faustino"
    assert entry["jersey_number"] == 11
    assert entry["joined_on"] == iso(TODAY)

    # Queda en la organización con el rol jugador.
    r = client.get(
        f"{API}/orgs/{league.organization.slug}/people/{entry['person_id']}",
        headers=league.admin.headers,
    )
    assert r.json()["roles"] == ["player"]
    assert r.json()["contact_phone"] == "3534 000000"

    # Si su documento ya estaba en otra organización, se vincula con su identidad.
    other_org = create_organization(db)
    other_admin = create_member(db, client, other_org, OrgRole.ORG_ADMIN)
    elsewhere = person(client, other_org, other_admin, "Ulises", "Ferrán")
    document = client.get(
        f"{API}/orgs/{other_org.slug}/people/{elsewhere['person_id']}",
        headers=other_admin.headers,
    ).json()["document_number"]
    r = client.post(
        league.url(league.mkt, "new-player"),
        headers=league.admin.headers,
        json=new_player(
            first_name="Otro", document_number=document, jersey_number=None
        ),
    )
    assert r.status_code == 200, r.text
    assert r.json()["person_id"] == elsewhere["person_id"]
    assert r.json()["first_name"] == "Ulises"

    # Si ya estaba en la organización con otro rol, suma el de jugador.
    coach = person(
        client, league.organization, league.admin, "Elvio", "Sarmiento", roles=["coach"]
    )
    coach_doc = client.get(
        f"{API}/orgs/{league.organization.slug}/people/{coach['person_id']}",
        headers=league.admin.headers,
    ).json()["document_number"]
    r = client.post(
        league.url(league.tyg, "new-player"),
        headers=league.admin.headers,
        json=new_player(document_number=coach_doc, jersey_number=11),
    )
    assert r.status_code == 200, r.text
    r = client.get(
        f"{API}/orgs/{league.organization.slug}/people/{coach['person_id']}",
        headers=league.admin.headers,
    )
    assert r.json()["roles"] == ["coach", "player"]


def test_new_player_conflicts_change_nothing(
    client: TestClient, league: League
) -> None:
    # Camiseta ocupada: no se carga la persona.
    add_one(
        client,
        league,
        league.mkt,
        person(client, league.organization, league.admin, "Ramiro", "Zubeldía")[
            "person_id"
        ],
        jersey_number=11,
    )
    data = new_player()
    r = client.post(
        league.url(league.mkt, "new-player"), headers=league.admin.headers, json=data
    )
    assert r.status_code == 409
    people = client.get(
        f"{API}/orgs/{league.organization.slug}/people",
        headers=league.admin.headers,
        params={"q": data["document_number"]},
    ).json()
    assert people["count"] == 0

    # Ya está en otro equipo del torneo: tampoco cambia nada.
    coach = person(
        client,
        league.organization,
        league.admin,
        "Elvio",
        "Sarmiento",
        roles=["coach", "player"],
    )
    add_one(client, league, league.tyg, coach["person_id"])
    doc = client.get(
        f"{API}/orgs/{league.organization.slug}/people/{coach['person_id']}",
        headers=league.admin.headers,
    ).json()["document_number"]
    r = client.post(
        league.url(league.mkt, "new-player"),
        headers=league.admin.headers,
        json=new_player(document_number=doc, jersey_number=None),
    )
    assert r.status_code == 409
    assert r.json()["detail"].startswith(
        "Elvio Sarmiento ya está en el plantel de Tiro y Gimnasia en este torneo: "
        "no se permiten pases a mitad de torneo"
    )

    r = client.post(
        league.url(league.mkt, "new-player"),
        headers=league.admin.headers,
        json=new_player(document_number="12"),
    )
    assert r.status_code == 422


# --- Permisos ----------------------------------------------------------------------------------


def test_the_delegate_manages_only_the_rosters_of_their_teams(
    client: TestClient, db: Session
) -> None:
    league, teams = make_league(client, db)
    delegate = create_member(db, client, league.organization, OrgRole.DELEGATE)
    post(
        client,
        league.organization,
        league.admin,
        f"teams/{teams['mkt']['id']}/delegates",
        {"user_id": str(delegate.user.id)},
    )
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    other = person(client, league.organization, league.admin, "Tomás", "Anchorena")
    in_tyg = add_one(client, league, league.tyg, other["person_id"])

    # Su equipo: alta, camiseta, nuevo jugador y baja.
    body = client.get(league.url(league.mkt), headers=delegate.headers).json()
    assert body["can_manage"] is True
    entry = add_one(
        client,
        league,
        league.mkt,
        player["person_id"],
        member=delegate,
        jersey_number=8,
    )
    r = client.patch(
        league.url(league.mkt, entry["id"]),
        headers=delegate.headers,
        json={"jersey_number": 9},
    )
    assert r.status_code == 200
    r = client.post(
        league.url(league.mkt, "new-player"),
        headers=delegate.headers,
        json=new_player(),
    )
    assert r.status_code == 200, r.text
    r = client.post(
        league.url(league.mkt, f"{entry['id']}/leave"),
        headers=delegate.headers,
        json={},
    )
    assert r.status_code == 200
    # Borrar es del administrador.
    r = client.delete(league.url(league.mkt, entry["id"]), headers=delegate.headers)
    assert r.status_code == 403

    # El de otro equipo: lo ve, pero no lo toca.
    body = client.get(league.url(league.tyg), headers=delegate.headers).json()
    assert body["can_manage"] is False
    assert body["count"] == 1
    forbidden = "Solo el administrador o un delegado de Tiro y Gimnasia pueden cambiar su plantel"
    for r in (
        add(
            client,
            league,
            league.tyg,
            [{"person_id": player["person_id"]}],
            member=delegate,
        ),
        client.post(
            league.url(league.tyg, "new-player"),
            headers=delegate.headers,
            json=new_player(),
        ),
        client.patch(
            league.url(league.tyg, in_tyg["id"]),
            headers=delegate.headers,
            json={"jersey_number": 1},
        ),
        client.post(
            league.url(league.tyg, f"{in_tyg['id']}/leave"),
            headers=delegate.headers,
            json={},
        ),
    ):
        assert r.status_code == 403
        assert r.json()["detail"] == forbidden

    # Si deja de ser delegado del equipo, ya no lo gestiona.
    client.delete(
        f"{API}/orgs/{league.organization.slug}/teams/{teams['mkt']['id']}/delegates/{delegate.user.id}",
        headers=league.admin.headers,
    )
    body = client.get(league.url(league.mkt), headers=delegate.headers).json()
    assert body["can_manage"] is False


@pytest.mark.parametrize(
    "role",
    [
        OrgRole.SCOREKEEPER,
        OrgRole.DELEGATE,
        OrgRole.COACH,
        OrgRole.REFEREE,
        OrgRole.PLAYER,
    ],
)
def test_other_members_only_read(
    client: TestClient, db: Session, league: League, role: OrgRole
) -> None:
    member = create_member(db, client, league.organization, role)
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    entry = add_one(client, league, league.mkt, player["person_id"])

    r = client.get(league.url(league.mkt), headers=member.headers)
    assert r.status_code == 200
    assert r.json()["count"] == 1
    assert r.json()["can_manage"] is False
    assert (
        add(
            client,
            league,
            league.tyg,
            [{"person_id": player["person_id"]}],
            member=member,
        ).status_code
        == 403
    )
    r = client.delete(league.url(league.mkt, entry["id"]), headers=member.headers)
    assert r.status_code == 403


def test_cross_organization_rosters(client: TestClient, db: Session) -> None:
    league_a, _ = make_league(client, db)
    league_b, teams_b = make_league(client, db)
    player_b = person(client, league_b.organization, league_b.admin, "Ulises", "Ferrán")
    entry_b = add_one(client, league_b, league_b.mkt, player_b["person_id"])

    # La inscripción de B, por la ruta de A: no existe.
    as_a = League(
        league_a.organization,
        league_a.admin,
        league_b.tournament,
        league_b.mkt,
        league_b.tyg,
    )
    assert (
        client.get(as_a.url(league_b.mkt), headers=league_a.admin.headers).status_code
        == 404
    )
    assert (
        client.post(
            as_a.url(league_b.mkt),
            headers=league_a.admin.headers,
            json={"players": [{"person_id": player_b["person_id"]}]},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            as_a.url(league_b.mkt, entry_b["id"]), headers=league_a.admin.headers
        ).status_code
        == 404
    )
    # La entrada de B, por un plantel de A: no existe.
    r = client.patch(
        league_a.url(league_a.mkt, entry_b["id"]),
        headers=league_a.admin.headers,
        json={"jersey_number": 3},
    )
    assert r.status_code == 404
    # La inscripción de un torneo por la ruta de otro torneo: no existe.
    wrong = dict(league_b.mkt, tournament_id=str(uuid.uuid4()))
    assert (
        client.get(league_b.url(wrong), headers=league_b.admin.headers).status_code
        == 404
    )
    # Un admin de A no ve nada de B, ni con su propio slug.
    assert (
        client.get(
            league_b.url(league_b.mkt), headers=league_a.admin.headers
        ).status_code
        == 404
    )
    # Los planteles de un equipo de B, desde A.
    r = client.get(
        f"{API}/orgs/{league_a.organization.slug}/teams/{teams_b['mkt']['id']}/rosters",
        headers=league_a.admin.headers,
    )
    assert r.status_code == 404


# --- Planteles de un equipo, baja de la inscripción y de la persona ----------------------------


def test_team_rosters(client: TestClient, db: Session) -> None:
    league, teams = make_league(client, db)
    clausura = tournament(client, league.organization, league.admin, "Clausura 2026")
    in_clausura = register(
        client, league.organization, league.admin, clausura["id"], [teams["mkt"]["id"]]
    )
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    add_one(client, league, league.mkt, player["person_id"])
    add_one(client, league, in_clausura["MKT"], player["person_id"])
    member = create_member(db, client, league.organization, OrgRole.PLAYER)

    r = client.get(
        f"{API}/orgs/{league.organization.slug}/teams/{teams['mkt']['id']}/rosters",
        headers=member.headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 2
    # Del torneo más nuevo al más viejo.
    assert [roster["tournament_name"] for roster in body["data"]] == [
        "Clausura 2026",
        "Apertura 2026",
    ]
    assert body["data"][1]["registration_id"] == league.mkt["id"]
    assert body["data"][1]["active_count"] == 1
    assert body["data"][1]["season_name"].startswith("2026")
    assert body["data"][1]["category_name"].startswith("Primera")


def test_removing_the_registration_removes_its_roster(
    client: TestClient, league: League
) -> None:
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    add_one(client, league, league.mkt, player["person_id"])
    r = client.delete(
        f"{API}/orgs/{league.organization.slug}/tournaments/{league.tournament['id']}"
        f"/registrations/{league.mkt['id']}",
        headers=league.admin.headers,
    )
    assert r.status_code == 200
    assert (
        client.get(league.url(league.mkt), headers=league.admin.headers).status_code
        == 404
    )
    # Ya no está en ningún plantel del torneo: puede entrar en otro equipo.
    add_one(client, league, league.tyg, player["person_id"])


def test_a_person_in_a_roster_stays_in_the_organization(
    client: TestClient, league: League
) -> None:
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    entry = add_one(client, league, league.mkt, player["person_id"])
    url = f"{API}/orgs/{league.organization.slug}/people/{player['person_id']}"
    r = client.delete(url, headers=league.admin.headers)
    assert r.status_code == 409
    assert r.json()["detail"].startswith(
        "No se puede quitar a Ramiro Zubeldía de la organización"
    )
    client.delete(league.url(league.mkt, entry["id"]), headers=league.admin.headers)
    assert client.delete(url, headers=league.admin.headers).status_code == 200


def test_merging_people_moves_their_rosters(
    client: TestClient,
    league: League,
    superuser_token_headers: dict[str, str],
) -> None:
    """El mismo jugador cargado dos veces, con documentos distintos."""
    source = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    target = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    other = person(client, league.organization, league.admin, "Tomás", "Anchorena")
    # Con historial en el plantel de otro torneo y activo dos veces en este (una por
    # cada carga).
    clausura = tournament(client, league.organization, league.admin, "Clausura 2026")
    tyg_clausura = register(
        client,
        league.organization,
        league.admin,
        clausura["id"],
        [league.tyg["team"]["id"]],
    )["TyG"]
    old = add_one(
        client, league, tyg_clausura, other["person_id"], joined_on=days_ago(30)
    )
    client.post(
        league.url(tyg_clausura, f"{old['id']}/leave"),
        headers=league.admin.headers,
        json={"left_on": days_ago(20)},
    )
    in_tyg = add_one(
        client, league, tyg_clausura, source["person_id"], joined_on=days_ago(40)
    )
    client.post(
        league.url(tyg_clausura, f"{in_tyg['id']}/leave"),
        headers=league.admin.headers,
        json={"left_on": days_ago(35)},
    )
    add_one(client, league, league.mkt, source["person_id"], jersey_number=7)
    add_one(client, league, league.mkt, target["person_id"])

    r = client.post(
        f"{API}/platform/people/merge",
        headers=superuser_token_headers,
        json={
            "source_person_id": source["person_id"],
            "target_person_id": target["person_id"],
        },
    )
    assert r.status_code == 200, r.text

    mkt = client.get(
        league.url(league.mkt),
        headers=league.admin.headers,
        params={"include_inactive": True},
    ).json()
    assert [e["person_id"] for e in mkt["data"]] == [target["person_id"]]
    tyg = client.get(
        league.url(tyg_clausura),
        headers=league.admin.headers,
        params={"include_inactive": True},
    ).json()
    assert target["person_id"] in [e["person_id"] for e in tyg["data"]]


# --- Altas hasta los playoffs ------------------------------------------------------------


def short(value: date) -> str:
    return value.strftime("%d/%m")


def tournament_path(league: League, path: str) -> str:
    return f"tournaments/{league.tournament['id']}/{path}"


def stage_with_games(
    client: TestClient, league: League, name: str, group_format: str, day: date
) -> None:
    """Una fase con un cuadro de los dos equipos, su fixture y todos sus partidos
    programados ese día (a las 20, hora de Argentina)."""
    stage = post(
        client,
        league.organization,
        league.admin,
        tournament_path(league, "stages"),
        {"name": name},
    )
    group = post(
        client,
        league.organization,
        league.admin,
        tournament_path(league, f"stages/{stage['id']}/groups"),
        {
            "name": name,
            "format": group_format,
            "slots": {"registration_ids": [league.mkt["id"], league.tyg["id"]]},
        },
    )
    kind = "round-robin" if group_format == "round_robin" else "knockout"
    fixture = post(
        client,
        league.organization,
        league.admin,
        tournament_path(league, f"groups/{group['id']}/fixture/{kind}"),
        None,
    )
    for round_ in fixture["rounds"]:
        for game in round_["games"]:
            r = client.patch(
                f"{API}/orgs/{league.organization.slug}/"
                + tournament_path(league, f"games/{game['id']}"),
                headers=league.admin.headers,
                json={"scheduled_at": f"{iso(day)}T20:00:00"},
            )
            assert r.status_code == 200, r.text


def closing(client: TestClient, league: League, member: Member) -> tuple[Any, Any]:
    body = client.get(league.url(league.mkt), headers=member.headers).json()
    return body["roster_closes_on"], body["roster_closed"]


def test_additions_are_open_without_playoffs(
    client: TestClient, league: League
) -> None:
    # Una fase regular con partidos hoy no cierra nada.
    stage_with_games(client, league, "Fase regular", "round_robin", TODAY)
    assert closing(client, league, league.admin) == (None, False)
    # Una fase de eliminación sin partidos programados, tampoco.
    stage = post(
        client,
        league.organization,
        league.admin,
        tournament_path(league, "stages"),
        {"name": "Playoffs"},
    )
    post(
        client,
        league.organization,
        league.admin,
        tournament_path(league, f"stages/{stage['id']}/groups"),
        {"name": "Copa", "format": "knockout"},
    )
    assert closing(client, league, league.admin) == (None, False)
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    add_one(client, league, league.mkt, player["person_id"])


def test_additions_are_open_until_the_day_before_the_playoffs(
    client: TestClient, league: League
) -> None:
    tomorrow = TODAY + timedelta(days=1)
    stage_with_games(client, league, "Fase regular", "round_robin", TODAY)
    stage_with_games(client, league, "Playoffs", "knockout", tomorrow)
    # La que cuenta es la primera fase con eliminación, por orden, no por fecha.
    stage_with_games(
        client, league, "Copa de consuelo", "knockout", TODAY - timedelta(days=10)
    )
    assert closing(client, league, league.admin) == (iso(tomorrow), False)

    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    entry = add_one(client, league, league.mkt, player["person_id"])
    # Pero no con una fecha de alta en los playoffs, ni al alta ni al corregirla.
    late = person(client, league.organization, league.admin, "Tomás", "Anchorena")
    r = add(
        client,
        league,
        league.mkt,
        [{"person_id": late["person_id"]}],
        joined_on=iso(tomorrow),
    )
    assert r.status_code == 409
    assert r.json()["detail"] == (
        f"La fecha de alta tiene que ser anterior al {short(tomorrow)}, "
        "cuando empiezan los playoffs"
    )
    r = client.patch(
        league.url(league.mkt, entry["id"]),
        headers=league.admin.headers,
        json={"joined_on": iso(tomorrow)},
    )
    assert r.status_code == 409


@pytest.mark.parametrize("days_before", [0, 3])
def test_additions_close_when_the_playoffs_start(
    client: TestClient, db: Session, days_before: int
) -> None:
    """Con el primer partido de playoffs hoy o antes, ni el administrador ni el
    delegado dan de alta; las bajas y las correcciones siguen."""
    league, teams = make_league(client, db)
    delegate = create_member(db, client, league.organization, OrgRole.DELEGATE)
    post(
        client,
        league.organization,
        league.admin,
        f"teams/{teams['mkt']['id']}/delegates",
        {"user_id": str(delegate.user.id)},
    )
    players = [
        person(client, league.organization, league.admin, "Ramiro", "Zubeldía"),
        person(client, league.organization, league.admin, "Tomás", "Anchorena"),
    ]
    entries = [
        add_one(client, league, league.mkt, p["person_id"], joined_on=days_ago(30))
        for p in players
    ]
    start = TODAY - timedelta(days=days_before)
    stage_with_games(client, league, "Playoffs", "knockout", start)

    late = person(client, league.organization, league.admin, "Baltasar", "Irigoyen")
    closed = f"Las altas cerraron: la fase de playoffs empezó el {short(start)}"
    for member in (league.admin, delegate):
        assert closing(client, league, member) == (iso(start), True)
        r = add(
            client,
            league,
            league.mkt,
            [{"person_id": late["person_id"]}],
            member=member,
            joined_on=days_ago(40),
        )
        assert r.status_code == 409
        assert r.json()["detail"] == closed
        data = new_player()
        r = client.post(
            league.url(league.mkt, "new-player"), headers=member.headers, json=data
        )
        assert r.status_code == 409
        assert r.json()["detail"] == closed
        # No queda cargada la persona.
        found = client.get(
            f"{API}/orgs/{league.organization.slug}/people",
            headers=league.admin.headers,
            params={"q": data["document_number"]},
        ).json()
        assert found["count"] == 0

    # En cualquier equipo del torneo.
    r = add(client, league, league.tyg, [{"person_id": late["person_id"]}])
    assert r.status_code == 409

    # Las bajas y los cambios de camiseta siguen, para los dos.
    for member, entry in zip((league.admin, delegate), entries, strict=True):
        r = client.patch(
            league.url(league.mkt, entry["id"]),
            headers=member.headers,
            json={"jersey_number": 33},
        )
        assert r.status_code == 200, r.text
        r = client.post(
            league.url(league.mkt, f"{entry['id']}/leave"),
            headers=member.headers,
            json={},
        )
        assert r.status_code == 200, r.text
