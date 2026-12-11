"""Vista previa de links para WhatsApp y otras apps (#56)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.services import previews
from tests.api.routes.test_standings import Tabla

WHATSAPP = "WhatsApp/2.23.20.0 A"
FACEBOOK = "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)"
CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0 Safari/537.36"


@pytest.mark.parametrize("agent", [WHATSAPP, FACEBOOK])
def test_bots_get_the_page_with_open_graph(client: TestClient, agent: str) -> None:
    # Sin Accept: text/html, como muchos bots
    r = client.get(
        "/liga-empresarial/tabla", headers={"user-agent": agent, "accept": "*/*"}
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    base = settings.FRONTEND_HOST.rstrip("/")
    assert (
        f'<meta property="og:url" content="{base}/liga-empresarial/tabla" />' in r.text
    )
    assert (
        f'<meta property="og:image" content="{base}/assets/images/og-basyss.png" />'
        in r.text
    )
    assert (
        f'<meta property="og:title" content="{settings.PROJECT_NAME}: fixture' in r.text
    )
    assert "<title>" in r.text


def test_landing_has_its_own_preview(client: TestClient) -> None:
    r = client.get("/", headers={"user-agent": WHATSAPP, "accept": "*/*"})
    base = settings.FRONTEND_HOST.rstrip("/")
    assert r.status_code == 200
    assert (
        f"<title>{settings.PROJECT_NAME} · {previews.LANDING_TITLE}</title>" in r.text
    )
    assert (
        f'<meta property="og:image" content="{base}/assets/images/og-portada.png" />'
        in r.text
    )
    assert f'<meta property="og:url" content="{base}/" />' in r.text


def test_api_is_not_intercepted(client: TestClient) -> None:
    # La API no se intercepta aunque la pida un bot, y un navegador pasa derecho.
    # (Las páginas para navegadores las sirve app.frontend; en los tests no hay build.)
    for agent in (WHATSAPP, CHROME):
        r = client.get(
            f"{settings.API_V1_STR}/utils/health-check/", headers={"user-agent": agent}
        )
        assert r.json() is True
    r = client.get(
        f"{settings.API_V1_STR}/utils/settings/", headers={"user-agent": FACEBOOK}
    )
    assert r.headers["content-type"] == "application/json"


def test_render_escapes_and_replaces_title() -> None:
    preview = previews.Preview(
        title='Liga "A" & <B>',
        description="Tabla",
        url="https://basyss.phyros.net/a",
        image="https://basyss.phyros.net/i.png",
    )
    html = previews.render(
        "<html><head><title>Basyss</title></head><body></body></html>", preview
    )
    assert "<title>Liga &quot;A&quot; &amp; &lt;B&gt;</title>" in html
    assert 'content="Liga &quot;A&quot; &amp; &lt;B&gt;"' in html
    assert html.count("<title>") == 1
    assert html.index('property="og:title"') < html.index("</head>")


def test_read_index(tmp_path: Path) -> None:
    assert previews.read_index(tmp_path) == previews.FALLBACK_HTML
    (tmp_path / "index.html").write_text("<html>vite</html>", encoding="utf-8")
    assert previews.read_index(tmp_path) == "<html>vite</html>"


def test_bot_detection() -> None:
    assert previews.is_preview_bot(WHATSAPP)
    assert previews.is_preview_bot("TelegramBot (like TwitterBot)")
    assert not previews.is_preview_bot(CHROME)
    assert previews.is_page("/liga/tabla")
    assert not previews.is_page("/api/v1/utils/health-check/")
    assert not previews.is_page("/assets/index.js")


def test_public_pages_have_their_own_preview(client: TestClient, db: Session) -> None:
    """E5.6: el torneo y el partido públicos muestran su nombre; una organización que no
    existe muestra la vista previa general (no revela cuáles hay)."""
    tabla = Tabla(client, db)
    tabla.result(tabla.games[0], {"home_score": 70, "away_score": 61})
    slug = tabla.liga.organization.slug
    t = tabla.liga.tournament

    def title(path: str) -> str:
        r = client.get(path, headers={"user-agent": WHATSAPP, "accept": "*/*"})
        assert r.status_code == 200
        return r.text.split("<title>")[1].split("</title>")[0]

    assert tabla.liga.organization.name in title(f"/{slug}")
    assert "· " in title(f"/{slug}/torneos/{t}")
    game = title(f"/{slug}/torneos/{t}/partidos/{tabla.games[0]['id']}")
    assert "70 - 61" in game
    assert "fixture, tabla y resultados" in title("/no-existe-esta-liga")


def test_ranking_has_its_own_preview(client: TestClient) -> None:
    """E13.3: el link del ranking lleva la categoría y la zona en el título."""

    def page(query: str) -> str:
        r = client.get(
            f"/ranking{query}", headers={"user-agent": WHATSAPP, "accept": "*/*"}
        )
        assert r.status_code == 200
        return r.text

    def title(text: str) -> str:
        return text.split("<title>")[1].split("</title>")[0]

    catalog = client.get(f"{settings.API_V1_STR}/ranking-categories").json()["data"]
    maxi = next(
        c["id"] for c in catalog if c["name"] == "Maxi +35" and c["gender"] == "male"
    )
    city = page(f"?categoria={maxi}&ciudad=14042170")
    assert title(city) == "Ranking Maxi +35 masculino · Villa María"
    base = settings.FRONTEND_HOST.rstrip("/")
    assert (
        f'<meta property="og:url" content="{base}/ranking?categoria={maxi}'
        "&amp;ciudad=14042170" in city
    )
    assert (
        f'<meta property="og:image" content="{base}/assets/images/og-basyss.png" />'
        in city
    )
    assert title(page(f"?categoria={maxi}&provincia=14")) == (
        "Ranking Maxi +35 masculino · Córdoba"
    )
    assert title(page(f"?categoria={maxi}")) == "Ranking Maxi +35 masculino"
    general = f"{previews.RANKING_TITLE} · {settings.PROJECT_NAME}"
    assert title(page("")) == general
    assert title(page("?categoria=no-es-un-id&ciudad=1")) == general
    assert title(page(f"?categoria={maxi}&ciudad=no-existe")) == general
    assert (
        title(page("?categoria=00000000-0000-0000-0000-000000000000&ciudad=1"))
        == general
    )
