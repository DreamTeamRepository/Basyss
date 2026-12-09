"""Cuántas consultas hace el ranking (E13.3, ADR 0013): como mucho `MAX_QUERIES` por
pedido, y las mismas con una organización y un torneo que con tres organizaciones y
dos torneos. Las planillas se agrupan en una sola consulta; las demás son la
categoría, las organizaciones de la zona, sus planes y los equipos."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from tests.api.routes.test_achievements_queries import counting
from tests.utils.ranking import (
    CORDOBA,
    VILLA_MARIA,
    VILLA_NUEVA,
    LigaDeZona,
    adults,
    ranking_category_id,
)

API = settings.API_V1_STR
MAX_QUERIES = 10


def test_ranking_queries_do_not_grow(client: TestClient, db: Session) -> None:
    category = ranking_category_id(client, "Libre")
    first = LigaDeZona(
        client, db, adults(*(f"{n} Consultas" for n in "ABCDE")), ranking="Libre"
    )
    first.season([2, 2, 2, 2, 2])
    person = first.person_id(0)
    requests: dict[str, Callable[[], object]] = {
        "ciudad": lambda: client.get(
            f"{API}/public/rankings",
            params={
                "ranking_category_id": category,
                "zone": "city",
                "code": VILLA_MARIA,
            },
        ),
        "provincia": lambda: client.get(
            f"{API}/public/rankings",
            params={
                "ranking_category_id": category,
                "zone": "province",
                "code": CORDOBA,
            },
        ),
        "opciones": lambda: client.get(f"{API}/public/rankings/options"),
        "persona": lambda: client.get(f"{API}/public/rankings/people/{person}"),
    }

    def count() -> dict[str, int]:
        found = {}
        for name, request in requests.items():
            with counting() as statements:
                r = request()
                assert r.status_code == 200  # type: ignore[attr-defined]
            found[name] = len(statements)
        return found

    before = count()
    assert max(before.values()) <= MAX_QUERIES, before

    # La misma persona juega en dos organizaciones más (una de Villa Nueva) y en un
    # segundo torneo: las consultas no cambian.
    for city in (VILLA_MARIA, VILLA_NUEVA):
        other = LigaDeZona(
            client,
            db,
            [
                (*p[:3], doc)
                for p, doc in zip(first.players, first.documents, strict=True)
            ],
            city=city,
            ranking="Libre",
            tournaments=2,
        )
        other.season([3, 3, 3, 3, 3])
        other.play([1, 1, 1, 1, 1], tournament=1)
    assert count() == before
