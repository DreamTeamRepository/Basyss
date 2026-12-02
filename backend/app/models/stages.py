"""Fases de un torneo, sus cuadros y los cupos de cada cuadro (ADR 0008).

Una fase tiene uno o más cuadros que se juegan en paralelo. Un cuadro es todos contra
todos o de eliminación, y sus cupos son equipos inscriptos o posiciones de un cuadro de
una fase anterior ("1° de Fase regular"), que se resuelven en la etapa 4.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import model_validator
from sqlalchemy import CheckConstraint, String, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.domain.knockout import BEST_OF_MESSAGE, BEST_OF_OPTIONS, Reseeding
from app.models.common import get_datetime_utc
from app.models.competition import NamedInput
from app.models.teams import RegistrationTeam

# Cotas de los atajos: más que suficiente para un torneo amateur.
MAX_SLOTS = 64
MAX_BEST_OF = max(BEST_OF_OPTIONS)
# El chequeo de la base para `best_of`: "best_of IN (1, 3, 5, 7)".
BEST_OF_CHECK = f"best_of IN ({', '.join(map(str, BEST_OF_OPTIONS))})"


class GroupFormat(StrEnum):
    """El formato de un cuadro."""

    ROUND_ROBIN = "round_robin"
    KNOCKOUT = "knockout"


# --- Tablas ---------------------------------------------------------------------


class Stage(SQLModel, table=True):
    """Una fase de un torneo. Las fases se juegan en orden (`order`, de 1 en adelante)."""

    __table_args__ = (UniqueConstraint("tournament_id", "name", name="uq_stage_name"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tournament_id: uuid.UUID = Field(
        foreign_key="tournament.id", nullable=False, ondelete="CASCADE", index=True
    )
    name: str = Field(max_length=100)
    order: int
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class Group(SQLModel, table=True):
    """Un cuadro de una fase. Los campos que no aplican a su formato quedan en su valor
    neutro: `legs` 1 en eliminación; `best_of` 1, `reseeding` fijo y sin tercer puesto en
    todos contra todos. Los cuadros de una fase se muestran en orden (`order`, de 1 en
    adelante)."""

    # "group" es palabra reservada de SQL: la tabla va en plural.
    __tablename__ = "stage_group"
    __table_args__ = (
        UniqueConstraint("stage_id", "name", name="uq_group_name"),
        # Se chequea al confirmar: así se pueden reordenar los cuadros de una fase.
        UniqueConstraint(
            "stage_id",
            "order",
            name="uq_group_order",
            deferrable=True,
            initially="DEFERRED",
        ),
        CheckConstraint("legs IN (1, 2)", name="ck_group_legs"),
        CheckConstraint(BEST_OF_CHECK, name="ck_group_best_of"),
        CheckConstraint('"order" >= 1', name="ck_group_order"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    stage_id: uuid.UUID = Field(
        foreign_key="stage.id", nullable=False, ondelete="CASCADE", index=True
    )
    name: str = Field(max_length=100)
    order: int
    format: GroupFormat = Field(sa_type=String(20))
    # Todos contra todos: a una o dos ruedas.
    legs: int = 1
    # Eliminación: cada cruce a 1, 3, 5 o 7 partidos (la misma serie en toda la llave),
    # con su reacomodo y el partido por el tercer puesto opcional.
    best_of: int = 1
    reseeding: Reseeding = Field(default=Reseeding.FIXED, sa_type=String(20))
    third_place: bool = False
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class GroupSlot(SQLModel, table=True):
    """Un cupo de un cuadro: o bien un equipo inscripto (`registration_id`), o bien la
    posición N de un cuadro de una fase anterior (`source_group_id` + `source_position`).

    Los cupos se numeran de 1 a n (`seed`) sin huecos. La misma posición de un cuadro no
    alimenta dos cupos.
    """

    __tablename__ = "group_slot"
    __table_args__ = (
        # Se chequea al confirmar: así se pueden reordenar los cupos de un cuadro.
        UniqueConstraint(
            "group_id",
            "seed",
            name="uq_group_slot_seed",
            deferrable=True,
            initially="DEFERRED",
        ),
        UniqueConstraint("group_id", "registration_id", name="uq_group_slot_team"),
        UniqueConstraint(
            "source_group_id", "source_position", name="uq_group_slot_source"
        ),
        CheckConstraint(
            "(registration_id IS NOT NULL AND source_group_id IS NULL"
            " AND source_position IS NULL)"
            " OR (registration_id IS NULL AND source_group_id IS NOT NULL"
            " AND source_position IS NOT NULL)",
            name="ck_group_slot_kind",
        ),
        CheckConstraint("seed >= 1", name="ck_group_slot_seed"),
        CheckConstraint("source_position >= 1", name="ck_group_slot_position"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    group_id: uuid.UUID = Field(
        foreign_key="stage_group.id", nullable=False, ondelete="CASCADE", index=True
    )
    seed: int
    # No se da de baja una inscripción que ocupa un cupo, ni se borra un cuadro del que
    # otro toma posiciones (409 en los servicios). La cascada es para borrar el torneo
    # entero: Postgres chequea cada clave antes de terminar las cascadas paralelas.
    registration_id: uuid.UUID | None = Field(
        default=None, foreign_key="registration.id", ondelete="CASCADE", index=True
    )
    source_group_id: uuid.UUID | None = Field(
        default=None, foreign_key="stage_group.id", ondelete="CASCADE", index=True
    )
    source_position: int | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)


# --- Esquemas de la API -----------------------------------------------------------


class StageCreate(NamedInput):
    name: str = Field(min_length=1, max_length=100)


class StageUpdate(NamedInput):
    name: str = Field(min_length=1, max_length=100)


class StageOrder(SQLModel):
    """Todas las fases del torneo, en el orden nuevo."""

    stage_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


class GroupOrder(SQLModel):
    """Todos los cuadros de la fase, en el orden nuevo."""

    group_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


class SlotsCreate(SQLModel):
    """Cupos para sumar al final de un cuadro, de una de dos formas:

    - `registration_ids`: equipos inscriptos, en ese orden (por ejemplo, todos).
    - `source_group_id` + `from_position` + `to_position`: las posiciones de un cuadro de
      una fase anterior (Copa de Oro: 1 a 4 de Fase regular). Una sola: desde = hasta.
    """

    registration_ids: list[uuid.UUID] | None = Field(
        default=None, min_length=1, max_length=MAX_SLOTS
    )
    source_group_id: uuid.UUID | None = None
    from_position: int | None = Field(default=None, ge=1, le=MAX_SLOTS)
    to_position: int | None = Field(default=None, ge=1, le=MAX_SLOTS)

    @model_validator(mode="after")
    def _one_kind(self) -> Self:
        by_position = (self.source_group_id, self.from_position, self.to_position)
        if self.registration_ids is not None:
            if any(value is not None for value in by_position):
                raise ValueError(
                    "Elegí equipos inscriptos o posiciones de otro cuadro, no las dos cosas"
                )
            return self
        if any(value is None for value in by_position):
            raise ValueError(
                "Elegí los equipos inscriptos o el cuadro y las posiciones (desde y hasta)"
            )
        assert self.from_position is not None and self.to_position is not None
        if self.to_position < self.from_position:
            raise ValueError("La posición final no puede ser anterior a la inicial")
        return self


class GroupOptions(SQLModel):
    """El formato de un cuadro y sus opciones."""

    @model_validator(mode="after")
    def _best_of_options(self) -> Self:
        best_of = getattr(self, "best_of", None)
        if best_of is not None and best_of not in BEST_OF_OPTIONS:
            raise ValueError(BEST_OF_MESSAGE)
        return self


class GroupCreate(NamedInput, GroupOptions):
    name: str = Field(min_length=1, max_length=100)
    format: GroupFormat
    legs: int = Field(default=1, ge=1, le=2)
    best_of: int = Field(default=1, ge=1, le=MAX_BEST_OF)
    reseeding: Reseeding = Reseeding.FIXED
    third_place: bool = False
    # Los cupos con los que nace el cuadro (por ejemplo, todos los inscriptos). Sin
    # cupos, se suman después.
    slots: SlotsCreate | None = None


class GroupUpdate(NamedInput, GroupOptions):
    """Solo cambia lo que se manda; un null no cambia nada."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    format: GroupFormat | None = None
    legs: int | None = Field(default=None, ge=1, le=2)
    best_of: int | None = Field(default=None, ge=1, le=MAX_BEST_OF)
    reseeding: Reseeding | None = None
    third_place: bool | None = None


class SlotOrder(SQLModel):
    """Todos los cupos del cuadro, en el orden nuevo (el primero es el cupo 1)."""

    slot_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_SLOTS)


class GroupSlotPublic(SQLModel):
    id: uuid.UUID
    group_id: uuid.UUID
    seed: int
    registration_id: uuid.UUID | None
    # El equipo, si el cupo es directo.
    team: RegistrationTeam | None
    source_group_id: uuid.UUID | None
    source_position: int | None
    # Cómo se muestra: el nombre del equipo, o "1° de Fase regular".
    label: str


class GroupPublic(SQLModel):
    id: uuid.UUID
    stage_id: uuid.UUID
    name: str
    # Su lugar entre los cuadros de la fase, de 1 en adelante.
    order: int
    format: GroupFormat
    legs: int
    best_of: int
    reseeding: Reseeding
    third_place: bool
    slots: list[GroupSlotPublic]
    # Si ya tiene rondas o partidos generados: entonces no se cambia su estructura.
    has_fixture: bool
    created_at: datetime


class StagePublic(SQLModel):
    id: uuid.UUID
    tournament_id: uuid.UUID
    name: str
    order: int
    # Los cuadros de la fase, que se juegan en paralelo.
    groups: list[GroupPublic]
    created_at: datetime


class StagesPublic(SQLModel):
    data: list[StagePublic]
    count: int
