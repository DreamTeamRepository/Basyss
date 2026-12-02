import warnings
from pathlib import Path
from typing import Literal, Self

from pydantic import (
    EmailStr,
    HttpUrl,
    PostgresDsn,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
    )
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str
    # 60 minutes * 24 hours * 8 days = 8 days
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8
    FRONTEND_HOST: str = "http://localhost:5173"
    FASTAPI_ENV: Literal["development"] | None = None

    PROJECT_NAME: str
    SENTRY_DSN: HttpUrl | None = None
    DATABASE_URL: PostgresDsn
    # Con TESTING=1 (lo pone tests/conftest.py) se usa una base aparte, "<base>_test",
    # que los tests recrean en cada corrida sin tocar la de desarrollo.
    TESTING: bool = False

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _use_psycopg_driver(cls, value: str | PostgresDsn) -> str:
        database_url = str(value)
        for scheme in ("postgres://", "postgresql://"):
            if database_url.startswith(scheme):
                return database_url.replace(scheme, "postgresql+psycopg://", 1)
        return database_url

    @model_validator(mode="after")
    def _use_test_database(self) -> Self:
        if self.TESTING:
            base, _, name = str(self.DATABASE_URL).rpartition("/")
            if not name.endswith("_test"):
                self.DATABASE_URL = PostgresDsn(f"{base}/{name}_test")
        return self

    INVITATION_EXPIRE_DAYS: int = 7

    # Archivos subidos (fotos y escudos); ver app/core/storage.py.
    # "local": disco, servido en MEDIA_URL (desarrollo y tests). "spaces": DigitalOcean Spaces (producción).
    STORAGE_BACKEND: Literal["local", "spaces"] = "local"
    MEDIA_DIR: str = str(Path(__file__).resolve().parents[2] / "media")
    MEDIA_URL: str = "/media"
    SPACES_ENDPOINT: str | None = None
    SPACES_REGION: str | None = None
    SPACES_BUCKET: str | None = None
    SPACES_ACCESS_KEY: str | None = None
    SPACES_SECRET_KEY: str | None = None
    # URL pública de los objetos (el CDN del bucket)
    SPACES_CDN_URL: str | None = None

    @model_validator(mode="after")
    def _require_spaces_settings(self) -> Self:
        if self.STORAGE_BACKEND == "spaces":
            missing = [
                name
                for name in (
                    "SPACES_ENDPOINT",
                    "SPACES_REGION",
                    "SPACES_BUCKET",
                    "SPACES_ACCESS_KEY",
                    "SPACES_SECRET_KEY",
                    "SPACES_CDN_URL",
                )
                if not getattr(self, name)
            ]
            if missing:
                raise ValueError(
                    f"STORAGE_BACKEND=spaces necesita {', '.join(missing)}"
                )
        return self

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    EMAIL_TEST_USER: EmailStr = "test@example.com"
    FIRST_SUPERUSER: EmailStr
    FIRST_SUPERUSER_PASSWORD: str

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.FASTAPI_ENV == "development":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        for host in self.DATABASE_URL.hosts():
            self._check_default_secret("DATABASE_URL password", host["password"])
        self._check_default_secret(
            "FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD
        )

        return self


settings = Settings()  # type: ignore # ty: ignore[unused-ignore-comment]
