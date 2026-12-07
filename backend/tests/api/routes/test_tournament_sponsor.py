"""El sponsor del torneo (E11.3): lo carga el administrador si el plan de la
organización incluye la función, y aparece en la respuesta pública del torneo."""

import random
import string
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import OrgRole
from tests.utils.liga import Liga
from tests.utils.organization import create_member, create_organization

API = settings.API_V1_STR
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 32
NO_PLAN = "El plan de la organización no incluye esto"


def plan_without_sponsor(client: TestClient, headers: dict[str, str]) -> str:
    code = "plan-" + "".join(random.choices(string.ascii_lowercase, k=8))
    r = client.post(
        f"{API}/plans/",
        headers=headers,
        json={"code": code, "name": "Sin sponsor", "features": ["public_site"]},
    )
    assert r.status_code == 200, r.text
    return code


def public_sponsor(client: TestClient, liga: Liga) -> Any:
    r = client.get(
        f"{API}/public/orgs/{liga.organization.slug}/tournaments/{liga.tournament}"
    )
    assert r.status_code == 200, r.text
    return r.json()["sponsor"]


def logo(liga: Liga, data: bytes, name: str = "logo.png") -> Any:
    return liga.client.put(
        liga.url(liga.t("sponsor/logo")),
        headers=liga.admin.headers,
        files={"file": (name, data, "image/png")},
    )


def test_admin_sets_changes_and_removes_the_sponsor(
    client: TestClient, db: Session
) -> None:
    liga = Liga(client, db, teams=[("Tato", "TAT"), ("Balcap", "BAL")])
    assert liga.ok("get", liga.t("sponsor")) is None
    assert public_sponsor(client, liga) is None

    # Sin nombre no hay sponsor: el logo va después.
    r = logo(liga, PNG)
    assert r.status_code == 400
    assert r.json()["detail"] == "Cargá primero el nombre del sponsor"

    r = liga.call("put", liga.t("sponsor"), {"name": "   "})
    assert r.status_code == 422

    sponsor = liga.ok("put", liga.t("sponsor"), {"name": "  Panadería  La Espiga "})
    assert sponsor == {"name": "Panadería La Espiga", "logo_url": None}

    r = logo(liga, PNG)
    assert r.status_code == 200, r.text
    first_url = r.json()["logo_url"]
    assert first_url.startswith(f"/media/tournaments/{liga.tournament}/sponsor/")
    assert first_url.endswith(".png")
    assert client.get(first_url).content == PNG
    assert liga.ok("get", liga.t("sponsor")) == {
        "name": "Panadería La Espiga",
        "logo_url": first_url,
    }
    assert public_sponsor(client, liga) == {
        "name": "Panadería La Espiga",
        "logo_url": first_url,
    }

    # Cambiar el logo borra el anterior; cambiar el nombre deja el logo.
    r = logo(liga, WEBP, "logo.webp")
    assert r.status_code == 200
    second_url = r.json()["logo_url"]
    assert second_url.endswith(".webp") and second_url != first_url
    assert client.get(first_url).status_code == 404
    sponsor = liga.ok("put", liga.t("sponsor"), {"name": "Corralón El Tala"})
    assert sponsor == {"name": "Corralón El Tala", "logo_url": second_url}

    # Sacar el logo deja el nombre.
    assert liga.ok("delete", liga.t("sponsor/logo")) == {
        "name": "Corralón El Tala",
        "logo_url": None,
    }
    assert client.get(second_url).status_code == 404
    # Sacarlo de nuevo no hace nada.
    assert liga.ok("delete", liga.t("sponsor/logo"))["logo_url"] is None

    # Sacar el sponsor saca también su logo.
    third_url = logo(liga, PNG).json()["logo_url"]
    assert liga.ok("delete", liga.t("sponsor")) == {"message": "Sponsor sacado"}
    assert client.get(third_url).status_code == 404
    assert liga.ok("get", liga.t("sponsor")) is None
    assert public_sponsor(client, liga) is None


def test_invalid_logo(client: TestClient, db: Session) -> None:
    liga = Liga(client, db, teams=[("Tato", "TAT"), ("Balcap", "BAL")])
    liga.ok("put", liga.t("sponsor"), {"name": "La Espiga"})

    r = logo(liga, b"no es una imagen")
    assert r.status_code == 400
    assert r.json()["detail"] == "El logo tiene que ser JPG, PNG o WebP"
    # Un RIFF que no es WebP tampoco.
    r = logo(liga, b"RIFF\x00\x00\x00\x00WAVE" + b"\x00" * 16)
    assert r.status_code == 400

    r = logo(liga, PNG + b"\x00" * (5 * 1024 * 1024))
    assert r.status_code == 400
    assert r.json()["detail"] == "El logo no puede pesar más de 5 MB"
    assert liga.ok("get", liga.t("sponsor"))["logo_url"] is None


def test_only_the_admin_manages_the_sponsor(client: TestClient, db: Session) -> None:
    liga = Liga(client, db, teams=[("Tato", "TAT"), ("Balcap", "BAL")])
    liga.ok("put", liga.t("sponsor"), {"name": "La Espiga"})
    for role in (OrgRole.DELEGATE, OrgRole.SCOREKEEPER, OrgRole.PLAYER):
        member = create_member(db, client, liga.organization, role)
        for method, body in (("get", None), ("put", {"name": "Pirata"})):
            r = liga.call(method, liga.t("sponsor"), body, member=member)
            assert r.status_code == 403, (role, method)
        r = liga.call("delete", liga.t("sponsor"), member=member)
        assert r.status_code == 403
        r = liga.call("delete", liga.t("sponsor/logo"), member=member)
        assert r.status_code == 403
        r = client.put(
            liga.url(liga.t("sponsor/logo")),
            headers=member.headers,
            files={"file": ("logo.png", PNG, "image/png")},
        )
        assert r.status_code == 403
    assert liga.ok("get", liga.t("sponsor")) == {"name": "La Espiga", "logo_url": None}


def test_sponsor_depends_on_the_plan(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    liga = Liga(client, db, teams=[("Tato", "TAT"), ("Balcap", "BAL")])
    liga.ok("put", liga.t("sponsor"), {"name": "La Espiga"})
    assert logo(liga, PNG).status_code == 200
    assert public_sponsor(client, liga) is not None

    code = plan_without_sponsor(client, superuser_token_headers)
    r = client.patch(
        f"{API}/organizations/{liga.organization.id}",
        headers=superuser_token_headers,
        json={"plan_code": code},
    )
    assert r.status_code == 200, r.text

    # Sin la función: la API la rechaza y el público no ve el sponsor.
    for method, path, body in (
        ("get", "sponsor", None),
        ("put", "sponsor", {"name": "Otra"}),
        ("delete", "sponsor/logo", None),
        ("delete", "sponsor", None),
    ):
        r = liga.call(method, liga.t(path), body)
        assert r.status_code == 403, (method, path)
        assert r.json()["detail"] == NO_PLAN
    r = logo(liga, PNG)
    assert r.status_code == 403
    assert public_sponsor(client, liga) is None

    # Con la función de nuevo, vuelve el sponsor que tenía.
    client.patch(
        f"{API}/plans/{code}",
        headers=superuser_token_headers,
        json={"features": ["public_site", "sponsor"]},
    )
    sponsor = public_sponsor(client, liga)
    assert sponsor["name"] == "La Espiga"


def test_cross_organization_sponsor(client: TestClient, db: Session) -> None:
    """El administrador de otra organización no ve ni toca el sponsor: ni por la ruta
    de esta organización ni con el id del torneo en la suya."""
    liga = Liga(client, db, teams=[("Tato", "TAT"), ("Balcap", "BAL")])
    liga.ok("put", liga.t("sponsor"), {"name": "La Espiga"})
    other = create_organization(db)
    admin_other = create_member(db, client, other, OrgRole.ORG_ADMIN)

    for slug in (liga.organization.slug, other.slug):
        base = f"{API}/orgs/{slug}/tournaments/{liga.tournament}/sponsor"
        headers = admin_other.headers
        assert client.get(base, headers=headers).status_code == 404
        r = client.put(base, headers=headers, json={"name": "Pirata"})
        assert r.status_code == 404
        assert client.delete(base, headers=headers).status_code == 404
        assert client.delete(f"{base}/logo", headers=headers).status_code == 404
        r = client.put(
            f"{base}/logo",
            headers=headers,
            files={"file": ("logo.png", PNG, "image/png")},
        )
        assert r.status_code == 404
    assert liga.ok("get", liga.t("sponsor")) == {"name": "La Espiga", "logo_url": None}


def test_deleting_the_tournament_deletes_the_logo(
    client: TestClient, db: Session
) -> None:
    liga = Liga(client, db, teams=[("Tato", "TAT"), ("Balcap", "BAL")])
    tournament = liga.new_tournament("Clausura 2026")
    liga.tournament = tournament
    liga.ok("put", liga.t("sponsor"), {"name": "La Espiga"})
    url = logo(liga, PNG).json()["logo_url"]
    assert client.get(url).status_code == 200
    liga.ok("delete", f"tournaments/{tournament}")
    assert client.get(url).status_code == 404
