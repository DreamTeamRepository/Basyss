from sqlmodel import Session, create_engine, select

from app import crud
from app.core.config import settings
from app.models import Feature, Plan, User, UserCreate

engine = create_engine(str(settings.DATABASE_URL), pool_pre_ping=True)


# make sure all SQLModel models are imported (app.models) before initializing DB
# otherwise, SQLModel might fail to initialize relationships properly
# for more details: https://github.com/fastapi/full-stack-fastapi-template/issues/28

# Planes disponibles. Por ahora uno solo, gratis y con todas las funciones.
DEFAULT_PLANS: list[tuple[str, str, list[Feature]]] = [
    ("gratis", "Gratis", list(Feature)),
]


def init_db(session: Session) -> None:
    # Tables are created with Alembic migrations (scripts/prestart.sh)

    for code, name, features in DEFAULT_PLANS:
        plan = session.exec(select(Plan).where(Plan.code == code)).first()
        if not plan:
            session.add(Plan(code=code, name=name, features=list(features)))
    session.commit()

    user = session.exec(
        select(User).where(User.email == settings.FIRST_SUPERUSER)
    ).first()
    if not user:
        user_in = UserCreate(
            email=settings.FIRST_SUPERUSER,
            password=settings.FIRST_SUPERUSER_PASSWORD,
            is_superuser=True,
        )
        user = crud.create_user(session=session, user_create=user_in)
