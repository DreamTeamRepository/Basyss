"""Health check: lo usan el deploy (GET) y UptimeRobot (HEAD)."""

from fastapi.testclient import TestClient

from app.core.config import settings

URL = f"{settings.API_V1_STR}/utils/health-check/"


def test_health_check_get(client: TestClient) -> None:
    r = client.get(URL)
    assert r.status_code == 200
    assert r.json() is True


def test_health_check_head(client: TestClient) -> None:
    r = client.head(URL)
    assert r.status_code == 200
    assert r.content == b""
