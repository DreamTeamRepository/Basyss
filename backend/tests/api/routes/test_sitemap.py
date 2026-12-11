"""Sitemap por organización (E10.3): torneos, equipos, partidos y jugadores mayores."""

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from tests.api.routes.test_box_scores import box, finish, lines
from tests.api.routes.test_lineups import Alineacion
from tests.utils.utils import unique_document

API = settings.API_V1_STR


def test_sitemap(client: TestClient, db: Session) -> None:
    a = Alineacion(client, db)
    minor = a.liga.ok(
        "post",
        a.liga.t(f"registrations/{a.home}/roster/new-player"),
        {
            "first_name": "Tomás",
            "last_name": "Pequeño",
            "birth_date": "2012-05-01",
            "document_type": "dni",
            "document_number": unique_document(),
            "jersey_number": 77,
        },
    )
    a.roster[a.home].insert(0, minor)
    for registration in (a.home, a.away):
        assert a.save(registration, a.body(registration, count=8)).status_code == 200
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "live"})
    finish(a, 30, 21)
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "final"})
    assert box(a, a.home, lines(a, a.home, [10, 10, 5, 5])).status_code == 200

    r = client.get(f"{API}/public/orgs/{a.liga.organization.slug}/sitemap.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith(
        "application/xml"
    )
    xml = r.text
    t = f"/torneos/{a.liga.tournament}"
    assert t in xml
    assert f"{t}/equipos/{a.home}" in xml
    assert f"{t}/partidos/{a.game['id']}" in xml
    adult = a.roster[a.home][1]["person_id"]
    assert f"{t}/jugadores/{adult}" in xml
    assert f"/jugadores/{minor['person_id']}" not in xml
    assert client.get(f"{API}/public/orgs/no-existe/sitemap.xml").status_code == 404
