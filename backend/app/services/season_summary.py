"""Resumen de temporada (E12.7): el de un jugador en un torneo terminado, para la serie
de placas de su página pública.

Reglas que sostiene este módulo (las decisiones están en `app/domain/season_summary.py`):
- Se calcula **al leer**, como los logros (E12.1), sobre las proyecciones guardadas: las
  estadísticas (`PlayerTournamentStats`) y los premios del torneo (`round_awards`, que
  dicen si terminó y los lados de cada partido, #262). Una corrección (o reabrir un
  partido) rehace las proyecciones y se ve en la próxima lectura.
- Existe solo cuando terminó el torneo entero (cada partido finalizado o cerrado, salvo
  los de una serie ya definida) y para quien jugó en él con planilla. Un menor no tiene
  resumen; quien ocultó su perfil de carrera (E13.4), tampoco (404).
- Los números son los de la página del jugador en el torneo (`PlayerTournamentStats`);
  el mejor partido sale de sus líneas de planilla y su lugar en los líderes, del ranking
  entero del torneo (`player_stats.read_leaders`).
- La comparación es con su torneo anterior aunque sea de otra organización, entre las
  que cuentan para su carrera (`achievements.career_organizations`). Una organización de
  demo compara solo con organizaciones de demo y una real, solo con reales: la demo
  nunca se mezcla con lo real (E11.1).
- Los logros y premios son los de sus logros (`achievements.person_history`) que
  pasaron en este torneo.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping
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
from app.errors import NotFoundError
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


def tournament_totals(rows: Iterable[PlayerTournamentStats]) -> SeasonTotals:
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
) -> list[tuple[PlayerTournamentStats, Tournament, Organization, Season]]:
    """Los números de la persona en cada torneo (de organizaciones activas), con la
    temporada de cada torneo (así no se pide aparte, #262)."""
    return [
        (stats, tournament, organization, season)
        for stats, tournament, organization, season in session.exec(
            select(PlayerTournamentStats, Tournament, Organization, Season)
            .join(
                OrgPerson, col(OrgPerson.id) == col(PlayerTournamentStats.org_person_id)
            )
            .join(
                Tournament,
                col(Tournament.id) == col(PlayerTournamentStats.tournament_id),
            )
            .join(Organization, col(Organization.id) == col(Tournament.organization_id))
            .join(Season, col(Season.id) == col(Tournament.season_id))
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
    rows: list[tuple[PlayerTournamentStats, Tournament, Organization, Season]],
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
    _, previous, previous_org, season = chosen[0]
    return SeasonPrevious(
        tournament_id=previous.id,
        tournament_name=previous.name,
        season_name=season.name,
        organization_slug=previous_org.slug,
        organization_name=previous_org.name,
        totals=tournament_totals(stats for stats, *_ in chosen),
    )


def leader_places(
    session: Session, tournament: Tournament, person_id: uuid.UUID
) -> list[SeasonLeaderPlace]:
    ranking = player_stats.read_leaders(session, tournament, limit=None, brands=False)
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
    played: list[achievements.PlayedGame],
    teams: Mapping[uuid.UUID, Team],
) -> SeasonBestGame | None:
    """El mejor partido de la persona en el torneo. `played`: sus partidos que cuentan
    (de `achievements.person_history`); `teams`: el equipo de cada inscripción."""
    mine = {p.game.id: p for p in played if p.tournament.id == tournament.id}
    lines = {
        game_id: StatLine(**{name: getattr(p.line, name) for name in COUNTED})
        for game_id, p in mine.items()
    }
    best = best_game(
        SummaryGame(
            game=game_id,
            played_at=p.game.scheduled_at or p.game.created_at,
            line=lines[game_id],
        )
        for game_id, p in mine.items()
    )
    if best is None or not isinstance(best.game, uuid.UUID):
        return None
    chosen, stat_line = mine[best.game], lines[best.game]
    line, game, round_name = chosen.line, chosen.game, chosen.round_name
    # Los lados del partido como los muestra el fixture, de los premios guardados (#262).
    sides = session.get(AwardGame, best.game)
    if sides is None:
        return None
    home = sides.home_registration_id == line.registration_id
    rival_id = sides.away_registration_id if home else sides.home_registration_id
    rival_label = sides.away_label if home else sides.home_label
    rival = teams.get(rival_id) if rival_id else None
    return SeasonBestGame(
        game_id=game.id,
        played_at=game.scheduled_at,
        round_name=round_name,
        opponent_name=rival.name if rival else rival_label,
        opponent_short_name=rival.short_name if rival else None,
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
    terminó, no jugó con planilla o es menor. Si ocultó su perfil (E13.4), no hay
    resumen ni placas: 404, como su página en el torneo."""
    person = session.get(Person, person_id)
    if person and person.profile_hidden:
        raise NotFoundError("Jugador no encontrado")
    if not person or people.is_minor(person):
        return None
    rows = _person_stats(session, person_id)
    mine = [row for row in rows if row[1].id == tournament.id]
    if not mine:
        return None
    if not round_awards.is_finished(session, tournament.id):
        return None
    # Los equipos de la organización (y su marca) en una consulta, y el de cada
    # inscripción del torneo en otra.
    brands = team_brands(session, organization.id)
    teams = dict(
        session.exec(
            select(Registration.id, Team)
            .join(Team, col(Team.id) == col(Registration.team_id))
            .where(Registration.tournament_id == tournament.id)
        ).all()
    )
    found_all, played = achievements.person_history(session, person)
    best = _best_game(session, tournament, played, teams)
    if best is None:
        return None
    # El equipo con el que más jugó (si pasó de uno a otro en el torneo).
    main = max((stats for stats, *_ in mine), key=lambda s: (s.games, s.updated_at))
    team = teams[main.registration_id]
    season = mine[0][3]
    category = session.get(Category, tournament.category_id)
    found = [a for a in found_all if a.tournament_id == tournament.id]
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
        season_name=season.name,
        category_name=category.name if category else "",
        registration_id=main.registration_id,
        team_name=team.name,
        team_short_name=team.short_name,
        team_brand=brands.get(team.id),
        sponsor=sponsors.public_sponsor(plan, tournament, storage),
        totals=tournament_totals(stats for stats, *_ in mine),
        leaders=leader_places(session, tournament, person_id),
        best_game=best,
        previous=_previous(session, organization, tournament, person_id, rows),
        awards=SeasonAwards(**counts),
        achievements=_summary_achievements(found),
    )
