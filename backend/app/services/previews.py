"""Vista previa de los links (Open Graph) para WhatsApp y otras apps que la arman (#56).

Los bots de vista previa no ejecutan JavaScript y muchos no piden HTML (no mandan
`Accept: text/html`), así que FastAPI les respondía 404. A ellos el servidor les devuelve el
`index.html` del frontend con los metadatos ya puestos. Los navegadores siguen igual.

La portada (`/`) tiene la suya, para quien organiza una liga; el resto, la general.
Las páginas públicas (#47) suman la suya (torneo, fixture, tabla, partido) en
`preview_for`, sin revelar organizaciones que no son públicas (ADR 0003). El perfil de
carrera por link propio (`/j/<link>`, E13.2) también, con la imagen general (ADR 0012) y
nunca para un menor (que no tiene perfil). El ranking (`/ranking`, E13.3) arma la suya
con los filtros del link ("Ranking Maxi +35 masculino · Villa María"), con la imagen
general.
"""

import contextlib
import uuid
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
# La portada (/) es para quien organiza una liga: su propio titular e imagen.
LANDING_IMAGE_PATH = "/assets/images/og-portada.png"
LANDING_TITLE = "Tu liga de básquet, en vivo"
LANDING_DESCRIPTION = (
    "Resultados, planilla FIBA, tabla y líderes de tu liga, cargados desde la mesa "
    "y en un link para WhatsApp."
)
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


def preview_for(path: str, query: str = "") -> Preview:
    """La vista previa de la página: la de la organización, el torneo o el partido si son
    públicos (#47 y E5.6); si no, la general (sin revelar qué organizaciones existen)."""
    base = settings.FRONTEND_HOST.rstrip("/")
    if path.strip("/") == "":
        return Preview(
            title=f"{settings.PROJECT_NAME} · {LANDING_TITLE}",
            description=LANDING_DESCRIPTION,
            url=f"{base}/",
            image=f"{base}{LANDING_IMAGE_PATH}",
        )
    if path.strip("/") == RANKING_PATH:
        return Preview(
            *_ranking_preview(query),
            url=f"{base}/{RANKING_PATH}" + (f"?{query}" if query else ""),
            image=f"{base}{IMAGE_PATH}",
        )
    title, description = (
        f"{settings.PROJECT_NAME}: fixture, tabla y resultados",
        "Torneos de básquet de tu liga, para seguir y compartir.",
    )
    with contextlib.suppress(Exception):
        title, description = _public_preview(path) or (title, description)
    return Preview(
        title=title,
        description=description,
        url=f"{base}{path}",
        image=f"{base}{IMAGE_PATH}",
    )


def _public_preview(path: str) -> tuple[str, str] | None:
    from sqlmodel import Session, select

    from app.core.db import engine
    from app.models import Feature, Organization, Plan
    from app.services import schedule, tournaments

    parts = [p for p in path.split("/") if p]
    if not parts:
        return None
    if parts[0] == "j" and len(parts) == 2:
        return _profile_preview(parts[1])
    with Session(engine) as session:
        org = session.exec(
            select(Organization).where(Organization.slug == parts[0])
        ).first()
        plan = session.get(Plan, org.plan_id) if org else None
        if (
            not org
            or not plan
            or not org.is_active
            or Feature.PUBLIC_SITE not in plan.features
        ):
            return None
        if len(parts) < 3 or parts[1] != "torneos":
            return org.name, f"Torneos, fixture y tablas de {org.name}."
        tournament = tournaments.get_tournament(session, org, uuid.UUID(parts[2]))
        if len(parts) >= 5 and parts[3] == "partidos":
            game_id = uuid.UUID(parts[4])
            game = next(
                g
                for g in schedule.tournament_games(session, org, tournament.id)
                if g.id == game_id
            )
            played = game.home_score is not None and game.away_score is not None
            title = (
                f"{game.home.label} {game.home_score} - {game.away_score} {game.away.label}"
                if played
                else f"{game.home.label} vs. {game.away.label}"
            )
            return (
                f"{title} · {tournament.name}",
                f"{game.group_name} · {game.round_name} · {org.name}",
            )
        return (
            f"{tournament.name} · {org.name}",
            "Fixture, tabla de posiciones y resultados.",
        )


RANKING_PATH = "ranking"
RANKING_TITLE = "Ranking de jugadores"
RANKING_DESCRIPTION = (
    "Los jugadores de cada categoría por valoración promedio en los últimos 12 meses, "
    "por ciudad y por provincia."
)


def _ranking_preview(query: str) -> tuple[str, str]:
    """El título con la categoría de ranking y la zona del link
    (`?categoria=<id>&ciudad=<código>` o `&provincia=<código>`); si faltan o no
    existen, el general del ranking."""
    from urllib.parse import parse_qs

    from sqlmodel import Session

    from app.core.db import engine
    from app.domain.ranking import MIN_GAMES
    from app.models import RankingCategory, RankingZone
    from app.services import rankings

    general = f"{RANKING_TITLE} · {settings.PROJECT_NAME}", RANKING_DESCRIPTION
    params = {key: values[0] for key, values in parse_qs(query).items()}
    zone, code = (
        (RankingZone.CITY, params["ciudad"])
        if params.get("ciudad")
        else (RankingZone.PROVINCE, params.get("provincia", ""))
    )
    with contextlib.suppress(Exception), Session(engine) as session:
        category = session.get(RankingCategory, uuid.UUID(params["categoria"]))
        if category is None:
            return general
        label = rankings.category_label(category).label
        if not code:
            return f"Ranking {label}", RANKING_DESCRIPTION
        place = rankings.zone_public(zone, code).name
        return (
            f"Ranking {label} · {place}",
            f"Los jugadores de {place} por valoración promedio en los últimos 12 "
            f"meses, con al menos {MIN_GAMES} partidos.",
        )
    return general


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _profile_preview(link: str) -> tuple[str, str] | None:
    """El perfil de carrera: el nombre y su carrera (partidos, puntos y organizaciones).
    None si no hay perfil (menor, link que no existe): queda la general."""
    from sqlmodel import Session

    from app.core.db import engine
    from app.errors import NotFoundError
    from app.services import career

    with Session(engine) as session:
        try:
            profile = career.public_profile(session, link)
        except NotFoundError:
            return None
    totals = profile.totals
    where = (
        profile.tournaments[0].organization_name
        if profile.organizations == 1
        else _count(profile.organizations, "organización", "organizaciones")
    )
    average = f"{totals.points_average:.1f}".replace(".", ",")
    description = (
        f"{_count(totals.games, 'partido', 'partidos')} · "
        f"{_count(totals.points, 'punto', 'puntos')} ({average} por partido) · "
        f"{where}"
    )
    if profile.is_demo:
        description += " · Datos de ejemplo"
    return f"{profile.name} · Perfil de carrera", description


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
