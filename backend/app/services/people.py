"""Personas únicas en la plataforma y su lugar en cada organización (ADR 0006).

Reglas que sostiene este módulo:
- El documento identifica a la persona: cargar uno que ya existe vincula a esa persona.
- Una organización ve la identidad de la persona (nombre, nacimiento, documento, foto) y
  solo sus propios datos privados (contacto, consentimiento). Nunca ve en qué otras
  organizaciones está.
- La identidad la edita la organización mientras la persona sea solo suya y nadie la haya
  reclamado. Si no, se pide una corrección que resuelve el administrador de la plataforma.
"""

import uuid
from datetime import date
from typing import Any

from sqlmodel import Session, col, func, or_, select

from app.core.storage import (
    IMAGE_EXTENSIONS,
    MAX_IMAGE_BYTES,
    Storage,
    detect_image_type,
)
from app.domain.roster import RosterRole
from app.domain.scheduling import local_day
from app.errors import ConflictError, DomainError, ForbiddenError, NotFoundError
from app.models import (
    ADULT_AGE,
    CorrectionCreate,
    CorrectionDetail,
    CorrectionPublic,
    DocumentType,
    IdentityCorrection,
    IdentityFields,
    IdentityUpdate,
    Invitation,
    Organization,
    OrgPerson,
    OrgPersonCreate,
    OrgPersonPublic,
    OrgPersonRole,
    OrgPersonUpdate,
    OrgRole,
    Person,
    PersonMerge,
    PersonPublic,
    PersonRole,
    PublicMvpVote,
    Registration,
    RosterEntry,
    User,
    get_datetime_utc,
)
from app.models.people import age_on
from app.services import schedule

IDENTITY_FIELDS = (
    "first_name",
    "last_name",
    "birth_date",
    "document_type",
    "document_number",
)

# Rol de acceso que recibe quien reclama una persona, según lo que es en la organización.
CLAIM_ROLE = {
    PersonRole.PLAYER: OrgRole.PLAYER,
    PersonRole.COACH: OrgRole.COACH,
    PersonRole.DELEGATE: OrgRole.DELEGATE,
    PersonRole.REFEREE: OrgRole.REFEREE,
}


def _today() -> date:
    """El día de hoy en la hora de la organización (Argentina), no en UTC: de noche, en
    UTC ya es mañana."""
    return local_day(get_datetime_utc())


def is_minor(person: Person, today: date | None = None) -> bool:
    return age_on(person.birth_date, today or _today()) < ADULT_AGE


def has_public_profile(person: Person) -> bool:
    """Si la persona tiene perfil de carrera público (y con él, página del jugador en
    cada torneo, logros, ranking y placas individuales): mayor y sin ocultar (E13.4)."""
    return not person.profile_hidden and not is_minor(person)


# --- Lecturas ----------------------------------------------------------------------


def _roles(session: Session, org_person: OrgPerson) -> list[PersonRole]:
    rows = session.exec(
        select(OrgPersonRole.role).where(OrgPersonRole.org_person_id == org_person.id)
    ).all()
    return sorted(PersonRole(role) for role in rows)


def _organization_ids(session: Session, person_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        session.exec(
            select(OrgPerson.organization_id).where(OrgPerson.person_id == person_id)
        ).all()
    )


def can_edit_identity(
    session: Session, person: Person, organization_id: uuid.UUID
) -> bool:
    return person.user_id is None and _organization_ids(session, person.id) == [
        organization_id
    ]


def org_person_view(
    session: Session,
    org_person: OrgPerson,
    person: Person,
    storage: Storage,
    *,
    show_private: bool,
) -> OrgPersonPublic:
    roles = _roles(session, org_person)
    minor = is_minor(person)
    return OrgPersonPublic(
        person_id=person.id,
        first_name=person.first_name,
        last_name=person.last_name,
        birth_date=person.birth_date,
        is_minor=minor,
        document_type=person.document_type if show_private else None,
        document_number=person.document_number if show_private else None,
        photo_url=storage.url(person.photo_key) if person.photo_key else None,
        roles=roles,
        contact_email=org_person.contact_email if show_private else None,
        contact_phone=org_person.contact_phone if show_private else None,
        guardian_name=org_person.guardian_name if show_private else None,
        guardian_consent_at=org_person.guardian_consent_at,
        needs_consent=bool(
            minor
            and PersonRole.PLAYER in roles
            and org_person.guardian_consent_at is None
        ),
        can_edit_identity=can_edit_identity(
            session, person, org_person.organization_id
        ),
        claimed=person.user_id is not None,
        created_at=org_person.created_at,
    )


def get_org_person(
    session: Session, organization: Organization, person_id: uuid.UUID
) -> tuple[OrgPerson, Person]:
    org_person = session.exec(
        select(OrgPerson).where(
            OrgPerson.organization_id == organization.id,
            OrgPerson.person_id == person_id,
        )
    ).first()
    if not org_person:
        raise NotFoundError("Esa persona no está en la organización")
    person = session.get(Person, person_id)
    assert person
    return org_person, person


def list_org_people(
    session: Session,
    organization: Organization,
    role: PersonRole | None = None,
    q: str | None = None,
) -> list[tuple[OrgPerson, Person]]:
    query = (
        select(OrgPerson, Person)
        .join(Person, col(Person.id) == col(OrgPerson.person_id))
        .where(OrgPerson.organization_id == organization.id)
    )
    if role:
        query = query.where(
            col(OrgPerson.id).in_(
                select(OrgPersonRole.org_person_id).where(OrgPersonRole.role == role)
            )
        )
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(
                col(Person.first_name).ilike(pattern),
                col(Person.last_name).ilike(pattern),
                col(Person.document_number).ilike(pattern),
            )
        )
    rows = session.exec(
        query.order_by(col(Person.last_name), col(Person.first_name))
    ).all()
    return [(org_person, person) for org_person, person in rows]


# --- Alta y edición ------------------------------------------------------------------


def _find_by_document(
    session: Session, document_type: DocumentType, document_number: str
) -> Person | None:
    return session.exec(
        select(Person).where(
            Person.document_type == document_type,
            Person.document_number == document_number,
        )
    ).first()


def _set_roles(
    session: Session, org_person: OrgPerson, roles: list[PersonRole]
) -> None:
    for existing in session.exec(
        select(OrgPersonRole).where(OrgPersonRole.org_person_id == org_person.id)
    ).all():
        session.delete(existing)
    session.flush()
    for role in sorted(set(roles)):
        session.add(OrgPersonRole(org_person_id=org_person.id, role=role))


def _new_person(
    session: Session, organization: Organization, data: IdentityFields
) -> Person:
    person = Person(
        first_name=data.first_name.strip(),
        last_name=data.last_name.strip(),
        birth_date=data.birth_date,
        document_type=data.document_type,
        document_number=data.document_number,
        created_by_organization_id=organization.id,
    )
    session.add(person)
    session.flush()
    return person


def _new_org_person(
    session: Session,
    organization: Organization,
    person: Person,
    contact_email: str | None,
    contact_phone: str | None,
) -> OrgPerson:
    org_person = OrgPerson(
        organization_id=organization.id,
        person_id=person.id,
        contact_email=str(contact_email) if contact_email else None,
        contact_phone=contact_phone,
    )
    session.add(org_person)
    session.flush()
    return org_person


def create_org_person(
    session: Session, organization: Organization, data: OrgPersonCreate
) -> tuple[OrgPerson, Person]:
    """Carga una persona en la organización. Si el documento ya existe, la vincula a esa
    persona (y se conserva su identidad)."""
    person = _find_by_document(session, data.document_type, data.document_number)
    if person:
        if organization.id in _organization_ids(session, person.id):
            raise ConflictError("Esa persona ya está cargada en la organización")
    else:
        person = _new_person(session, organization, data)
    org_person = _new_org_person(
        session, organization, person, data.contact_email, data.contact_phone
    )
    _set_roles(session, org_person, data.roles)
    session.commit()
    session.refresh(org_person)
    session.refresh(person)
    return org_person, person


def add_with_role(
    session: Session,
    organization: Organization,
    data: IdentityFields,
    role: PersonRole,
    *,
    contact_email: str | None = None,
    contact_phone: str | None = None,
) -> tuple[OrgPerson, Person]:
    """Carga una persona con un rol (jugador o entrenador), sin hacer commit (lo hace
    quien la llama: el alta en un plantel). Si su documento ya existe, la vincula a esa
    persona; si ya estaba en la organización, le suma el rol. En los dos casos, su
    identidad y sus datos de contacto quedan como estaban."""
    person = _find_by_document(session, data.document_type, data.document_number)
    if not person:
        person = _new_person(session, organization, data)
    org_person = session.exec(
        select(OrgPerson).where(
            OrgPerson.organization_id == organization.id,
            OrgPerson.person_id == person.id,
        )
    ).first()
    if not org_person:
        org_person = _new_org_person(
            session, organization, person, contact_email, contact_phone
        )
    ensure_role(session, org_person, role)
    return org_person, person


def ensure_role(session: Session, org_person: OrgPerson, role: PersonRole) -> None:
    """Le suma el rol a la persona en la organización si no lo tiene (sin commit)."""
    if role not in _roles(session, org_person):
        session.add(OrgPersonRole(org_person_id=org_person.id, role=role))
        session.flush()


def _identity_changes(data: IdentityUpdate) -> dict[str, Any]:
    values = data.model_dump(exclude_unset=True, include=set(IDENTITY_FIELDS))
    return {key: value for key, value in values.items() if value is not None}


def _apply_identity(session: Session, person: Person, changes: dict[str, Any]) -> None:
    # IdentityUpdate exige el tipo y el número de documento juntos.
    if "document_type" in changes:
        other = _find_by_document(
            session, DocumentType(changes["document_type"]), changes["document_number"]
        )
        if other and other.id != person.id:
            raise ConflictError(
                "Ya hay otra persona con ese documento: si son la misma, pedí una fusión"
            )
    old_name = (person.first_name, person.last_name)
    for key, value in changes.items():
        if key in ("first_name", "last_name"):
            value = value.strip()
        setattr(person, key, value)
    person.updated_at = get_datetime_utc()
    session.add(person)
    if (person.first_name, person.last_name) != old_name:
        # El link propio pasa al del nombre nuevo y el viejo redirige (E13.2). Adentro:
        # `profile_links` usa este módulo.
        from app.services import profile_links

        session.flush()
        profile_links.rename(session, person, *old_name)


def _ensure_not_refereeing(
    session: Session, org_person: OrgPerson, person: Person
) -> None:
    """409 si la persona arbitra partidos que todavía no terminaron: se reasignan antes
    de quitarle el rol árbitro."""
    count = schedule.refereed_games(session, org_person, only_unfinished=True)
    if count:
        raise ConflictError(
            f"{person.first_name} {person.last_name} es árbitro de "
            f"{schedule.games_label(count)} sin terminar. Asignales otro árbitro antes "
            "de quitarle el rol"
        )


def update_org_person(
    session: Session,
    organization: Organization,
    person_id: uuid.UUID,
    data: OrgPersonUpdate,
) -> tuple[OrgPerson, Person]:
    org_person, person = get_org_person(session, organization, person_id)
    changes = _identity_changes(data)
    if changes:
        if not can_edit_identity(session, person, organization.id):
            raise ForbiddenError(
                "Los datos de identidad de esta persona ya no se pueden editar desde la "
                "organización: pedí una corrección"
            )
        _apply_identity(session, person, changes)

    provided = data.model_dump(exclude_unset=True)
    if "contact_email" in provided:
        org_person.contact_email = (
            str(data.contact_email) if data.contact_email else None
        )
    if "contact_phone" in provided:
        org_person.contact_phone = data.contact_phone
    if data.roles is not None:
        if PersonRole.REFEREE not in data.roles:
            _ensure_not_refereeing(session, org_person, person)
        _set_roles(session, org_person, data.roles)
    session.add(org_person)
    session.commit()
    session.refresh(org_person)
    session.refresh(person)
    return org_person, person


def remove_from_organization(
    session: Session, organization: Organization, person_id: uuid.UUID
) -> None:
    """Quita a la persona de la organización. La persona sigue existiendo en la plataforma.
    No se puede si está (o estuvo) en algún plantel ni si arbitra (o arbitró) algún
    partido: ese historial es del torneo."""
    org_person, person = get_org_person(session, organization, person_id)
    rosters = session.exec(
        select(func.count())
        .select_from(RosterEntry)
        .where(RosterEntry.org_person_id == org_person.id)
    ).one()
    if rosters:
        raise ConflictError(
            f"No se puede quitar a {person.first_name} {person.last_name} de la "
            "organización: está en el plantel de un equipo. Si ya no juega, dalo de "
            "baja del plantel."
        )
    refereed = schedule.refereed_games(session, org_person, only_unfinished=False)
    if refereed:
        raise ConflictError(
            f"No se puede quitar a {person.first_name} {person.last_name} de la "
            f"organización: es árbitro de {schedule.games_label(refereed)}. Si ya no "
            "arbitra, asignale esos partidos a otro árbitro."
        )
    session.delete(org_person)
    session.commit()


# --- Consentimiento de menores ---------------------------------------------------------


def set_consent(
    session: Session,
    organization: Organization,
    person_id: uuid.UUID,
    guardian_name: str,
) -> tuple[OrgPerson, Person]:
    org_person, person = get_org_person(session, organization, person_id)
    org_person.guardian_name = guardian_name.strip()
    org_person.guardian_consent_at = get_datetime_utc()
    session.add(org_person)
    session.commit()
    session.refresh(org_person)
    return org_person, person


def remove_consent(
    session: Session, organization: Organization, person_id: uuid.UUID
) -> tuple[OrgPerson, Person]:
    org_person, person = get_org_person(session, organization, person_id)
    org_person.guardian_name = None
    org_person.guardian_consent_at = None
    session.add(org_person)
    session.commit()
    session.refresh(org_person)
    return org_person, person


# --- Foto -------------------------------------------------------------------------------


def set_photo(
    session: Session,
    organization: Organization,
    person_id: uuid.UUID,
    data: bytes,
    storage: Storage,
) -> tuple[OrgPerson, Person]:
    org_person, person = get_org_person(session, organization, person_id)
    if not can_edit_identity(session, person, organization.id):
        raise ForbiddenError(
            "La foto de esta persona ya no se puede cambiar desde la organización"
        )
    if len(data) > MAX_IMAGE_BYTES:
        raise DomainError("La foto no puede pesar más de 5 MB")
    content_type = detect_image_type(data)
    if not content_type:
        raise DomainError("La foto tiene que ser JPG, PNG o WebP")
    key = f"people/{person.id}/{uuid.uuid4().hex}.{IMAGE_EXTENSIONS[content_type]}"
    storage.save(key, data)
    if person.photo_key:
        storage.delete(person.photo_key)
    person.photo_key = key
    session.add(person)
    session.commit()
    session.refresh(person)
    return org_person, person


def remove_photo(
    session: Session, organization: Organization, person_id: uuid.UUID, storage: Storage
) -> tuple[OrgPerson, Person]:
    org_person, person = get_org_person(session, organization, person_id)
    if not can_edit_identity(session, person, organization.id):
        raise ForbiddenError(
            "La foto de esta persona ya no se puede cambiar desde la organización"
        )
    if person.photo_key:
        storage.delete(person.photo_key)
        person.photo_key = None
        session.add(person)
        session.commit()
        session.refresh(person)
    return org_person, person


# --- Correcciones de identidad -------------------------------------------------------


def request_correction(
    session: Session,
    organization: Organization,
    person_id: uuid.UUID,
    data: CorrectionCreate,
    requested_by: User,
) -> IdentityCorrection:
    get_org_person(session, organization, person_id)
    correction = IdentityCorrection(
        person_id=person_id,
        organization_id=organization.id,
        requested_by_id=requested_by.id,
        changes=data.changes.model_dump(mode="json", exclude_none=True),
        note=data.note,
    )
    session.add(correction)
    session.commit()
    session.refresh(correction)
    return correction


def list_corrections(
    session: Session, pending_only: bool = True
) -> list[IdentityCorrection]:
    query = select(IdentityCorrection)
    if pending_only:
        query = query.where(col(IdentityCorrection.resolved_at).is_(None))
    return list(session.exec(query.order_by(col(IdentityCorrection.created_at))).all())


def resolve_correction(
    session: Session, correction_id: uuid.UUID, approved: bool
) -> IdentityCorrection:
    correction = session.get(IdentityCorrection, correction_id)
    if not correction:
        raise NotFoundError("Ese pedido de corrección no existe")
    if correction.resolved_at:
        raise ConflictError("Ese pedido ya se resolvió")
    if approved:
        person = session.get(Person, correction.person_id)
        assert person
        changes = _identity_changes(IdentityUpdate.model_validate(correction.changes))
        _apply_identity(session, person, changes)
    correction.approved = approved
    correction.resolved_at = get_datetime_utc()
    session.add(correction)
    session.commit()
    session.refresh(correction)
    return correction


# --- Plataforma: búsqueda, edición y fusión -----------------------------------------------


def person_public(session: Session, person: Person, storage: Storage) -> PersonPublic:
    return PersonPublic(
        id=person.id,
        first_name=person.first_name,
        last_name=person.last_name,
        birth_date=person.birth_date,
        document_type=person.document_type,
        document_number=person.document_number,
        photo_url=storage.url(person.photo_key) if person.photo_key else None,
        claimed=person.user_id is not None,
        organization_count=len(_organization_ids(session, person.id)),
        created_at=person.created_at,
        profile_link=None if is_minor(person) else person.profile_link,
        profile_hidden=person.profile_hidden,
    )


def correction_detail(
    session: Session, correction: IdentityCorrection, storage: Storage
) -> CorrectionDetail:
    person = session.get(Person, correction.person_id)
    organization = session.get(Organization, correction.organization_id)
    assert person and organization  # FK con borrado en cascada
    return CorrectionDetail(
        **CorrectionPublic.model_validate(
            correction, from_attributes=True
        ).model_dump(),
        person=person_public(session, person, storage),
        organization_name=organization.name,
    )


def search_people(
    session: Session, q: str | None, skip: int = 0, limit: int = 100
) -> tuple[list[Person], int]:
    query = select(Person)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(
                col(Person.first_name).ilike(pattern),
                col(Person.last_name).ilike(pattern),
                col(Person.document_number).ilike(pattern),
            )
        )
    count = session.exec(select(func.count()).select_from(query.subquery())).one()
    people = session.exec(
        query.order_by(col(Person.last_name), col(Person.first_name))
        .offset(skip)
        .limit(limit)
    ).all()
    return list(people), count


def update_identity(
    session: Session, person_id: uuid.UUID, data: IdentityUpdate
) -> Person:
    """Edición directa (administrador de la plataforma)."""
    person = session.get(Person, person_id)
    if not person:
        raise NotFoundError("Esa persona no existe")
    _apply_identity(session, person, _identity_changes(data))
    session.commit()
    session.refresh(person)
    return person


def _move_roster_entries(
    session: Session, source: OrgPerson, target: OrgPerson
) -> None:
    """Pasa los planteles de una persona fusionada a la que queda. Si las dos estaban
    activas en el mismo plantel como jugador (o las dos en el cuerpo técnico), era la
    misma persona cargada dos veces: queda una."""
    active_in = {
        (registration_id, RosterRole(role).is_staff)
        for registration_id, role in session.exec(
            select(RosterEntry.registration_id, RosterEntry.role).where(
                RosterEntry.org_person_id == target.id,
                col(RosterEntry.left_on).is_(None),
            )
        ).all()
    }
    for entry in session.exec(
        select(RosterEntry).where(RosterEntry.org_person_id == source.id)
    ).all():
        if (
            entry.left_on is None
            and (entry.registration_id, RosterRole(entry.role).is_staff) in active_in
        ):
            session.delete(entry)
        else:
            entry.org_person_id = target.id
            session.add(entry)
    session.flush()


def merge_people(
    session: Session, source_id: uuid.UUID, target_id: uuid.UUID, merged_by: User
) -> Person:
    """Fusiona la persona de origen dentro de la de destino: todo pasa al destino y el
    origen se borra, dejando un registro con sus datos.

    Cada etapa que agregue tablas que apunten a Person tiene que sumarlas acá.
    """
    source = session.get(Person, source_id)
    target = session.get(Person, target_id)
    if not source or not target:
        raise NotFoundError("Esa persona no existe")
    if source.user_id and target.user_id and source.user_id != target.user_id:
        raise ConflictError(
            "Las dos personas fueron reclamadas por cuentas distintas: no se pueden fusionar"
        )

    # Los torneos donde la persona en la organización de origen desaparece: sus
    # proyecciones (estadísticas y premios) se rehacen con la que queda (#262).
    touched: set[uuid.UUID] = set()
    for org_person in session.exec(
        select(OrgPerson).where(OrgPerson.person_id == source.id)
    ).all():
        existing = session.exec(
            select(OrgPerson).where(
                OrgPerson.organization_id == org_person.organization_id,
                OrgPerson.person_id == target.id,
            )
        ).first()
        if existing:
            touched.update(
                session.exec(
                    select(Registration.tournament_id)
                    .join(
                        RosterEntry,
                        col(RosterEntry.registration_id) == col(Registration.id),
                    )
                    .where(RosterEntry.org_person_id == org_person.id)
                ).all()
            )
            roles = _roles(session, existing) + _roles(session, org_person)
            existing.contact_email = existing.contact_email or org_person.contact_email
            existing.contact_phone = existing.contact_phone or org_person.contact_phone
            if not existing.guardian_consent_at and org_person.guardian_consent_at:
                existing.guardian_consent_at = org_person.guardian_consent_at
                existing.guardian_name = org_person.guardian_name
            session.add(existing)
            _move_roster_entries(session, org_person, existing)
            schedule.move_referee_assignments(session, org_person, existing)
            session.delete(org_person)
            session.flush()
            _set_roles(session, existing, roles)
        else:
            org_person.person_id = target.id
            session.add(org_person)

    for invitation in session.exec(
        select(Invitation).where(Invitation.person_id == source.id)
    ).all():
        invitation.person_id = target.id
        session.add(invitation)
    for correction in session.exec(
        select(IdentityCorrection).where(IdentityCorrection.person_id == source.id)
    ).all():
        correction.person_id = target.id
        session.add(correction)
    # Los votos del MVP del público (E12.6) van a la persona que queda.
    for vote in session.exec(
        select(PublicMvpVote).where(PublicMvpVote.person_id == source.id)
    ).all():
        vote.person_id = target.id
        session.add(vote)

    # El link propio de la de origen (y sus links viejos) redirigen a la de destino.
    from app.services import profile_links

    snapshot = source.model_dump(mode="json", warnings=False)
    profile_links.merge(session, source, target)
    user_id = source.user_id
    target.photo_key = target.photo_key or source.photo_key
    # Si cualquiera de las dos había ocultado su perfil (E13.4), queda oculto: lo vuelve
    # a mostrar quien la reclamó.
    target.profile_hidden = target.profile_hidden or source.profile_hidden

    session.delete(source)
    session.flush()
    if user_id and not target.user_id:
        target.user_id = user_id
    target.updated_at = get_datetime_utc()
    session.add(target)
    session.add(
        PersonMerge(
            source_person_id=source_id,
            target_person_id=target.id,
            merged_by_id=merged_by.id,
            source_snapshot=snapshot,
        )
    )
    if touched:
        # Adentro: `projections` usa los servicios que importan este módulo.
        from app.services import projections

        session.flush()
        for tournament_id in touched:
            projections.refresh_tournament(session, tournament_id)
    session.flush()
    profile_links.refresh_people(session, [target.id])
    session.commit()
    session.refresh(target)
    return target


# --- Reclamo -------------------------------------------------------------------------------


def claim_role(session: Session, org_person: OrgPerson) -> OrgRole:
    roles = _roles(session, org_person)
    for person_role in (
        PersonRole.PLAYER,
        PersonRole.COACH,
        PersonRole.DELEGATE,
        PersonRole.REFEREE,
    ):
        if person_role in roles:
            return CLAIM_ROLE[person_role]
    return (
        OrgRole.PLAYER
    )  # pragma: no cover - toda persona en una organización tiene un rol


def check_claimable(session: Session, person_id: uuid.UUID, user: User) -> Person:
    """Valida que el usuario pueda quedar vinculado a la persona."""
    person = session.get(Person, person_id)
    if not person:
        raise NotFoundError("Esa persona no existe")
    if person.user_id and person.user_id != user.id:
        raise ConflictError("Esa persona ya fue reclamada por otra cuenta")
    other = session.exec(select(Person).where(Person.user_id == user.id)).first()
    if other and other.id != person.id:
        raise ConflictError("Tu cuenta ya está vinculada a otra persona")
    return person


def link_user(session: Session, person: Person, user: User) -> None:
    person.user_id = user.id
    session.add(person)


def my_person(session: Session, user: User) -> Person | None:
    return session.exec(select(Person).where(Person.user_id == user.id)).first()


def update_my_identity(session: Session, user: User, data: IdentityUpdate) -> Person:
    """La persona que reclamó su perfil corrige su nombre o nacimiento. El documento solo
    lo cambia el administrador de la plataforma."""
    person = my_person(session, user)
    if not person:
        raise NotFoundError("Tu cuenta no está vinculada a ninguna persona")
    changes = _identity_changes(data)
    if "document_type" in changes or "document_number" in changes:
        raise ForbiddenError(
            "El documento solo lo corrige el administrador de la plataforma"
        )
    _apply_identity(session, person, changes)
    session.commit()
    session.refresh(person)
    return person


def set_my_profile_hidden(session: Session, user: User, hidden: bool) -> Person:
    """Oculta o vuelve a mostrar el perfil de carrera (E13.4). Solo la cuenta que
    reclamó a la persona: no hay otro camino (ni la organización ni la plataforma)."""
    person = my_person(session, user)
    if not person:
        raise NotFoundError("Tu cuenta no está vinculada a ninguna persona")
    person.profile_hidden = hidden
    person.updated_at = get_datetime_utc()
    session.add(person)
    session.commit()
    session.refresh(person)
    return person
