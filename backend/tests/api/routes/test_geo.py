"""Provincias y localidades de Georef (ADR 0014): públicas, desde la copia."""

from fastapi.testclient import TestClient

from app.core.config import settings

API = settings.API_V1_STR
CORDOBA = "14"
VILLA_MARIA = "14042170"
VILLA_NUEVA = "14042180"


def test_provinces_are_public_and_sorted(client: TestClient) -> None:
    r = client.get(f"{API}/geo/provinces")
    assert r.status_code == 200
    assert "max-age" in r.headers["cache-control"]
    provinces = r.json()["data"]
    assert len(provinces) == 24
    assert {"id": CORDOBA, "name": "Córdoba"} in provinces
    names = [p["name"] for p in provinces]
    # Por nombre, sin que las tildes manden al final: Córdoba va antes que Corrientes.
    assert names.index("Córdoba") < names.index("Corrientes")
    assert names[0] == "Buenos Aires"


def test_localities_of_a_province(client: TestClient) -> None:
    r = client.get(f"{API}/geo/localities", params={"province": CORDOBA})
    assert r.status_code == 200
    localities = r.json()["data"]
    assert all(loc["province_id"] == CORDOBA for loc in localities)
    by_id = {loc["id"]: loc for loc in localities}
    assert by_id[VILLA_MARIA] == {
        "id": VILLA_MARIA,
        "name": "Villa María",
        "province_id": CORDOBA,
        "department": "General San Martín",
    }
    # Villa María y Villa Nueva son dos ciudades del mismo departamento.
    assert by_id[VILLA_NUEVA]["department"] == "General San Martín"
    names = [loc["name"] for loc in localities]
    assert names.index("Villa María") < names.index("Villa Nueva")
    assert len(localities) > 400


def test_localities_of_an_unknown_province(client: TestClient) -> None:
    r = client.get(f"{API}/geo/localities", params={"province": "99"})
    assert r.status_code == 404
    assert r.json()["detail"] == "Esa provincia no existe"
    r = client.get(f"{API}/geo/localities")
    assert r.status_code == 422
