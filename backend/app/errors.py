"""Errores de dominio. app/main.py los traduce a respuestas HTTP con su status."""


class DomainError(Exception):
    status_code = 400

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(DomainError):
    status_code = 404


class ForbiddenError(DomainError):
    status_code = 403


class ConflictError(DomainError):
    status_code = 409


class UnprocessableError(DomainError):
    """Un dato que se entiende pero no se puede usar (por ejemplo, un delegado que no
    tiene ese rol en la organización)."""

    status_code = 422


class UnavailableError(DomainError):
    """La función depende de algo que no está configurado (por ejemplo, el email)."""

    status_code = 503


class TooManyRequestsError(DomainError):
    """Demasiados pedidos de un mismo origen (por ejemplo, votos desde una misma IP)."""

    status_code = 429
