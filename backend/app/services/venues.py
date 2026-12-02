"""Sedes de una organización.

Reglas que sostiene este módulo:
- Cada sede es de una sola organización: se busca siempre dentro de la del contexto.
- El nombre no se repite dentro de la organización (sin distinguir mayúsculas).
- No se borra una sede con partidos que todavía no terminaron (409, con cuántos). Los
  que terminaron quedan sin sede.
"""

import uuid

from sqlmodel import Session, col, func, select

from app.errors import ConflictError, NotFoundError
from app.models import (
    Organization,
    Venue,
    VenueCreate,
    VenueUpdate,
    get_datetime_utc,
)
from app.services import schedule

DUPLICATE_NAME = "Ya hay una sede con ese nombre en la organización"


def list_venues(session: Session, organization: Organization) -> list[Venue]:
    return list(
        session.exec(
            select(Venue)
            .where(Venue.organization_id == organization.id)
            .order_by(func.lower(Venue.name))
        ).all()
    )


def get_venue(
    session: Session, organization: Organization, venue_id: uuid.UUID
) -> Venue:
    venue = session.exec(
        select(Venue).where(
            Venue.id == venue_id, Venue.organization_id == organization.id
        )
    ).first()
    if not venue:
        raise NotFoundError("Esa sede no está en la organización")
    return venue


def _check_name(
    session: Session,
    organization: Organization,
    name: str,
    exclude_id: uuid.UUID | None = None,
) -> None:
    query = select(Venue.id).where(
        Venue.organization_id == organization.id,
        func.lower(Venue.name) == name.lower(),
    )
    if exclude_id:
        query = query.where(col(Venue.id) != exclude_id)
    if session.exec(query).first():
        raise ConflictError(DUPLICATE_NAME)


def create_venue(
    session: Session, organization: Organization, data: VenueCreate
) -> Venue:
    _check_name(session, organization, data.name)
    venue = Venue.model_validate(data, update={"organization_id": organization.id})
    session.add(venue)
    session.commit()
    session.refresh(venue)
    return venue


def update_venue(
    session: Session,
    organization: Organization,
    venue_id: uuid.UUID,
    data: VenueUpdate,
) -> Venue:
    venue = get_venue(session, organization, venue_id)
    changes = data.model_dump(exclude_unset=True)
    # Los obligatorios se pueden omitir pero no borrar; el link del mapa sí.
    changes = {
        key: value
        for key, value in changes.items()
        if value is not None or key == "maps_url"
    }
    if "name" in changes:
        _check_name(session, organization, changes["name"], exclude_id=venue.id)
    venue.sqlmodel_update(changes)
    venue.updated_at = get_datetime_utc()
    session.add(venue)
    session.commit()
    session.refresh(venue)
    return venue


def delete_venue(
    session: Session, organization: Organization, venue_id: uuid.UUID
) -> None:
    venue = get_venue(session, organization, venue_id)
    schedule.ensure_venue_unused(session, venue)
    session.delete(venue)
    session.commit()
