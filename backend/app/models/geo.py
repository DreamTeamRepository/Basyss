"""Provincias y localidades de Georef (ADR 0014): solo lectura, desde la copia de
`app/data/georef/`."""

from sqlmodel import SQLModel


class ProvincePublic(SQLModel):
    id: str
    name: str


class ProvincesPublic(SQLModel):
    data: list[ProvincePublic]


class LocalityPublic(SQLModel):
    id: str
    name: str
    province_id: str
    # El nombre del departamento: distingue localidades con el mismo nombre.
    department: str


class LocalitiesPublic(SQLModel):
    data: list[LocalityPublic]
