"""El cuerpo técnico del plantel (DT y asistentes) y la lista de personas para sumar
(E3.16)."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import OrgRole
from tests.api.routes.test_rosters import (
    TODAY,
    League,
    add_one,
    days_ago,
    iso,
    make_league,
    new_player,
    person,
    post,
    stage_with_games,
    tournament,
)
from tests.utils.organization import Member, create_member

API = settings.API_V1_STR


@pytest.fixture
def league(client: TestClient, db: Session) -> League:
    return make_league(client, db)[0]


def add_staff(
    client: TestClient,
    league: League,
    registration: dict[str, Any],
    person_ids: list[str],
    role: str = "head_coach",
    *,
    member: Member | None = None,
    **extra: Any,
) -> Any:
    return client.post(
        league.url(registration),
        headers=(member or league.admin).headers,
        json={
            "players": [{"person_id": person_id} for person_id in person_ids],
            "role": role,
            **extra,
        },
    )


def staff_one(
    client: TestClient,
    league: League,
    registration: dict[str, Any],
    person_id: str,
    role: str = "head_coach",
    **extra: Any,
) -> dict[str, Any]:
    r = add_staff(client, league, registration, [person_id], role, **extra)
    assert r.status_code == 200, r.text
    entry: dict[str, Any] = r.json()["data"][0]
    return entry


def roles_of(client: TestClient, league: League, person_id: str) -> list[str]:
    r = client.get(
        f"{API}/orgs/{league.organization.slug}/people/{person_id}",
        headers=league.admin.headers,
    )
    roles: list[str] = r.json()["roles"]
    return roles


def roster(
    client: TestClient, league: League, registration: dict[str, Any], **params: Any
) -> dict[str, Any]:
    r = client.get(
        league.url(registration), headers=league.admin.headers, params=params
    )
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


def candidates(
    client: TestClient,
    league: League,
    registration: dict[str, Any],
    member: Member | None = None,
    **params: Any,
) -> Any:
    return client.get(
        league.url(registration, "candidates"),
        headers=(member or league.admin).headers,
        params=params,
    )


def names(response: Any) -> list[str]:
    assert response.status_code == 200, response.text
    return [f"{c['last_name']}, {c['first_name']}" for c in response.json()["data"]]


# --- Cuerpo técnico -------------------------------------------------------------------------


def test_head_coach_and_assistants(client: TestClient, db: Session) -> None:
    league, teams = make_league(client, db)
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    add_one(client, league, league.tyg, player["person_id"], jersey_number=7)
    # Una persona de la organización con otro rol: suma el rol entrenador.
    pochi = person(
        client,
        league.organization,
        league.admin,
        "Julieta",
        "Novaretto",
        roles=["referee"],
    )
    dt = staff_one(client, league, league.tyg, pochi["person_id"])
    assert dt["role"] == "head_coach"
    assert dt["jersey_number"] is None
    assert dt["active"] is True
    assert dt["joined_on"] == iso(TODAY)
    assert roles_of(client, league, pochi["person_id"]) == ["coach", "referee"]

    assistant = person(
        client, league.organization, league.admin, "Elvio", "Sarmiento", roles=["coach"]
    )
    staff_one(client, league, league.tyg, assistant["person_id"], "assistant_coach")

    # El plantel trae a todos con su rol; los conteos son solo de jugadores.
    body = roster(client, league, league.tyg)
    assert body["count"] == 3
    assert body["active_count"] == 1
    assert {(e["last_name"], e["role"]) for e in body["data"]} == {
        ("Zubeldía", "player"),
        ("Novaretto", "head_coach"),
        ("Sarmiento", "assistant_coach"),
    }
    r = client.get(
        f"{API}/orgs/{league.organization.slug}/teams/{teams['tyg']['id']}/rosters",
        headers=league.admin.headers,
    )
    assert r.json()["data"][0]["active_count"] == 1


def test_one_head_coach_and_up_to_two_assistants(
    client: TestClient, league: League
) -> None:
    coaches = [
        person(client, league.organization, league.admin, "Entrenador", f"N{i}")[
            "person_id"
        ]
        for i in range(5)
    ]
    # Dos DT a la vez, no.
    r = add_staff(client, league, league.mkt, coaches[:2])
    assert r.status_code == 409
    assert r.json()["detail"] == "El plantel tiene un solo DT: elegí a una sola persona"
    dt = staff_one(client, league, league.mkt, coaches[0], joined_on=days_ago(10))
    # Con un DT activo, otro no entra (tampoco como persona nueva).
    r = add_staff(client, league, league.mkt, [coaches[1]])
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "El plantel ya tiene DT: dalo de baja antes de sumar otro"
    )
    r = client.post(
        league.url(league.mkt, "new-player"),
        headers=league.admin.headers,
        json=new_player(role="head_coach", jersey_number=None),
    )
    assert r.status_code == 409

    # Hasta dos asistentes.
    r = add_staff(client, league, league.mkt, coaches[1:4], "assistant_coach")
    assert r.status_code == 409
    assert r.json()["detail"] == "El cuerpo técnico tiene hasta 2 asistentes"
    r = add_staff(client, league, league.mkt, coaches[1:3], "assistant_coach")
    assert r.status_code == 200, r.text
    r = add_staff(client, league, league.mkt, [coaches[3]], "assistant_coach")
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "El cuerpo técnico tiene hasta 2 asistentes: da de baja a uno antes de sumar otro"
    )

    # Cambiar de DT: se da de baja al anterior y entra el nuevo (el historial queda).
    r = client.post(
        league.url(league.mkt, f"{dt['id']}/leave"),
        headers=league.admin.headers,
        json={},
    )
    assert r.status_code == 200, r.text
    staff_one(client, league, league.mkt, coaches[4])
    body = roster(client, league, league.mkt, include_inactive=True)
    head_coaches = [e for e in body["data"] if e["role"] == "head_coach"]
    assert [(e["person_id"], e["active"]) for e in head_coaches] == [
        (coaches[4], True),
        (coaches[0], False),
    ]


def test_staff_never_wears_a_jersey(client: TestClient, league: League) -> None:
    coach = person(client, league.organization, league.admin, "Elvio", "Sarmiento")
    r = client.post(
        league.url(league.mkt),
        headers=league.admin.headers,
        json={
            "players": [{"person_id": coach["person_id"], "jersey_number": 4}],
            "role": "assistant_coach",
        },
    )
    assert r.status_code == 422
    assert r.json()["detail"] == "El cuerpo técnico no lleva camiseta"
    r = client.post(
        league.url(league.mkt, "new-player"),
        headers=league.admin.headers,
        json=new_player(role="head_coach", jersey_number=4),
    )
    assert r.status_code == 422
    # No queda cargada la persona.
    entry = staff_one(client, league, league.mkt, coach["person_id"])
    url = league.url(league.mkt, entry["id"])
    r = client.patch(url, headers=league.admin.headers, json={"jersey_number": 4})
    assert r.status_code == 422
    r = client.patch(url, headers=league.admin.headers, json={"jersey_number": None})
    assert r.status_code == 200
    # Sus fechas sí se corrigen.
    r = client.patch(url, headers=league.admin.headers, json={"joined_on": days_ago(5)})
    assert r.status_code == 200
    assert r.json()["joined_on"] == days_ago(5)
    # Un rol que no existe.
    r = client.post(
        league.url(league.mkt),
        headers=league.admin.headers,
        json={"players": [{"person_id": coach["person_id"]}], "role": "captain"},
    )
    assert r.status_code == 422


def test_a_player_can_also_coach_the_team(client: TestClient, league: League) -> None:
    """El jugador que además dirige: jugador y DT del mismo plantel. Pero no dos roles
    del cuerpo técnico a la vez."""
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    add_one(client, league, league.mkt, player["person_id"], jersey_number=10)
    staff_one(client, league, league.mkt, player["person_id"], joined_on=days_ago(2))
    body = roster(client, league, league.mkt)
    assert sorted(e["role"] for e in body["data"]) == ["head_coach", "player"]
    assert body["active_count"] == 1
    assert roles_of(client, league, player["person_id"]) == ["coach", "player"]

    r = add_staff(client, league, league.mkt, [player["person_id"]], "assistant_coach")
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Ramiro Zubeldía ya está en el cuerpo técnico de Maxikiosco Tato "
        f"(desde el {(TODAY - timedelta(days=2)).strftime('%d/%m/%Y')})"
    )


def test_new_staff_from_the_roster(client: TestClient, league: League) -> None:
    r = client.post(
        league.url(league.mkt, "new-player"),
        headers=league.admin.headers,
        json=new_player(role="head_coach", jersey_number=None),
    )
    assert r.status_code == 200, r.text
    entry = r.json()
    assert entry["role"] == "head_coach"
    # Queda en la organización con el rol entrenador, no jugador.
    assert roles_of(client, league, entry["person_id"]) == ["coach"]

    # Si ya era jugador de la organización (por su documento), suma el rol.
    player = person(client, league.organization, league.admin, "Tomás", "Anchorena")
    document = client.get(
        f"{API}/orgs/{league.organization.slug}/people/{player['person_id']}",
        headers=league.admin.headers,
    ).json()["document_number"]
    r = client.post(
        league.url(league.mkt, "new-player"),
        headers=league.admin.headers,
        json=new_player(
            role="assistant_coach", document_number=document, jersey_number=None
        ),
    )
    assert r.status_code == 200, r.text
    assert r.json()["first_name"] == "Tomás"
    assert roles_of(client, league, player["person_id"]) == ["coach", "player"]


def test_no_transfers_for_the_staff(client: TestClient, league: League) -> None:
    coach = person(client, league.organization, league.admin, "Elvio", "Sarmiento")
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")
    dt = staff_one(
        client, league, league.tyg, coach["person_id"], joined_on=days_ago(9)
    )
    client.post(
        league.url(league.tyg, f"{dt['id']}/leave"),
        headers=league.admin.headers,
        json={"left_on": days_ago(3)},
    )
    add_one(client, league, league.tyg, player["person_id"])

    # El DT que se fue de TyG no dirige otro equipo del torneo, ni juega en él.
    message = (
        "Elvio Sarmiento ya estuvo en el plantel de Tiro y Gimnasia en este torneo: "
        "no se permiten pases a mitad de torneo"
    )
    for role in ("head_coach", "assistant_coach", "player"):
        r = add_staff(client, league, league.mkt, [coach["person_id"]], role)
        assert r.status_code == 409
        assert r.json()["detail"] == message
    # Y un jugador de TyG tampoco pasa al cuerpo técnico de otro equipo.
    r = add_staff(client, league, league.mkt, [player["person_id"]])
    assert r.status_code == 409
    # Ninguno sumó el rol entrenador en el intento.
    assert roles_of(client, league, player["person_id"]) == ["player"]
    # En otro torneo, sí.
    clausura = tournament(client, league.organization, league.admin, "Clausura 2026")
    in_clausura = post(
        client,
        league.organization,
        league.admin,
        f"tournaments/{clausura['id']}/registrations",
        {"team_ids": [league.mkt["team"]["id"]]},
    )["data"][0]
    staff_one(client, league, in_clausura, coach["person_id"])


def test_the_staff_changes_even_in_the_playoffs(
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
    stage_with_games(client, league, "Playoffs", "knockout", TODAY - timedelta(days=1))
    assert roster(client, league, league.mkt)["roster_closed"] is True
    coach = person(client, league.organization, league.admin, "Elvio", "Sarmiento")
    player = person(client, league.organization, league.admin, "Ramiro", "Zubeldía")

    # Los jugadores no entran; el DT sí, también con el delegado y como persona nueva.
    r = add_staff(
        client, league, league.mkt, [player["person_id"]], "player", member=delegate
    )
    assert r.status_code == 409
    r = add_staff(client, league, league.mkt, [coach["person_id"]], member=delegate)
    assert r.status_code == 200, r.text
    r = client.post(
        league.url(league.mkt, "new-player"),
        headers=delegate.headers,
        json=new_player(role="assistant_coach", jersey_number=None),
    )
    assert r.status_code == 200, r.text
    # Y su fecha de alta puede ser de los playoffs.
    entry = r.json()
    r = client.patch(
        league.url(league.mkt, entry["id"]),
        headers=delegate.headers,
        json={"joined_on": iso(TODAY)},
    )
    assert r.status_code == 200, r.text


def test_only_the_admin_and_the_team_delegates_manage_the_staff(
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
    coach = person(client, league.organization, league.admin, "Elvio", "Sarmiento")
    in_tyg = staff_one(client, league, league.tyg, coach["person_id"])

    # Su equipo: alta, baja y la lista para elegir.
    other = person(client, league.organization, league.admin, "Julieta", "Novaretto")
    r = add_staff(client, league, league.mkt, [other["person_id"]], member=delegate)
    assert r.status_code == 200, r.text
    r = client.post(
        league.url(league.mkt, f"{r.json()['data'][0]['id']}/leave"),
        headers=delegate.headers,
        json={},
    )
    assert r.status_code == 200
    assert candidates(client, league, league.mkt, delegate).status_code == 200

    # El de otro equipo, no.
    forbidden = "Solo el administrador o un delegado de Tiro y Gimnasia pueden cambiar su plantel"
    for r in (
        add_staff(client, league, league.tyg, [other["person_id"]], member=delegate),
        client.post(
            league.url(league.tyg, "new-player"),
            headers=delegate.headers,
            json=new_player(role="head_coach", jersey_number=None),
        ),
        client.post(
            league.url(league.tyg, f"{in_tyg['id']}/leave"),
            headers=delegate.headers,
            json={},
        ),
        candidates(client, league, league.tyg, delegate),
    ):
        assert r.status_code == 403
        assert r.json()["detail"] == forbidden
    # Ni otros miembros.
    scorekeeper = create_member(db, client, league.organization, OrgRole.SCOREKEEPER)
    assert candidates(client, league, league.mkt, scorekeeper).status_code == 403


def test_merging_people_with_staff_entries(
    client: TestClient,
    league: League,
    superuser_token_headers: dict[str, str],
) -> None:
    """La misma DT cargada dos veces: queda una sola en el cuerpo técnico."""
    source = person(client, league.organization, league.admin, "Julieta", "Novaretto")
    target = person(client, league.organization, league.admin, "Julieta", "Novaretto")
    staff_one(client, league, league.mkt, source["person_id"], "assistant_coach")
    staff_one(client, league, league.mkt, target["person_id"])
    r = client.post(
        f"{API}/platform/people/merge",
        headers=superuser_token_headers,
        json={
            "source_person_id": source["person_id"],
            "target_person_id": target["person_id"],
        },
    )
    assert r.status_code == 200, r.text
    body = roster(client, league, league.mkt, include_inactive=True)
    assert [(e["person_id"], e["role"]) for e in body["data"]] == [
        (target["person_id"], "head_coach")
    ]


# --- Las personas para sumar ("Ya jugó en la liga") ------------------------------------------


def test_candidates_for_the_players(client: TestClient, league: League) -> None:
    org, admin = league.organization, league.admin
    free = person(client, org, admin, "Ana", "Libre")
    left_here = person(client, org, admin, "Bruno", "Volvió")
    active_here = person(client, org, admin, "Carla", "Activa")
    in_tyg = person(client, org, admin, "Dante", "Otro")
    left_tyg = person(client, org, admin, "Elsa", "Seva")
    person(client, org, admin, "Fabio", "Coach", roles=["coach"])
    person(client, org, admin, "Gael", "Chico", birth_date="2014-05-20")

    entry = add_one(
        client, league, league.mkt, left_here["person_id"], joined_on=days_ago(9)
    )
    client.post(
        league.url(league.mkt, f"{entry['id']}/leave"),
        headers=admin.headers,
        json={"left_on": days_ago(2)},
    )
    add_one(client, league, league.mkt, active_here["person_id"])
    add_one(client, league, league.tyg, in_tyg["person_id"])
    gone = add_one(
        client, league, league.tyg, left_tyg["person_id"], joined_on=days_ago(9)
    )
    client.post(
        league.url(league.tyg, f"{gone['id']}/leave"),
        headers=admin.headers,
        json={"left_on": days_ago(2)},
    )

    # Solo jugadores, sin los de otro equipo del torneo (aunque se hayan ido) ni los
    # activos en este. El que se fue de este puede volver.
    r = candidates(client, league, league.mkt)
    assert names(r) == ["Chico, Gael", "Libre, Ana", "Volvió, Bruno"]
    assert r.json()["count"] == 3
    chico = r.json()["data"][0]
    assert chico["is_minor"] is True
    assert chico["needs_consent"] is True
    assert chico["is_coach"] is False
    # `role=player` es lo mismo que no mandarlo.
    assert names(candidates(client, league, league.mkt, role="player")) == names(r)
    # Busca por nombre, apellido o documento.
    assert names(candidates(client, league, league.mkt, q="libr")) == ["Libre, Ana"]
    document = client.get(
        f"{API}/orgs/{org.slug}/people/{free['person_id']}", headers=admin.headers
    ).json()["document_number"]
    assert names(candidates(client, league, league.mkt, q=document)) == ["Libre, Ana"]
    assert names(candidates(client, league, league.mkt, q="  ")) == names(r)
    # Desde TyG, al revés.
    assert names(candidates(client, league, league.tyg)) == [
        "Chico, Gael",
        "Libre, Ana",
        "Seva, Elsa",
    ]


def test_candidates_for_the_staff(client: TestClient, league: League) -> None:
    org, admin = league.organization, league.admin
    player_here = person(client, org, admin, "Ana", "Jugadora")
    person(client, org, admin, "Bruno", "Entrenador", roles=["coach"])
    person(client, org, admin, "Carla", "Árbitro", roles=["referee"])
    dt_here = person(client, org, admin, "Dante", "Dirige", roles=["coach"])
    in_tyg = person(client, org, admin, "Elsa", "Otra", roles=["coach"])
    add_one(client, league, league.mkt, player_here["person_id"])
    staff_one(client, league, league.mkt, dt_here["person_id"])
    staff_one(client, league, league.tyg, in_tyg["person_id"])

    # Cualquier persona de la organización, salvo el cuerpo técnico activo de este
    # plantel y quien está en otro equipo del torneo. El jugador puede dirigir. Primero
    # los que ya son entrenadores.
    r = candidates(client, league, league.mkt, role="assistant_coach")
    assert names(r) == ["Entrenador, Bruno", "Árbitro, Carla", "Jugadora, Ana"]
    assert {c["last_name"]: c["is_coach"] for c in r.json()["data"]} == {
        "Árbitro": False,
        "Entrenador": True,
        "Jugadora": False,
    }
    assert names(candidates(client, league, league.mkt, role="head_coach")) == names(r)
    # Como jugador, en TyG: ni el árbitro ni los entrenadores, y la jugadora está en
    # otro equipo del torneo.
    assert names(candidates(client, league, league.tyg)) == []


def test_candidates_of_another_organization(client: TestClient, db: Session) -> None:
    league_a, _ = make_league(client, db)
    league_b, _ = make_league(client, db)
    person(client, league_b.organization, league_b.admin, "Ulises", "Ferrán")
    as_a = League(
        league_a.organization,
        league_a.admin,
        league_b.tournament,
        league_b.mkt,
        league_b.tyg,
    )
    r = client.get(as_a.url(league_b.mkt, "candidates"), headers=league_a.admin.headers)
    assert r.status_code == 404
    # Y en la propia, solo su gente.
    person(client, league_a.organization, league_a.admin, "Ana", "Libre")
    assert names(candidates(client, league_a, league_a.mkt)) == ["Libre, Ana"]
