"""Resumen de temporada (E12.7): el de un jugador en un torneo terminado, para la serie
de placas de su página pública.

Reglas que sostiene este módulo (las decisiones están en `app/domain/season_summary.py`):
- Se calcula **al leer**, como los logros (E12.1), sobre las proyecciones guardadas: las
  estadísticas (`PlayerTournamentStats`) y los premios del torneo (`round_awards`, que
  dicen si terminó y los lados de cada partido, #262). Una corrección (o reabrir un
  partido) rehace las proyecciones y se ve en la próxima lectura.
- Existe solo cuando terminó el torneo entero (cada partido finalizado o cerrado, salvo
  los de una serie ya definida) y para quien jugó en él con planilla. Un menor no tiene
  resumen.
- Los números son los de la página del jugador en el torneo (`PlayerTournamentStats`);
  el mejor partido sale de sus líneas de planilla y su lugar en los líderes, del ranking
  entero del torneo (`player_stats.read_leaders`).
- La comparación es con su torneo anterior aunque sea de otra organización, entre las
  que cuentan para su carrera (`achievements.career_organizations`). Una organización de
  demo compara solo con organizaciones de demo y una real, solo con reales: la demo
  nunca se mezcla con lo real (E11.1).
- Los logros y premios son los de sus logros (`achievements.people_achievements`) que
  pasaron en este torneo.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime

from sqlmodel import Session, col, func, select

from app.core.storage import Storage
from app.domain.achievements import AchievementKind, stat_value
from app.domain.box_score import COUNTED, StatLine
from app.domain.efficiency import LEADER_STATS, efficiency
from app.domain.season_summary import (
    PlayedTournament,
    SummaryGame,
    best_game,
    previous_tournament,
)
from app.models import (
    AchievementLine,
    AwardGame,
    BoxScoreLine,
    Category,
    DetailLevel,
    Game,
    GameStatus,
    Group,
    Organization,
    OrgPerson,
    Person,
    Plan,
    PlayerTournamentStats,
    PublicAchievement,
    Registration,
    RosterEntry,
    Round,
    Season,
    Stage,
    Team,
    Tournament,
)
from app.models.season_summary import (
    PublicSeasonSummary,
    SeasonAwards,
    SeasonBestGame,
    SeasonLeaderPlace,
    SeasonPrevious,
    SeasonTotals,
)
from app.services import (
    achievements,
    people,
    player_stats,
    round_awards,
    sponsors,
)
from app.services.teams import team_brands

COUNTED_STATUS = (GameStatus.FINAL, GameStatus.CLOSED)
DETAILED = (DetailLevel.BOX_SCORE, DetailLevel.PLAY_BY_PLAY)
# Los premios cuentan como "veces"; el resto de los logros va en la placa de logros.
AWARD_KINDS = {
    AchievementKind.GAME_MVP: "game_mvp",
    AchievementKind.ROUND_MVP: "round_mvp",
    AchievementKind.ROUND_IDEAL_TEAM: "round_ideal_team",
    AchievementKind.PUBLIC_MVP: "public_mvp",
}


def _percent(made: int, attempted: int) -> float | None:
    return round(100 * made / attempted, 1) if attempted else None


def _totals(rows: Iterable[PlayerTournamentStats]) -> SeasonTotals:
    """Los números de un torneo, sumando sus inscripciones (si pasó de un equipo a
    otro del mismo torneo)."""
    sums: dict[str, int] = defaultdict(int)
    for row in rows:
        sums["games"] += row.games
        for name in COUNTED:
            sums[name] += getattr(row, name) or 0
    line = StatLine(**{name: sums[name] for name in COUNTED})
    games = sums["games"]

    def per(total: int) -> float:
        return round(total / games, 1) if games else 0.0

    field_made = line.two_made + line.three_made
    field_attempted = line.two_attempted + line.three_attempted
    eff = efficiency(line)
    return SeasonTotals(
        games=games,
        points=line.points,
        rebounds=line.rebounds,
        assists=line.assists,
        steals=line.steals,
        blocks=line.blocks,
        efficiency=eff,
        three_made=line.three_made,
        three_attempted=line.three_attempted,
        field_goals_made=field_made,
        field_goals_attempted=field_attempted,
        points_average=per(line.points),
        rebounds_average=per(line.rebounds),
        assists_average=per(line.assists),
        efficiency_average=per(eff),
        three_percent=_percent(line.three_made, line.three_attempted),
        field_goal_percent=_percent(field_made, field_attempted),
    )


def _person_stats(
    session: Session, person_id: uuid.UUID
) -> list[tuple[PlayerTournamentStats, Tournament, Organization]]:
    """Los números de la persona en cada torneo (de organizaciones activas)."""
    return [
        (stats, tournament, organization)
        for stats, tournament, organization in session.exec(
            select(PlayerTournamentStats, Tournament, Organization)
            .join(
                OrgPerson, col(OrgPerson.id) == col(PlayerTournamentStats.org_person_id)
            )
            .join(
                Tournament,
                col(Tournament.id) == col(PlayerTournamentStats.tournament_id),
            )
            .join(Organization, col(Organization.id) == col(Tournament.organization_id))
            .where(OrgPerson.person_id == person_id, col(Organization.is_active))
        ).all()
        if stats.games > 0
    ]


def _last_played(
    session: Session, person_id: uuid.UUID, tournament_ids: set[uuid.UUID]
) -> dict[uuid.UUID, datetime]:
    """Cuándo jugó la persona su último partido con planilla en cada torneo (un partido
    sin fecha, cuando se armó el fixture)."""
    if not tournament_ids:
        return {}
    played_at = func.coalesce(col(Game.scheduled_at), col(Game.created_at))
    return {
        tournament_id: last
        for tournament_id, last in session.exec(
            select(Stage.tournament_id, func.max(played_at))
            .select_from(BoxScoreLine)
            .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
            .join(Group, col(Group.id) == col(Game.group_id))
            .join(Stage, col(Stage.id) == col(Group.stage_id))
            .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
            .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
            .where(
                OrgPerson.person_id == person_id,
                col(Stage.tournament_id).in_(tournament_ids),
                col(Game.status).in_(COUNTED_STATUS),
            )
            .group_by(col(Stage.tournament_id))
        ).all()
        if last is not None
    }


def _previous(
    session: Session,
    organization: Organization,
    tournament: Tournament,
    person_id: uuid.UUID,
    rows: list[tuple[PlayerTournamentStats, Tournament, Organization]],
) -> SeasonPrevious | None:
    # La demo compara con la demo y lo real con lo real; después, la regla de la carrera.
    same = [row for row in rows if row[2].is_demo == organization.is_demo]
    shown = achievements.career_organizations(session, (row[2] for row in same))
    others = [row for row in same if row[2].id in shown and row[1].id != tournament.id]
    if not others:
        return None
    last = _last_played(
        session, person_id, {row[1].id for row in others} | {tournament.id}
    )
    if tournament.id not in last:
        return None
    previous_id = previous_tournament(
        PlayedTournament(tournament.id, last[tournament.id]),
        (PlayedTournament(t_id, at) for t_id, at in last.items()),
    )
    if previous_id is None:
        return None
    chosen = [row for row in others if row[1].id == previous_id]
    _, previous, previous_org = chosen[0]
    season = session.get(Season, previous.season_id)
    return SeasonPrevious(
        tournament_id=previous.id,
        tournament_name=previous.name,
        season_name=season.name if season else "",
        organization_slug=previous_org.slug,
        organization_name=previous_org.name,
        totals=_totals(stats for stats, *_ in chosen),
    )


def _leader_places(
    session: Session, tournament: Tournament, person_id: uuid.UUID
) -> list[SeasonLeaderPlace]:
    ranking = player_stats.read_leaders(session, tournament, limit=None)
    places = []
    for stat in ranking.stats:
        mine = [leader for leader in stat.leaders if leader.person_id == person_id]
        if not mine:
            continue
        best = min(mine, key=lambda leader: leader.position)
        # Ser "1° en asistencias" sin ninguna no es un lugar para mostrar.
        if best.total <= 0:
            continue
        places.append(
            SeasonLeaderPlace(
                stat=stat.stat,
                position=best.position,
                ranked=len(stat.leaders),
                total=best.total,
                average=best.average,
            )
        )
    order = {stat: index for index, stat in enumerate(LEADER_STATS)}
    return sorted(places, key=lambda p: (p.position, order.get(p.stat, 0)))


def _best_game(
    session: Session,
    tournament: Tournament,
    person_id: uuid.UUID,
) -> SeasonBestGame | None:
    rows = session.exec(
        select(BoxScoreLine, Game)
        .join(Game, col(Game.id) == col(BoxScoreLine.game_id))
        .join(Group, col(Group.id) == col(Game.group_id))
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .join(RosterEntry, col(RosterEntry.id) == col(BoxScoreLine.roster_entry_id))
        .join(OrgPerson, col(OrgPerson.id) == col(RosterEntry.org_person_id))
        .where(
            Stage.tournament_id == tournament.id,
            OrgPerson.person_id == person_id,
            col(Game.status).in_(COUNTED_STATUS),
            col(Game.detail_level).in_(DETAILED),
        )
    ).all()
    lines = {
        game.id: (line, StatLine(**{name: getattr(line, name) for name in COUNTED}))
        for line, game in rows
    }
    best = best_game(
        SummaryGame(
            game=game.id,
            played_at=game.scheduled_at or game.created_at,
            line=lines[game.id][1],
        )
        for _, game in rows
    )
    if best is None or not isinstance(best.game, uuid.UUID):
        return None
    line, stat_line = lines[best.game]
    # Los lados del partido como los muestra el fixture, de los premios guardados (#262).
    found = session.exec(
        select(AwardGame, Game, Round.name)
        .join(Game, col(Game.id) == col(AwardGame.game_id))
        .join(Round, col(Round.id) == col(Game.round_id))
        .where(AwardGame.game_id == best.game)
    ).first()
    if found is None:
        return None
    sides, game, round_name = found
    home = sides.home_registration_id == line.registration_id
    rival_id = sides.away_registration_id if home else sides.home_registration_id
    rival_label = sides.away_label if home else sides.home_label
    rival = (
        session.exec(
            select(Team.name, Team.short_name)
            .join(Registration, col(Registration.team_id) == col(Team.id))
            .where(Registration.id == rival_id)
        ).first()
        if rival_id
        else None
    )
    return SeasonBestGame(
        game_id=game.id,
        played_at=game.scheduled_at,
        round_name=round_name,
        opponent_name=rival[0] if rival else rival_label,
        opponent_short_name=rival[1] if rival else None,
        team_score=game.home_score if home else game.away_score,
        opponent_score=game.away_score if home else game.home_score,
        line=AchievementLine(
            **{
                stat: stat_value(stat_line, stat)
                for stat in AchievementLine.model_fields
            }
        ),
    )


def _summary_achievements(found: list[PublicAchievement]) -> list[PublicAchievement]:
    """De los logros del torneo, los que no son premios, sin repetir: de cada récord,
    el último (el más alto) y de las rachas, la más larga. Del más viejo al más nuevo."""
    kept: dict[tuple[str, str], PublicAchievement] = {}
    for a in found:
        if a.kind in AWARD_KINDS:
            continue
        if a.kind == AchievementKind.PERSONAL_RECORD:
            kept[(a.kind, a.stat or "")] = a
        elif a.kind == AchievementKind.SCORING_STREAK:
            current = kept.get((a.kind, ""))
            if current is None or (a.value or 0) > (current.value or 0):
                kept[(a.kind, "")] = a
        else:
            kept[(a.kind, a.key)] = a
    order = {a.key: index for index, a in enumerate(found)}
    return sorted(kept.values(), key=lambda a: order[a.key])


def season_summary(
    session: Session,
    organization: Organization,
    plan: Plan,
    storage: Storage,
    tournament: Tournament,
    person_id: uuid.UUID,
) -> PublicSeasonSummary | None:
    """El resumen de la persona en el torneo, o None si todavía no hay: el torneo no
    terminó, no jugó con planilla o es menor."""
    person = session.get(Person, person_id)
    if not person or people.is_minor(person):
        return None
    rows = _person_stats(session, person_id)
    mine = [row for row in rows if row[1].id == tournament.id]
    if not mine:
        return None
    if not round_awards.is_finished(session, tournament.id):
        return None
    best = _best_game(session, tournament, person_id)
    if best is None:
        return None
    # El equipo con el que más jugó (si pasó de uno a otro en el torneo).
    main = max((stats for stats, *_ in mine), key=lambda s: (s.games, s.updated_at))
    team = session.exec(
        select(Team)
        .join(Registration, col(Registration.team_id) == col(Team.id))
        .where(Registration.id == main.registration_id)
    ).one()
    season = session.get(Season, tournament.season_id)
    category = session.get(Category, tournament.category_id)
    found = [
        a
        for a in achievements.people_achievements(session, [person_id]).get(
            person_id, []
        )
        if a.tournament_id == tournament.id
    ]
    counts: dict[str, int] = defaultdict(int)
    for a in found:
        if a.kind in AWARD_KINDS:
            counts[AWARD_KINDS[a.kind]] += 1
    return PublicSeasonSummary(
        person_id=person.id,
        name=f"{person.first_name} {person.last_name}",
        organization_slug=organization.slug,
        organization_name=organization.name,
        tournament_id=tournament.id,
        tournament_name=tournament.name,
        season_name=season.name if season else "",
        category_name=category.name if category else "",
        registration_id=main.registration_id,
        team_name=team.name,
        team_short_name=team.short_name,
        team_brand=team_brands(session, organization.id).get(team.id),
        sponsor=sponsors.public_sponsor(plan, tournament, storage),
        totals=_totals(stats for stats, *_ in mine),
        leaders=_leader_places(session, tournament, person_id),
        best_game=best,
        previous=_previous(session, organization, tournament, person_id, rows),
        awards=SeasonAwards(**counts),
        achievements=_summary_achievements(found),
    )
