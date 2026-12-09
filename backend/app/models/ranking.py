"""Categorías de ranking (ADR 0014): el catálogo de la plataforma que junta las
categorías equivalentes de distintas organizaciones, por ejemplo Maxi +35 masculino."""

import uuid
from datetime import datetime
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
