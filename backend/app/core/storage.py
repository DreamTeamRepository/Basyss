"""Almacenamiento de archivos (fotos y escudos).

En desarrollo y tests, disco local servido en /media. En producción, DigitalOcean Spaces
(compatible con S3), con la misma interfaz. Se elige con STORAGE_BACKEND.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from app.core.config import settings

IMAGE_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/webp": (b"RIFF",),
}
IMAGE_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def detect_image_type(data: bytes) -> str | None:
    """El tipo real de la imagen según sus primeros bytes (no confiar en el nombre)."""
    for content_type, signatures in IMAGE_SIGNATURES.items():
        if any(data.startswith(signature) for signature in signatures):
            if content_type == "image/webp" and data[8:12] != b"WEBP":
                continue
            return content_type
    return None


class Storage(Protocol):
    def save(self, key: str, data: bytes) -> None: ...

    def delete(self, key: str) -> None: ...

    def url(self, key: str) -> str: ...


class LocalStorage:
    def __init__(self, base_dir: Path, base_url: str) -> None:
        self.base_dir = base_dir
        self.base_url = base_url.rstrip("/")

    def _path(self, key: str) -> Path:
        path = (self.base_dir / key).resolve()
        if not path.is_relative_to(self.base_dir.resolve()):
            raise ValueError("Clave de archivo inválida")
        return path

    def save(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def url(self, key: str) -> str:
        return f"{self.base_url}/{key}"


class S3Client(Protocol):
    """Lo que SpacesStorage usa del cliente S3 de boto3."""

    def put_object(self, **kwargs: Any) -> Any: ...

    def delete_object(self, **kwargs: Any) -> Any: ...


class SpacesStorage:
    """DigitalOcean Spaces. Los objetos son públicos de lectura y se sirven por el CDN.

    Las claves llevan un UUID (ver services/people.py), así que la URL no se adivina: quien la
    ve es porque la API se la dio, y la API no se la da al público para las fotos de menores.
    """

    def __init__(self, client: S3Client, bucket: str, public_url: str) -> None:
        self.client = client
        self.bucket = bucket
        self.public_url = public_url.rstrip("/")

    def save(self, key: str, data: bytes) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ACL="public-read",
            ContentType=detect_image_type(data) or "application/octet-stream",
            # La clave cambia con cada archivo nuevo: el contenido de una clave nunca cambia
            CacheControl="public, max-age=31536000, immutable",
        )

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def url(self, key: str) -> str:
        return f"{self.public_url}/{key}"


@lru_cache
def _spaces_storage() -> SpacesStorage:
    # boto3 suma ~45 MB de RAM al importarse: solo se carga si se usa Spaces
    import boto3  # type: ignore[import-untyped]

    client = boto3.client(
        "s3",
        endpoint_url=settings.SPACES_ENDPOINT,
        region_name=settings.SPACES_REGION,
        aws_access_key_id=settings.SPACES_ACCESS_KEY,
        aws_secret_access_key=settings.SPACES_SECRET_KEY,
    )
    assert settings.SPACES_BUCKET and settings.SPACES_CDN_URL  # los exige la config
    return SpacesStorage(client, settings.SPACES_BUCKET, settings.SPACES_CDN_URL)


def get_storage() -> Storage:
    if settings.STORAGE_BACKEND == "spaces":
        return _spaces_storage()
    return LocalStorage(Path(settings.MEDIA_DIR), settings.MEDIA_URL)
