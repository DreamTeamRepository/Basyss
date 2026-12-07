"""El escudo de un equipo (E11.2): dos colores y una imagen, que cargan el administrador y
los delegados del equipo y que viajan en las inscripciones, la tabla y lo público."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import OrgRole
from app.services.teams import DEFAULT_BRAND_COLORS
from tests.utils.liga import Liga, regular_season
from tests.utils.organization import Member, create_member

API = settings.API_V1_STR
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture
def liga(client: TestClient, db: Session) -> Liga:
    return Liga(client, db, [("Maxikiosco Tato", "MKT"), ("Balcap", "BAL")])


def team_id(liga: Liga, index: int = 0) -> str:
    return str(liga.registrations[index]["team"]["id"])


def brand(liga: Liga, body: dict[str, Any], member: Member, index: int = 0) -> Any:
    return liga.client.patch(
        liga.url(f"teams/{team_id(liga, index)}/brand"),
        headers=member.headers,
        json=body,
    )


def crest(
    liga: Liga, member: Member, data: bytes = PNG, index: int = 0, name: str = "e.png"
) -> Any:
    return liga.client.put(
        liga.url(f"teams/{team_id(liga, index)}/crest"),
        headers=member.headers,
        files={"file": (name, data, "image/png")},
    )


def delegate_of(db: Session, liga: Liga, index: int) -> Member:
    member = create_member(db, liga.client, liga.organization, OrgRole.DELEGATE)
    liga.ok(
        "post",
        f"teams/{team_id(liga, index)}/delegates",
        {"user_id": str(member.user.id)},
    )
    return member


def public(liga: Liga, path: str) -> Any:
    r = liga.client.get(
        f"{API}/public/orgs/{liga.organization.slug}/tournaments/{liga.tournament}/{path}"
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_without_colors_each_team_has_its_own_default_pair(liga: Liga) -> None:
    teams = liga.ok("get", "teams")["data"]
    brands = {t["short_name"]: t["brand"] for t in teams}
    assert all(
        t["primary_color"] is None and t["secondary_color"] is None for t in teams
    )
    # Por orden de alta: MKT el primer par, BAL el segundo.
    assert (brands["MKT"]["primary_color"], brands["MKT"]["secondary_color"]) == (
        DEFAULT_BRAND_COLORS[0]
    )
    assert (brands["BAL"]["primary_color"], brands["BAL"]["secondary_color"]) == (
        DEFAULT_BRAND_COLORS[1]
    )
    assert brands["MKT"]["crest_url"] is None
    # La paleta no repite pares.
    assert len(set(DEFAULT_BRAND_COLORS)) == len(DEFAULT_BRAND_COLORS) >= 12


def _luminance(hex_color: str) -> float:
    """Luminancia relativa de WCAG 2."""
    linear: list[float] = []
    for i in (1, 3, 5):
        c = int(hex_color[i : i + 2], 16) / 255
        linear.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


@pytest.mark.parametrize("primary,secondary", DEFAULT_BRAND_COLORS)
def test_default_pairs_take_white_text(primary: str, secondary: str) -> None:
    # La sigla va en blanco sobre el principal: contraste AA (4,5:1) en todos los pares,
    # y el secundario distinto del principal (es el borde).
    assert 1.05 / (_luminance(primary) + 0.05) >= 4.5, primary
    assert primary != secondary


def test_admin_changes_colors(liga: Liga) -> None:
    r = brand(
        liga, {"primary_color": "#a1b2c3", "secondary_color": "ffffff"}, liga.admin
    )
    assert r.status_code == 200, r.text
    team = r.json()
    assert team["primary_color"] == "#A1B2C3" and team["secondary_color"] == "#FFFFFF"
    assert team["brand"]["primary_color"] == "#A1B2C3"

    # Solo cambia lo que se manda.
    r = brand(liga, {"secondary_color": "#000000"}, liga.admin)
    assert r.json()["primary_color"] == "#A1B2C3"
    assert r.json()["secondary_color"] == "#000000"

    # Con su color propio, Balcap pasa a ser el primero sin colores: toma el primer par.
    bal = next(t for t in liga.ok("get", "teams")["data"] if t["short_name"] == "BAL")
    assert bal["brand"]["primary_color"] == DEFAULT_BRAND_COLORS[0][0]

    # Vacío o null borra el color: vuelve al par por defecto.
    r = brand(liga, {"primary_color": "", "secondary_color": None}, liga.admin)
    assert r.status_code == 200, r.text
    assert r.json()["primary_color"] is None and r.json()["secondary_color"] is None
    assert r.json()["brand"]["primary_color"] == DEFAULT_BRAND_COLORS[0][0]


def test_only_primary_gets_a_white_secondary(liga: Liga) -> None:
    r = brand(liga, {"primary_color": "#123456"}, liga.admin)
    assert r.json()["brand"]["secondary_color"] == "#FFFFFF"


@pytest.mark.parametrize("color", ["rojo", "#12345", "#1234567", "#GGGGGG", "12"])
def test_invalid_colors(liga: Liga, color: str) -> None:
    r = brand(liga, {"primary_color": color}, liga.admin)
    assert r.status_code == 422
    assert "#1D4ED8" in r.text


def test_crest(liga: Liga) -> None:
    r = crest(liga, liga.admin)
    assert r.status_code == 200, r.text
    url = r.json()["brand"]["crest_url"]
    assert url.startswith(f"/media/teams/{team_id(liga)}/") and url.endswith(".png")
    assert liga.client.get(url).content == PNG

    # Otro escudo reemplaza al anterior.
    r = crest(liga, liga.admin)
    assert r.json()["brand"]["crest_url"] != url
    assert liga.client.get(url).status_code == 404
    url = r.json()["brand"]["crest_url"]

    r = crest(liga, liga.admin, b"no es imagen")
    assert r.status_code == 400
    assert r.json()["detail"] == "El escudo tiene que ser JPG, PNG o WebP"
    r = crest(liga, liga.admin, PNG + b"\x00" * (5 * 1024 * 1024))
    assert r.status_code == 400
    assert r.json()["detail"] == "El escudo no puede pesar más de 5 MB"

    r = liga.client.delete(
        liga.url(f"teams/{team_id(liga)}/crest"), headers=liga.admin.headers
    )
    assert r.status_code == 200
    assert r.json()["brand"]["crest_url"] is None
    assert liga.client.get(url).status_code == 404
    # Sacarlo otra vez no falla.
    r = liga.client.delete(
        liga.url(f"teams/{team_id(liga)}/crest"), headers=liga.admin.headers
    )
    assert r.status_code == 200


def test_deleting_the_team_deletes_its_crest(liga: Liga) -> None:
    team = liga.ok("post", "teams", {"name": "RN19", "short_name": "RN19"})
    r = liga.client.put(
        liga.url(f"teams/{team['id']}/crest"),
        headers=liga.admin.headers,
        files={"file": ("e.png", PNG, "image/png")},
    )
    url = r.json()["brand"]["crest_url"]
    liga.ok("delete", f"teams/{team['id']}")
    assert liga.client.get(url).status_code == 404


def test_the_team_delegate_changes_colors_and_crest(db: Session, liga: Liga) -> None:
    delegate = delegate_of(db, liga, 0)
    r = brand(liga, {"primary_color": "#0F766E"}, delegate)
    assert r.status_code == 200, r.text
    assert r.json()["brand"]["primary_color"] == "#0F766E"
    assert crest(liga, delegate).status_code == 200
    r = liga.client.delete(
        liga.url(f"teams/{team_id(liga)}/crest"), headers=delegate.headers
    )
    assert r.status_code == 200

    # Pero no el nombre ni la sigla.
    r = liga.client.patch(
        liga.url(f"teams/{team_id(liga)}"),
        headers=delegate.headers,
        json={"name": "Otro nombre"},
    )
    assert r.status_code == 403


def test_others_cannot_change_the_crest(db: Session, liga: Liga) -> None:
    other_delegate = delegate_of(db, liga, 1)
    scorekeeper = create_member(db, liga.client, liga.organization, OrgRole.SCOREKEEPER)
    for member in (other_delegate, scorekeeper):
        r = brand(liga, {"primary_color": "#0F766E"}, member)
        assert r.status_code == 403
        assert "Maxikiosco Tato" in r.json()["detail"]
        assert crest(liga, member).status_code == 403
        r = liga.client.delete(
            liga.url(f"teams/{team_id(liga)}/crest"), headers=member.headers
        )
        assert r.status_code == 403
    team = liga.ok("get", f"teams/{team_id(liga)}")
    assert team["primary_color"] is None and team["brand"]["crest_url"] is None


def test_cross_organization(client: TestClient, db: Session, liga: Liga) -> None:
    other = Liga(client, db, [("RN19", "RN19")])
    tato = team_id(liga)
    # El administrador de otra organización no llega al equipo, ni por id.
    r = client.patch(
        other.url(f"teams/{tato}/brand"),
        headers=other.admin.headers,
        json={"primary_color": "#000000"},
    )
    assert r.status_code == 404
    r = client.put(
        other.url(f"teams/{tato}/crest"),
        headers=other.admin.headers,
        files={"file": ("e.png", PNG, "image/png")},
    )
    assert r.status_code == 404
    r = client.delete(other.url(f"teams/{tato}/crest"), headers=other.admin.headers)
    assert r.status_code == 404
    # Ni con su slug sobre la otra organización: no es miembro.
    r = client.patch(
        liga.url(f"teams/{tato}/brand"),
        headers=other.admin.headers,
        json={"primary_color": "#000000"},
    )
    assert r.status_code == 404
    assert liga.ok("get", f"teams/{tato}")["primary_color"] is None
    # Los pares por defecto son de cada organización: las dos arrancan por el primero.
    assert (
        other.ok("get", "teams")["data"][0]["brand"]["primary_color"]
        == DEFAULT_BRAND_COLORS[0][0]
    )


def test_brand_in_registrations_standings_and_public_pages(liga: Liga) -> None:
    brand(liga, {"primary_color": "#A1B2C3", "secondary_color": "#112233"}, liga.admin)
    url = crest(liga, liga.admin).json()["brand"]["crest_url"]
    expected = {
        "primary_color": "#A1B2C3",
        "secondary_color": "#112233",
        "crest_url": url,
    }

    registrations = liga.ok("get", liga.t("registrations"))["data"]
    by_name = {r["team"]["short_name"]: r["team"]["brand"] for r in registrations}
    assert by_name["MKT"] == expected
    assert by_name["BAL"]["primary_color"] == DEFAULT_BRAND_COLORS[0][0]

    _, group = regular_season(liga)
    assert {s["team"]["short_name"]: s["team"]["brand"] for s in group["slots"]}[
        "MKT"
    ] == expected
    liga.ok("post", liga.t(f"groups/{group['id']}/fixture/round-robin"))

    # La tabla de posiciones, la de la administración y la pública.
    standings = liga.t(f"groups/{group['id']}/standings")
    for path in (
        liga.url(standings),
        f"{API}/public/orgs/{liga.organization.slug}/{standings}",
    ):
        rows = liga.client.get(path, headers=liga.admin.headers).json()["rows"]
        assert {r["team"]["short_name"]: r["team"]["brand"] for r in rows}["MKT"] == (
            expected
        )

    # Los partidos del torneo público, uno por uno y en la página del equipo.
    games = public(liga, "")["games"]
    assert games
    tato = liga.registrations[0]["id"]
    for game in games:
        assert game["home_brand"] and game["away_brand"]
        sides = {game["home"]: game["home_brand"], game["away"]: game["away_brand"]}
        assert sides["Maxikiosco Tato"] == expected
        assert public(liga, f"games/{game['id']}")["home_brand"] == game["home_brand"]

    team = public(liga, f"teams/{tato}")
    assert team["short_name"] == "MKT" and team["brand"] == expected
    balcap = public(liga, f"teams/{liga.registrations[1]['id']}")
    assert balcap["brand"]["primary_color"] == DEFAULT_BRAND_COLORS[0][0]
    assert balcap["brand"]["crest_url"] is None


def test_a_game_without_teams_yet_has_no_brand(liga: Liga) -> None:
    _, regular = regular_season(liga)
    liga.ok("post", liga.t(f"groups/{regular['id']}/fixture/round-robin"))
    final_stage = liga.stage("Final")
    final = liga.group(
        final_stage,
        name="Final",
        format="knockout",
        slots={"source_group_id": regular["id"], "from_position": 1, "to_position": 2},
    )
    liga.ok("post", liga.t(f"groups/{final['id']}/fixture/knockout"))
    games = [g for g in public(liga, "")["games"] if g["group_id"] == final["id"]]
    assert games
    assert all(g["home_brand"] is None and g["away_brand"] is None for g in games)
    assert all(
        g["home_short_name"] is None and g["away_short_name"] is None for g in games
    )


def test_public_games_carry_the_short_name(liga: Liga) -> None:
    """E11.5: la placa del resultado usa la sigla cuando el nombre no entra."""
    _, group = regular_season(liga)
    liga.ok("post", liga.t(f"groups/{group['id']}/fixture/round-robin"))
    names = {"Maxikiosco Tato": "MKT", "Balcap": "BAL"}
    games = public(liga, "")["games"]
    assert games
    for game in games:
        assert names[game["home"]] == game["home_short_name"]
        assert names[game["away"]] == game["away_short_name"]
        one = public(liga, f"games/{game['id']}")
        assert (one["home_short_name"], one["away_short_name"]) == (
            game["home_short_name"],
            game["away_short_name"],
        )
    team = public(liga, f"teams/{liga.registrations[0]['id']}")
    assert {g["home_short_name"] for g in team["games"]} <= {"MKT", "BAL"}
