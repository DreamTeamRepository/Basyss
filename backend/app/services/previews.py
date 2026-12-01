"""Vista previa de los links (Open Graph) para WhatsApp y otras apps que la arman (#56).

Los bots de vista previa no ejecutan JavaScript y muchos no piden HTML (no mandan
`Accept: text/html`), así que FastAPI les respondía 404. A ellos el servidor les devuelve el
`index.html` del frontend con los metadatos ya puestos. Los navegadores siguen igual.

Por ahora todas las rutas tienen la vista previa general de Basyss. Las páginas públicas
(#47) suman la suya (torneo, fixture, tabla, partido) en `preview_for`, sin revelar
organizaciones que no son públicas (ADR 0003).
"""

from dataclasses import dataclass
from html import escape
from pathlib import Path

from app.core.config import settings

# Fragmentos del User-Agent de los bots que arman vistas previas de links
PREVIEW_BOTS = (
    "whatsapp",
    "facebookexternalhit",
    "facebot",
    "twitterbot",
    "telegrambot",
    "slackbot",
    "linkedinbot",
    "discordbot",
    "skypeuripreview",
    "pinterest",
)

# Rutas que no son páginas del frontend
NOT_PAGES = ("/api/", "/media/", "/assets/", "/docs", "/redoc")

IMAGE_PATH = "/assets/images/og-basyss.png"
IMAGE_WIDTH = 1200
IMAGE_HEIGHT = 630

FALLBACK_HTML = (
    '<!doctype html><html lang="es"><head><meta charset="utf-8"><title></title>'
    "</head><body></body></html>"
)


@dataclass(frozen=True)
class Preview:
    title: str
    description: str
    url: str
    image: str


def is_preview_bot(user_agent: str) -> bool:
    agent = user_agent.lower()
    return any(bot in agent for bot in PREVIEW_BOTS)


def is_page(path: str) -> bool:
    return not path.startswith(NOT_PAGES)


def preview_for(path: str) -> Preview:
    base = settings.FRONTEND_HOST.rstrip("/")
    return Preview(
        title=f"{settings.PROJECT_NAME}: fixture, tabla y resultados",
        description="Torneos de básquet de tu liga, para seguir y compartir.",
        url=f"{base}{path}",
        image=f"{base}{IMAGE_PATH}",
    )


def render(index_html: str, preview: Preview) -> str:
    """El `index.html` con el título y los metadatos de la vista previa."""
    title = escape(preview.title)
    tags = "\n".join(
        f'    <meta {attribute}="{name}" content="{escape(value)}" />'
        for attribute, name, value in (
            ("property", "og:type", "website"),
            ("property", "og:site_name", settings.PROJECT_NAME),
            ("property", "og:locale", "es_AR"),
            ("property", "og:title", preview.title),
            ("property", "og:description", preview.description),
            ("property", "og:url", preview.url),
            ("property", "og:image", preview.image),
            ("property", "og:image:width", str(IMAGE_WIDTH)),
            ("property", "og:image:height", str(IMAGE_HEIGHT)),
            ("name", "twitter:card", "summary_large_image"),
            ("name", "description", preview.description),
        )
    )
    start = index_html.find("<title>")
    end = index_html.find("</title>", start)
    if start != -1 and end != -1:
        index_html = (
            index_html[:start] + f"<title>{title}</title>" + index_html[end + 8 :]
        )
    return index_html.replace("</head>", f"{tags}\n  </head>", 1)


def read_index(frontend_dir: Path) -> str:
    index = frontend_dir / "index.html"
    return index.read_text(encoding="utf-8") if index.is_file() else FALLBACK_HTML
