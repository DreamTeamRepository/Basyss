"""El comando para poner la ciudad de una organización existente (E13.1)."""

import pytest
from sqlmodel import Session

from app import set_organization_city
from app.errors import UnprocessableError
from tests.utils.organization import create_organization


def test_sets_the_city_once(db: Session) -> None:
    organization = create_organization(db)
    for _ in range(2):  # la segunda vez no cambia nada
        set_organization_city.main([organization.slug, "14", "14042170"])
    db.refresh(organization)
    assert (organization.city_name, organization.province_name) == (
        "Villa María",
        "Córdoba",
    )


def test_validates_like_the_api(db: Session) -> None:
    organization = create_organization(db)
    with pytest.raises(UnprocessableError, match="no es de Santa Fe"):
        set_organization_city.set_city(db, organization.slug, "82", "14042170")
    with pytest.raises(SystemExit, match="No hay una organización"):
        set_organization_city.main(["no-existe-esta", "14", "14042170"])
