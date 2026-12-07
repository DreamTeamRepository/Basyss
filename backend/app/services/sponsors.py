"""El sponsor de un torneo (E11.3): la marca que lo acompaña y aparece en sus placas.

Reglas que sostiene este módulo:
- Uno por torneo, con nombre y, si tiene, logo. Sin nombre no hay sponsor: el logo se
  sube después de cargar el nombre, y sacar el sponsor saca también el logo.
- El logo se valida por sus bytes (JPG, PNG o WebP, hasta 5 MB), como las fotos.
- Que la organización lo pueda usar lo decide el plan (`Feature.SPONSOR`): las rutas lo
  piden con `require_feature`, y la respuesta pública lo trae solo si el plan lo incluye.
"""

import uuid

from sqlmodel import Session

from app.core.storage import (
    IMAGE_EXTENSIONS,
    MAX_IMAGE_BYTES,
    Storage,
    detect_image_type,
)
from app.errors import DomainError
from app.models import (
    Feature,
    Organization,
    Plan,
    SponsorPublic,
    SponsorUpdate,
    Tournament,
    get_datetime_utc,
)
from app.services.tournaments import get_tournament


def sponsor_public(tournament: Tournament, storage: Storage) -> SponsorPublic | None:
    if not tournament.sponsor_name:
        return None
    return SponsorPublic(
        name=tournament.sponsor_name,
        logo_url=storage.url(tournament.sponsor_logo_key)
        if tournament.sponsor_logo_key
        else None,
    )


def public_sponsor(
    plan: Plan, tournament: Tournament, storage: Storage
) -> SponsorPublic | None:
    """El sponsor que se muestra al público: solo si el plan incluye la función."""
    if Feature.SPONSOR not in plan.features:
        return None
    return sponsor_public(tournament, storage)


def _save(session: Session, tournament: Tournament) -> Tournament:
    tournament.updated_at = get_datetime_utc()
    session.add(tournament)
    session.commit()
    session.refresh(tournament)
    return tournament


def set_sponsor(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    data: SponsorUpdate,
) -> Tournament:
    """Carga o cambia el nombre del sponsor. El logo, si había, queda."""
    tournament = get_tournament(session, organization, tournament_id)
    tournament.sponsor_name = data.name
    return _save(session, tournament)


def set_logo(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    data: bytes,
    storage: Storage,
) -> Tournament:
    tournament = get_tournament(session, organization, tournament_id)
    if not tournament.sponsor_name:
        raise DomainError("Cargá primero el nombre del sponsor")
    if len(data) > MAX_IMAGE_BYTES:
        raise DomainError("El logo no puede pesar más de 5 MB")
    content_type = detect_image_type(data)
    if not content_type:
        raise DomainError("El logo tiene que ser JPG, PNG o WebP")
    key = (
        f"tournaments/{tournament.id}/sponsor/"
        f"{uuid.uuid4().hex}.{IMAGE_EXTENSIONS[content_type]}"
    )
    storage.save(key, data)
    if tournament.sponsor_logo_key:
        storage.delete(tournament.sponsor_logo_key)
    tournament.sponsor_logo_key = key
    return _save(session, tournament)


def _drop_logo(tournament: Tournament, storage: Storage) -> None:
    if tournament.sponsor_logo_key:
        storage.delete(tournament.sponsor_logo_key)
        tournament.sponsor_logo_key = None


def remove_logo(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    storage: Storage,
) -> Tournament:
    tournament = get_tournament(session, organization, tournament_id)
    if not tournament.sponsor_logo_key:
        return tournament
    _drop_logo(tournament, storage)
    return _save(session, tournament)


def remove_sponsor(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    storage: Storage,
) -> Tournament:
    """Saca el sponsor del torneo, con su logo."""
    tournament = get_tournament(session, organization, tournament_id)
    _drop_logo(tournament, storage)
    tournament.sponsor_name = None
    return _save(session, tournament)
