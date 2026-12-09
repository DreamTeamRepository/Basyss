"""Pone la ciudad de una organización que ya existe (E13.1, ADR 0014).

Uso (en el servidor, dentro del contenedor del backend):

    python -m app.set_organization_city liga-empresarial 14 14042170

Los argumentos son el identificador de la organización, el código de Georef de la
provincia y el de la localidad (14 es Córdoba; 14042170, Villa María). Valida los códigos
igual que la pantalla y es idempotente: si la organización ya está en esa ciudad, no
cambia nada. No toca las categorías de la organización.
"""

import argparse
import logging

from sqlmodel import Session, select

from app.core.db import engine
from app.models import Organization, OrganizationUpdate
from app.services import organizations

logger = logging.getLogger(__name__)


def set_city(
    session: Session, slug: str, province_code: str, city_code: str
) -> Organization:
    organization = session.exec(
        select(Organization).where(Organization.slug == slug)
    ).first()
    if not organization:
        raise SystemExit(f"No hay una organización /{slug}")
    if (organization.province_code, organization.city_code) == (
        province_code,
        city_code,
    ):
        logger.info("/%s ya está en %s", slug, organization.city_name)
        return organization
    organization = organizations.update_organization(
        session,
        organization,
        OrganizationUpdate(province_code=province_code, city_code=city_code),
    )
    logger.info(
        "/%s queda en %s, %s",
        slug,
        organization.city_name,
        organization.province_name,
    )
    return organization


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("slug", help="Identificador de la organización")
    parser.add_argument("provincia", help="Código de Georef de la provincia")
    parser.add_argument("localidad", help="Código de Georef de la localidad")
    args = parser.parse_args(argv)
    with Session(engine) as session:
        set_city(session, args.slug, args.provincia, args.localidad)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
