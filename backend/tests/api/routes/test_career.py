"""Perfil de carrera entre organizaciones (E10.1): suma todas las organizaciones
públicas de la persona; un menor no tiene perfil público."""

import random
import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import OrgPerson, PlayerTournamentStats
from tests.api.routes.test_box_scores import box, finish, lines
from tests.api.routes.test_lineups import Alineacion

API = settings.API_V1_STR


def played(a: Alineacion) -> None:
    for registration in (a.home, a.away):
        assert a.save(registration, a.body(registration, count=8)).status_code == 200
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "live"})
    finish(a, 30, 21)
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "final"})
    assert box(a, a.home, lines(a, a.home, [10, 10, 5, 5])).status_code == 200


def test_career_sums_organizations(client: TestClient, db: Session) -> None:
    a = Alineacion(client, db)
    played(a)
    person_id = uuid.UUID(a.roster[a.home][0]["person_id"])
    r = client.get(f"{API}/public/people/{person_id}/career")
    assert r.status_code == 200, r.text
    first = r.json()
    assert first["points"] == 10 and len(first["tournaments"]) == 1

    # La misma persona juega en otra organización: el perfil suma las dos.
    b = Alineacion(client, db)
    org_person = OrgPerson(organization_id=b.liga.organization.id, person_id=person_id)
    db.add(org_person)
    db.commit()
    db.add(
        PlayerTournamentStats(
            tournament_id=uuid.UUID(b.liga.tournament),
            registration_id=uuid.UUID(b.home),
            org_person_id=org_person.id,
            games=1,
            two_made=4,
        )
    )
    db.commit()
    both = client.get(f"{API}/public/people/{person_id}/career").json()
    assert both["points"] == 18 and both["games"] == 2
    assert {t["organization_slug"] for t in both["tournaments"]} == {
        a.liga.organization.slug,
        b.liga.organization.slug,
    }
    assert db.exec(select(OrgPerson).where(OrgPerson.person_id == person_id)).all()


def test_minor_has_no_public_profile(client: TestClient, db: Session) -> None:
    a = Alineacion(client, db)
    minor = a.liga.ok(
        "post",
        a.liga.t(f"registrations/{a.home}/roster/new-player"),
        {
            "first_name": "Tomás",
            "last_name": "Pequeño",
            "birth_date": "2012-05-01",
            "document_type": "dni",
            "document_number": str(random.randint(10_000_000, 99_999_999)),
            "jersey_number": 77,
        },
    )
    r = client.get(f"{API}/public/people/{minor['person_id']}/career")
    assert r.status_code == 404
    assert client.get(f"{API}/public/people/{uuid.uuid4()}/career").status_code == 404
