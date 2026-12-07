"""Torneos de una organización, con su reglamento (ADR 0008).

Los lee cualquier miembro de la organización; los gestiona su administrador.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, UploadFile

from app.api.deps import (
    OrgAdminDep,
    OrgContextDep,
    PlayerStatsDep,
    SessionDep,
    SponsorFeatureDep,
)
from app.core.storage import MAX_IMAGE_BYTES, Storage, get_storage
from app.models import (
    Message,
    SponsorPublic,
    SponsorUpdate,
    TournamentCreate,
    TournamentDetail,
    TournamentLeadersPublic,
    TournamentsPublic,
    TournamentStatsPublic,
    TournamentUpdate,
)
from app.services import player_stats, sponsors
from app.services import tournaments as service

router = APIRouter(prefix="/orgs/{org_slug}/tournaments", tags=["tournaments"])

StorageDep = Annotated[Storage, Depends(get_storage)]


@router.get("", response_model=TournamentsPublic)
def read_tournaments(
    session: SessionDep,
    ctx: OrgContextDep,
    season_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
) -> Any:
    tournaments = service.list_tournaments(
        session, ctx.organization, season_id=season_id, category_id=category_id
    )
    return TournamentsPublic(data=tournaments, count=len(tournaments))


@router.post("", response_model=TournamentDetail)
def create_tournament(
    session: SessionDep, ctx: OrgAdminDep, data: TournamentCreate
) -> Any:
    tournament = service.create_tournament(session, ctx.organization, data)
    return service.tournament_detail(session, tournament)


@router.get("/{tournament_id}", response_model=TournamentDetail)
def read_tournament(
    session: SessionDep, ctx: OrgContextDep, tournament_id: uuid.UUID
) -> Any:
    tournament = service.get_tournament(session, ctx.organization, tournament_id)
    return service.tournament_detail(session, tournament)


@router.get("/{tournament_id}/stats", response_model=TournamentStatsPublic)
def read_tournament_stats(
    session: SessionDep, ctx: PlayerStatsDep, tournament_id: uuid.UUID
) -> Any:
    """Las estadísticas acumuladas del torneo por jugador y por equipo (E6.3), de las
    planillas de los partidos terminados."""
    tournament = service.get_tournament(session, ctx.organization, tournament_id)
    return player_stats.read_tournament_stats(session, tournament)


@router.get("/{tournament_id}/leaders", response_model=TournamentLeadersPublic)
def read_tournament_leaders(
    session: SessionDep, ctx: PlayerStatsDep, tournament_id: uuid.UUID
) -> Any:
    """Los líderes de cada estadística (promedio por partido) entre los jugadores que
    alcanzan el mínimo de partidos del reglamento (E6.5)."""
    tournament = service.get_tournament(session, ctx.organization, tournament_id)
    return player_stats.read_leaders(session, tournament)


@router.patch("/{tournament_id}", response_model=TournamentDetail)
def update_tournament(
    session: SessionDep,
    ctx: OrgAdminDep,
    tournament_id: uuid.UUID,
    data: TournamentUpdate,
) -> Any:
    tournament = service.update_tournament(
        session, ctx.organization, tournament_id, data
    )
    return service.tournament_detail(session, tournament)


@router.delete("/{tournament_id}", response_model=Message)
def delete_tournament(
    session: SessionDep, ctx: OrgAdminDep, storage: StorageDep, tournament_id: uuid.UUID
) -> Any:
    tournament = service.get_tournament(session, ctx.organization, tournament_id)
    logo_key = tournament.sponsor_logo_key
    service.delete_tournament(session, ctx.organization, tournament_id)
    # Que el logo del sponsor no quede huérfano en el almacenamiento.
    if logo_key:
        storage.delete(logo_key)
    return Message(message="Torneo borrado")


# --- Sponsor (E11.3) ---------------------------------------------------------------
# Lo gestiona el administrador, si el plan de la organización incluye la función.


@router.get("/{tournament_id}/sponsor", response_model=SponsorPublic | None)
def read_sponsor(
    session: SessionDep,
    ctx: OrgAdminDep,
    _: SponsorFeatureDep,
    storage: StorageDep,
    tournament_id: uuid.UUID,
) -> Any:
    """El sponsor del torneo, o null si no tiene."""
    tournament = service.get_tournament(session, ctx.organization, tournament_id)
    return sponsors.sponsor_public(tournament, storage)


@router.put("/{tournament_id}/sponsor", response_model=SponsorPublic)
def update_sponsor(
    session: SessionDep,
    ctx: OrgAdminDep,
    _: SponsorFeatureDep,
    storage: StorageDep,
    tournament_id: uuid.UUID,
    data: SponsorUpdate,
) -> Any:
    """Carga o cambia el nombre del sponsor."""
    tournament = sponsors.set_sponsor(session, ctx.organization, tournament_id, data)
    return sponsors.sponsor_public(tournament, storage)


@router.delete("/{tournament_id}/sponsor", response_model=Message)
def delete_sponsor(
    session: SessionDep,
    ctx: OrgAdminDep,
    _: SponsorFeatureDep,
    storage: StorageDep,
    tournament_id: uuid.UUID,
) -> Any:
    """Saca el sponsor del torneo, con su logo."""
    sponsors.remove_sponsor(session, ctx.organization, tournament_id, storage)
    return Message(message="Sponsor sacado")


@router.put("/{tournament_id}/sponsor/logo", response_model=SponsorPublic)
def upload_sponsor_logo(
    session: SessionDep,
    ctx: OrgAdminDep,
    _: SponsorFeatureDep,
    storage: StorageDep,
    tournament_id: uuid.UUID,
    file: UploadFile,
) -> Any:
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    tournament = sponsors.set_logo(
        session, ctx.organization, tournament_id, data, storage
    )
    return sponsors.sponsor_public(tournament, storage)


@router.delete("/{tournament_id}/sponsor/logo", response_model=SponsorPublic | None)
def delete_sponsor_logo(
    session: SessionDep,
    ctx: OrgAdminDep,
    _: SponsorFeatureDep,
    storage: StorageDep,
    tournament_id: uuid.UUID,
) -> Any:
    tournament = sponsors.remove_logo(session, ctx.organization, tournament_id, storage)
    return sponsors.sponsor_public(tournament, storage)
