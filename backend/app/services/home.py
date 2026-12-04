"""El Inicio de la organización: lo que pasa hoy y, para el administrador, lo que falta
hacer.

Reglas que sostiene:
- Todo es de la organización del contexto; los días van en la hora de Argentina.
- "Sin resultado": un partido programado (sin empezar) cuyo horario más la duración
  estimada por el reglamento del torneo ya pasó, con los dos equipos conocidos.
- "Para programar": por cuadro, la primera fecha que todavía tiene partidos sin día.
- Próximos: los programados hasta dentro de `UPCOMING_DAYS` días, más los que ya
  arrancaron sin superar su duración (los atrasados van a "sin resultado").
- Planillero y sede faltantes se avisan para los partidos de los próximos
  `ALERT_DAYS` días.
- Un torneo está en marcha mientras su cuadro con más fechas tenga alguna sin terminar.
"""

import uuid
from collections import defaultdict
from datetime import datetime, timedelta

from sqlmodel import Session, col, func, select
from sqlmodel.sql.expression import SelectOfScalar

from app.domain.ruleset import effective_ruleset
from app.domain.scheduling import day_start, estimated_duration, local_day, to_utc
from app.models import (
    Game,
    GameStatus,
    Group,
    HomePending,
    HomeRoundToSchedule,
    HomeSetup,
    HomeTournament,
    Invitation,
    Membership,
    Organization,
    OrgHome,
    OrgRole,
    Round,
    Season,
    Stage,
    Team,
    Tournament,
    TournamentGamePublic,
    Venue,
)
from app.services.schedule import annotate, games_by_ids

UPCOMING_DAYS = 7
UPCOMING_LIMIT = 12
RECENT_LIMIT = 5
ALERT_DAYS = 14
PENDING_LIMIT = 50

FINISHED = (GameStatus.FINAL, GameStatus.CLOSED)


def _ids(session: Session, query: SelectOfScalar[uuid.UUID]) -> list[uuid.UUID]:
    return list(session.exec(query).all())


def _overdue(
    session: Session, organization: Organization, now: datetime
) -> list[uuid.UUID]:
    """Los partidos programados que ya se tendrían que haber jugado."""
    rows = session.exec(
        select(Game.id, Game.scheduled_at, Tournament.ruleset)
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .join(Tournament, col(Tournament.id) == col(Stage.tournament_id))
        .where(
            Game.organization_id == organization.id,
            Game.status == GameStatus.SCHEDULED,
            col(Game.scheduled_at).is_not(None),
            col(Game.scheduled_at) < now,
        )
        .order_by(col(Game.scheduled_at))
    ).all()
    overdue: list[uuid.UUID] = []
    for game_id, scheduled_at, ruleset in rows:
        assert scheduled_at is not None  # Filtrado por la consulta.
        rules = effective_ruleset(ruleset)
        duration = estimated_duration(
            rules.period_count, rules.period_minutes, rules.schedule_margin_minutes
        )
        if to_utc(scheduled_at) + duration <= now:
            overdue.append(game_id)
    return overdue


def _rounds_to_schedule(
    session: Session, organization: Organization
) -> list[HomeRoundToSchedule]:
    unscheduled = dict(
        session.exec(
            select(Game.round_id, func.count(col(Game.id)))
            .where(
                Game.organization_id == organization.id,
                Game.status == GameStatus.SCHEDULED,
                col(Game.scheduled_at).is_(None),
            )
            .group_by(col(Game.round_id))
        ).all()
    )
    if not unscheduled:
        return []
    rows = session.exec(
        select(Round, Group, Stage, Tournament)
        .join(Group, col(Group.id) == col(Round.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .join(Tournament, col(Tournament.id) == col(Stage.tournament_id))
        .where(col(Round.id).in_(list(unscheduled)))
        .order_by(col(Tournament.name), col(Stage.order), col(Round.number))
    ).all()
    first: dict[uuid.UUID, HomeRoundToSchedule] = {}
    for round_, group, stage, tournament in rows:
        if group.id not in first:
            first[group.id] = HomeRoundToSchedule(
                tournament_id=tournament.id,
                tournament_name=tournament.name,
                group_id=group.id,
                group_name=group.name,
                stage_name=stage.name,
                round_id=round_.id,
                round_name=round_.name,
                games=unscheduled[round_.id],
            )
    return list(first.values())


def _tournaments(session: Session, organization: Organization) -> list[HomeTournament]:
    rows = session.exec(
        select(Game.round_id, Game.status, Game.group_id, Stage.tournament_id)
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(Game.organization_id == organization.id)
    ).all()
    names = dict(
        session.exec(
            select(Tournament.id, Tournament.name).where(
                Tournament.organization_id == organization.id
            )
        ).all()
    )
    # torneo → cuadro → fecha → ¿terminaron todos sus partidos?
    rounds: dict[uuid.UUID, dict[uuid.UUID, dict[uuid.UUID, bool]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    for round_id, status, group_id, tournament_id in rows:
        done = rounds[tournament_id][group_id].get(round_id, True)
        rounds[tournament_id][group_id][round_id] = done and status in FINISHED
    tournaments: list[HomeTournament] = []
    for tournament_id, groups in rounds.items():
        longest = max(groups.values(), key=len)
        played = sum(longest.values())
        if played < len(longest):
            tournaments.append(
                HomeTournament(
                    id=tournament_id,
                    name=names[tournament_id],
                    rounds_played=played,
                    rounds_total=len(longest),
                )
            )
    return sorted(tournaments, key=lambda t: t.name)


def _exists(session: Session, query: SelectOfScalar[uuid.UUID]) -> bool:
    return session.exec(query.limit(1)).first() is not None


def _setup(session: Session, organization: Organization) -> HomeSetup:
    org = organization.id
    return HomeSetup(
        has_season=_exists(
            session, select(Season.id).where(Season.organization_id == org)
        ),
        has_venues=_exists(
            session, select(Venue.id).where(Venue.organization_id == org)
        ),
        has_teams=_exists(session, select(Team.id).where(Team.organization_id == org)),
        has_tournament=_exists(
            session, select(Tournament.id).where(Tournament.organization_id == org)
        ),
        has_fixture=_exists(
            session, select(Game.id).where(Game.organization_id == org)
        ),
        has_members=_exists(
            session,
            select(Membership.id).where(
                Membership.organization_id == org,
                Membership.role != OrgRole.ORG_ADMIN,
            ),
        )
        or _exists(
            session,
            select(Invitation.id).where(
                Invitation.organization_id == org,
                col(Invitation.revoked_at).is_(None),
            ),
        ),
    )


def org_home(
    session: Session, organization: Organization, *, is_admin: bool, now: datetime
) -> OrgHome:
    org = organization.id
    live = _ids(
        session,
        select(Game.id)
        .where(Game.organization_id == org, Game.status == GameStatus.LIVE)
        .order_by(col(Game.scheduled_at)),
    )
    overdue = _overdue(session, organization, now)
    until = day_start(local_day(now) + timedelta(days=UPCOMING_DAYS + 1))
    upcoming = _ids(
        session,
        select(Game.id)
        .where(
            Game.organization_id == org,
            Game.status == GameStatus.SCHEDULED,
            # Los que ya arrancaron y todavía no superan su duración siguen acá.
            col(Game.scheduled_at).is_not(None),
            col(Game.scheduled_at) < until,
            col(Game.id).not_in(overdue),
        )
        .order_by(col(Game.scheduled_at))
        .limit(UPCOMING_LIMIT),
    )
    recent = _ids(
        session,
        select(Game.id)
        .where(Game.organization_id == org, col(Game.status).in_(FINISHED))
        .order_by(
            col(Game.scheduled_at).desc().nulls_last(), col(Game.updated_at).desc()
        )
        .limit(RECENT_LIMIT),
    )
    alerts_until = now + timedelta(days=ALERT_DAYS)
    soon = (
        Game.organization_id == org,
        Game.status == GameStatus.SCHEDULED,
        col(Game.scheduled_at) >= now,
        col(Game.scheduled_at) < alerts_until,
    )
    without_scorekeeper = (
        _ids(
            session,
            select(Game.id)
            .where(*soon, col(Game.scorekeeper_user_id).is_(None))
            .order_by(col(Game.scheduled_at))
            .limit(PENDING_LIMIT),
        )
        if is_admin
        else []
    )
    without_venue = (
        _ids(
            session,
            select(Game.id)
            .where(*soon, col(Game.venue_id).is_(None))
            .order_by(col(Game.scheduled_at))
            .limit(PENDING_LIMIT),
        )
        if is_admin
        else []
    )

    wanted = {*live, *upcoming, *recent}
    if is_admin:
        wanted.update(overdue[:PENDING_LIMIT], without_scorekeeper, without_venue)
    by_id = {game.id: game for game in games_by_ids(session, organization, wanted)}
    annotate(session, organization, list(by_id.values()))

    def pick(ids: list[uuid.UUID]) -> list[TournamentGamePublic]:
        return [by_id[game_id] for game_id in ids if game_id in by_id]

    home = OrgHome(
        live=pick(live),
        upcoming=pick(upcoming),
        recent=pick(recent),
        tournaments=_tournaments(session, organization),
    )
    if not is_admin:
        return home
    home.pending = HomePending(
        results_missing=[
            game
            for game in pick(overdue[:PENDING_LIMIT])
            if game.home.registration_id and game.away.registration_id
        ],
        rounds_to_schedule=_rounds_to_schedule(session, organization),
        without_scorekeeper=pick(without_scorekeeper),
        without_venue=pick(without_venue),
        invitations_pending=session.exec(
            select(func.count(col(Invitation.id))).where(
                Invitation.organization_id == org,
                col(Invitation.accepted_at).is_(None),
                col(Invitation.revoked_at).is_(None),
                col(Invitation.expires_at) > now,
            )
        ).one(),
    )
    home.setup = _setup(session, organization)
    return home
