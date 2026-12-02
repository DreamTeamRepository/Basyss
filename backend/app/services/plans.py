"""Planes y las funciones que habilita cada uno (E10.5).

Las rutas y pantallas consultan el plan de la organización (`require_feature`), nunca
condiciones sueltas: cambiar qué incluye un plan se hace acá y vale para todas.
"""

from sqlmodel import Session, col, select

from app.errors import ConflictError, NotFoundError
from app.models import Plan, PlanCreate, PlanPublic, PlanUpdate


def to_public(plan: Plan) -> PlanPublic:
    return PlanPublic.model_validate(plan, from_attributes=True)


def list_plans(session: Session) -> list[Plan]:
    return list(session.exec(select(Plan).order_by(col(Plan.created_at))).all())


def get_plan(session: Session, code: str) -> Plan:
    plan = session.exec(select(Plan).where(Plan.code == code)).first()
    if not plan:
        raise NotFoundError("Plan no encontrado")
    return plan


def create_plan(session: Session, data: PlanCreate) -> Plan:
    if session.exec(select(Plan).where(Plan.code == data.code)).first():
        raise ConflictError("Ya hay un plan con ese código")
    plan = Plan(code=data.code, name=data.name, features=sorted(set(data.features)))
    session.add(plan)
    session.commit()
    session.refresh(plan)
    return plan


def update_plan(session: Session, plan: Plan, data: PlanUpdate) -> Plan:
    if data.name is not None:
        plan.name = data.name
    if data.features is not None:
        plan.features = sorted(set(data.features))
    session.add(plan)
    session.commit()
    session.refresh(plan)
    return plan
