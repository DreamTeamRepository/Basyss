"""Premios guardados de cada torneo (#262, ADR 0013): una proyección de las planillas y
los resultados, como la tabla de posiciones y las estadísticas (ADR 0002). Se reescribe
entera para el torneo en la misma transacción que cambia uno de sus partidos
(`app/services/projections.refresh_tournament`) y se puede reconstruir desde cero
(`python -m app.rebuild_standings`); nunca se edita a mano.

Las personas van por `org_person_id` (como `PlayerTournamentStats`): una fusión de
personas mueve la persona en la organización a la que queda y lo guardado sigue valiendo.
Los nombres (de la fecha, el cuadro, la fase, la persona o el equipo) no se guardan: se
leen al mostrar, así que cambiarlos no pide rehacer nada.
"""

import uuid
from datetime import datetime

from sqlmodel import Field, SQLModel

from app.models.box_scores import BoxScoreStats
from app.models.common import get_datetime_utc


class AwardTournament(SQLModel, table=True):
    """Que el torneo tiene sus premios guardados, y si terminó (E12.7). Sin esta fila,
    los logros se muestran sin premios."""

    __tablename__ = "award_tournament"

    tournament_id: uuid.UUID = Field(
        foreign_key="tournament.id", primary_key=True, ondelete="CASCADE"
    )
    finished: bool = False
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class AwardGame(SQLModel, table=True):
    """Un partido terminado del torneo como lo muestra el fixture (los lados ya
    resueltos, también en eliminación) y su MVP, si tiene planilla."""

    __tablename__ = "award_game"

    game_id: uuid.UUID = Field(
        foreign_key="game.id", primary_key=True, ondelete="CASCADE"
    )
    tournament_id: uuid.UUID = Field(
        foreign_key="tournament.id", nullable=False, ondelete="CASCADE", index=True
    )
    home_registration_id: uuid.UUID | None = Field(
        default=None, foreign_key="registration.id", ondelete="SET NULL"
    )
    home_label: str
    away_registration_id: uuid.UUID | None = Field(
        default=None, foreign_key="registration.id", ondelete="SET NULL"
    )
    away_label: str
    mvp_org_person_id: uuid.UUID | None = Field(
        default=None, foreign_key="org_person.id", ondelete="SET NULL", index=True
    )


class AwardRound(SQLModel, table=True):
    """Una fecha (o ronda) completa con premios: su lugar en el torneo y el partido más
    parejo (para la placa de la fecha, E12.5)."""

    __tablename__ = "award_round"

    round_id: uuid.UUID = Field(
        foreign_key="round.id", primary_key=True, ondelete="CASCADE"
    )
    tournament_id: uuid.UUID = Field(
        foreign_key="tournament.id", nullable=False, ondelete="CASCADE", index=True
    )
    group_id: uuid.UUID = Field(
        foreign_key="stage_group.id", nullable=False, ondelete="CASCADE"
    )
    # El orden de las fechas en el torneo (fase, cuadro y fecha), desde 0.
    position: int
    closest_game_id: uuid.UUID | None = Field(
        default=None, foreign_key="game.id", ondelete="SET NULL"
    )


class AwardRoundPlayer(BoxScoreStats, table=True):
    """Un jugador del equipo ideal de la fecha, con su mejor partido de la fecha y su
    línea de ese partido. `position` 1 es el MVP de la fecha."""

    __tablename__ = "award_round_player"

    round_id: uuid.UUID = Field(
        foreign_key="award_round.round_id", primary_key=True, ondelete="CASCADE"
    )
    position: int = Field(primary_key=True)
    tournament_id: uuid.UUID = Field(
        foreign_key="tournament.id", nullable=False, ondelete="CASCADE", index=True
    )
    org_person_id: uuid.UUID = Field(
        foreign_key="org_person.id", nullable=False, ondelete="CASCADE", index=True
    )
    registration_id: uuid.UUID = Field(
        foreign_key="registration.id", nullable=False, ondelete="CASCADE"
    )
    game_id: uuid.UUID = Field(
        foreign_key="game.id", nullable=False, ondelete="CASCADE"
    )
