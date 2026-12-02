"""Semilla de la Liga Empresarial (E4.7): deja los puestos reales con cualquier azar, se
puede volver a correr y no corre fuera de desarrollo."""

import random

import pytest
from fastapi.testclient import TestClient

from app import seed_liga
from app.core.config import settings


def standings_order(api: seed_liga.Api) -> list[str]:
    o = f"/orgs/{seed_liga.SLUG}"
    [tournament] = api("get", f"{o}/tournaments")["data"]
    t = f"{o}/tournaments/{tournament['id']}"
    regular = next(g for s in api("get", f"{t}/stages")["data"] for g in s["groups"])
    rows = api("get", f"{t}/groups/{regular['id']}/standings")["rows"]
    return [row["team"]["short_name"] for row in rows]


@pytest.mark.parametrize("rng_seed", [1, 2])
def test_seed_reproduces_the_real_positions(client: TestClient, rng_seed: int) -> None:
    seed_liga.delete_pilot()
    api = seed_liga.Api(client)
    seed_liga.seed(api, random.Random(rng_seed))
    assert standings_order(api) == [short for _, short in seed_liga.TEAMS]
    # La Copa de Oro queda con sus equipos y sin jugar.
    o = f"/orgs/{seed_liga.SLUG}"
    [tournament] = api("get", f"{o}/tournaments")["data"]
    stages = api("get", f"{o}/tournaments/{tournament['id']}/stages")["data"]
    oro = next(g for g in stages[1]["groups"] if g["name"] == "Copa de Oro")
    assert [s["label"] for s in oro["slots"]] == [n for n, _ in seed_liga.TEAMS[:4]]


def test_only_in_development(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "FASTAPI_ENV", None)
    with pytest.raises(SystemExit):
        seed_liga.main()
