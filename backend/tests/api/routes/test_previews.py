"""Vista previa de links para WhatsApp y otras apps (#56)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services import previews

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


def test_browsers_and_api_are_not_touched(client: TestClient) -> None:
    # Un navegador sin Accept de HTML sigue igual que antes (404 en JSON)
    r = client.get(
        "/liga-empresarial/tabla",
        headers={"user-agent": CHROME, "accept": "application/json"},
    )
    assert r.status_code == 404
    # La API no se intercepta aunque la pida un bot
    r = client.get(
        f"{settings.API_V1_STR}/utils/health-check/", headers={"user-agent": WHATSAPP}
    )
    assert r.json() is True
    # POST tampoco
    r = client.post("/liga-empresarial/tabla", headers={"user-agent": WHATSAPP})
    assert r.status_code != 200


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
