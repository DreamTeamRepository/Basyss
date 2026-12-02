"""Tabla de posiciones guardada (E4.3): una proyección de los partidos terminados de un
cuadro todos contra todos. Se reescribe entera en la misma transacción que cada resultado
y se puede reconstruir desde cero; nunca se edita a mano (ADR 0002)."""

import uuid
from datetime import datetime

from sqlalchemy import String, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.domain.standings import Criterion
from app.models.common import get_datetime_utc
from app.models.teams import RegistrationTeam


class StandingRow(SQLModel, table=True):
    __tablename__ = "standing_row"
    __table_args__ = (
        UniqueConstraint("group_id", "slot_id", name="uq_standing_row_slot"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    group_id: uuid.UUID = Field(
        foreign_key="stage_group.id", nullable=False, ondelete="CASCADE", index=True
    )
    slot_id: uuid.UUID = Field(
        foreign_key="group_slot.id", nullable=False, ondelete="CASCADE"
    )
    position: int
    played: int = 0
    won: int = 0
    lost: int = 0
    points_for: int = 0
    points_against: int = 0
    points: int = 0
    # El criterio del Apéndice D que definió la posición (`Criterion`, E4.4).
    criterion: Criterion = Field(default=Criterion.POINTS, sa_type=String(30))
    # La versión del cálculo que la generó (`STANDINGS_VERSION`).
    version: int
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class StandingRowPublic(SQLModel):
    position: int
    slot_id: uuid.UUID
    # El nombre del equipo, o "1° de Fase regular" si el cupo todavía no tiene equipo.
    label: str
    team: RegistrationTeam | None
    played: int
    won: int
    lost: int
    points_for: int
    points_against: int
    diff: int
    points: int
    criterion: Criterion
    # Cómo se lee el criterio: "Diferencia entre los empatados".
    criterion_name: str


class StandingsPublic(SQLModel):
    group_id: uuid.UUID
    rows: list[StandingRowPublic]
