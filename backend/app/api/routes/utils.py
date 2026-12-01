from typing import Any

from fastapi import APIRouter, Depends
from pydantic.networks import EmailStr

from app.api.deps import get_current_active_superuser
from app.core.config import settings
from app.errors import UnavailableError
from app.models import Message, PublicSettings
from app.utils import generate_test_email, send_email

router = APIRouter(prefix="/utils", tags=["utils"])


@router.post(
    "/test-email/",
    dependencies=[Depends(get_current_active_superuser)],
    status_code=201,
)
def test_email(email_to: EmailStr) -> Message:
    """
    Test emails.
    """
    if not settings.emails_enabled:
        raise UnavailableError("El email no está configurado")
    email_data = generate_test_email(email_to=email_to)
    send_email(
        email_to=email_to,
        subject=email_data.subject,
        html_content=email_data.html_content,
    )
    return Message(message="Test email sent")


@router.get("/settings/", response_model=PublicSettings)
def read_public_settings() -> Any:
    """Lo que la interfaz necesita saber de la configuración (por ejemplo, si hay email)."""
    return PublicSettings(emails_enabled=settings.emails_enabled)


@router.get("/health-check/")
async def health_check() -> bool:
    return True


# UptimeRobot (plan gratis) y otros monitores consultan con HEAD: sin esto, 405
@router.head("/health-check/", include_in_schema=False)
async def health_check_head() -> None:
    return None
