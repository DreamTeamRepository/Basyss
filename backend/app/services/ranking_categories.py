"""El catálogo de categorías de ranking de la plataforma (ADR 0014).

Reglas que sostiene este módulo:
- Solo hay categorías de ranking masculinas o femeninas: las mixtas no rankean.
- El nombre es único dentro de la rama, sin distinguir mayúsculas.
- Una categoría de una organización se asocia solo a una categoría de ranking de su
  misma rama; una mixta no se asocia a ninguna.
- No se cambia la rama de una categoría de ranking que ya tiene categorías asociadas.
"""

import uuid

from sqlmodel import Session, col, func, select

from app.errors import ConflictError, NotFoundError, UnprocessableError
from app.models import (
    Category,
    CategoryGender,
    RankingCategory,
    RankingCategoryCreate,
    RankingCategoryUpdate,
)

NOT_FOUND = "Esa categoría de ranking no existe"
GENDER_LABELS = {CategoryGender.MALE: "masculina", CategoryGender.FEMALE: "femenina"}


def list_ranking_categories(session: Session) -> list[RankingCategory]:
    """Por rama (masculino primero) y edad: Libre, Maxi +30, Maxi +35..."""
    return list(
        session.exec(
            select(RankingCategory).order_by(
                col(RankingCategory.gender).desc(),
                col(RankingCategory.min_age).asc().nulls_first(),
                func.lower(RankingCategory.name),
            )
        ).all()
    )


def get_ranking_category(
    session: Session, ranking_category_id: uuid.UUID
) -> RankingCategory:
    item = session.get(RankingCategory, ranking_category_id)
    if not item:
        raise NotFoundError(NOT_FOUND)
    return item


def _check_name(
    session: Session,
    name: str,
    gender: CategoryGender,
    exclude_id: uuid.UUID | None = None,
) -> None:
    query = select(RankingCategory.id).where(
        RankingCategory.gender == gender,
        func.lower(RankingCategory.name) == name.lower(),
    )
    if exclude_id:
        query = query.where(RankingCategory.id != exclude_id)
    if session.exec(query).first():
        raise ConflictError(
            f"Ya hay una categoría de ranking {name} {GENDER_LABELS[gender]}"
        )


def _save(session: Session, item: RankingCategory) -> RankingCategory:
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def create_ranking_category(
    session: Session, data: RankingCategoryCreate
) -> RankingCategory:
    _check_name(session, data.name, data.gender)
    return _save(session, RankingCategory.model_validate(data))


def update_ranking_category(
    session: Session, ranking_category_id: uuid.UUID, data: RankingCategoryUpdate
) -> RankingCategory:
    item = get_ranking_category(session, ranking_category_id)
    changes = data.model_dump(exclude_unset=True)
    for required in ("name", "gender"):
        if changes.get(required, ...) is None:
            del changes[required]
    name = changes.get("name", item.name)
    gender = changes.get("gender", item.gender)
    if name != item.name or gender != item.gender:
        _check_name(session, name, gender, exclude_id=item.id)
    if gender != item.gender:
        associated = session.exec(
            select(func.count())
            .select_from(Category)
            .where(Category.ranking_category_id == item.id)
        ).one()
        if associated:
            raise ConflictError(
                f"No se puede cambiar la rama de {item.name}: tiene categorías "
                "de organizaciones asociadas"
            )
    item.sqlmodel_update(changes)
    return _save(session, item)


def check_association(
    session: Session, gender: CategoryGender, ranking_category_id: uuid.UUID | None
) -> None:
    """Que una categoría de esa rama se pueda asociar a esa categoría de ranking."""
    if ranking_category_id is None:
        return
    ranking = session.get(RankingCategory, ranking_category_id)
    if not ranking:
        raise UnprocessableError(NOT_FOUND)
    if gender == CategoryGender.MIXED:
        raise UnprocessableError(
            "Las categorías mixtas no entran en el ranking: dejala sin categoría "
            "de ranking"
        )
    if ranking.gender != gender:
        raise UnprocessableError(
            f"Una categoría {GENDER_LABELS[gender]} solo se asocia a una "
            f"categoría de ranking {GENDER_LABELS[gender]}"
        )
