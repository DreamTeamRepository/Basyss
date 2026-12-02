"""Páginas públicas (E4.6 y E6.6): sin iniciar sesión, en /public/orgs/{org_slug}.

Solo responde para organizaciones activas cuyo plan incluye las páginas públicas; si no,
la organización "no existe" (404), igual que para alguien sin membresía (ADR 0003).
Devuelve solo datos públicos (ver `app/models/public.py`).
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session, col, select

from app.api.deps import ORG_NOT_FOUND, SessionDep
from app.core.db import engine
from app.domain.game_status import GameStatus
from app.domain.roster import RosterRole
from app.models import (
    DetailLevel,
    Feature,
    Game,
    GameBoxScorePublic,
    Group,
    Organization,
    OrgPerson,
    Person,
    Plan,
    Registration,
    RosterEntry,
    Stage,
    StandingsPublic,
    Team,
    TournamentGamePublic,
    TournamentLeadersPublic,
    TournamentPublic,
)
from app.models.public import (
    PublicGame,
    PublicGroup,
    PublicLiveGame,
    PublicOrganization,
    PublicPlayer,
    PublicTeam,
    PublicTeamPlayer,
    PublicTournament,
    PublicTournamentDetail,
)
from app.services import (
    box_scores,
    live,
    people,
    player_stats,
    schedule,
    stages,
    standings,
)
from app.services import plays as plays_service
from app.services import tournaments as tournaments_service

router = APIRouter(prefix="/public/orgs/{org_slug}", tags=["public"])


class PublicOrg:
    def __init__(self, organization: Organization, plan: Plan) -> None:
        self.organization = organization
        self.player_stats = Feature.PLAYER_STATS in plan.features


def get_public_org(org_slug: str, session: SessionDep) -> PublicOrg:
    organization = session.exec(
        select(Organization).where(Organization.slug == org_slug)
    ).first()
    plan = session.get(Plan, organization.plan_id) if organization else None
    if (
        not organization
        or not plan
        or not organization.is_active
        or Feature.PUBLIC_SITE not in plan.features
    ):
        raise HTTPException(status_code=404, detail=ORG_NOT_FOUND)
    return PublicOrg(organization, plan)


PublicOrgDep = Annotated[PublicOrg, Depends(get_public_org)]


def _tournament(t: TournamentPublic) -> PublicTournament:
    return PublicTournament(
        id=t.id, name=t.name, season_name=t.season.name, category_name=t.category.name
    )


def _game(g: TournamentGamePublic) -> PublicGame:
    return PublicGame(
        id=g.id,
        group_id=g.group_id,
        stage_name=g.stage_name,
        group_name=g.group_name,
        round_name=g.round_name,
        status=g.status,
        scheduled_at=g.scheduled_at,
        venue_name=g.venue_name,
        home=g.home.label,
        away=g.away.label,
        home_score=g.home_score,
        away_score=g.away_score,
        periods=g.periods,
        outcome=g.outcome,
        referees=[r.name for r in g.referees],
    )


@router.get("", response_model=PublicOrganization)
def read_public_organization(session: SessionDep, org: PublicOrgDep) -> Any:
    """El inicio de la organización: su nombre y sus torneos."""
    tournaments = tournaments_service.list_tournaments(session, org.organization)
    live_games = []
    for t in tournaments:
        for g in schedule.tournament_games(session, org.organization, t.id):
            if g.status != GameStatus.LIVE:
                continue
            home, away = g.home_score, g.away_score
            game = session.get(Game, g.id)
            if game and game.detail_level == DetailLevel.PLAY_BY_PLAY:
                score = plays_service.list_plays(session, game)
                home, away = score.home_score, score.away_score
            live_games.append(
                PublicLiveGame(
                    id=g.id,
                    tournament_id=t.id,
                    tournament_name=t.name,
                    home=g.home.label,
                    away=g.away.label,
                    home_score=home,
                    away_score=away,
                )
            )
    return PublicOrganization(
        name=org.organization.name,
        slug=org.organization.slug,
        tournaments=[_tournament(t) for t in tournaments],
        player_stats=org.player_stats,
        live_games=live_games,
    )


@router.get("/tournaments/{tournament_id}", response_model=PublicTournamentDetail)
def read_public_tournament(
    session: SessionDep, org: PublicOrgDep, tournament_id: uuid.UUID
) -> Any:
    """El torneo con sus cuadros y todos sus partidos (fixture y resultados)."""
    tournament = tournaments_service.get_tournament(
        session, org.organization, tournament_id
    )
    public = tournaments_service.tournament_detail(session, tournament)
    groups = session.exec(
        select(Group, Stage)
        .join(Stage, col(Stage.id) == Group.stage_id)
        .where(Stage.tournament_id == tournament.id)
        .order_by(col(Stage.order), col(Group.order))
    ).all()
    games = schedule.tournament_games(session, org.organization, tournament.id)
    return PublicTournamentDetail(
        **_tournament(public).model_dump(),
        organization_name=org.organization.name,
        player_stats=org.player_stats,
        groups=[
            PublicGroup(id=g.id, stage_name=s.name, name=g.name, format=g.format)
            for g, s in groups
        ],
        games=[_game(g) for g in games],
    )


@router.get(
    "/tournaments/{tournament_id}/groups/{group_id}/standings",
    response_model=StandingsPublic,
)
def read_public_standings(
    session: SessionDep,
    org: PublicOrgDep,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
) -> Any:
    """La tabla de posiciones de un cuadro todos contra todos."""
    group = stages.get_group(session, org.organization, tournament_id, group_id)
    return standings.read_standings(session, group)


@router.get("/tournaments/{tournament_id}/games/{game_id}", response_model=PublicGame)
def read_public_game(
    session: SessionDep, org: PublicOrgDep, tournament_id: uuid.UUID, game_id: uuid.UUID
) -> Any:
    """El partido: resultado, parciales, sede y árbitros."""
    schedule.get_game(session, org.organization, tournament_id, game_id)
    [game] = [
        g
        for g in schedule.tournament_games(session, org.organization, tournament_id)
        if g.id == game_id
    ]
    return _game(game)


@router.get(
    "/tournaments/{tournament_id}/games/{game_id}/box-score",
    response_model=GameBoxScorePublic,
)
def read_public_box_score(
    session: SessionDep, org: PublicOrgDep, tournament_id: uuid.UUID, game_id: uuid.UUID
) -> Any:
    """La planilla del partido (E6.6), si el plan incluye estadísticas por jugador."""
    if not org.player_stats:
        raise HTTPException(
            status_code=404, detail="Esta organización no publica planillas"
        )
    tournament, game = schedule.get_game(
        session, org.organization, tournament_id, game_id
    )
    box = box_scores.read_box_score(session, org.organization, tournament, game)
    minors = _minors(
        session,
        [
            line.person_id
            for team in (box.home, box.away)
            if team
            for line in team.lines
        ],
    )
    for team in (box.home, box.away):
        for line in team.lines if team else []:
            if line.person_id in minors:
                line.last_name = f"{line.last_name[:1]}."
    return box


@router.get(
    "/tournaments/{tournament_id}/leaders", response_model=TournamentLeadersPublic
)
def read_public_leaders(
    session: SessionDep, org: PublicOrgDep, tournament_id: uuid.UUID
) -> Any:
    """Los líderes del torneo (E6.6), si el plan incluye estadísticas por jugador."""
    if not org.player_stats:
        raise HTTPException(
            status_code=404, detail="Esta organización no publica líderes"
        )
    tournament = tournaments_service.get_tournament(
        session, org.organization, tournament_id
    )
    leaders = player_stats.read_leaders(session, tournament)
    minors = _minors(
        session, [leader.person_id for stat in leaders.stats for leader in stat.leaders]
    )
    for stat in leaders.stats:
        for leader in stat.leaders:
            if leader.person_id in minors:
                first, _, last = leader.name.partition(" ")
                leader.name = f"{first} {last[:1]}." if last else first
    return leaders


# --- Equipo y jugador (E6.6) ----------------------------------------------------------

EFFICIENCY_EXPLAINED = (
    "Valoración FIBA: puntos + rebotes + asistencias + robos + tapas - tiros errados "
    "(de campo y libres) - pérdidas - faltas recibidas en contra"
)


def _minors(session: SessionDep, person_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """Los menores entre esas personas: en público se muestran con nombre e inicial."""
    if not person_ids:
        return set()
    people_rows = session.exec(
        select(Person).where(col(Person.id).in_(set(person_ids)))
    )
    return {p.id for p in people_rows if people.is_minor(p)}


def _public_name(first: str, last: str, minor: bool) -> str:
    return f"{first} {last[:1]}." if minor else f"{first} {last}"


@router.get(
    "/tournaments/{tournament_id}/teams/{registration_id}",
    response_model=PublicTeam,
)
def read_public_team(
    session: SessionDep,
    org: PublicOrgDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
) -> Any:
    """El equipo en el torneo: plantel, partidos y, si el plan lo incluye, estadísticas."""
    tournament = tournaments_service.get_tournament(
        session, org.organization, tournament_id
    )
    registration = session.get(Registration, registration_id)
    if not registration or registration.tournament_id != tournament.id:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")
    team = session.get(Team, registration.team_id)
    assert team
    entries = session.exec(
        select(RosterEntry, Person)
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Person, col(Person.id) == col(OrgPerson.person_id))
        .where(
            RosterEntry.registration_id == registration.id,
            col(RosterEntry.left_on).is_(None),
            RosterEntry.role == RosterRole.PLAYER,
        )
        .order_by(col(RosterEntry.jersey_number))
    ).all()
    games = [
        _game(g)
        for g in schedule.tournament_games(session, org.organization, tournament.id)
        if registration.id in (g.home.registration_id, g.away.registration_id)
    ]
    stats = (
        player_stats.read_tournament_stats(session, tournament)
        if org.player_stats
        else None
    )
    minors = {p.id for _, p in entries if people.is_minor(p)}
    return PublicTeam(
        registration_id=registration.id,
        name=team.name,
        players=[
            PublicTeamPlayer(
                person_id=person.id,
                name=_public_name(
                    person.first_name, person.last_name, person.id in minors
                ),
                jersey_number=entry.jersey_number,
            )
            for entry, person in entries
        ],
        games=games,
        points=next(
            (t.points for t in stats.teams if t.registration_id == registration.id),
            None,
        )
        if stats
        else None,
        player_stats=org.player_stats,
    )


@router.get(
    "/tournaments/{tournament_id}/players/{person_id}", response_model=PublicPlayer
)
def read_public_player(
    session: SessionDep,
    org: PublicOrgDep,
    tournament_id: uuid.UUID,
    person_id: uuid.UUID,
) -> Any:
    """El jugador en el torneo, con sus totales, promedios y la valoración explicada."""
    if not org.player_stats:
        raise HTTPException(
            status_code=404, detail="Esta organización no publica jugadores"
        )
    tournament = tournaments_service.get_tournament(
        session, org.organization, tournament_id
    )
    stats = player_stats.read_tournament_stats(session, tournament)
    line = next((p for p in stats.players if p.person_id == person_id), None)
    if line is None:
        raise HTTPException(status_code=404, detail="Jugador no encontrado")
    person = session.get(Person, person_id)
    assert person
    minor = people.is_minor(person)
    return PublicPlayer(
        person_id=person_id,
        name=_public_name(line.first_name, line.last_name, minor),
        registration_id=line.registration_id,
        team_name=line.team_name,
        games=line.games,
        points=line.points,
        rebounds=line.rebounds,
        assists=line.assists,
        steals=line.steals,
        blocks=line.blocks,
        efficiency=line.efficiency,
        efficiency_average=line.efficiency_average,
        efficiency_explained=EFFICIENCY_EXPLAINED,
    )


@router.get("/tournaments/{tournament_id}/games/{game_id}/plays")
def read_public_plays(
    session: SessionDep,
    org: PublicOrgDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    after: int = 0,
) -> Any:
    """Las jugadas del partido desde el cursor `after` (el último `seq` que vio el
    cliente), con el marcador (E9.1). Sin datos de la carga."""
    _, game = schedule.get_game(session, org.organization, tournament_id, game_id)
    plays, home, away = plays_service.plays_after(session, game, after)
    cursor = int(str(plays[-1]["seq"])) if plays else after
    return {"plays": plays, "cursor": cursor, "home_score": home, "away_score": away}


@router.get("/tournaments/{tournament_id}/games/{game_id}/live")
def live_game(
    session: SessionDep,
    org: PublicOrgDep,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    after: int = 0,
) -> StreamingResponse:
    """Las novedades del partido por SSE (E9.1): primero lo que le falta al cliente
    desde `after` y después cada jugada que llega. Al reconectar, EventSource manda el
    último id como `Last-Event-ID`; el cliente lo pasa como `after`."""
    _, game = schedule.get_game(session, org.organization, tournament_id, game_id)

    def read(cursor: int) -> tuple[list[dict[str, object]], int, int]:
        with Session(engine) as fresh:
            return plays_service.plays_after(fresh, game, cursor)

    return StreamingResponse(
        live.stream(game.id, after, read),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
