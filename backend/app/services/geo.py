"""Provincias y localidades de Georef (ADR 0014).

Se leen una sola vez de la copia de `app/data/georef/` (la actualiza
`scripts/update_georef.py`) y quedan en memoria: son unos 4000 registros.
"""

import json
import unicodedata
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.errors import NotFoundError, UnprocessableError
from app.models import LocalityPublic, ProvincePublic

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "georef"

PROVINCE_NOT_FOUND = "Esa provincia no existe"


def _sort_key(name: str) -> str:
    """Para ordenar por nombre sin que las tildes manden al final."""
    plain = unicodedata.normalize("NFKD", name)
    return "".join(c for c in plain if not unicodedata.combining(c)).casefold()


@dataclass(frozen=True)
class _Georef:
    provinces: dict[str, ProvincePublic]
    localities: dict[str, LocalityPublic]
    by_province: dict[str, list[LocalityPublic]]


@cache
def _georef() -> _Georef:
    raw_provinces = json.loads(
        (DATA_DIR / "provincias.json").read_text(encoding="utf-8")
    )["provincias"]
    raw_localities = json.loads(
        (DATA_DIR / "localidades.json").read_text(encoding="utf-8")
    )["localidades"]
    provinces = {
        code: ProvincePublic(id=code, name=name) for code, name in raw_provinces
    }
    localities = {
        code: LocalityPublic(
            id=code, name=name, province_id=province, department=department
        )
        for code, name, province, department in raw_localities
    }
    by_province: dict[str, list[LocalityPublic]] = {code: [] for code in provinces}
    for locality in localities.values():
        by_province[locality.province_id].append(locality)
    for items in by_province.values():
        items.sort(key=lambda loc: (_sort_key(loc.name), _sort_key(loc.department)))
    return _Georef(provinces, localities, by_province)


def list_provinces() -> list[ProvincePublic]:
    """Las provincias por nombre."""
    return sorted(_georef().provinces.values(), key=lambda p: _sort_key(p.name))


def list_localities(province_code: str) -> list[LocalityPublic]:
    """Todas las localidades de la provincia, por nombre y departamento."""
    georef = _georef()
    if province_code not in georef.provinces:
        raise NotFoundError(PROVINCE_NOT_FOUND)
    return list(georef.by_province[province_code])


@dataclass(frozen=True)
class City:
    """La ciudad validada de una organización, con los nombres de la copia."""

    city_code: str
    city_name: str
    province_code: str
    province_name: str


def resolve_city(province_code: str | None, city_code: str | None) -> City | None:
    """Valida la provincia y la localidad, que van juntas o ninguna (sin ninguna, la
    ciudad se borra). La localidad tiene que ser de esa provincia."""
    if not province_code and not city_code:
        return None
    if not province_code:
        raise UnprocessableError("Elegí la provincia de la ciudad")
    if not city_code:
        raise UnprocessableError("Elegí la ciudad")
    georef = _georef()
    province = georef.provinces.get(province_code)
    if not province:
        raise UnprocessableError(PROVINCE_NOT_FOUND)
    locality = georef.localities.get(city_code)
    if not locality:
        raise UnprocessableError("Esa ciudad no está en el listado de Georef")
    if locality.province_id != province.id:
        raise UnprocessableError(f"{locality.name} no es de {province.name}")
    return City(
        city_code=locality.id,
        city_name=locality.name,
        province_code=province.id,
        province_name=province.name,
    )


def find_province(code: str) -> ProvincePublic | None:
    return _georef().provinces.get(code)


def find_locality(code: str) -> LocalityPublic | None:
    return _georef().localities.get(code)
