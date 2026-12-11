"""Perfil de carrera con link propio (E13.2): el link nace con el primer partido que
cuenta siendo mayor, es único, estable al cambiar de equipo, pasa al nombre nuevo con
una corrección (el viejo redirige), redirige en una fusión, no existe para menores y
lleva `-demo` para personas solo de demo."""

import random
import string
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import assign_profile_links
from app.core.config import settings
from app.domain import profile_link
from app.models import Person
from tests.api.routes.test_achievements_queries import counting
from tests.api.routes.test_box_scores import box, finish, lines
from tests.api.routes.test_career import mark_demo
from tests.api.routes.test_lineups import Alineacion
from tests.utils.utils import unique_document

API = settings.API_V1_STR
WHATSAPP = "WhatsApp/2.23.20.0 A"


def unique(prefix: str) -> str:
    """Un apellido que no se repite entre pruebas (la base se comparte)."""
    return prefix + "".join(random.choices(string.ascii_lowercase, k=8))


def document() -> str:
    return unique_document()


def add_player(
    a: Alineacion,
    registration: str,
    first: str,
    last: str,
    *,
    birth_date: str = "1990-03-03",
    dni: str | None = None,
    jersey: int | None = None,
) -> dict[str, Any]:
    """Suma un jugador al principio del plantel (así juega y anota en `play`)."""
    entry: dict[str, Any] = a.liga.ok(
        "post",
        a.liga.t(f"registrations/{registration}/roster/new-player"),
        {
            "first_name": first,
            "last_name": last,
            "birth_date": birth_date,
            "document_type": "dni",
            "document_number": dni or document(),
            "jersey_number": jersey or 40 + len(a.roster[registration]),
        },
    )
    a.roster[registration].insert(0, entry)
    return entry


def play(a: Alineacion) -> None:
    """El partido, con planilla y finalizado: los primeros del local anotan."""
    for registration in (a.home, a.away):
        assert a.save(registration, a.body(registration, count=8)).status_code == 200
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "live"})
    finish(a, 30, 21)
    a.liga.ok("post", a.liga.t(f"games/{a.game['id']}/status"), {"status": "final"})
    assert box(a, a.home, lines(a, a.home, [10, 10, 5, 5])).status_code == 200


def link_of(db: Session, person_id: str) -> str | None:
    person = db.get(Person, uuid.UUID(person_id))
    assert person
    db.refresh(person)
    return person.profile_link


def profile(client: TestClient, link: str) -> Any:
    return client.get(f"{API}/public/profiles/{link}")


def test_same_name_gets_distinct_links(client: TestClient, db: Session) -> None:
    a = Alineacion(client, db)
    last = unique("Bergese")
    first = add_player(a, a.home, "Diego", last, jersey=23)
    second = add_player(a, a.home, "Diego", last, jersey=24)
    # Sin partidos todavía, nadie tiene link.
    assert link_of(db, first["person_id"]) is None
    play(a)
    base = f"diego-{last.lower()}"
    # En el orden en que se crearon las personas.
    assert link_of(db, first["person_id"]) == base
    assert link_of(db, second["person_id"]) == f"{base}-2"

    r = profile(client, base)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["link"] == base
    assert data["person_id"] == first["person_id"]
    assert data["name"] == f"Diego {last}"
    assert data["is_demo"] is False
    assert data["organizations"] == 1
    assert data["current"]["jersey_number"] == 23
    assert data["current"]["totals"]["games"] == 1
    assert data["totals"]["points"] == 10
    assert [g["line"]["points"] for g in data["games"]] == [10]
    assert data["games"][0]["opponent_name"]
    assert data["games"][0]["team_score"] == 30
    assert data["games"][0]["opponent_score"] == 21
    assert len(data["tournaments"]) == 1
    assert profile(client, f"{base}-2").json()["person_id"] == second["person_id"]
    # La página del jugador en el torneo y la carrera enlazan al perfil.
    org = f"{API}/public/orgs/{a.liga.organization.slug}"
    player = client.get(
        f"{org}/tournaments/{a.liga.tournament}/players/{first['person_id']}"
    ).json()
    assert player["link"] == base
    career = client.get(f"{API}/public/people/{first['person_id']}/career").json()
    assert career["link"] == base
    assert profile(client, "no-existe-nadie").status_code == 404


def test_link_survives_a_new_team_and_organization(
    client: TestClient, db: Session
) -> None:
    """La misma persona (mismo documento) juega en otro equipo de otra organización: su
    link no cambia y su perfil suma las dos."""
    a = Alineacion(client, db)
    last = unique("Ferreyra")
    dni = document()
    lucas = add_player(a, a.home, "Lucas", last, dni=dni)
    play(a)
    link = link_of(db, lucas["person_id"])
    assert link == f"lucas-{last.lower()}"

    b = Alineacion(client, db)
    again = add_player(b, b.home, "Lucas", last, dni=dni, jersey=17)
    assert again["person_id"] == lucas["person_id"]
    play(b)
    assert link_of(db, lucas["person_id"]) == link
    data = profile(client, link).json()
    assert data["organizations"] == 2
    assert {t["organization_slug"] for t in data["tournaments"]} == {
        a.liga.organization.slug,
        b.liga.organization.slug,
    }
    assert data["totals"]["games"] == 2


def test_name_correction_moves_the_link(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    a = Alineacion(client, db)
    last = unique("Gaido")
    dni = document()
    person = add_player(a, a.home, "Nico", last, dni=dni)
    play(a)
    old = link_of(db, person["person_id"])
    assert old == f"nico-{last.lower()}"
    # En una segunda organización ya no la edita la organización: pide una corrección.
    b = Alineacion(client, db)
    add_player(b, b.home, "Nico", last, dni=dni)
    r = b.liga.call(
        "post",
        f"people/{person['person_id']}/corrections",
        {"changes": {"first_name": "Nicolás"}},
    )
    assert r.status_code == 200, r.text
    r = client.post(
        f"{API}/platform/corrections/{r.json()['id']}/resolve",
        headers=superuser_token_headers,
        json={"approved": True},
    )
    assert r.status_code == 200, r.text
    new = f"nicolas-{last.lower()}"
    assert link_of(db, person["person_id"]) == new
    # El viejo redirige: responde el perfil con el link vigente.
    data = profile(client, old).json()
    assert data["link"] == new and data["person_id"] == person["person_id"]
    # Y nunca se reasigna: otra persona con el nombre viejo recibe otro.
    c = Alineacion(client, db)
    other = add_player(c, c.home, "Nico", last)
    play(c)
    assert link_of(db, other["person_id"]) == f"{old}-2"
    # Volver al nombre de antes recupera su link viejo (era suyo).
    r = client.patch(
        f"{API}/platform/people/{person['person_id']}",
        headers=superuser_token_headers,
        json={"first_name": "Nico"},
    )
    assert r.status_code == 200, r.text
    assert link_of(db, person["person_id"]) == old
    assert profile(client, new).json()["link"] == old


def test_merge_redirects_the_source_link(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    a = Alineacion(client, db)
    last = unique("Rossi")
    target = add_player(a, a.home, "Juan", last)
    source = add_player(a, a.away, "Juan", last + "x")
    play(a)
    assert box(a, a.away, lines(a, a.away, [6])).status_code == 200
    target_link = link_of(db, target["person_id"])
    source_link = link_of(db, source["person_id"])
    assert target_link and source_link and target_link != source_link
    r = client.post(
        f"{API}/platform/people/merge",
        headers=superuser_token_headers,
        json={
            "source_person_id": source["person_id"],
            "target_person_id": target["person_id"],
        },
    )
    assert r.status_code == 200, r.text
    data = profile(client, source_link).json()
    assert data["person_id"] == target["person_id"]
    assert data["link"] == target_link


def test_minor_has_no_link(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    a = Alineacion(client, db)
    last = unique("Pequeño")
    minor = add_player(a, a.home, "Tomás", last, birth_date="2012-05-01")
    adult = add_player(a, a.home, "Martín", last)
    play(a)
    assert link_of(db, minor["person_id"]) is None
    assert link_of(db, adult["person_id"])
    org = f"{API}/public/orgs/{a.liga.organization.slug}"
    player = client.get(
        f"{org}/tournaments/{a.liga.tournament}/players/{minor['person_id']}"
    ).json()
    assert player["link"] is None
    minor_link = f"tomas-{profile_link.slugify(last)}"
    assert profile(client, minor_link).status_code == 404
    # Si tenía link y se corrige la fecha de nacimiento a la de un menor: 404 igual.
    link = link_of(db, adult["person_id"])
    r = client.patch(
        f"{API}/platform/people/{adult['person_id']}",
        headers=superuser_token_headers,
        json={"birth_date": "2013-01-01"},
    )
    assert r.status_code == 200, r.text
    assert profile(client, str(link)).status_code == 404
    player = client.get(
        f"{org}/tournaments/{a.liga.tournament}/players/{adult['person_id']}"
    ).json()
    assert player["link"] is None


def test_demo_people_get_a_demo_link(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    demo = Alineacion(client, db)
    mark_demo(client, superuser_token_headers, demo.liga.organization)
    last = unique("Bergese")
    dni = document()
    diego = add_player(demo, demo.home, "Diego", last, dni=dni)
    play(demo)
    demo_link = f"diego-{last.lower()}-demo"
    assert link_of(db, diego["person_id"]) == demo_link
    data = profile(client, demo_link).json()
    assert data["is_demo"] is True
    sitemap = client.get(f"{API}/public/profiles/sitemap.xml").text
    assert f"/j/{demo_link}<" not in sitemap

    # Juega en una organización real: recibe el link normal y el de demo redirige.
    real = Alineacion(client, db)
    add_player(real, real.home, "Diego", last, dni=dni)
    play(real)
    link = f"diego-{last.lower()}"
    assert link_of(db, diego["person_id"]) == link
    data = profile(client, demo_link).json()
    assert data["link"] == link and data["is_demo"] is False
    assert data["organizations"] == 1


def test_organization_leaves_demo(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    """Si la organización deja de ser de demo, sus jugadores reciben el link normal (el
    de demo redirige); si vuelve a serlo, el de demo."""
    a = Alineacion(client, db)
    mark_demo(client, superuser_token_headers, a.liga.organization)
    last = unique("Bossio")
    person = add_player(a, a.home, "Iván", last)
    play(a)
    link = f"ivan-{last.lower()}"
    assert link_of(db, person["person_id"]) == f"{link}-demo"
    mark_demo(client, superuser_token_headers, a.liga.organization, False)
    assert link_of(db, person["person_id"]) == link
    assert profile(client, f"{link}-demo").json()["link"] == link
    mark_demo(client, superuser_token_headers, a.liga.organization)
    assert link_of(db, person["person_id"]) == f"{link}-demo"
    assert profile(client, link).json()["link"] == f"{link}-demo"


def test_sitemap_lists_public_profiles(client: TestClient, db: Session) -> None:
    a = Alineacion(client, db)
    last = unique("Sosa")
    adult = add_player(a, a.home, "Ana", last)
    minor = add_player(a, a.home, "Sol", last, birth_date="2013-02-02")
    play(a)
    r = client.get(f"{API}/public/profiles/sitemap.xml")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    base = settings.FRONTEND_HOST.rstrip("/")
    assert f"<loc>{base}/j/{link_of(db, adult['person_id'])}</loc>" in r.text
    assert f"sol-{last.lower()}" not in r.text
    assert link_of(db, minor["person_id"]) is None


def test_sitemap_queries_do_not_grow(client: TestClient, db: Session) -> None:
    """El sitemap de perfiles lee cada plan una vez: las consultas no crecen con la
    cantidad de personas (antes, una por persona con link)."""
    a = Alineacion(client, db)
    add_player(a, a.home, "Ana", unique("Mapa"))
    play(a)
    with counting() as before:
        assert client.get(f"{API}/public/profiles/sitemap.xml").status_code == 200
    b = Alineacion(client, db)
    for n in range(4):
        add_player(b, b.home, f"Ana{'abcd'[n]}", unique("Mapa"))
    play(b)
    with counting() as after:
        r = client.get(f"{API}/public/profiles/sitemap.xml")
        assert r.status_code == 200
    # Las personas, sus organizaciones y un plan por cada plan distinto (en la corrida
    # entera hay más planes de otras pruebas): no una consulta por persona.
    assert len(after) == len(before), after
    assert len(after) < r.text.count("<loc>")


def test_backfill_assigns_missing_links(client: TestClient, db: Session) -> None:
    """`app.assign_profile_links` asigna los que faltan (como después del deploy) y es
    idempotente."""
    a = Alineacion(client, db)
    last = unique("Tosco")
    first = add_player(a, a.home, "Leo", last)
    second = add_player(a, a.home, "Leo", last)
    play(a)
    for entry in (first, second):
        person = db.get(Person, uuid.UUID(entry["person_id"]))
        assert person
        person.profile_link = None
        db.add(person)
    db.commit()
    assign_profile_links.main()
    assign_profile_links.main()
    base = f"leo-{last.lower()}"
    assert link_of(db, first["person_id"]) == base
    assert link_of(db, second["person_id"]) == f"{base}-2"


def test_profile_preview(client: TestClient, db: Session) -> None:
    a = Alineacion(client, db)
    last = unique("Peralta")
    person = add_player(a, a.home, "Ema", last)
    play(a)
    link = link_of(db, person["person_id"])
    r = client.get(f"/j/{link}", headers={"user-agent": WHATSAPP, "accept": "*/*"})
    assert r.status_code == 200
    assert f"<title>Ema {last} · Perfil de carrera</title>" in r.text
    assert "1 partido · 10 puntos (10,0 por partido)" in r.text
    assert a.liga.organization.name in r.text
    # Sin perfil (menor o link que no existe): la general.
    r = client.get("/j/no-existe", headers={"user-agent": WHATSAPP, "accept": "*/*"})
    assert "Perfil de carrera" not in r.text
