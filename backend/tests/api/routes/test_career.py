"""Perfil de carrera entre organizaciones (E10.1): suma todas las organizaciones
públicas de la persona; un menor no tiene perfil público; las organizaciones de demo
no se mezclan con las reales (E11.1)."""

import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import Organization, OrgPerson, Plan, PlayerTournamentStats
from tests.api.routes.test_box_scores import box, finish, lines
from tests.api.routes.test_lineups import Alineacion
from tests.utils.utils import unique_document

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


def also_plays_in(db: Session, b: Alineacion, person_id: uuid.UUID) -> None:
    """La persona juega un partido (8 puntos) en la organización de `b`."""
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


def mark_demo(
    client: TestClient,
    headers: dict[str, str],
    organization: Organization,
    is_demo: bool = True,
) -> None:
    r = client.patch(
        f"{API}/organizations/{organization.id}",
        headers=headers,
        json={"is_demo": is_demo},
    )
    assert r.status_code == 200, r.text


def test_career_leaves_demo_out(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    """Una persona que juega en una organización real y en una de demo: su carrera
    pública suma solo la real."""
    a = Alineacion(client, db)
    played(a)
    person_id = uuid.UUID(a.roster[a.home][0]["person_id"])
    demo = Alineacion(client, db)
    mark_demo(client, superuser_token_headers, demo.liga.organization)
    also_plays_in(db, demo, person_id)

    career = client.get(f"{API}/public/people/{person_id}/career").json()
    assert career["points"] == 10 and career["games"] == 1
    assert career["is_demo"] is False
    assert [t["organization_slug"] for t in career["tournaments"]] == [
        a.liga.organization.slug
    ]

    # Si se desmarca, vuelve a sumar las dos.
    mark_demo(client, superuser_token_headers, demo.liga.organization, False)
    both = client.get(f"{API}/public/people/{person_id}/career").json()
    assert both["points"] == 18 and both["games"] == 2


def test_career_only_in_demo_organizations(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    """Una persona que solo juega en organizaciones de demo: su carrera suma esas (la
    demo muestra la carrera entre sus propias organizaciones)."""
    a = Alineacion(client, db)
    mark_demo(client, superuser_token_headers, a.liga.organization)
    played(a)
    person_id = uuid.UUID(a.roster[a.home][0]["person_id"])
    b = Alineacion(client, db)
    mark_demo(client, superuser_token_headers, b.liga.organization)
    also_plays_in(db, b, person_id)

    career = client.get(f"{API}/public/people/{person_id}/career").json()
    assert career["points"] == 18 and career["games"] == 2
    assert career["is_demo"] is True
    assert {t["organization_slug"] for t in career["tournaments"]} == {
        a.liga.organization.slug,
        b.liga.organization.slug,
    }


def test_real_organization_without_public_stats_hides_demo(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    """Si la organización real no publica estadísticas por jugador, la carrera tampoco
    se arma con la demo: no hay perfil público."""
    real = Alineacion(client, db)
    played(real)
    person_id = uuid.UUID(real.roster[real.home][0]["person_id"])
    demo = Alineacion(client, db)
    mark_demo(client, superuser_token_headers, demo.liga.organization)
    also_plays_in(db, demo, person_id)
    plan = Plan(
        code=f"publico-{uuid.uuid4().hex[:8]}", name="Público", features=["public_site"]
    )
    db.add(plan)
    db.commit()
    r = client.patch(
        f"{API}/organizations/{real.liga.organization.id}",
        headers=superuser_token_headers,
        json={"plan_code": plan.code},
    )
    assert r.status_code == 200, r.text
    r = client.get(f"{API}/public/people/{person_id}/career")
    assert r.status_code == 404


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
            "document_number": unique_document(),
            "jersey_number": 77,
        },
    )
    r = client.get(f"{API}/public/people/{minor['person_id']}/career")
    assert r.status_code == 404
    assert client.get(f"{API}/public/people/{uuid.uuid4()}/career").status_code == 404
