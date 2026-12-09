"""Fases de un torneo, sus cuadros y los cupos de cada cuadro (ADR 0008).

Reglas que sostiene este módulo:
- Todo se busca dentro del torneo, y el torneo dentro de la organización del contexto:
  una fase, un cuadro, un cupo o una inscripción de otro torneo no existe (404).
- Las fases se numeran de 1 en adelante (`order`), los cuadros de una fase también
  (`order`) y los cupos de un cuadro (`seed`), sin huecos: al borrar o reordenar se
  renumeran. El orden de los cuadros es solo cómo se muestran (se juegan en paralelo).
- El nombre de una fase no se repite en el torneo, ni el de un cuadro en su fase.
- Los campos que no aplican al formato quedan en su valor neutro: `legs` 1 en
  eliminación; `best_of` 1, reacomodo fijo y sin tercer puesto en todos contra todos.
  El partido por el tercer puesto necesita al menos 4 cupos.
- Un cupo directo es una inscripción del torneo que no está en otro cupo del cuadro ni
  de otro cuadro de la misma fase (se juegan en paralelo).
- Un cupo "posición N del cuadro X": X es de una fase anterior del mismo torneo, N no
  supera la cantidad de cupos de X, y la misma posición de X no alimenta dos cupos. Por
  eso no se reordenan las fases si un cuadro quedaría antes que el que lo alimenta, ni se
  achica o borra un cuadro del que otro toma posiciones.
- Un cuadro con el fixture generado no cambia su estructura (409, `fixtures.py`).
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from sqlmodel import Session, col, func, select

from app.domain.knockout import THIRD_PLACE_MIN_SLOTS, Reseeding
from app.errors import ConflictError, NotFoundError, UnprocessableError
from app.models import (
    Game,
    GameStatus,
    Group,
    GroupCreate,
    GroupFormat,
    GroupPublic,
    GroupSlot,
    GroupSlotPublic,
    GroupUpdate,
    Organization,
    Registration,
    SlotsCreate,
    Stage,
    StagePublic,
    StandingRow,
    Team,
    TeamBrand,
    Tournament,
    get_datetime_utc,
)
from app.models.stages import MAX_SLOTS
from app.services import fixtures
from app.services.registrations import get_registration, registration_team
from app.services.teams import team_brands
from app.services.tournaments import get_tournament

STAGE_NOT_FOUND = "Esa fase no está en el torneo"
GROUP_NOT_FOUND = "Ese cuadro no está en el torneo"
SLOT_NOT_FOUND = "Ese cupo no está en el cuadro"
THIRD_PLACE_NEEDS = (
    f"El partido por el tercer puesto necesita al menos {THIRD_PLACE_MIN_SLOTS} cupos"
)


# --- Lectura: el formato completo del torneo, con las etiquetas de los cupos -----------


@dataclass
class TournamentFormat:
    """Las fases, cuadros y cupos de un torneo, cargados de una vez."""

    stages: list[Stage]
    groups: list[Group]
    slots: dict[uuid.UUID, list[GroupSlot]]
    teams: dict[uuid.UUID, Team]
    with_fixture: set[uuid.UUID]
    # El escudo de cada equipo de la organización (E11.2). Equipo -> escudo.
    brands: dict[uuid.UUID, TeamBrand] = field(default_factory=dict)
    # Cupos de posición ya resueltos (E4.5): el cuadro de origen terminó y la tabla dice
    # qué equipo quedó en esa posición. Cupo -> inscripción.
    resolved: dict[uuid.UUID, uuid.UUID] = field(default_factory=dict)
    stage_by_id: dict[uuid.UUID, Stage] = field(init=False)
    group_by_id: dict[uuid.UUID, Group] = field(init=False)
    groups_by_stage: dict[uuid.UUID, list[Group]] = field(init=False)

    def __post_init__(self) -> None:
        self.stage_by_id = {stage.id: stage for stage in self.stages}
        self.group_by_id = {group.id: group for group in self.groups}
        self.groups_by_stage = defaultdict(list)
        for group in self.groups:
            self.groups_by_stage[group.stage_id].append(group)

    def source_name(self, group: Group) -> str:
        """Cómo se nombra un cuadro como origen de posiciones: el de su fase si es el
        único de la fase ("1° de Fase regular"), o el suyo ("2° de Zona A")."""
        if len(self.groups_by_stage[group.stage_id]) == 1:
            return self.stage_by_id[group.stage_id].name
        return group.name

    def registration_of(self, slot: GroupSlot) -> uuid.UUID | None:
        """El equipo del cupo: el inscripto, o el que quedó en esa posición del cuadro de
        origen si ya terminó (E4.5)."""
        return slot.registration_id or self.resolved.get(slot.id)

    def slot_registrations(self, group: Group) -> dict[uuid.UUID, uuid.UUID | None]:
        return {slot.id: self.registration_of(slot) for slot in self.slots[group.id]}

    def slot_seeds(self, group: Group) -> dict[uuid.UUID, int]:
        return {slot.id: slot.seed for slot in self.slots[group.id]}

    def slot_label(self, slot: GroupSlot) -> str:
        registration = self.registration_of(slot)
        if registration is not None:
            return self.teams[registration].name
        assert slot.source_group_id is not None
        source = self.group_by_id[slot.source_group_id]
        return f"{slot.source_position}° de {self.source_name(source)}"

    def slot_labels(self, group: Group) -> dict[uuid.UUID, str]:
        return {slot.id: self.slot_label(slot) for slot in self.slots[group.id]}

    def slot_public(self, slot: GroupSlot) -> GroupSlotPublic:
        registration = self.registration_of(slot)
        team = self.teams[registration] if registration is not None else None
        return GroupSlotPublic(
            id=slot.id,
            group_id=slot.group_id,
            seed=slot.seed,
            registration_id=slot.registration_id,
            team=registration_team(team, self.brands) if team else None,
            source_group_id=slot.source_group_id,
            source_position=slot.source_position,
            label=self.slot_label(slot),
        )

    def group_public(self, group: Group) -> GroupPublic:
        return GroupPublic(
            id=group.id,
            stage_id=group.stage_id,
            name=group.name,
            order=group.order,
            format=group.format,
            legs=group.legs,
            best_of=group.best_of,
            reseeding=group.reseeding,
            third_place=group.third_place,
            slots=[self.slot_public(slot) for slot in self.slots[group.id]],
            has_fixture=group.id in self.with_fixture,
            created_at=group.created_at,
        )

    def stage_public(self, stage: Stage) -> StagePublic:
        return StagePublic(
            id=stage.id,
            tournament_id=stage.tournament_id,
            name=stage.name,
            order=stage.order,
            groups=[self.group_public(g) for g in self.groups_by_stage[stage.id]],
            created_at=stage.created_at,
        )

    def stages_public(self) -> list[StagePublic]:
        return [self.stage_public(stage) for stage in self.stages]


def load_format(session: Session, tournament: Tournament) -> TournamentFormat:
    stages = list(
        session.exec(
            select(Stage)
            .where(Stage.tournament_id == tournament.id)
            .order_by(col(Stage.order))
        ).all()
    )
    groups = list(
        session.exec(
            select(Group)
            .join(Stage, col(Stage.id) == col(Group.stage_id))
            .where(Stage.tournament_id == tournament.id)
            .order_by(col(Stage.order), col(Group.order))
        ).all()
    )
    slots: dict[uuid.UUID, list[GroupSlot]] = defaultdict(list)
    if groups:
        for slot in session.exec(
            select(GroupSlot)
            .where(col(GroupSlot.group_id).in_([group.id for group in groups]))
            .order_by(col(GroupSlot.seed))
        ).all():
            slots[slot.group_id].append(slot)
    teams = dict(
        session.exec(
            select(Registration.id, Team)
            .join(Team, col(Team.id) == col(Registration.team_id))
            .where(Registration.tournament_id == tournament.id)
        ).all()
    )
    return TournamentFormat(
        stages=stages,
        groups=groups,
        slots=slots,
        teams=teams,
        with_fixture=fixtures.groups_with_fixture(
            session, [group.id for group in groups]
        ),
        resolved=_resolve_positions(session, groups, slots),
        brands=team_brands(session, tournament.organization_id),
    )


def _finished_round_robin_groups(
    session: Session, groups: list[Group]
) -> set[uuid.UUID]:
    """Los cuadros todos contra todos con fixture y todos sus partidos terminados."""
    ids = [g.id for g in groups if g.format == GroupFormat.ROUND_ROBIN]
    if not ids:
        return set()
    rows = session.exec(
        select(
            Game.group_id,
            func.count(),
            func.count().filter(
                col(Game.status).in_([GameStatus.FINAL, GameStatus.CLOSED])
            ),
        )
        .where(col(Game.group_id).in_(ids))
        .group_by(col(Game.group_id))
    ).all()
    return {group_id for group_id, total, done in rows if total and total == done}


def _resolve_positions(
    session: Session,
    groups: list[Group],
    slots: dict[uuid.UUID, list[GroupSlot]],
) -> dict[uuid.UUID, uuid.UUID]:
    """E4.5: los cupos "posición N del cuadro X" cuyo cuadro de origen (todos contra
    todos) ya terminó, con el equipo que quedó en esa posición según su tabla guardada."""
    finished = _finished_round_robin_groups(session, groups)
    if not finished:
        return {}
    position_slot: dict[tuple[uuid.UUID, int], uuid.UUID] = {
        (row.group_id, row.position): row.slot_id
        for row in session.exec(
            select(StandingRow).where(col(StandingRow.group_id).in_(finished))
        ).all()
    }
    slot_by_id = {
        slot.id: slot for group_slots in slots.values() for slot in group_slots
    }
    resolved: dict[uuid.UUID, uuid.UUID] = {}

    def team(slot: GroupSlot, seen: frozenset[uuid.UUID]) -> uuid.UUID | None:
        if slot.registration_id is not None:
            return slot.registration_id
        if slot.id in seen or slot.source_group_id not in finished:
            return None
        assert slot.source_position is not None
        source_slot = position_slot.get((slot.source_group_id, slot.source_position))
        if source_slot is None or source_slot not in slot_by_id:
            return None
        return team(slot_by_id[source_slot], seen | {slot.id})

    for slot in slot_by_id.values():
        if slot.source_group_id is not None:
            registration = team(slot, frozenset())
            if registration is not None:
                resolved[slot.id] = registration
    return resolved


def _refresh(session: Session, tournament_id: uuid.UUID) -> None:
    """Rehace las proyecciones del torneo (`projections`): una fase o un cuadro de más
    o de menos cambia si terminó el torneo, y el orden, el de las fechas con premios.
    Los cupos no: solo se tocan sin fixture, y un cuadro sin fechas no tiene premios."""
    # Adentro: `projections` lee el formato del torneo de este módulo.
    from app.services import projections

    projections.refresh_tournament(session, tournament_id)


def list_stages(
    session: Session, organization: Organization, tournament_id: uuid.UUID
) -> list[StagePublic]:
    """Las fases del torneo en orden, con sus cuadros y cupos."""
    tournament = get_tournament(session, organization, tournament_id)
    return load_format(session, tournament).stages_public()


def stage_public(session: Session, stage: Stage) -> StagePublic:
    tournament = session.get(Tournament, stage.tournament_id)
    assert tournament
    return load_format(session, tournament).stage_public(stage)


def group_public(session: Session, group: Group) -> GroupPublic:
    stage = session.get(Stage, group.stage_id)
    assert stage
    tournament = session.get(Tournament, stage.tournament_id)
    assert tournament
    return load_format(session, tournament).group_public(group)


# --- Fases ---------------------------------------------------------------------------


def get_stage(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    stage_id: uuid.UUID,
) -> Stage:
    tournament = get_tournament(session, organization, tournament_id)
    stage = session.get(Stage, stage_id)
    if not stage or stage.tournament_id != tournament.id:
        raise NotFoundError(STAGE_NOT_FOUND)
    return stage


def _check_stage_name(
    session: Session,
    tournament_id: uuid.UUID,
    name: str,
    exclude_id: uuid.UUID | None = None,
) -> None:
    query = select(Stage.id).where(
        Stage.tournament_id == tournament_id,
        func.lower(Stage.name) == name.lower(),
    )
    if exclude_id:
        query = query.where(col(Stage.id) != exclude_id)
    if session.exec(query).first():
        raise ConflictError(f"Ya hay una fase {name} en el torneo")


def create_stage(
    session: Session, organization: Organization, tournament_id: uuid.UUID, name: str
) -> Stage:
    """Suma la fase al final del torneo."""
    tournament = get_tournament(session, organization, tournament_id)
    _check_stage_name(session, tournament.id, name)
    last = session.exec(
        select(func.max(Stage.order)).where(Stage.tournament_id == tournament.id)
    ).one()
    stage = Stage(tournament_id=tournament.id, name=name, order=(last or 0) + 1)
    session.add(stage)
    _refresh(session, tournament.id)
    session.commit()
    session.refresh(stage)
    return stage


def update_stage(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    stage_id: uuid.UUID,
    name: str,
) -> Stage:
    stage = get_stage(session, organization, tournament_id, stage_id)
    if name != stage.name:
        _check_stage_name(session, stage.tournament_id, name, exclude_id=stage.id)
    stage.name = name
    stage.updated_at = get_datetime_utc()
    session.add(stage)
    session.commit()
    session.refresh(stage)
    return stage


def _check_feeding_order(fmt: TournamentFormat, order: dict[uuid.UUID, int]) -> None:
    """Cada cuadro que toma posiciones de otro tiene que ser de una fase posterior."""
    for group in fmt.groups:
        for slot in fmt.slots[group.id]:
            if slot.source_group_id is None:
                continue
            source = fmt.group_by_id[slot.source_group_id]
            if order[source.stage_id] >= order[group.stage_id]:
                raise ConflictError(
                    f"{group.name} toma posiciones de {fmt.source_name(source)}: "
                    f"{fmt.stage_by_id[source.stage_id].name} tiene que jugarse antes "
                    f"que {fmt.stage_by_id[group.stage_id].name}"
                )


def reorder_stages(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    stage_ids: list[uuid.UUID],
) -> list[StagePublic]:
    """Las fases en el orden de `stage_ids`, que tiene que traerlas a todas."""
    tournament = get_tournament(session, organization, tournament_id)
    fmt = load_format(session, tournament)
    if len(stage_ids) != len(fmt.stages) or set(stage_ids) != set(fmt.stage_by_id):
        raise UnprocessableError("Mandá todas las fases del torneo, cada una una vez")
    order = {stage_id: index for index, stage_id in enumerate(stage_ids, start=1)}
    _check_feeding_order(fmt, order)
    for stage in fmt.stages:
        stage.order = order[stage.id]
        session.add(stage)
    _refresh(session, tournament.id)
    session.commit()
    return load_format(session, tournament).stages_public()


def _fed_groups(
    fmt: TournamentFormat, source_ids: set[uuid.UUID], outside: set[uuid.UUID]
) -> list[Group]:
    """Los cuadros de `outside` que toman posiciones de alguno de `source_ids`."""
    return [
        fmt.group_by_id[group_id]
        for group_id in outside
        if any(slot.source_group_id in source_ids for slot in fmt.slots[group_id])
    ]


def delete_stage(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    stage_id: uuid.UUID,
) -> Stage:
    """Borra la fase con sus cuadros y lo generado de ellos; renumera las demás."""
    stage = get_stage(session, organization, tournament_id, stage_id)
    tournament = session.get(Tournament, stage.tournament_id)
    assert tournament
    fmt = load_format(session, tournament)
    own = {group.id for group in fmt.groups_by_stage[stage.id]}
    fed = _fed_groups(fmt, own, set(fmt.group_by_id) - own)
    if fed:
        raise ConflictError(
            f"{fed[0].name} toma posiciones de {stage.name}. Sacá esos cupos antes de "
            "borrar la fase"
        )
    session.delete(stage)
    session.flush()
    for index, other in enumerate((s for s in fmt.stages if s.id != stage.id), start=1):
        other.order = index
        session.add(other)
    _refresh(session, tournament.id)
    session.commit()
    return stage


# --- Cuadros --------------------------------------------------------------------------


def get_group(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
) -> Group:
    tournament = get_tournament(session, organization, tournament_id)
    group = session.exec(
        select(Group)
        .join(Stage, col(Stage.id) == col(Group.stage_id))
        .where(Group.id == group_id, Stage.tournament_id == tournament.id)
    ).first()
    if not group:
        raise NotFoundError(GROUP_NOT_FOUND)
    return group


def _check_group_name(
    session: Session,
    stage: Stage,
    name: str,
    exclude_id: uuid.UUID | None = None,
) -> None:
    query = select(Group.id).where(
        Group.stage_id == stage.id, func.lower(Group.name) == name.lower()
    )
    if exclude_id:
        query = query.where(col(Group.id) != exclude_id)
    if session.exec(query).first():
        raise ConflictError(f"Ya hay un cuadro {name} en {stage.name}")


def _neutralize(group: Group) -> None:
    """Los campos que no aplican al formato vuelven a su valor neutro."""
    if group.format == GroupFormat.ROUND_ROBIN:
        group.best_of = 1
        group.reseeding = Reseeding.FIXED
        group.third_place = False
    else:
        group.legs = 1


def _check_third_place(group: Group, slot_count: int) -> None:
    if group.third_place and slot_count < THIRD_PLACE_MIN_SLOTS:
        raise UnprocessableError(
            f"{THIRD_PLACE_NEEDS}: {group.name} tiene {slot_count}"
        )


def create_group(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    stage_id: uuid.UUID,
    data: GroupCreate,
) -> Group:
    """Crea el cuadro en la fase, con los cupos que vengan (todo o nada)."""
    stage = get_stage(session, organization, tournament_id, stage_id)
    _check_group_name(session, stage, data.name)
    last = session.exec(
        select(func.max(Group.order)).where(Group.stage_id == stage.id)
    ).one()
    group = Group(
        stage_id=stage.id,
        name=data.name,
        order=(last or 0) + 1,
        format=data.format,
        legs=data.legs,
        best_of=data.best_of,
        reseeding=data.reseeding,
        third_place=data.third_place,
    )
    _neutralize(group)
    session.add(group)
    session.flush()
    count = _add_slots(session, organization, group, data.slots) if data.slots else 0
    _check_third_place(group, count)
    _refresh(session, stage.tournament_id)
    session.commit()
    session.refresh(group)
    return group


STRUCTURE = ("format", "legs", "best_of", "reseeding", "third_place")


def update_group(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    data: GroupUpdate,
) -> Group:
    group = get_group(session, organization, tournament_id, group_id)
    stage = session.get(Stage, group.stage_id)
    assert stage
    if data.name is not None and data.name != group.name:
        _check_group_name(session, stage, data.name, exclude_id=group.id)
        group.name = data.name
    before = {name: getattr(group, name) for name in STRUCTURE}
    for name in STRUCTURE:
        value = getattr(data, name)
        if value is not None:
            setattr(group, name, value)
    _neutralize(group)
    if any(getattr(group, name) != before[name] for name in STRUCTURE):
        fixtures.ensure_no_fixture(session, group)
        _check_third_place(group, _slot_count(session, group))
    group.updated_at = get_datetime_utc()
    session.add(group)
    _refresh(session, stage.tournament_id)
    session.commit()
    session.refresh(group)
    return group


def delete_group(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
) -> Group:
    """Borra el cuadro con sus cupos y lo generado (rondas, cruces y partidos)."""
    group = get_group(session, organization, tournament_id, group_id)
    fed = session.exec(
        select(Group.name)
        .join(GroupSlot, col(GroupSlot.group_id) == col(Group.id))
        .where(GroupSlot.source_group_id == group.id)
        .order_by(func.lower(Group.name))
    ).first()
    if fed:
        raise ConflictError(
            f"{fed} toma posiciones de {group.name}. Sacá esos cupos antes de borrar "
            "el cuadro"
        )
    session.delete(group)
    session.flush()
    _renumber_groups(session, group.stage_id)
    _refresh(session, tournament_id)
    session.commit()
    return group


def _stage_groups(session: Session, stage_id: uuid.UUID) -> list[Group]:
    return list(
        session.exec(
            select(Group).where(Group.stage_id == stage_id).order_by(col(Group.order))
        ).all()
    )


def _renumber_groups(session: Session, stage_id: uuid.UUID) -> None:
    for order, group in enumerate(_stage_groups(session, stage_id), start=1):
        group.order = order
        session.add(group)


def reorder_groups(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    stage_id: uuid.UUID,
    group_ids: list[uuid.UUID],
) -> Stage:
    """Los cuadros de la fase en el orden de `group_ids`, que tiene que traerlos a todos.

    Es solo el orden en que se muestran: se juegan en paralelo, así que no cambia nada de
    sus cupos ni de su fixture.
    """
    stage = get_stage(session, organization, tournament_id, stage_id)
    groups = {group.id: group for group in _stage_groups(session, stage.id)}
    if len(group_ids) != len(groups) or set(group_ids) != set(groups):
        raise UnprocessableError("Mandá todos los cuadros de la fase, cada uno una vez")
    for order, group_id in enumerate(group_ids, start=1):
        groups[group_id].order = order
        session.add(groups[group_id])
    _refresh(session, stage.tournament_id)
    session.commit()
    session.refresh(stage)
    return stage


# --- Cupos ---------------------------------------------------------------------------


def _slot_count(session: Session, group: Group) -> int:
    return session.exec(
        select(func.count())
        .select_from(GroupSlot)
        .where(GroupSlot.group_id == group.id)
    ).one()


def _add_slots(
    session: Session, organization: Organization, group: Group, data: SlotsCreate
) -> int:
    """Suma los cupos al final del cuadro (sin confirmar) y devuelve cuántos tiene."""
    stage = session.get(Stage, group.stage_id)
    assert stage
    tournament = session.get(Tournament, stage.tournament_id)
    assert tournament
    fmt = load_format(session, tournament)
    current = fmt.slots[group.id]

    new_slots: list[GroupSlot]
    if data.registration_ids is not None:
        registrations = [
            get_registration(session, organization, reg_id, tournament_id=tournament.id)
            for reg_id in dict.fromkeys(data.registration_ids)
        ]
        # En la misma fase (este cuadro y los paralelos), cada equipo juega en un cupo.
        taken = {
            slot.registration_id: other
            for other in fmt.groups_by_stage[stage.id]
            for slot in fmt.slots[other.id]
            if slot.registration_id is not None
        }
        for registration in registrations:
            if registration.id in taken:
                team = fmt.teams[registration.id]
                other = taken[registration.id]
                raise ConflictError(
                    f"{team.name} ya tiene un cupo en {other.name}"
                    if other.id == group.id
                    else f"{team.name} ya juega {other.name}, en la misma fase"
                )
        new_slots = [
            GroupSlot(group_id=group.id, seed=0, registration_id=registration.id)
            for registration in registrations
        ]
    else:
        assert data.source_group_id is not None
        assert data.from_position is not None and data.to_position is not None
        source = fmt.group_by_id.get(data.source_group_id)
        if source is None:
            raise NotFoundError(GROUP_NOT_FOUND)
        source_stage = fmt.stage_by_id[source.stage_id]
        if source_stage.order >= stage.order:
            raise UnprocessableError(
                "Un cupo solo puede tomar posiciones de un cuadro de una fase anterior"
            )
        name = fmt.source_name(source)
        available = len(fmt.slots[source.id])
        if data.to_position > available:
            raise UnprocessableError(
                f"{name} tiene {available} cupos: no hay posición {data.to_position}"
                if available != 1
                else f"{name} tiene 1 cupo: no hay posición {data.to_position}"
            )
        used = {
            slot.source_position: fmt.group_by_id[slot.group_id]
            for slots in fmt.slots.values()
            for slot in slots
            if slot.source_group_id == source.id
        }
        positions = range(data.from_position, data.to_position + 1)
        for position in positions:
            if position in used:
                raise ConflictError(
                    f"La posición {position} de {name} ya es un cupo de "
                    f"{used[position].name}"
                )
        new_slots = [
            GroupSlot(
                group_id=group.id,
                seed=0,
                source_group_id=source.id,
                source_position=position,
            )
            for position in positions
        ]

    total = len(current) + len(new_slots)
    if total > MAX_SLOTS:
        raise UnprocessableError(f"Un cuadro puede tener hasta {MAX_SLOTS} cupos")
    for seed, slot in enumerate(new_slots, start=len(current) + 1):
        slot.seed = seed
    session.add_all(new_slots)
    session.flush()
    return total


def add_slots(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    data: SlotsCreate,
) -> Group:
    """Suma cupos al final del cuadro: equipos inscriptos o posiciones de otro cuadro."""
    group = get_group(session, organization, tournament_id, group_id)
    fixtures.ensure_no_fixture(session, group)
    _add_slots(session, organization, group, data)
    session.commit()
    return group


def _group_slots(session: Session, group: Group) -> list[GroupSlot]:
    return list(
        session.exec(
            select(GroupSlot)
            .where(GroupSlot.group_id == group.id)
            .order_by(col(GroupSlot.seed))
        ).all()
    )


def reorder_slots(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    slot_ids: list[uuid.UUID],
) -> Group:
    """Los cupos en el orden de `slot_ids` (el primero es el cupo 1)."""
    group = get_group(session, organization, tournament_id, group_id)
    fixtures.ensure_no_fixture(session, group)
    slots = {slot.id: slot for slot in _group_slots(session, group)}
    if len(slot_ids) != len(slots) or set(slot_ids) != set(slots):
        raise UnprocessableError("Mandá todos los cupos del cuadro, cada uno una vez")
    for seed, slot_id in enumerate(slot_ids, start=1):
        slots[slot_id].seed = seed
        session.add(slots[slot_id])
    session.commit()
    return group


def delete_slot(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    group_id: uuid.UUID,
    slot_id: uuid.UUID,
) -> Group:
    """Saca el cupo y renumera los que siguen."""
    group = get_group(session, organization, tournament_id, group_id)
    slots = _group_slots(session, group)
    slot = next((s for s in slots if s.id == slot_id), None)
    if slot is None:
        raise NotFoundError(SLOT_NOT_FOUND)
    fixtures.ensure_no_fixture(session, group)
    remaining = len(slots) - 1
    if group.third_place and remaining < THIRD_PLACE_MIN_SLOTS:
        raise ConflictError(
            f"{group.name} juega el partido por el tercer puesto, que necesita al "
            f"menos {THIRD_PLACE_MIN_SLOTS} cupos. Sacalo antes de dejarlo con "
            f"{remaining}"
        )
    # Con un cupo menos, el cuadro tiene una posición menos para alimentar a otro.
    fed = session.exec(
        select(Group.name, GroupSlot.source_position)
        .join(Group, col(Group.id) == col(GroupSlot.group_id))
        .where(
            GroupSlot.source_group_id == group.id,
            col(GroupSlot.source_position) > remaining,
        )
        .order_by(col(GroupSlot.source_position).desc())
    ).first()
    if fed:
        fed_name, position = fed
        raise ConflictError(
            f"{fed_name} toma la posición {position} de {group.name}: con un cupo "
            "menos, no la tendría"
        )
    session.delete(slot)
    session.flush()
    for seed, other in enumerate((s for s in slots if s.id != slot.id), start=1):
        other.seed = seed
        session.add(other)
    session.commit()
    return group
