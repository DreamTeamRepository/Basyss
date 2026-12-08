"""Armado del fixture de un cuadro todos contra todos: sus fechas y partidos.

Reglas que sostiene:
- Solo para cuadros todos contra todos con al menos 2 cupos. Las fechas y los partidos
  salen de `round_robin(n, legs)` (dominio puro), con los cupos en orden de `seed`.
- Los partidos se cruzan entre cupos (`home_slot_id`/`away_slot_id`), tengan o no equipo
  todavía ("5° de Fase regular"), y nacen programados, sin fecha, sede ni árbitros.
- La fecha libre no es un partido: se calcula al leer el fixture.
- Con `draw`, antes de armarlo se sortea el orden de los cupos (al azar, independiente
  del anterior) y se guarda: el fixture sale de ese orden nuevo.
- Un cuadro con fixture solo se vuelve a armar a pedido (`regenerate`), mientras ningún
  partido haya salido de programado. Si algún partido ya tiene fecha, sede, árbitros o
  planillero, además hay que confirmar que se pierden (`discard_assignments`).
"""

from sqlmodel import Session, col, func, or_, select

from app.domain.round_robin import MIN_SLOTS, round_robin
from app.errors import ConflictError
from app.models import (
    Game,
    GameReferee,
    GameStatus,
    Group,
    GroupFormat,
    GroupSlot,
    Organization,
    Round,
)
from app.services import fixtures


def _ensure_can_regenerate(
    session: Session, group: Group, *, regenerate: bool, discard_assignments: bool
) -> None:
    if not regenerate:
        raise ConflictError(
            f"{group.name} ya tiene el fixture generado. Para armarlo de nuevo, "
            "regeneralo o borralo primero"
        )
    started = session.exec(
        select(Game.id).where(
            Game.group_id == group.id, Game.status != GameStatus.SCHEDULED
        )
    ).first()
    if started:
        raise ConflictError(
            f"No se puede regenerar el fixture de {group.name}: ya tiene partidos que "
            "no están programados"
        )
    with_referees = select(GameReferee.game_id)
    assigned = session.exec(
        select(func.count())
        .select_from(Game)
        .where(
            Game.group_id == group.id,
            or_(
                col(Game.scheduled_at).is_not(None),
                col(Game.venue_id).is_not(None),
                col(Game.scorekeeper_user_id).is_not(None),
                col(Game.id).in_(with_referees),
            ),
        )
    ).one()
    if assigned and not discard_assignments:
        games = "1 partido" if assigned == 1 else f"{assigned} partidos"
        raise ConflictError(
            f"Al regenerar el fixture de {group.name} se pierden la fecha, la sede, "
            f"los árbitros y el planillero asignados a {games}. Confirmá que querés "
            "perderlos para seguir"
        )


def generate(
    session: Session,
    organization: Organization,
    group: Group,
    *,
    regenerate: bool = False,
    discard_assignments: bool = False,
    draw: bool = False,
) -> None:
    """Arma (o vuelve a armar) las fechas y los partidos del cuadro; con `draw`, después
    de sortear el orden de sus cupos."""
    if group.format != GroupFormat.ROUND_ROBIN:
        raise ConflictError(
            f"{group.name} no es todos contra todos: su fixture se arma como llave"
        )
    slots = list(
        session.exec(
            select(GroupSlot)
            .where(GroupSlot.group_id == group.id)
            .order_by(col(GroupSlot.seed))
        ).all()
    )
    if len(slots) < MIN_SLOTS:
        raise ConflictError(
            f"{group.name} necesita al menos {MIN_SLOTS} cupos para armar el fixture"
        )
    if fixtures.has_fixture(session, group):
        _ensure_can_regenerate(
            session,
            group,
            regenerate=regenerate,
            discard_assignments=discard_assignments,
        )
        # Las fechas se llevan en cascada sus partidos y árbitros. Se borran antes de
        # crear las nuevas, que reusan sus números.
        for round_ in session.exec(
            select(Round).where(Round.group_id == group.id)
        ).all():
            session.delete(round_)
        session.flush()
    if draw:
        slots = fixtures.draw_slots(session, slots)

    for spec in round_robin(len(slots), group.legs):
        round_ = Round(group_id=group.id, number=spec.number, name=spec.name)
        session.add(round_)
        session.flush()
        session.add_all(
            Game(
                organization_id=organization.id,
                group_id=group.id,
                round_id=round_.id,
                home_slot_id=slots[pairing.home].id,
                away_slot_id=slots[pairing.away].id,
            )
            for pairing in spec.games
        )
    fixtures.refresh_projections(session, group)
    session.commit()
