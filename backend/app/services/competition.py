"""Temporadas y categorías de una organización (ADR 0008).

Reglas que sostiene este módulo:
- Todo se busca dentro de la organización del contexto: un id de otra organización no
  existe (404).
- El nombre es único dentro de la organización, sin distinguir mayúsculas ni espacios de
  más ("2027" y " 2027 " son la misma temporada).
- No se borra una temporada ni una categoría que tenga torneos (409).
- Una categoría se asocia solo a una categoría de ranking de su misma rama; una mixta,
  a ninguna (ADR 0014, ver `ranking_categories.check_association`).
"""

import uuid
from typing import Any

from sqlmodel import Session, col, func, select

from app.errors import ConflictError, DomainError, NotFoundError
from app.models import (
    Category,
    CategoryCreate,
    CategoryUpdate,
    Organization,
    Season,
    SeasonCreate,
    SeasonUpdate,
    Tournament,
)
from app.models.competition import check_ages, check_dates
from app.services.ranking_categories import check_association

SEASON_NOT_FOUND = "Esa temporada no existe en la organización"
CATEGORY_NOT_FOUND = "Esa categoría no existe en la organización"


def _get[Named: (Season, Category)](
    session: Session,
    model: type[Named],
    organization: Organization,
    item_id: uuid.UUID,
    not_found: str,
) -> Named:
    item = session.get(model, item_id)
    if not item or item.organization_id != organization.id:
        raise NotFoundError(not_found)
    return item


def _check_name[Named: (Season, Category)](
    session: Session,
    model: type[Named],
    organization: Organization,
    name: str,
    conflict: str,
    exclude_id: uuid.UUID | None = None,
) -> None:
    query = select(model.id).where(
        model.organization_id == organization.id,
        func.lower(model.name) == name.lower(),
    )
    if exclude_id:
        query = query.where(model.id != exclude_id)
    if session.exec(query).first():
        raise ConflictError(conflict)


def _changes(data: SeasonUpdate | CategoryUpdate) -> dict[str, Any]:
    changes = data.model_dump(exclude_unset=True)
    # El nombre y la rama no se pueden borrar: un null no cambia nada.
    for required in ("name", "gender"):
        if changes.get(required, ...) is None:
            del changes[required]
    return changes


def _tournaments(count: int) -> str:
    return "1 torneo" if count == 1 else f"{count} torneos"


def _save[Named: (Season, Category)](session: Session, item: Named) -> Named:
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


# --- Temporadas ------------------------------------------------------------------------


def list_seasons(session: Session, organization: Organization) -> list[Season]:
    """La más nueva primero: por fecha de inicio y, sin fechas, por nombre."""
    return list(
        session.exec(
            select(Season)
            .where(Season.organization_id == organization.id)
            .order_by(
                col(Season.starts_on).desc().nulls_last(), col(Season.name).desc()
            )
        ).all()
    )


def get_season(
    session: Session, organization: Organization, season_id: uuid.UUID
) -> Season:
    return _get(session, Season, organization, season_id, SEASON_NOT_FOUND)


def _season_conflict(name: str) -> str:
    return f"Ya hay una temporada {name} en la organización"


def create_season(
    session: Session, organization: Organization, data: SeasonCreate
) -> Season:
    _check_name(session, Season, organization, data.name, _season_conflict(data.name))
    season = Season.model_validate(data, update={"organization_id": organization.id})
    return _save(session, season)


def update_season(
    session: Session,
    organization: Organization,
    season_id: uuid.UUID,
    data: SeasonUpdate,
) -> Season:
    season = get_season(session, organization, season_id)
    changes = _changes(data)
    if "name" in changes:
        _check_name(
            session,
            Season,
            organization,
            changes["name"],
            _season_conflict(changes["name"]),
            exclude_id=season.id,
        )
    try:
        check_dates(
            changes.get("starts_on", season.starts_on),
            changes.get("ends_on", season.ends_on),
        )
    except ValueError as error:
        raise DomainError(str(error)) from error
    season.sqlmodel_update(changes)
    return _save(session, season)


def delete_season(
    session: Session, organization: Organization, season_id: uuid.UUID
) -> None:
    season = get_season(session, organization, season_id)
    count = session.exec(
        select(func.count()).where(Tournament.season_id == season.id)
    ).one()
    if count:
        raise ConflictError(
            f"No se puede borrar la temporada {season.name}: tiene {_tournaments(count)}"
        )
    session.delete(season)
    session.commit()


# --- Categorías ------------------------------------------------------------------------


def list_categories(session: Session, organization: Organization) -> list[Category]:
    return list(
        session.exec(
            select(Category)
            .where(Category.organization_id == organization.id)
            .order_by(func.lower(Category.name))
        ).all()
    )


def get_category(
    session: Session, organization: Organization, category_id: uuid.UUID
) -> Category:
    return _get(session, Category, organization, category_id, CATEGORY_NOT_FOUND)


def _category_conflict(name: str) -> str:
    return f"Ya hay una categoría {name} en la organización"


def create_category(
    session: Session, organization: Organization, data: CategoryCreate
) -> Category:
    _check_name(
        session, Category, organization, data.name, _category_conflict(data.name)
    )
    check_association(session, data.gender, data.ranking_category_id)
    category = Category.model_validate(
        data, update={"organization_id": organization.id}
    )
    return _save(session, category)


def update_category(
    session: Session,
    organization: Organization,
    category_id: uuid.UUID,
    data: CategoryUpdate,
) -> Category:
    category = get_category(session, organization, category_id)
    changes = _changes(data)
    if "name" in changes:
        _check_name(
            session,
            Category,
            organization,
            changes["name"],
            _category_conflict(changes["name"]),
            exclude_id=category.id,
        )
    try:
        check_ages(
            changes.get("min_age", category.min_age),
            changes.get("max_age", category.max_age),
        )
    except ValueError as error:
        raise DomainError(str(error)) from error
    # Se valida lo que queda: cambiar la rama también puede dejar mal la asociación.
    check_association(
        session,
        changes.get("gender", category.gender),
        changes.get("ranking_category_id", category.ranking_category_id),
    )
    category.sqlmodel_update(changes)
    return _save(session, category)


def delete_category(
    session: Session, organization: Organization, category_id: uuid.UUID
) -> None:
    category = get_category(session, organization, category_id)
    count = session.exec(
        select(func.count()).where(Tournament.category_id == category.id)
    ).one()
    if count:
        raise ConflictError(
            f"No se puede borrar la categoría {category.name}: tiene {_tournaments(count)}"
        )
    session.delete(category)
    session.commit()
