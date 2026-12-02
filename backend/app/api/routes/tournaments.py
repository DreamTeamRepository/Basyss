"""Torneos de una organización, con su reglamento (ADR 0008).

Los lee cualquier miembro de la organización; los gestiona su administrador.
"""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import OrgAdminDep, OrgContextDep, PlayerStatsDep, SessionDep
from app.models import (
    Message,
    TournamentCreate,
    TournamentDetail,
    TournamentLeadersPublic,
    TournamentsPublic,
    TournamentStatsPublic,
    TournamentUpdate,
)
from app.services import player_stats
from app.services import tournaments as service

router = APIRouter(prefix="/orgs/{org_slug}/tournaments", tags=["tournaments"])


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
    session: SessionDep, ctx: OrgAdminDep, tournament_id: uuid.UUID
) -> Any:
    service.delete_tournament(session, ctx.organization, tournament_id)
    return Message(message="Torneo borrado")
