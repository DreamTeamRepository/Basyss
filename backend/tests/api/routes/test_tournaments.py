"""Torneos de una organización, con su reglamento (ADR 0008)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.domain.ruleset import FIBA_RULESET
from app.models import Organization, OrgRole
from tests.utils.organization import Member, create_member, create_organization

API = settings.API_V1_STR
FIBA = FIBA_RULESET.model_dump()
NO_CHANGES = dict.fromkeys(FIBA)


@pytest.fixture
def organization(db: Session) -> Organization:
    return create_organization(db)


@pytest.fixture
def admin(client: TestClient, db: Session, organization: Organization) -> Member:
    return create_member(db, client, organization, OrgRole.ORG_ADMIN)


def url(
    organization: Organization, resource: str = "tournaments", item: str = ""
) -> str:
    path = f"{API}/orgs/{organization.slug}/{resource}"
    return f"{path}/{item}" if item else path


def post(
    client: TestClient,
    organization: Organization,
    member: Member,
    resource: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    r = client.post(url(organization, resource), headers=member.headers, json=body)
    assert r.status_code == 200, r.text
    created: dict[str, Any] = r.json()
    return created


def season(
    client: TestClient, organization: Organization, admin: Member, name: str = "2026"
) -> dict[str, Any]:
    return post(client, organization, admin, "seasons", {"name": name})


def category(
    client: TestClient,
    organization: Organization,
    admin: Member,
    name: str = "Primera masculino",
) -> dict[str, Any]:
    return post(
        client, organization, admin, "categories", {"name": name, "gender": "male"}
    )


def tournament(
    client: TestClient,
    organization: Organization,
    admin: Member,
    name: str = "Apertura 2026",
    **body: Any,
) -> dict[str, Any]:
    """Un torneo nuevo, con temporada y categoría nuevas salvo que se pasen."""
    if "season_id" not in body:
        body["season_id"] = season(client, organization, admin)["id"]
    if "category_id" not in body:
        body["category_id"] = category(client, organization, admin)["id"]
    return post(client, organization, admin, "tournaments", {"name": name, **body})


# --- Alta, lectura, edición y borrado --------------------------------------------------


def test_new_tournament_plays_with_fiba_rules(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    s = season(client, organization, admin)
    c = category(client, organization, admin)
    created = tournament(
        client, organization, admin, season_id=s["id"], category_id=c["id"]
    )
    assert created["name"] == "Apertura 2026"
    assert created["season"] == {"id": s["id"], "name": "2026"}
    assert created["category"] == {
        "id": c["id"],
        "name": "Primera masculino",
        "gender": "male",
    }
    assert created["ruleset"] == NO_CHANGES
    assert created["effective_ruleset"] == FIBA
    assert created["fiba_ruleset"] == FIBA
    assert created["differs_from_fiba"] == []

    r = client.get(url(organization, item=created["id"]), headers=admin.headers)
    assert r.status_code == 200
    assert r.json() == created


def test_tournament_with_its_own_rules(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    created = tournament(
        client,
        organization,
        admin,
        # Lo que es igual a FIBA no se guarda como cambio.
        ruleset={"period_minutes": 8, "lineup_max_players": 15, "points_win": 2},
    )
    assert created["ruleset"] == {
        **NO_CHANGES,
        "period_minutes": 8,
        "lineup_max_players": 15,
    }
    assert created["effective_ruleset"] == {
        **FIBA,
        "period_minutes": 8,
        "lineup_max_players": 15,
    }
    assert created["differs_from_fiba"] == ["period_minutes", "lineup_max_players"]


def test_edit_name_and_rules(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    created = tournament(client, organization, admin, ruleset={"period_minutes": 8})
    path = url(organization, item=created["id"])

    r = client.patch(
        path,
        headers=admin.headers,
        json={"name": "  Clausura   2026 ", "ruleset": {"lineup_max_players": 15}},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == "Clausura 2026"
    # Las reglas que no se mandan quedan como estaban.
    assert body["differs_from_fiba"] == ["period_minutes", "lineup_max_players"]

    # Con el valor de FIBA, la regla deja de ser un cambio; en null, también.
    r = client.patch(
        path, headers=admin.headers, json={"ruleset": {"period_minutes": 10}}
    )
    assert r.json()["differs_from_fiba"] == ["lineup_max_players"]
    assert r.json()["ruleset"]["period_minutes"] is None
    r = client.patch(
        path, headers=admin.headers, json={"ruleset": {"lineup_max_players": None}}
    )
    assert r.json()["differs_from_fiba"] == []
    assert r.json()["effective_ruleset"] == FIBA

    # Sin reglamento ni nombre (o con nombre en null), no cambia nada.
    r = client.patch(path, headers=admin.headers, json={"name": None})
    assert r.status_code == 200
    assert r.json()["name"] == "Clausura 2026"


def test_move_to_another_season_and_category(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    created = tournament(client, organization, admin)
    s = season(client, organization, admin, "2027")
    c = category(client, organization, admin, "U17 masculino")
    r = client.patch(
        url(organization, item=created["id"]),
        headers=admin.headers,
        json={"season_id": s["id"], "category_id": c["id"]},
    )
    assert r.status_code == 200, r.text
    assert r.json()["season"]["name"] == "2027"
    assert r.json()["category"]["name"] == "U17 masculino"


def test_delete(client: TestClient, organization: Organization, admin: Member) -> None:
    created = tournament(client, organization, admin)
    path = url(organization, item=created["id"])
    r = client.delete(path, headers=admin.headers)
    assert r.status_code == 200
    assert r.json()["message"] == "Torneo borrado"
    assert client.get(path, headers=admin.headers).status_code == 404
    assert client.delete(path, headers=admin.headers).status_code == 404


def test_list_and_filters(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    s2026 = season(client, organization, admin, "2026")
    s2027 = post(
        client,
        organization,
        admin,
        "seasons",
        {"name": "2027", "starts_on": "2027-03-01"},
    )
    primera = category(client, organization, admin, "Primera masculino")
    u17 = category(client, organization, admin, "U17 masculino")
    for s, c, name in [
        (s2026, u17, "Apertura"),
        (s2026, primera, "Clausura"),
        (s2026, primera, "Apertura"),
        (s2027, primera, "Apertura"),
    ]:
        tournament(
            client, organization, admin, name, season_id=s["id"], category_id=c["id"]
        )

    r = client.get(url(organization), headers=admin.headers)
    assert r.status_code == 200
    assert r.json()["count"] == 4
    # Temporada más nueva primero; después por categoría y nombre.
    assert [
        (t["season"]["name"], t["category"]["name"], t["name"])
        for t in r.json()["data"]
    ] == [
        ("2027", "Primera masculino", "Apertura"),
        ("2026", "Primera masculino", "Apertura"),
        ("2026", "Primera masculino", "Clausura"),
        ("2026", "U17 masculino", "Apertura"),
    ]

    r = client.get(
        url(organization), headers=admin.headers, params={"season_id": s2026["id"]}
    )
    assert r.json()["count"] == 3
    r = client.get(
        url(organization),
        headers=admin.headers,
        params={"season_id": s2026["id"], "category_id": u17["id"]},
    )
    assert [t["name"] for t in r.json()["data"]] == ["Apertura"]


# --- Validaciones -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 101},
        {"ruleset": {"quarters": 4}},
        {"ruleset": {"period_minutes": 0}},
        {"ruleset": {"lineup_max_players": 0}},
        {"ruleset": {"lineup_max_players": 31}},
        {"ruleset": {"points_win": 1}},
    ],
)
def test_validations(
    client: TestClient,
    organization: Organization,
    admin: Member,
    body: dict[str, Any],
) -> None:
    s = season(client, organization, admin)
    c = category(client, organization, admin)
    r = client.post(
        url(organization),
        headers=admin.headers,
        json={"name": "Apertura", "season_id": s["id"], "category_id": c["id"], **body},
    )
    assert r.status_code == 422


def test_incoherent_points_explain_why(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    s = season(client, organization, admin)
    c = category(client, organization, admin)
    r = client.post(
        url(organization),
        headers=admin.headers,
        json={
            "name": "Apertura",
            "season_id": s["id"],
            "category_id": c["id"],
            "ruleset": {"points_win": 1},
        },
    )
    assert r.status_code == 422
    assert "Un partido ganado tiene que dar más puntos que uno perdido" in r.text


@pytest.mark.parametrize(
    "ruleset",
    [
        {"period_minutes": 0},
        {"lineup_max_players": 31},
        {"timeouts_first_half": -1},
        {"unknown": 1},
    ],
)
def test_edit_validations(
    client: TestClient,
    organization: Organization,
    admin: Member,
    ruleset: dict[str, Any],
) -> None:
    created = tournament(client, organization, admin)
    r = client.patch(
        url(organization, item=created["id"]),
        headers=admin.headers,
        json={"ruleset": ruleset},
    )
    assert r.status_code == 422


def test_edit_checks_the_resulting_points(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    """Se valida el reglamento que queda, no solo lo que se manda."""
    created = tournament(
        client, organization, admin, ruleset={"points_win": 3, "points_loss": 2}
    )
    r = client.patch(
        url(organization, item=created["id"]),
        headers=admin.headers,
        json={"ruleset": {"points_win": None}},
    )
    assert r.status_code == 400
    assert r.json()["detail"] == (
        "Un partido ganado tiene que dar más puntos que uno perdido"
    )


def test_lineup_max_players_from_one(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    created = tournament(client, organization, admin, ruleset={"lineup_max_players": 1})
    assert created["effective_ruleset"]["lineup_max_players"] == 1
    r = client.patch(
        url(organization, item=created["id"]),
        headers=admin.headers,
        json={"ruleset": {"lineup_max_players": 30}},
    )
    assert r.json()["effective_ruleset"]["lineup_max_players"] == 30


# --- Nombres repetidos ------------------------------------------------------------------


def test_repeated_name_in_the_same_season_and_category(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    s = season(client, organization, admin)
    c = category(client, organization, admin)
    tournament(client, organization, admin, season_id=s["id"], category_id=c["id"])
    r = client.post(
        url(organization),
        headers=admin.headers,
        json={
            "name": " apertura   2026 ",
            "season_id": s["id"],
            "category_id": c["id"],
        },
    )
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Ya hay un torneo apertura 2026 en Primera masculino de la temporada 2026"
    )

    # En otra categoría o en otra temporada, el mismo nombre vale.
    u17 = category(client, organization, admin, "U17 masculino")
    tournament(client, organization, admin, season_id=s["id"], category_id=u17["id"])
    s2027 = season(client, organization, admin, "2027")
    other = tournament(
        client, organization, admin, season_id=s2027["id"], category_id=c["id"]
    )

    # Mover un torneo adonde ya hay uno con su nombre, tampoco.
    r = client.patch(
        url(organization, item=other["id"]),
        headers=admin.headers,
        json={"season_id": s["id"]},
    )
    assert r.status_code == 409
    # Guardar el propio nombre con otras mayúsculas no choca consigo mismo.
    r = client.patch(
        url(organization, item=other["id"]),
        headers=admin.headers,
        json={"name": "APERTURA 2026"},
    )
    assert r.status_code == 200


# --- Temporadas y categorías con torneos -----------------------------------------------


def test_season_or_category_with_tournaments_cannot_be_deleted(
    client: TestClient, organization: Organization, admin: Member
) -> None:
    s = season(client, organization, admin)
    c = category(client, organization, admin)
    first = tournament(
        client, organization, admin, season_id=s["id"], category_id=c["id"]
    )

    r = client.delete(url(organization, "seasons", s["id"]), headers=admin.headers)
    assert r.status_code == 409
    assert r.json()["detail"] == "No se puede borrar la temporada 2026: tiene 1 torneo"

    tournament(
        client,
        organization,
        admin,
        "Clausura 2026",
        season_id=s["id"],
        category_id=c["id"],
    )
    r = client.delete(url(organization, "categories", c["id"]), headers=admin.headers)
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "No se puede borrar la categoría Primera masculino: tiene 2 torneos"
    )

    # Sin torneos, se borran.
    for t in client.get(url(organization), headers=admin.headers).json()["data"]:
        client.delete(url(organization, item=t["id"]), headers=admin.headers)
    assert first["id"]
    r = client.delete(url(organization, "seasons", s["id"]), headers=admin.headers)
    assert r.status_code == 200
    r = client.delete(url(organization, "categories", c["id"]), headers=admin.headers)
    assert r.status_code == 200


# --- Permisos ---------------------------------------------------------------------------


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
def test_members_read_but_only_the_admin_writes(
    client: TestClient,
    db: Session,
    organization: Organization,
    admin: Member,
    role: OrgRole,
) -> None:
    created = tournament(client, organization, admin)
    member = create_member(db, client, organization, role)

    r = client.get(url(organization), headers=member.headers)
    assert r.status_code == 200
    assert r.json()["count"] == 1
    r = client.get(url(organization, item=created["id"]), headers=member.headers)
    assert r.status_code == 200
    assert r.json()["effective_ruleset"] == FIBA

    body = {
        "name": "Otro",
        "season_id": created["season"]["id"],
        "category_id": created["category"]["id"],
    }
    for method, path, json in [
        ("POST", url(organization), body),
        ("PATCH", url(organization, item=created["id"]), {"name": "Otro"}),
        ("DELETE", url(organization, item=created["id"]), None),
    ]:
        r = client.request(method, path, headers=member.headers, json=json)
        assert r.status_code == 403, (method, path)
        assert r.json()["detail"] == "No tenés permisos para esta acción"


def test_platform_admin_manages_any_organization(
    client: TestClient,
    organization: Organization,
    admin: Member,
    superuser_token_headers: dict[str, str],
) -> None:
    s = season(client, organization, admin)
    c = category(client, organization, admin)
    r = client.post(
        url(organization),
        headers=superuser_token_headers,
        json={"name": "Apertura", "season_id": s["id"], "category_id": c["id"]},
    )
    assert r.status_code == 200


def test_anonymous_cannot_read(client: TestClient, organization: Organization) -> None:
    assert client.get(url(organization)).status_code == 401


# --- Acceso cruzado entre organizaciones -----------------------------------------------


def test_cross_organization_is_not_found(client: TestClient, db: Session) -> None:
    """Un administrador de A no ve ni toca los torneos de B, ni con la ruta de B ni con
    la suya, ni usa las temporadas y categorías de B."""
    org_a = create_organization(db)
    org_b = create_organization(db)
    admin_a = create_member(db, client, org_a, OrgRole.ORG_ADMIN)
    admin_b = create_member(db, client, org_b, OrgRole.ORG_ADMIN)
    item_b = tournament(client, org_b, admin_b)
    season_b = item_b["season"]["id"]
    category_b = item_b["category"]["id"]
    body = {"name": "Intruso", "season_id": season_b, "category_id": category_b}

    # Con la ruta de B: la organización "no existe" para A.
    for method, path, json in [
        ("GET", url(org_b), None),
        ("POST", url(org_b), body),
        ("GET", url(org_b, item=item_b["id"]), None),
        ("PATCH", url(org_b, item=item_b["id"]), {"name": "Intruso"}),
        ("DELETE", url(org_b, item=item_b["id"]), None),
    ]:
        r = client.request(method, path, headers=admin_a.headers, json=json)
        assert r.status_code == 404, (method, path)
        assert r.json()["detail"] == "Organización no encontrada"

    # Con la ruta de A: el torneo de B no existe.
    for method, path, json in [
        ("GET", url(org_a, item=item_b["id"]), None),
        ("PATCH", url(org_a, item=item_b["id"]), {"name": "Intruso"}),
        ("DELETE", url(org_a, item=item_b["id"]), None),
    ]:
        r = client.request(method, path, headers=admin_a.headers, json=json)
        assert r.status_code == 404, (method, path)
        assert r.json()["detail"] == "Ese torneo no existe en la organización"
    r = client.get(url(org_a), headers=admin_a.headers)
    assert r.json()["count"] == 0
    r = client.get(url(org_a), headers=admin_a.headers, params={"season_id": season_b})
    assert r.json()["count"] == 0

    # Tampoco puede crear un torneo de A en una temporada o categoría de B...
    season_a = season(client, org_a, admin_a)["id"]
    category_a = category(client, org_a, admin_a)["id"]
    for json, detail in [
        (
            {"name": "Intruso", "season_id": season_b, "category_id": category_a},
            "Esa temporada no existe en la organización",
        ),
        (
            {"name": "Intruso", "season_id": season_a, "category_id": category_b},
            "Esa categoría no existe en la organización",
        ),
    ]:
        r = client.post(url(org_a), headers=admin_a.headers, json=json)
        assert r.status_code == 404
        assert r.json()["detail"] == detail

    # ...ni mover uno suyo ahí.
    item_a = tournament(
        client, org_a, admin_a, season_id=season_a, category_id=category_a
    )
    for json in [{"season_id": season_b}, {"category_id": category_b}]:
        r = client.patch(
            url(org_a, item=item_a["id"]), headers=admin_a.headers, json=json
        )
        assert r.status_code == 404

    # El torneo de B sigue intacto.
    r = client.get(url(org_b, item=item_b["id"]), headers=admin_b.headers)
    assert r.json()["name"] == "Apertura 2026"
