"""Torneos de una organización, con su reglamento (ADR 0008)."""

import uuid
from datetime import datetime
from typing import Any, Self

from pydantic import model_validator
from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.domain.ruleset import Ruleset, RulesetOverrides, effective_ruleset
from app.models.common import get_datetime_utc
from app.models.competition import CategoryGender, NamedInput

# --- Tablas ---------------------------------------------------------------------


class Tournament(SQLModel, table=True):
    """Una competencia de una organización dentro de una temporada, para una categoría."""

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "season_id",
            "category_id",
            "name",
            name="uq_tournament_name",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    # Sin borrado en cascada: no se borra una temporada ni una categoría con torneos.
    season_id: uuid.UUID = Field(foreign_key="season.id", nullable=False, index=True)
    category_id: uuid.UUID = Field(
        foreign_key="category.id", nullable=False, index=True
    )
    name: str = Field(max_length=100)
    # Solo lo que difiere de FIBA (app/domain/ruleset.py). Vacío: el reglamento FIBA.
    ruleset: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    # El sponsor (E11.3): uno por torneo, con nombre y, si tiene, logo en el
    # almacenamiento de archivos (app/core/storage.py). Sin nombre, no hay sponsor.
    sponsor_name: str | None = Field(default=None, max_length=100)
    sponsor_logo_key: str | None = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


# --- Esquemas de la API -----------------------------------------------------------


class TournamentCreate(NamedInput):
    name: str = Field(min_length=1, max_length=100)
    season_id: uuid.UUID
    category_id: uuid.UUID
    # Solo lo que el torneo cambia de FIBA; sin nada, juega con el reglamento FIBA.
    ruleset: RulesetOverrides = Field(default_factory=RulesetOverrides)

    @model_validator(mode="after")
    def _valid_ruleset(self) -> Self:
        effective_ruleset(self.ruleset.model_dump(exclude_none=True))
        return self


class TournamentUpdate(NamedInput):
    """Solo cambia lo que se manda. En el reglamento, solo las reglas que se mandan: en
    null o con el valor de FIBA, la regla vuelve a ser la de FIBA."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    season_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    ruleset: RulesetOverrides | None = None


class SponsorUpdate(NamedInput):
    name: str = Field(min_length=1, max_length=100)


class SponsorPublic(SQLModel):
    """El sponsor de un torneo. Sin logo, `logo_url` en null."""

    name: str
    logo_url: str | None


class TournamentSeason(SQLModel):
    id: uuid.UUID
    name: str


class TournamentCategory(SQLModel):
    id: uuid.UUID
    name: str
    gender: CategoryGender


class TournamentPublic(SQLModel):
    id: uuid.UUID
    name: str
    season: TournamentSeason
    category: TournamentCategory
    # Lo que el torneo cambia de FIBA (lo demás, en null).
    ruleset: RulesetOverrides
    created_at: datetime


class TournamentsPublic(SQLModel):
    data: list[TournamentPublic]
    count: int


class TournamentDetail(TournamentPublic):
    # El reglamento con el que se juega: FIBA más los cambios del torneo.
    effective_ruleset: Ruleset
    # El de FIBA, para mostrar contra qué se compara cada regla.
    fiba_ruleset: Ruleset
    # Las reglas que difieren de FIBA, en el orden del reglamento.
    differs_from_fiba: list[str]
