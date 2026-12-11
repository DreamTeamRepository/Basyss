"""MVP del público (E12.6): la votación de un partido y sus votos.

Las reglas están en `app/domain/public_mvp.py` y el servicio en
`app/services/public_mvp.py`. Los votos son la fuente de verdad del premio: el ganador
no se guarda, se calcula al leer (y el logro sale de ahí, ADR 0002).

Privacidad: de quien vota no se guarda nada personal. La huella del dispositivo y la de
la conexión son HMAC con la clave del servidor y la votación como sal: no se puede
volver a la IP ni al identificador, ni cruzar dos votaciones.
"""

import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import Index, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc

# --- Tablas ---------------------------------------------------------------------


class PublicMvpPoll(SQLModel, table=True):
    """La votación de un partido: se abre la primera vez que se la mira con el partido
    terminado y con planilla, y cierra en `closes_at`."""

    __tablename__ = "public_mvp_poll"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    game_id: uuid.UUID = Field(
        foreign_key="game.id", nullable=False, ondelete="CASCADE", unique=True
    )
    opened_at: datetime = Field(default_factory=get_datetime_utc)
    closes_at: datetime


class PublicMvpVote(SQLModel, table=True):
    """Un voto: a quién y las huellas (nunca la IP ni el identificador en claro)."""

    __tablename__ = "public_mvp_vote"
    __table_args__ = (
        UniqueConstraint("poll_id", "device_hash", name="uq_public_mvp_vote_device"),
        Index("ix_public_mvp_vote_poll_ip", "poll_id", "ip_hash"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    poll_id: uuid.UUID = Field(
        foreign_key="public_mvp_poll.id", nullable=False, ondelete="CASCADE"
    )
    # La persona votada (una fusión de personas mueve sus votos).
    person_id: uuid.UUID = Field(
        foreign_key="person.id", nullable=False, ondelete="CASCADE", index=True
    )
    # HMAC del identificador del dispositivo y su user-agent.
    device_hash: str = Field(max_length=64)
    # HMAC de la IP.
    ip_hash: str = Field(max_length=64)
    created_at: datetime = Field(default_factory=get_datetime_utc)


# --- API pública ---------------------------------------------------------------------


class PublicMvpPlayer(SQLModel):
    """Un jugador que se puede votar: su línea del partido y, con la votación cerrada,
    sus votos."""

    person_id: uuid.UUID
    first_name: str
    # Un menor va con la inicial del apellido.
    last_name: str
    is_minor: bool = False
    # Ocultó su perfil de carrera (E13.4): se lo puede votar, pero no tiene placa.
    profile_hidden: bool = False
    jersey_number: int | None
    side: Literal["home", "away"]
    team_name: str
    points: int
    rebounds: int
    assists: int
    efficiency: int
    # Oculto (null) hasta el cierre.
    votes: int | None = None


class PublicMvpPollPublic(SQLModel):
    game_id: uuid.UUID
    status: Literal["open", "closed"]
    closes_at: datetime
    # Los cinco de mayor valoración y los demás que jugaron ("otro").
    candidates: list[PublicMvpPlayer]
    others: list[PublicMvpPlayer]
    # A quién votó este dispositivo (si mandó su identificador).
    voted_person_id: uuid.UUID | None = None
    # Con la votación cerrada: el total y el ganador (null si nadie votó).
    total_votes: int | None = None
    winner: PublicMvpPlayer | None = None


class PublicMvpVoteCreate(SQLModel):
    person_id: uuid.UUID
    # Un identificador al azar que el celular genera una vez y guarda.
    device_id: uuid.UUID


class PublicMvpCloseUpdate(SQLModel):
    """Solo en desarrollo (`/private`): mueve el cierre, para probar el resultado."""

    closes_at: datetime | None = None
