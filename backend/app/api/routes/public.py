"""Páginas públicas (E4.6 y E6.6): sin iniciar sesión, en /public/orgs/{org_slug}.

Solo responde para organizaciones activas cuyo plan incluye las páginas públicas; si no,
la organización "no existe" (404), igual que para alguien sin membresía (ADR 0003).
Devuelve solo datos públicos (ver `app/models/public.py`).
"""

import uuid
from datetime import date
from html import escape
from typing import Annotated, Any, NamedTuple

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlmodel import Session, col, select

from app.api.deps import ORG_NOT_FOUND, SessionDep
from app.core.config import settings
from app.core.db import engine
from app.core.storage import Storage, get_storage
from app.domain.achievements import stat_value
from app.domain.game_status import GameStatus
from app.domain.plays import Side
from app.domain.roster import RosterRole
from app.models import (
    AchievementLine,
    DetailLevel,
    Feature,
    Game,
    GameAchievementsPublic,
    GameBoxScorePublic,
    Group,
    Organization,
    OrgPerson,
    Person,
    PersonAchievementsPublic,
    Plan,
    PlayerTournamentStats,
    PublicMvpPollPublic,
    PublicMvpVoteCreate,
    Registration,
    RosterEntry,
    Round,
    Season,
    Stage,
    StandingsPublic,
    Team,
    TeamBrand,
    Tournament,
    TournamentGamePublic,
    TournamentLeadersPublic,
    TournamentPublic,
)
from app.models.public import (
    CareerTournament,
    PublicBye,
    PublicCareer,
    PublicGame,
    PublicGroup,
    PublicLineup,
    PublicLiveGame,
    PublicOrganization,
    PublicPlayer,
    PublicProfile,
    PublicRoundAwardPlayer,
    PublicRoundAwards,
    PublicShot,
    PublicTeam,
    PublicTeamAdvanced,
    PublicTeamPlayer,
    PublicTournament,
    PublicTournamentDetail,
    PublicTournamentRoundAwards,
)
from app.models.season_summary import PublicSeasonSummary
from app.services import (
    achievements,
    box_scores,
    career,
    live,
    people,
    player_stats,
    profile_links,
    public_mvp,
    round_awards,
    schedule,
    season_summary,
    sponsors,
    stages,
    standings,
)
from app.services import plays as plays_service
from app.services import teams as teams_service
from app.services import tournaments as tournaments_service

router = APIRouter(prefix="/public/orgs/{org_slug}", tags=["public"])


class PublicOrg:
    def __init__(self, organization: Organization, plan: Plan) -> None:
        self.organization = organization
        self.plan = plan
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


def _tournament(t: TournamentPublic, starts_on: date | None = None) -> PublicTournament:
    return PublicTournament(
        id=t.id,
        name=t.name,
        season_name=t.season.name,
        category_name=t.category.name,
        season_id=t.season.id,
        season_starts_on=starts_on,
    )


class _SideTeam(NamedTuple):
    brand: TeamBrand
    short_name: str
    team_id: uuid.UUID


def _registration_teams(
    session: Session, organization: Organization, tournament_id: uuid.UUID
) -> dict[uuid.UUID, _SideTeam]:
    """El escudo (E11.2) y la sigla (E11.5) de cada inscripción del torneo."""
    brands = teams_service.team_brands(session, organization.id)
    return {
        registration_id: _SideTeam(brands[team_id], short_name, team_id)
        for registration_id, team_id, short_name in session.exec(
            select(Registration.id, Registration.team_id, Team.short_name)
            .join(Team, col(Team.id) == Registration.team_id)
            .where(Registration.tournament_id == tournament_id)
        ).all()
    }


def _game(g: TournamentGamePublic, teams: dict[uuid.UUID, _SideTeam]) -> PublicGame:
    home = teams.get(g.home.registration_id) if g.home.registration_id else None
    away = teams.get(g.away.registration_id) if g.away.registration_id else None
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
        home_brand=home.brand if home else None,
        away_brand=away.brand if away else None,
        home_short_name=home.short_name if home else None,
        away_short_name=away.short_name if away else None,
        home_team_id=home.team_id if home else None,
        away_team_id=away.team_id if away else None,
    )


@router.get("", response_model=PublicOrganization)
def read_public_organization(session: SessionDep, org: PublicOrgDep) -> Any:
    """El inicio de la organización: su nombre y sus torneos."""
    tournaments = tournaments_service.list_tournaments(session, org.organization)
    seasons = {
        season.id: season
        for season in session.exec(
            select(Season).where(Season.organization_id == org.organization.id)
        )
    }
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
        is_demo=org.organization.is_demo,
        city_code=org.organization.city_code,
        city_name=org.organization.city_name,
        province_code=org.organization.province_code,
        province_name=org.organization.province_name,
        tournaments=[
            _tournament(
                t, seasons[t.season.id].starts_on if t.season.id in seasons else None
            )
            for t in tournaments
        ],
        player_stats=org.player_stats,
        live_games=live_games,
    )


@router.get("/tournaments/{tournament_id}", response_model=PublicTournamentDetail)
def read_public_tournament(
    session: SessionDep,
    org: PublicOrgDep,
    storage: Annotated[Storage, Depends(get_storage)],
    tournament_id: uuid.UUID,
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
    teams = _registration_teams(session, org.organization, tournament.id)
    return PublicTournamentDetail(
        **_tournament(public).model_dump(),
        organization_name=org.organization.name,
        player_stats=org.player_stats,
        groups=[
            PublicGroup(id=g.id, stage_name=s.name, name=g.name, format=g.format)
            for g, s in groups
        ],
        games=[_game(g, teams) for g in games],
        byes=[
            PublicBye(group_id=group_id, round_name=round_name, label=label)
            for group_id, round_name, label in schedule.tournament_byes(
                session, org.organization, tournament.id
            )
        ],
        sponsor=sponsors.public_sponsor(org.plan, tournament, storage),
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
    return _game(game, _registration_teams(session, org.organization, tournament_id))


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
    minors, hidden = _flags(
        session,
        [
            line.person_id
            for team in (box.home, box.away)
            if team
            for line in team.lines
        ],
    )
    # El MVP es una de estas líneas (el mismo objeto): sale igual. Quien ocultó su
    # perfil (E13.4) sigue en la planilla con su nombre, sin link ni placa.
    for team in (box.home, box.away):
        for line in team.lines if team else []:
            if line.person_id in minors:
                line.last_name = f"{line.last_name[:1]}."
                line.is_minor = True
            line.profile_hidden = line.person_id in hidden
    return box


@router.get(
    "/tournaments/{tournament_id}/games/{game_id}/achievements",
    response_model=GameAchievementsPublic,
)
def read_public_game_achievements(
    session: SessionDep, org: PublicOrgDep, tournament_id: uuid.UUID, game_id: uuid.UUID
) -> Any:
    """Los logros que pasaron en el partido (E12.1): récords personales y primeros
    doble-doble y triple-doble de sus jugadores mayores. Vacío si la organización no
    publica estadísticas por jugador (sus partidos no cuentan para los logros)."""
    _, game = schedule.get_game(session, org.organization, tournament_id, game_id)
    return achievements.game_achievements(session, game)


@router.get(
    "/tournaments/{tournament_id}/games/{game_id}/public-mvp",
    response_model=PublicMvpPollPublic | None,
)
def read_public_mvp_poll(
    session: SessionDep,
    org: PublicOrgDep,
    request: Request,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    device_id: uuid.UUID | None = None,
) -> Any:
    """La votación del MVP del público (E12.6): los candidatos y, si se manda el
    identificador del celular, a quién votó. Los votos y el ganador, solo cerrada. null
    si el partido no tiene votación (sin planilla, W.O., sin terminar o viejo) y 404 si
    la organización no publica estadísticas por jugador."""
    tournament, game = schedule.get_game(
        session, org.organization, tournament_id, game_id
    )
    return public_mvp.read_poll(
        session,
        org.organization,
        org.player_stats,
        tournament,
        game,
        device_id,
        request.headers.get("user-agent", ""),
    )


@router.post(
    "/tournaments/{tournament_id}/games/{game_id}/public-mvp/votes",
    response_model=PublicMvpPollPublic,
)
def vote_public_mvp(
    session: SessionDep,
    org: PublicOrgDep,
    request: Request,
    tournament_id: uuid.UUID,
    game_id: uuid.UUID,
    vote_in: PublicMvpVoteCreate,
) -> Any:
    """Vota al MVP del público, sin cuenta: un voto por celular (409 el segundo), con un
    límite de votos por conexión (429) y solo con la votación abierta (409)."""
    tournament, game = schedule.get_game(
        session, org.organization, tournament_id, game_id
    )
    return public_mvp.vote(
        session,
        org.organization,
        org.player_stats,
        tournament,
        game,
        vote_in,
        request.headers.get("user-agent", ""),
        request.client.host if request.client else "",
    )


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
    ids = {leader.person_id for stat in leaders.stats for leader in stat.leaders}
    persons = {
        p.id: p
        for p in (
            session.exec(select(Person).where(col(Person.id).in_(ids))) if ids else []
        )
    }
    # Con el nombre y el apellido de la persona, no partiendo el nombre completo: con un
    # nombre compuesto ("Juan Pablo Pérez") la inicial sería la del segundo nombre.
    names = {
        p.id: _public_name(p.first_name, p.last_name, minor=True)
        for p in persons.values()
        if people.is_minor(p)
    }
    for stat in leaders.stats:
        for leader in stat.leaders:
            if leader.person_id in names:
                leader.name = names[leader.person_id]
            person = persons.get(leader.person_id)
            # Sigue entre los líderes, sin link a su página (E13.4).
            leader.profile_hidden = bool(person and person.profile_hidden)
    return leaders


@router.get(
    "/tournaments/{tournament_id}/round-awards",
    response_model=PublicTournamentRoundAwards,
)
def read_public_round_awards(
    session: SessionDep, org: PublicOrgDep, tournament_id: uuid.UUID
) -> Any:
    """El MVP y el equipo ideal de cada fecha (o ronda) completa del torneo (E12.3), con
    la línea de cada uno y el partido más parejo (para la placa de la fecha). Solo
    aparecen cuando terminaron todos los partidos de la fecha. Si el plan no incluye
    estadísticas por jugador, no hay premios (404)."""
    if not org.player_stats:
        raise HTTPException(
            status_code=404, detail="Esta organización no publica estadísticas"
        )
    tournament = tournaments_service.get_tournament(
        session, org.organization, tournament_id
    )
    # Los premios guardados (#262): sin guardar todavía, no hay premios.
    awards = round_awards.stored_awards(session, tournament.id)
    if awards is None or not awards.rounds:
        return PublicTournamentRoundAwards(tournament_id=tournament.id, rounds=[])
    teams = _registration_teams(session, org.organization, tournament.id)
    team_names = dict(
        session.exec(
            select(Registration.id, Team.name)
            .join(Team, col(Team.id) == col(Registration.team_id))
            .where(Registration.tournament_id == tournament.id)
        ).all()
    )
    where = {
        round_id: (round_name, group, stage_name)
        for round_id, round_name, group, stage_name in session.exec(
            select(Round.id, Round.name, Group, Stage.name)
            .join(Group, col(Group.id) == col(Round.group_id))
            .join(Stage, col(Stage.id) == col(Group.stage_id))
            .where(col(Round.id).in_([r.round_id for r in awards.rounds]))
        ).all()
    }
    persons = dict(
        session.exec(
            select(OrgPerson.id, Person)
            .join(Person, col(Person.id) == col(OrgPerson.person_id))
            .where(
                col(OrgPerson.id).in_(
                    {a.org_person_id for r in awards.rounds for a in r.ideal_team}
                )
            )
        ).all()
    )
    closest = round_awards.games_public(
        session,
        tournament,
        awards,
        {r.closest_game_id for r in awards.rounds if r.closest_game_id},
        team_names,
    )
    schedule.annotate(session, org.organization, list(closest.values()))

    def player(position: int, award: round_awards.AwardLine) -> PublicRoundAwardPlayer:
        person = persons[award.org_person_id]
        minor = people.is_minor(person)
        side = teams.get(award.registration_id)
        return PublicRoundAwardPlayer(
            position=position,
            person_id=person.id,
            name=_public_name(person.first_name, person.last_name, minor),
            is_minor=minor,
            profile_hidden=person.profile_hidden,
            registration_id=award.registration_id,
            team_name=team_names.get(award.registration_id, ""),
            team_short_name=side.short_name if side else None,
            team_brand=side.brand if side else None,
            game_id=award.game_id,
            line=AchievementLine(
                **{
                    stat: stat_value(award.line, stat)
                    for stat in AchievementLine.model_fields
                }
            ),
        )

    rounds = []
    for r in awards.rounds:
        round_name, group, stage_name = where[r.round_id]
        ideal = [player(n, a) for n, a in enumerate(r.ideal_team, start=1)]
        game = closest.get(r.closest_game_id) if r.closest_game_id else None
        rounds.append(
            PublicRoundAwards(
                round_id=r.round_id,
                round_name=round_name,
                group_id=group.id,
                group_name=group.name,
                stage_name=stage_name,
                group_format=group.format,
                mvp=ideal[0],
                ideal_team=ideal,
                closest_game=_game(game, teams) if game else None,
            )
        )
    return PublicTournamentRoundAwards(tournament_id=tournament.id, rounds=rounds)


# --- Equipo y jugador (E6.6) ----------------------------------------------------------

EFFICIENCY_EXPLAINED = (
    "Valoración FIBA: puntos + rebotes + asistencias + robos + tapas - tiros errados "
    "(de campo y libres) - pérdidas - faltas recibidas en contra"
)


def _flags(
    session: SessionDep, person_ids: list[uuid.UUID]
) -> tuple[set[uuid.UUID], set[uuid.UUID]]:
    """Entre esas personas, los menores (en público, con nombre e inicial) y quienes
    ocultaron su perfil de carrera (E13.4: sin link a su página): una consulta."""
    if not person_ids:
        return set(), set()
    people_rows = session.exec(
        select(Person).where(col(Person.id).in_(set(person_ids)))
    ).all()
    return (
        {p.id for p in people_rows if people.is_minor(p)},
        {p.id for p in people_rows if p.profile_hidden},
    )


def _visible_player(session: SessionDep, person_id: uuid.UUID) -> Person:
    """La persona de la página del jugador en un torneo: 404 si ocultó su perfil de
    carrera (E13.4), como si no estuviera."""
    person = session.get(Person, person_id)
    if not person or person.profile_hidden:
        raise HTTPException(status_code=404, detail="Jugador no encontrado")
    return person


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
    teams = _registration_teams(session, org.organization, tournament.id)
    games = [
        _game(g, teams)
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
        team_id=team.id,
        name=team.name,
        players=[
            PublicTeamPlayer(
                person_id=person.id,
                name=_public_name(
                    person.first_name, person.last_name, person.id in minors
                ),
                jersey_number=entry.jersey_number,
                profile_hidden=person.profile_hidden,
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
        short_name=team.short_name,
        brand=teams[registration.id].brand,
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
    """El jugador en el torneo, con sus totales, promedios y la valoración explicada.
    404 si ocultó su perfil de carrera (E13.4)."""
    if not org.player_stats:
        raise HTTPException(
            status_code=404, detail="Esta organización no publica jugadores"
        )
    tournament = tournaments_service.get_tournament(
        session, org.organization, tournament_id
    )
    person = _visible_player(session, person_id)
    stats = player_stats.read_tournament_stats(session, tournament)
    line = next((p for p in stats.players if p.person_id == person_id), None)
    if line is None:
        raise HTTPException(status_code=404, detail="Jugador no encontrado")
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
        is_minor=minor,
        game_ids=player_stats.player_game_ids(session, tournament, person_id),
        link=career.public_link(person),
    )


@router.get(
    "/tournaments/{tournament_id}/players/{person_id}/season-summary",
    response_model=PublicSeasonSummary | None,
)
def read_public_season_summary(
    session: SessionDep,
    org: PublicOrgDep,
    storage: Annotated[Storage, Depends(get_storage)],
    tournament_id: uuid.UUID,
    person_id: uuid.UUID,
) -> Any:
    """El resumen de temporada del jugador (E12.7): sus números, su lugar en los
    líderes, su mejor partido, la comparación con su torneo anterior (aunque sea de otra
    organización) y sus logros del torneo, para la serie de placas. Solo con el torneo
    terminado y para mayores: si no, null. 404 si la organización no publica
    estadísticas por jugador o el torneo no es suyo."""
    if not org.player_stats:
        raise HTTPException(
            status_code=404, detail="Esta organización no publica jugadores"
        )
    tournament = tournaments_service.get_tournament(
        session, org.organization, tournament_id
    )
    return season_summary.season_summary(
        session, org.organization, org.plan, storage, tournament, person_id
    )


# --- Estadísticas avanzadas y mapa de tiros (E10.2 y E10.6) ----------------------------


def _play_by_play_games(
    session: SessionDep,
    org: PublicOrg,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
) -> list[tuple[Game, str]]:
    """Los partidos del equipo cargados jugada a jugada, con de qué lado jugó."""
    result = []
    for g in schedule.tournament_games(session, org.organization, tournament_id):
        if registration_id not in (g.home.registration_id, g.away.registration_id):
            continue
        game = session.get(Game, g.id)
        if game and game.detail_level == DetailLevel.PLAY_BY_PLAY:
            result.append(
                (game, "home" if g.home.registration_id == registration_id else "away")
            )
    return result


def _names(session: SessionDep, entry_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not entry_ids:
        return {}
    rows = session.exec(
        select(RosterEntry, Person)
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Person, col(Person.id) == col(OrgPerson.person_id))
        .where(col(RosterEntry.id).in_(entry_ids))
    ).all()
    return {
        e.id: _public_name(p.first_name, p.last_name, people.is_minor(p))
        for e, p in rows
    }


@router.get(
    "/tournaments/{tournament_id}/teams/{registration_id}/advanced",
    response_model=PublicTeamAdvanced | None,
)
def read_public_team_advanced(
    session: SessionDep,
    org: PublicOrgDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
) -> Any:
    """Posesiones, eficiencia y quintetos del equipo (E10.2), sumando sus partidos jugada
    a jugada. Sin ninguno (o sin la función en el plan), no hay sección: null."""
    if Feature.ADVANCED_STATS not in org.plan.features:
        return None
    games = _play_by_play_games(session, org, tournament_id, registration_id)
    if not games:
        return None
    points = 0
    possessions = 0.0
    lineups: dict[frozenset[uuid.UUID], list[int]] = {}
    for game, side in games:
        projection = plays_service.projection(session, game)
        team = projection.teams[Side(side)]
        points += team.points
        possessions += team.possessions
        for lu in projection.lineups:
            if lu.side.value != side:
                continue
            acc = lineups.setdefault(lu.players, [0, 0])
            acc[0] += lu.played_ms
            acc[1] += lu.plus_minus
    names = _names(session, {p for players in lineups for p in players})
    best = sorted(lineups.items(), key=lambda item: -item[1][0])[:5]
    return PublicTeamAdvanced(
        games=len(games),
        possessions=round(possessions, 1),
        efficiency=round(100 * points / possessions, 1) if possessions > 0 else None,
        lineups=[
            PublicLineup(
                players=sorted(names.get(p, "?") for p in players),
                minutes=round(ms / 60_000, 1),
                plus_minus=pm,
            )
            for players, (ms, pm) in best
        ],
    )


def _shots(
    session: SessionDep, games: list[tuple[Game, str]], entry_ids: set[uuid.UUID] | None
) -> list[PublicShot]:
    shots = []
    for game, side in games:
        for p in plays_service.effective_plays(session, game):
            if p.kind != "shot" or p.x is None or p.y is None or p.side != side:
                continue
            if entry_ids is not None and p.roster_entry_id not in entry_ids:
                continue
            shots.append(
                PublicShot(
                    x=p.x,
                    y=p.y,
                    points=int(p.details.get("points", 2)),
                    made=bool(p.details.get("made")),
                )
            )
    return shots


@router.get(
    "/tournaments/{tournament_id}/teams/{registration_id}/shots",
    response_model=list[PublicShot],
)
def read_public_team_shots(
    session: SessionDep,
    org: PublicOrgDep,
    tournament_id: uuid.UUID,
    registration_id: uuid.UUID,
) -> Any:
    """El mapa de tiros del equipo (E10.6): los tiros con posición; los que no la tienen
    no entran."""
    return _shots(
        session, _play_by_play_games(session, org, tournament_id, registration_id), None
    )


@router.get(
    "/tournaments/{tournament_id}/players/{person_id}/shots",
    response_model=list[PublicShot],
)
def read_public_player_shots(
    session: SessionDep,
    org: PublicOrgDep,
    tournament_id: uuid.UUID,
    person_id: uuid.UUID,
) -> Any:
    """El mapa de tiros del jugador en el torneo (E10.6). 404 si ocultó su perfil de
    carrera (E13.4)."""
    tournament = tournaments_service.get_tournament(
        session, org.organization, tournament_id
    )
    _visible_player(session, person_id)
    entries = session.exec(
        select(RosterEntry)
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .join(Registration, col(Registration.id) == col(RosterEntry.registration_id))
        .where(
            OrgPerson.person_id == person_id,
            Registration.tournament_id == tournament.id,
        )
    ).all()
    shots: list[PublicShot] = []
    for registration_id in {e.registration_id for e in entries}:
        games = _play_by_play_games(session, org, tournament.id, registration_id)
        shots += _shots(session, games, {e.id for e in entries})
    return shots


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


# --- Sitemap (E10.3) ------------------------------------------------------------------


@router.get("/sitemap.xml", response_class=Response)
def read_public_sitemap(session: SessionDep, org: PublicOrgDep) -> Response:
    """El sitemap de las páginas públicas de la organización (E10.3): inicio, torneos,
    equipos, partidos y jugadores mayores (los menores no se indexan, ni quienes
    ocultaron su perfil de carrera, E13.4)."""
    base = f"{settings.FRONTEND_HOST.rstrip('/')}/{org.organization.slug}"
    urls = [base]
    for t in tournaments_service.list_tournaments(session, org.organization):
        tb = f"{base}/torneos/{t.id}"
        urls.append(tb)
        registrations = session.exec(
            select(Registration).where(Registration.tournament_id == t.id)
        ).all()
        urls += [f"{tb}/equipos/{r.id}" for r in registrations]
        urls += [
            f"{tb}/partidos/{g.id}"
            for g in schedule.tournament_games(session, org.organization, t.id)
        ]
        if org.player_stats:
            tournament = tournaments_service.get_tournament(
                session, org.organization, t.id
            )
            players = player_stats.read_tournament_stats(session, tournament).players
            minors, hidden = _flags(session, [p.person_id for p in players])
            urls += [
                f"{tb}/jugadores/{p.person_id}"
                for p in players
                if p.person_id not in minors | hidden
            ]
    body = "".join(f"<url><loc>{escape(u)}</loc></url>" for u in urls)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'
    )
    return Response(content=xml, media_type="application/xml")


# --- Perfil de carrera (E10.1) --------------------------------------------------------

people_router = APIRouter(prefix="/public/people", tags=["public"])


@people_router.get("/{person_id}/career", response_model=PublicCareer)
def read_public_career(session: SessionDep, person_id: uuid.UUID) -> Any:
    """Las estadísticas de una persona sumando todos sus torneos en las organizaciones
    públicas (E10.1). Un menor no tiene perfil público (404), ni quien lo ocultó
    (E13.4)."""
    person = session.get(Person, person_id)
    if not person or not people.has_public_profile(person):
        raise HTTPException(status_code=404, detail="Perfil no encontrado")
    rows = session.exec(
        select(PlayerTournamentStats, Tournament, Organization, Team)
        .join(OrgPerson, col(OrgPerson.id) == col(PlayerTournamentStats.org_person_id))
        .join(
            Tournament, col(Tournament.id) == col(PlayerTournamentStats.tournament_id)
        )
        .join(Organization, col(Organization.id) == col(Tournament.organization_id))
        .join(
            Registration,
            col(Registration.id) == col(PlayerTournamentStats.registration_id),
        )
        .join(Team, col(Team.id) == col(Registration.team_id))
        .where(OrgPerson.person_id == person_id, col(Organization.is_active))
    ).all()
    # Las organizaciones de demo no se mezclan con las reales (E11.1) y solo cuentan
    # las que publican páginas y estadísticas por jugador (las mismas de los logros).
    shown = achievements.career_organizations(session, (row[2] for row in rows))
    lines = [row for row in rows if row[2].id in shown]
    if not lines:
        raise HTTPException(status_code=404, detail="Perfil no encontrado")

    def points(s: PlayerTournamentStats) -> int:
        return 2 * s.two_made + 3 * s.three_made + s.free_made

    return PublicCareer(
        person_id=person.id,
        link=person.profile_link,
        name=f"{person.first_name} {person.last_name}",
        is_demo=all(org.is_demo for _, _, org, _ in lines),
        games=sum(s.games for s, *_ in lines),
        points=sum(points(s) for s, *_ in lines),
        rebounds=sum(s.offensive_rebounds + s.defensive_rebounds for s, *_ in lines),
        assists=sum(s.assists for s, *_ in lines),
        tournaments=[
            CareerTournament(
                organization_name=org.name,
                organization_slug=org.slug,
                tournament_id=tournament.id,
                tournament_name=tournament.name,
                team_name=team.name,
                games=s.games,
                points=points(s),
            )
            for s, tournament, org, team in lines
        ],
    )


@people_router.get("/{person_id}/achievements", response_model=PersonAchievementsPublic)
def read_public_achievements(session: SessionDep, person_id: uuid.UUID) -> Any:
    """Los logros de una persona en todas sus organizaciones públicas (E12.1), del más
    nuevo al más viejo. Salen de los mismos partidos que su carrera. Un menor no tiene
    logros públicos: la lista viene vacía. Si ocultó su perfil de carrera (E13.4), 404."""
    person = session.get(Person, person_id)
    if not person or person.profile_hidden:
        raise HTTPException(status_code=404, detail="Persona no encontrada")
    return achievements.person_achievements(session, person)


# --- Perfil de carrera con link propio (E13.2) ----------------------------------------

profiles_router = APIRouter(prefix="/public/profiles", tags=["public"])


@profiles_router.get("/sitemap.xml", response_class=Response)
def read_public_profiles_sitemap(session: SessionDep) -> Response:
    """El sitemap de los perfiles de carrera (`/j/<link>`) de la plataforma: mayores con
    carrera pública, sin los que salen solo de organizaciones de demo."""
    base = f"{settings.FRONTEND_HOST.rstrip('/')}/j"
    body = "".join(
        f"<url><loc>{escape(f'{base}/{link}')}</loc></url>"
        for link in profile_links.sitemap_links(session)
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'
    )
    return Response(content=xml, media_type="application/xml")


@profiles_router.get("/{link}", response_model=PublicProfile)
def read_public_profile(session: SessionDep, link: str) -> Any:
    """El perfil de carrera por el link propio (E13.2). Con un link viejo (el nombre
    cambió, la persona se fusionó o dejó de ser solo de demo), el mismo perfil con el
    link vigente en `link`: la página pasa a ese. 404 si no existe o es de un menor."""
    return career.public_profile(session, link)
