"""Categorías de ranking (ADR 0014): el catálogo de la plataforma que junta las
categorías equivalentes de distintas organizaciones, por ejemplo Maxi +35 masculino."""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Self

from pydantic import field_validator, model_validator
from sqlalchemy import String, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc
from app.models.competition import MAX_AGE, CategoryGender, clean_name

MIXED_NOT_RANKED = (
    "Las categorías de ranking son masculinas o femeninas: las mixtas no rankean"
)


class RankingCategory(SQLModel, table=True):
    """Una categoría del catálogo de la plataforma. Libre no tiene edad mínima."""

    __tablename__ = "ranking_category"
    __table_args__ = (
        UniqueConstraint("gender", "name", name="uq_ranking_category_name"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(max_length=100)
    # Solo masculino o femenino: las categorías mixtas no rankean.
    gender: CategoryGender = Field(sa_type=String(20))
    min_age: int | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)


class RankingCategoryCreate(SQLModel):
    name: str = Field(min_length=1, max_length=100)
    gender: CategoryGender
    min_age: int | None = Field(default=None, ge=1, le=MAX_AGE)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str | None:
        return clean_name(value)

    @model_validator(mode="after")
    def _not_mixed(self) -> Self:
        if self.gender == CategoryGender.MIXED:
            raise ValueError(MIXED_NOT_RANKED)
        return self


class RankingCategoryUpdate(SQLModel):
    """Solo cambia lo que se manda. La edad mínima se borra mandándola en null."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    gender: CategoryGender | None = None
    min_age: int | None = Field(default=None, ge=1, le=MAX_AGE)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return clean_name(value)

    @model_validator(mode="after")
    def _not_mixed(self) -> Self:
        if self.gender == CategoryGender.MIXED:
            raise ValueError(MIXED_NOT_RANKED)
        return self


class RankingCategoryPublic(SQLModel):
    id: uuid.UUID
    name: str
    gender: CategoryGender
    min_age: int | None


class RankingCategoriesPublic(SQLModel):
    data: list[RankingCategoryPublic]


# --- Ranking (E13.3) ------------------------------------------------------------------


class RankingZone(StrEnum):
    """Dónde se compara: la ciudad de la organización o su provincia."""

    CITY = "city"
    PROVINCE = "province"


class RankingZonePublic(SQLModel):
    kind: RankingZone
    # El código de Georef (ADR 0014): la localidad o la provincia.
    code: str
    name: str
    # La provincia de la ciudad (vacía para una provincia).
    province_name: str | None = None


class RankingCategoryLabel(RankingCategoryPublic):
    # "Maxi +35 masculino": el nombre con la rama, como se muestra.
    label: str


class RankingEntryPublic(SQLModel):
    position: int
    person_id: uuid.UUID
    name: str
    # El link propio del perfil de carrera (`/j/<link>`, E13.2); sin link (todavía no
    # se asignó), la página no enlaza.
    profile_link: str | None = None
    games: int
    # La valoración promedio, con un decimal.
    efficiency_average: float
    # Dónde jugó su último partido dentro de la ventana.
    organization_name: str
    organization_slug: str
    team_name: str


class RankingPublic(SQLModel):
    ranking_category: RankingCategoryLabel
    zone: RankingZonePublic
    # Cuentan los partidos desde `since` (incluido) hasta `as_of`, la fecha de hoy.
    since: date
    as_of: date
    min_games: int
    entries: list[RankingEntryPublic]


class RankingOptionCategory(RankingCategoryLabel):
    """Una categoría de ranking con partidos que cuentan, y dónde los hay."""

    cities: list[RankingZonePublic]
    provinces: list[RankingZonePublic]


class RankingOptionsPublic(SQLModel):
    """Lo que hay para elegir en la página del ranking: solo lo que tiene partidos que
    cuentan en la ventana (puede que nadie llegue todavía al mínimo)."""

    categories: list[RankingOptionCategory]
    min_games: int


class PersonRankingPlace(SQLModel):
    """El lugar de una persona en un ranking: "2° en Villa María · Maxi +35
    masculino"."""

    ranking_category: RankingCategoryLabel
    zone: RankingZonePublic
    position: int
    # Cuántos aparecen en ese ranking.
    total: int
    games: int
    efficiency_average: float


class PersonRankingPublic(SQLModel):
    person_id: uuid.UUID
    # Por categoría de ranking: primero la ciudad y después la provincia.
    places: list[PersonRankingPlace]
