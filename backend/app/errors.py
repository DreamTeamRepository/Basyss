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


class UnavailableError(DomainError):
    """La función depende de algo que no está configurado (por ejemplo, el email)."""

    status_code = 503
