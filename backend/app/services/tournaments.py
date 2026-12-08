"""Torneos de una organización, con su reglamento (ADR 0008).

Reglas que sostiene este módulo:
- Todo se busca dentro de la organización del contexto: un torneo, una temporada o una
  categoría de otra organización no existe (404).
- El nombre no se repite dentro de la misma temporada y categoría (sin distinguir
  mayúsculas): puede haber un "Apertura" en Primera y otro en U17.
- El reglamento guarda solo lo que difiere de FIBA (app/domain/ruleset.py).
"""

import uuid

from sqlmodel import Session, col, func, select

from app.domain.ruleset import (
    FIBA_RULESET,
    InvalidRulesetError,
    RulesetOverrides,
    apply_overrides,
    effective_ruleset,
    overrides_of,
)
from app.errors import ConflictError, DomainError, NotFoundError
from app.models import (
    Category,
    Organization,
    Season,
    Tournament,
    TournamentCategory,
    TournamentCreate,
    TournamentDetail,
    TournamentPublic,
    TournamentSeason,
    TournamentUpdate,
    get_datetime_utc,
)
from app.services.competition import get_category, get_season

NOT_FOUND = "Ese torneo no existe en la organización"


def tournament_public(
    tournament: Tournament, season: Season, category: Category
) -> TournamentPublic:
    return TournamentPublic(
        id=tournament.id,
        name=tournament.name,
        season=TournamentSeason(id=season.id, name=season.name),
        category=TournamentCategory(
            id=category.id, name=category.name, gender=category.gender
        ),
        ruleset=RulesetOverrides.model_validate(tournament.ruleset),
        created_at=tournament.created_at,
    )


def tournament_detail(session: Session, tournament: Tournament) -> TournamentDetail:
    """El torneo con su reglamento efectivo y lo que cambia de FIBA."""
    season = session.get(Season, tournament.season_id)
    category = session.get(Category, tournament.category_id)
    assert season and category  # Claves foráneas: no pueden faltar.
    ruleset = effective_ruleset(tournament.ruleset)
    return TournamentDetail(
        **tournament_public(tournament, season, category).model_dump(),
        effective_ruleset=ruleset,
        fiba_ruleset=FIBA_RULESET,
        differs_from_fiba=list(overrides_of(ruleset)),
    )


def list_tournaments(
    session: Session,
    organization: Organization,
    season_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
) -> list[TournamentPublic]:
    """De la temporada más nueva a la más vieja; dentro de cada una, por categoría y
    nombre."""
    query = (
        select(Tournament, Season, Category)
        .join(Season, col(Tournament.season_id) == Season.id)
        .join(Category, col(Tournament.category_id) == Category.id)
        .where(Tournament.organization_id == organization.id)
    )
    if season_id:
        query = query.where(Tournament.season_id == season_id)
    if category_id:
        query = query.where(Tournament.category_id == category_id)
    query = query.order_by(
        col(Season.starts_on).desc().nulls_last(),
        col(Season.name).desc(),
        func.lower(Category.name),
        func.lower(Tournament.name),
    )
    return [
        tournament_public(tournament, season, category)
        for tournament, season, category in session.exec(query).all()
    ]


def get_tournament(
    session: Session, organization: Organization, tournament_id: uuid.UUID
) -> Tournament:
    tournament = session.get(Tournament, tournament_id)
    if not tournament or tournament.organization_id != organization.id:
        raise NotFoundError(NOT_FOUND)
    return tournament


def _check_name(
    session: Session,
    organization: Organization,
    season: Season,
    category: Category,
    name: str,
    exclude_id: uuid.UUID | None = None,
) -> None:
    query = select(Tournament.id).where(
        Tournament.organization_id == organization.id,
        Tournament.season_id == season.id,
        Tournament.category_id == category.id,
        func.lower(Tournament.name) == name.lower(),
    )
    if exclude_id:
        query = query.where(col(Tournament.id) != exclude_id)
    if session.exec(query).first():
        raise ConflictError(
            f"Ya hay un torneo {name} en {category.name} de la temporada {season.name}"
        )


def _save(session: Session, tournament: Tournament) -> Tournament:
    session.add(tournament)
    session.commit()
    session.refresh(tournament)
    return tournament


def create_tournament(
    session: Session, organization: Organization, data: TournamentCreate
) -> Tournament:
    season = get_season(session, organization, data.season_id)
    category = get_category(session, organization, data.category_id)
    _check_name(session, organization, season, category, data.name)
    overrides = apply_overrides({}, data.ruleset.model_dump(exclude_none=True))
    tournament = Tournament(
        organization_id=organization.id,
        season_id=season.id,
        category_id=category.id,
        name=data.name,
        ruleset=overrides,
    )
    return _save(session, tournament)


def update_tournament(
    session: Session,
    organization: Organization,
    tournament_id: uuid.UUID,
    data: TournamentUpdate,
) -> Tournament:
    tournament = get_tournament(session, organization, tournament_id)
    # Un null en el nombre, la temporada o la categoría no cambia nada.
    season = get_season(session, organization, data.season_id or tournament.season_id)
    category = get_category(
        session, organization, data.category_id or tournament.category_id
    )
    name = data.name or tournament.name
    if (name, season.id, category.id) != (
        tournament.name,
        tournament.season_id,
        tournament.category_id,
    ):
        _check_name(
            session, organization, season, category, name, exclude_id=tournament.id
        )
    if data.ruleset is not None:
        try:
            # Una regla en null vuelve a FIBA: por eso se mandan las que vinieron, en
            # null también, y no solo las que tienen valor.
            tournament.ruleset = apply_overrides(
                tournament.ruleset, data.ruleset.model_dump(exclude_unset=True)
            )
        except InvalidRulesetError as error:
            raise DomainError(str(error)) from error
    tournament.name = name
    tournament.season_id = season.id
    tournament.category_id = category.id
    tournament.updated_at = get_datetime_utc()
    if data.ruleset is not None:
        # El reglamento cambia la tabla (los puntos de cada partido): se rehace.
        # Adentro: `projections` usa los servicios que importan este módulo.
        from app.services import projections

        session.add(tournament)
        projections.refresh_tournament(session, tournament.id)
    return _save(session, tournament)


def delete_tournament(
    session: Session, organization: Organization, tournament_id: uuid.UUID
) -> None:
    tournament = get_tournament(session, organization, tournament_id)
    session.delete(tournament)
    session.commit()
