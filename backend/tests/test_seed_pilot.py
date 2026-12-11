"""La liga piloto (E5.7): carga lo real (equipos, cruces, resultados y fase final) y nada
inventado (ni usuarios, ni planteles, ni árbitros, ni planillas)."""

from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlmodel import Session, func, select

from app import seed_pilot
from app.core.config import settings
from app.models import Category, Membership, Organization, User

API = settings.API_V1_STR


def test_pilot_league(client: TestClient, db: Session) -> None:
    users_before = db.exec(select(func.count()).select_from(User)).one()
    with patch.object(seed_pilot, "local_day", return_value=date(2026, 12, 2)):
        seed_pilot.main()
        seed_pilot.main()  # la segunda vez no hace nada
    organization = db.exec(
        select(Organization).where(Organization.slug == seed_pilot.SLUG)
    ).one()
    assert db.exec(select(func.count()).select_from(User)).one() == users_before
    # La liga piloto es real: no es organización de demo (E11.1).
    assert not organization.is_demo
    # En Villa María, Córdoba; su Masters, sin categoría de ranking hasta confirmarla
    # con la liga (E13.1).
    assert (organization.city_name, organization.province_name) == (
        "Villa María",
        "Córdoba",
    )
    [category] = db.exec(
        select(Category).where(Category.organization_id == organization.id)
    ).all()
    assert category.ranking_category_id is None
    members = db.exec(
        select(Membership).where(Membership.organization_id == organization.id)
    ).all()
    assert [m.role for m in members] == [
        "org_admin"
    ]  # el administrador de la plataforma

    # Público: el torneo con los resultados reales y la tabla.
    r = client.get(f"{API}/public/orgs/{seed_pilot.SLUG}")
    assert r.status_code == 200
    [tournament] = r.json()["tournaments"]
    assert tournament["name"] == seed_pilot.TOURNAMENT
    detail = client.get(
        f"{API}/public/orgs/{seed_pilot.SLUG}/tournaments/{tournament['id']}"
    ).json()
    regular = [g for g in detail["games"] if g["group_name"] == "Fase regular"]
    assert len(regular) == 21
    assert [g["status"] for g in regular] == ["closed"] * 18 + ["scheduled"] * 3
    assert all(g["referees"] == [] for g in regular)
    assert len(detail["games"]) == 21 + 4 + 3
    # Sin planteles inventados: ninguna planilla publicada.
    played = regular[0]
    box = client.get(
        f"{API}/public/orgs/{seed_pilot.SLUG}/tournaments/{tournament['id']}"
        f"/games/{played['id']}/box-score"
    ).json()
    assert box["home"]["lines"] == [] and box["away"]["lines"] == []
    group = next(g for g in detail["groups"] if g["name"] == "Fase regular")
    standings = client.get(
        f"{API}/public/orgs/{seed_pilot.SLUG}/tournaments/{tournament['id']}"
        f"/groups/{group['id']}/standings"
    ).json()
    assert sum(row["played"] for row in standings["rows"]) == 36
