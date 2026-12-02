"""Fotos en DigitalOcean Spaces (#54): la misma API que con disco local, contra un doble de S3."""

from collections.abc import Generator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlmodel import Session

from app.core import storage as storage_module
from app.core.config import Settings, settings
from app.core.storage import LocalStorage, SpacesStorage, get_storage
from app.main import app
from app.models import OrgRole
from tests.utils.organization import create_member, create_organization

API = settings.API_V1_STR
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
CDN = "https://basyss-prod.nyc3.cdn.digitaloceanspaces.com"


class FakeS3:
    """Lo mínimo de un bucket S3: guarda lo que se sube y lo borra."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict[str, Any]] = {}

    def put_object(self, **kwargs: Any) -> None:
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = kwargs

    def delete_object(self, **kwargs: Any) -> None:
        self.objects.pop((kwargs["Bucket"], kwargs["Key"]), None)


@pytest.fixture
def s3() -> Generator[FakeS3]:
    fake = FakeS3()
    app.dependency_overrides[get_storage] = lambda: SpacesStorage(
        fake, "basyss-prod", CDN + "/"
    )
    yield fake
    app.dependency_overrides.pop(get_storage, None)


def _org_admin(client: TestClient, db: Session) -> tuple[str, dict[str, str]]:
    org = create_organization(db)
    return org.slug, create_member(db, client, org, OrgRole.ORG_ADMIN).headers


def _create_person(client: TestClient, slug: str, headers: dict[str, str]) -> str:
    r = client.post(
        f"{API}/orgs/{slug}/people",
        headers=headers,
        json={
            "first_name": "Ana",
            "last_name": "Spaces",
            "birth_date": date(1995, 3, 2).isoformat(),
            "document_type": "dni",
            "document_number": "41234567",
            "roles": ["player"],
        },
    )
    assert r.status_code == 200, r.text
    return str(r.json()["person_id"])


def test_photo_in_spaces(client: TestClient, db: Session, s3: FakeS3) -> None:
    slug, headers = _org_admin(client, db)
    person_id = _create_person(client, slug, headers)
    url = f"{API}/orgs/{slug}/people/{person_id}/photo"

    r = client.put(url, headers=headers, files={"file": ("foto.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    photo_url = r.json()["photo_url"]
    assert photo_url.startswith(f"{CDN}/people/{person_id}/")
    assert photo_url.endswith(".png")

    [(bucket, key)] = s3.objects
    stored = s3.objects[(bucket, key)]
    assert bucket == "basyss-prod"
    assert photo_url == f"{CDN}/{key}"
    assert stored["Body"] == PNG
    assert stored["ACL"] == "public-read"
    assert stored["ContentType"] == "image/png"

    # Otra foto reemplaza a la anterior y la borra del bucket
    r = client.put(url, headers=headers, files={"file": ("f.png", PNG, "image/png")})
    assert r.status_code == 200
    assert list(s3.objects) != [(bucket, key)]
    assert len(s3.objects) == 1

    r = client.delete(url, headers=headers)
    assert r.json()["photo_url"] is None
    assert s3.objects == {}


def test_storage_contract(tmp_path: Any) -> None:
    """Las dos implementaciones cumplen lo mismo: guardar, dar la URL y borrar."""
    fake = FakeS3()
    for storage, base_url in (
        (LocalStorage(tmp_path, "/media/"), "/media"),
        (SpacesStorage(fake, "b", CDN), CDN),
    ):
        storage.save("people/x/a.png", PNG)
        assert storage.url("people/x/a.png") == f"{base_url}/people/x/a.png"
        storage.delete("people/x/a.png")
        storage.delete("people/x/a.png")  # borrar lo que no está no falla
    assert not (tmp_path / "people/x/a.png").exists()
    assert fake.objects == {}


def test_local_storage_rejects_paths_outside(tmp_path: Any) -> None:
    with pytest.raises(ValueError):
        LocalStorage(tmp_path, "/media").save("../afuera.png", PNG)


def test_spaces_selected_by_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    spaces = {
        "STORAGE_BACKEND": "spaces",
        "SPACES_ENDPOINT": "https://nyc3.digitaloceanspaces.com",
        "SPACES_REGION": "nyc3",
        "SPACES_BUCKET": "basyss-prod",
        "SPACES_ACCESS_KEY": "clave",
        "SPACES_SECRET_KEY": "secreto",
        "SPACES_CDN_URL": CDN,
    }
    storage_module._spaces_storage.cache_clear()
    with monkeypatch.context() as m:
        for name, value in spaces.items():
            m.setattr(settings, name, value)
        storage = get_storage()
    storage_module._spaces_storage.cache_clear()
    assert isinstance(storage, SpacesStorage)
    assert storage.bucket == "basyss-prod"
    assert storage.url("k.png") == f"{CDN}/k.png"
    assert isinstance(get_storage(), LocalStorage)


def test_spaces_requires_its_settings() -> None:
    with pytest.raises(ValidationError, match="SPACES_BUCKET"):
        Settings(
            STORAGE_BACKEND="spaces",
            SPACES_ENDPOINT="https://nyc3.digitaloceanspaces.com",
            SPACES_REGION="nyc3",
            SPACES_ACCESS_KEY="clave",
            SPACES_SECRET_KEY="secreto",
            SPACES_CDN_URL=CDN,
        )
