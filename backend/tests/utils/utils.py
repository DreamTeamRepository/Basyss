import itertools
import random
import string

from fastapi.testclient import TestClient

from app.core.config import settings


def random_lower_string() -> str:
    return "".join(random.choices(string.ascii_lowercase, k=32))


def random_email() -> str:
    return f"{random_lower_string()}@{random_lower_string()}.com"


# Documentos únicos en toda la corrida: la base de pruebas es una sola y cargar una
# persona con un documento que ya existe la vincula con esa (ADR 0006). Con documentos
# al azar, dos pruebas podían compartir a una persona sin saberlo (el jugador "C" que
# faltaba en `test_rankings.py::test_demo_organizations_never_count`). El rango no lo
# usan los documentos fijos de las pruebas ni los de la demo (90 a 92 millones).
_documents = itertools.count(70_000_000)


def unique_document() -> str:
    """Un DNI que ninguna otra persona de la base de pruebas tiene."""
    return str(next(_documents))


def get_superuser_token_headers(client: TestClient) -> dict[str, str]:
    login_data = {
        "username": settings.FIRST_SUPERUSER,
        "password": settings.FIRST_SUPERUSER_PASSWORD,
    }
    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=login_data)
    tokens = r.json()
    a_token = tokens["access_token"]
    headers = {"Authorization": f"Bearer {a_token}"}
    return headers
