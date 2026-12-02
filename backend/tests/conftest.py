import os
import tempfile

# Antes de importar la app: usar la base de tests ("<base>_test"), no la de desarrollo,
# y guardar los archivos subidos en una carpeta temporal.
os.environ["TESTING"] = "1"
os.environ["MEDIA_DIR"] = tempfile.mkdtemp(prefix="basquetapp-media-")

from collections.abc import Generator  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from hypothesis import settings as hypothesis_settings  # noqa: E402
from sqlalchemy import create_engine, make_url, text  # noqa: E402
from sqlmodel import Session  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.db import engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from tests.utils.user import authentication_token_from_email  # noqa: E402
from tests.utils.utils import get_superuser_token_headers  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Pruebas de propiedades (ADR 0011): en el CI, siempre los mismos ejemplos, para que un
# rojo se pueda repetir y no aparezca de casualidad en otro PR.
hypothesis_settings.register_profile("ci", derandomize=True, print_blob=True)
if os.environ.get("CI"):
    hypothesis_settings.load_profile("ci")


def _recreate_test_database() -> None:
    """Borra y crea la base de tests, y le aplica todas las migraciones."""
    url = make_url(str(settings.DATABASE_URL))
    assert url.database and url.database.endswith("_test"), url.database
    admin_engine = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    with admin_engine.connect() as connection:
        connection.execute(
            text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)')
        )
        connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin_engine.dispose()

    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "app/alembic"))
    command.upgrade(alembic_config, "head")


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session]:
    _recreate_test_database()
    with Session(engine) as session:
        init_db(session)
        yield session


@pytest.fixture(scope="module")
def client() -> Generator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def superuser_token_headers(client: TestClient) -> dict[str, str]:
    return get_superuser_token_headers(client)


@pytest.fixture(scope="module")
def normal_user_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db
    )
