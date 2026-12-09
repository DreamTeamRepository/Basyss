"""Temporadas y categorías de una organización (ADR 0008)."""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Self

from pydantic import field_validator, model_validator
from sqlalchemy import String, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.common import get_datetime_utc

MAX_AGE = 99


class CategoryGender(StrEnum):
    """La rama de una categoría."""

    MALE = "male"
    FEMALE = "female"
    MIXED = "mixed"


def clean_name(value: str | None) -> str | None:
    """El nombre sin espacios de más. Uno en blanco no vale."""
    if value is None:
        return None
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError("Escribí un nombre")
    return cleaned


def check_dates(starts_on: date | None, ends_on: date | None) -> None:
    if starts_on and ends_on and ends_on < starts_on:
        raise ValueError("La fecha de fin no puede ser anterior a la de inicio")


def check_ages(min_age: int | None, max_age: int | None) -> None:
    if min_age is not None and max_age is not None and max_age < min_age:
        raise ValueError("La edad máxima no puede ser menor que la mínima")


# --- Tablas ---------------------------------------------------------------------


class Season(SQLModel, table=True):
    """El período en que una organización agrupa sus torneos, por ejemplo 2027."""

    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_season_name"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    name: str = Field(max_length=100)
    # Opcionales: sirven para ordenar y para mostrar el período, no restringen nada.
    starts_on: date | None = None
    ends_on: date | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)


class Category(SQLModel, table=True):
    """La división de un torneo por edad, nivel y rama, por ejemplo U13 femenino.

    El nivel (Primera, Primera B) va en el nombre. Las edades son opcionales: U13 es
    edad máxima 13; Maxi +35, edad mínima 35; Primera no tiene ninguna. Por ahora son
    informativas: la inscripción todavía no las controla.
    """

    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_category_name"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", nullable=False, ondelete="CASCADE", index=True
    )
    name: str = Field(max_length=100)
    gender: CategoryGender = Field(sa_type=String(20))
    min_age: int | None = None
    max_age: int | None = None
    # La categoría de ranking a la que corresponde (ADR 0014). Sin asociar, no entra en
    # el ranking. Una mixta nunca se asocia; las demás, solo a una de su misma rama.
    ranking_category_id: uuid.UUID | None = Field(
        default=None,
        foreign_key="ranking_category.id",
        ondelete="SET NULL",
        index=True,
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


# --- Esquemas de la API -----------------------------------------------------------


class NamedInput(SQLModel):
    @field_validator("name", check_fields=False)
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return clean_name(value)


class SeasonCreate(NamedInput):
    name: str = Field(min_length=1, max_length=100)
    starts_on: date | None = None
    ends_on: date | None = None

    @model_validator(mode="after")
    def _dates(self) -> Self:
        check_dates(self.starts_on, self.ends_on)
        return self


class SeasonUpdate(NamedInput):
    """Solo cambia lo que se manda. Las fechas se borran mandándolas en null."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    starts_on: date | None = None
    ends_on: date | None = None


class SeasonPublic(SQLModel):
    id: uuid.UUID
    name: str
    starts_on: date | None
    ends_on: date | None
    created_at: datetime


class SeasonsPublic(SQLModel):
    data: list[SeasonPublic]
    count: int


class CategoryCreate(NamedInput):
    name: str = Field(min_length=1, max_length=100)
    gender: CategoryGender
    min_age: int | None = Field(default=None, ge=1, le=MAX_AGE)
    max_age: int | None = Field(default=None, ge=1, le=MAX_AGE)
    ranking_category_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _ages(self) -> Self:
        check_ages(self.min_age, self.max_age)
        return self


class CategoryUpdate(NamedInput):
    """Solo cambia lo que se manda. Las edades y la categoría de ranking se borran
    mandándolas en null."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    gender: CategoryGender | None = None
    min_age: int | None = Field(default=None, ge=1, le=MAX_AGE)
    max_age: int | None = Field(default=None, ge=1, le=MAX_AGE)
    ranking_category_id: uuid.UUID | None = None


class CategoryPublic(SQLModel):
    id: uuid.UUID
    name: str
    gender: CategoryGender
    min_age: int | None
    max_age: int | None
    ranking_category_id: uuid.UUID | None = None
    created_at: datetime


class CategoriesPublic(SQLModel):
    data: list[CategoryPublic]
    count: int
