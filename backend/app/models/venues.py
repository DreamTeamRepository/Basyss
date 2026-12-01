"""Sedes: las canchas donde una organización programa partidos, con su dirección."""

import uuid
from datetime import datetime

from pydantic import field_validator
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc


def _clean(value: str | None) -> str | None:
    """Sin espacios de más; un texto vacío es lo mismo que no indicarlo."""
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned or None


def _required(value: str) -> str:
    cleaned = _clean(value)
    if not cleaned:
        raise ValueError("Este dato es obligatorio")
    return cleaned


def _maps_url(value: str | None) -> str | None:
    cleaned = _clean(value)
    if cleaned and not cleaned.lower().startswith(("https://", "http://")):
        raise ValueError("El link del mapa tiene que empezar con https://")
    return cleaned


# --- Tablas ---------------------------------------------------------------------


class Venue(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_venue_name"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    name: str = Field(max_length=100)
    # Calle y número (o lo que la ubique: "Ruta 158 km 3").
    address: str = Field(max_length=200)
    city: str = Field(max_length=100)
    province: str = Field(max_length=100)
    maps_url: str | None = Field(default=None, max_length=500)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


# --- Esquemas de la API -----------------------------------------------------------


class VenueCreate(SQLModel):
    name: str = Field(max_length=100)
    address: str = Field(max_length=200)
    city: str = Field(max_length=100)
    province: str = Field(max_length=100)
    maps_url: str | None = Field(default=None, max_length=500)

    @field_validator("name", "address", "city", "province")
    @classmethod
    def _required_text(cls, value: str) -> str:
        return _required(value)

    @field_validator("maps_url")
    @classmethod
    def _valid_maps_url(cls, value: str | None) -> str | None:
        return _maps_url(value)


class VenueUpdate(SQLModel):
    name: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    province: str | None = Field(default=None, max_length=100)
    # null borra el link.
    maps_url: str | None = Field(default=None, max_length=500)

    @field_validator("name", "address", "city", "province")
    @classmethod
    def _required_if_present(cls, value: str | None) -> str | None:
        # Se puede omitir, pero no dejar vacío.
        return None if value is None else _required(value)

    @field_validator("maps_url")
    @classmethod
    def _valid_maps_url(cls, value: str | None) -> str | None:
        return _maps_url(value)


class VenuePublic(SQLModel):
    id: uuid.UUID
    name: str
    address: str
    city: str
    province: str
    maps_url: str | None
    created_at: datetime


class VenuesPublic(SQLModel):
    data: list[VenuePublic]
    count: int
