"""Almacenamiento de archivos (fotos y escudos).

En desarrollo y tests, disco local servido en /media. En producción, DigitalOcean Spaces
(compatible con S3): se implementa en la etapa 5 con la misma interfaz.
"""

from pathlib import Path
from typing import Protocol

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


def get_storage() -> Storage:
    return LocalStorage(Path(settings.MEDIA_DIR), settings.MEDIA_URL)
