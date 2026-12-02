"""Aceptación de la etapa 3 (#40): los dos formatos de la Liga Empresarial armados de
punta a punta, solo con llamadas HTTP, como lo hace la pantalla.

- **Actual**: temporada 2026, Primera masculino, cuartos de 8 minutos, sede SSD, los 7
  equipos con delegado y plantel (que carga cada delegado), Fase regular todos contra
  todos a una rueda (7 fechas, 21 partidos, una fecha libre por equipo) y Fase final con
  la Copa de Oro (1° a 4°: semis 1-4 y 2-3, final y tercer puesto) en paralelo con la
  Copa de Plata (5° a 7°, triangular). Después, la Fecha 1 programada en SSD con árbitro
  y planillero.
- **Anterior**: 8 equipos, Copa de Oro y Copa de Plata de 4, las dos de eliminación con
  tercer puesto.

Los usuarios entran por invitación: el email se intercepta para tomar el link, como si
la persona lo abriera.
"""

import re
import uuid
from collections import Counter
from collections.abc import Generator
from itertools import combinations
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from tests.utils.liga import LIGA_EMPRESARIAL
from tests.utils.utils import random_lower_string

API = settings.API_V1_STR
PASSWORD = "contraseña-de-prueba"
# Sábado 7 de marzo de 2026, en la hora de Argentina.
FECHA_1 = "2026-03-07"
# Un equipo de ejemplo para completar los 8 del formato anterior.
EQUIPO_DE_EJEMPLO = ("Equipo de ejemplo", "EJE")
SSD = "Sociedad Sportiva Devoto (SSD)"


@pytest.fixture
def emails() -> Generator[MagicMock]:
    with patch("app.services.organizations.send_email") as mocked:
        yield mocked


class ApiSession:
    """Alguien con sesión iniciada, que llama a la API de la organización."""

    def __init__(self, client: TestClient, headers: dict[str, str], slug: str) -> None:
        self.client = client
        self.headers = headers
        self.slug = slug

    def call(self, method: str, path: str, body: Any = None) -> Any:
        url = path if path.startswith("/") else f"/orgs/{self.slug}/{path}"
        kwargs: dict[str, Any] = {"headers": self.headers}
        if body is not None:
            kwargs["json"] = body
        return getattr(self.client, method)(f"{API}{url}", **kwargs)

    def ok(self, method: str, path: str, body: Any = None) -> Any:
        r = self.call(method, path, body)
        assert r.status_code == 200, f"{method.upper()} {path}: {r.text}"
        return r.json()


class LigaEmpresarial:
    """La organización armada desde cero: la crea el administrador de la plataforma,
    con su primer administrador invitado por email."""

    def __init__(self, client: TestClient, emails: MagicMock) -> None:
        self.client = client
        self.emails = emails
        self.slug = f"liga-empresarial-{random_lower_string()[:8]}"
        r = client.post(
            f"{API}/login/access-token",
            data={
                "username": settings.FIRST_SUPERUSER,
                "password": settings.FIRST_SUPERUSER_PASSWORD,
            },
        )
        platform = ApiSession(
            client, {"Authorization": f"Bearer {r.json()['access_token']}"}, self.slug
        )
        admin_email = self.email("admin")
        organization = platform.ok(
            "post",
            "/organizations/",
            {
                "name": "Liga Empresarial de Básquet",
                "slug": self.slug,
                "admin_email": admin_email,
            },
        )
        assert organization["slug"] == self.slug
        self.admin = self.accept(admin_email, "Administración de la Liga")
        assert self.admin.ok("get", "")["roles"] == ["org_admin"]

    def email(self, who: str) -> str:
        return f"{who}-{uuid.uuid4().hex[:8]}@example.com"

    def accept(self, email: str, full_name: str) -> ApiSession:
        """Abre el link del último email que recibió `email` y crea su cuenta."""
        sent = [c for c in self.emails.call_args_list if c.kwargs["email_to"] == email]
        assert sent, f"No llegó ningún email a {email}"
        match = re.search(
            r"invitacion\?token=([\w-]+)", sent[-1].kwargs["html_content"]
        )
        assert match
        r = self.client.post(
            f"{API}/invitations/{match.group(1)}/accept",
            json={"full_name": full_name, "password": PASSWORD},
        )
        assert r.status_code == 200, r.text
        token = r.json()["access_token"]
        return ApiSession(self.client, {"Authorization": f"Bearer {token}"}, self.slug)

    def invite(self, role: str, full_name: str) -> tuple[ApiSession, str]:
        """Invita a alguien con ese rol; devuelve su sesión y su id de usuario."""
        email = self.email(role)
        self.admin.ok("post", "invitations", {"email": email, "role": role})
        member = self.accept(email, full_name)
        return member, member.ok("get", "/users/me")["id"]

    def ok(self, method: str, path: str, body: Any = None) -> Any:
        return self.admin.ok(method, path, body)

    def tournament(self, name: str, ruleset: dict[str, Any]) -> dict[str, Any]:
        season = self.ok("post", "seasons", {"name": "2026"})
        category = self.ok("post", "categories", {"name": "Primera", "gender": "male"})
        tournament: dict[str, Any] = self.ok(
            "post",
            "tournaments",
            {
                "name": name,
                "season_id": season["id"],
                "category_id": category["id"],
                "ruleset": ruleset,
            },
        )
        return tournament


def labels(sides: list[dict[str, Any]]) -> list[str]:
    return [side["label"] for side in sides]


def bracket(rounds: list[dict[str, Any]]) -> list[tuple[str, list[tuple[str, str]]]]:
    return [
        (r["name"], [(m["home"]["label"], m["away"]["label"]) for m in r["matchups"]])
        for r in rounds
    ]


def check_round_robin(rounds: list[dict[str, Any]], teams: list[str]) -> None:
    """Todos contra todos a una rueda: cada par se cruza una sola vez, nadie juega dos
    veces en una fecha y, con cantidad impar, cada equipo tiene una sola fecha libre."""
    n = len(teams)
    assert len(rounds) == (n if n % 2 else n - 1)
    assert [r["name"] for r in rounds] == [
        f"Fecha {i}" for i in range(1, len(rounds) + 1)
    ]
    pairs = [
        frozenset((g["home"]["label"], g["away"]["label"]))
        for r in rounds
        for g in r["games"]
    ]
    assert len(pairs) == n * (n - 1) // 2
    assert set(pairs) == {frozenset(p) for p in combinations(teams, 2)}
    for r in rounds:
        playing = [
            label for g in r["games"] for label in labels([g["home"], g["away"]])
        ]
        assert len(playing) == len(set(playing)) == n - n % 2
        assert len(r["byes"]) == n % 2
        assert all(g["status"] == "scheduled" for g in r["games"])
    byes = Counter(label for r in rounds for label in labels(r["byes"]))
    assert byes == (Counter(teams) if n % 2 else Counter())


def test_formato_actual(client: TestClient, emails: MagicMock) -> None:
    liga = LigaEmpresarial(client, emails)

    # --- Temporada, categoría, torneo con reglamento propio y sede ---------------------
    tournament = liga.tournament("Liga Empresarial", {"period_minutes": 8})
    assert tournament["season"]["name"] == "2026"
    assert (tournament["category"]["name"], tournament["category"]["gender"]) == (
        "Primera",
        "male",
    )
    assert tournament["effective_ruleset"]["period_minutes"] == 8
    assert tournament["fiba_ruleset"]["period_minutes"] == 10
    assert tournament["differs_from_fiba"] == ["period_minutes"]
    t = f"tournaments/{tournament['id']}"
    venue = liga.ok(
        "post",
        "venues",
        {
            "name": SSD,
            "address": "Bv. Sarmiento 50",
            "city": "Devoto",
            "province": "Córdoba",
        },
    )

    # --- Equipos con delegado e inscripción --------------------------------------------
    teams = [
        liga.ok("post", "teams", {"name": n, "short_name": s})
        for n, s in LIGA_EMPRESARIAL
    ]
    names = [team["name"] for team in teams]
    delegates: list[ApiSession] = []
    for team in teams:
        delegate, user_id = liga.invite("delegate", f"Delegado de {team['short_name']}")
        shown = liga.ok("post", f"teams/{team['id']}/delegates", {"user_id": user_id})
        assert [d["user_id"] for d in shown["delegates"]] == [user_id]
        delegates.append(delegate)
    # Cada delegado ve solo el equipo que representa.
    for delegate, team in zip(delegates, teams, strict=True):
        mine = delegate.ok("get", "teams?mine=true")["data"]
        assert [t["id"] for t in mine] == [team["id"]]

    registrations = liga.ok(
        "post", f"{t}/registrations", {"team_ids": [team["id"] for team in teams]}
    )["data"]
    assert sorted(r["team"]["name"] for r in registrations) == sorted(names)
    by_team = {r["team"]["id"]: r for r in registrations}
    registrations = [by_team[team["id"]] for team in teams]

    # --- Planteles: los carga el delegado de cada equipo -------------------------------
    for i, (delegate, registration) in enumerate(
        zip(delegates, registrations, strict=True)
    ):
        roster = f"{t}/registrations/{registration['id']}/roster"
        for number in range(1, 9):
            delegate.ok(
                "post",
                f"{roster}/new-player",
                {
                    "first_name": f"Jugador {number}",
                    "last_name": f"De {registration['team']['short_name']}",
                    "birth_date": "1990-05-10",
                    "document_type": "dni",
                    "document_number": f"{30 + i}{number:06d}",
                    "jersey_number": number * 3,
                },
            )
        shown = delegate.ok("get", roster)
        assert shown["can_manage"] is True
        assert (shown["count"], shown["active_count"]) == (8, 8)
    # Un delegado no toca el plantel de otro equipo, aunque lo pueda ver.
    other = f"{t}/registrations/{registrations[1]['id']}/roster"
    assert delegates[0].ok("get", other)["can_manage"] is False
    r = delegates[0].call(
        "post",
        f"{other}/new-player",
        {
            "first_name": "Colado",
            "last_name": "Ajeno",
            "birth_date": "1990-01-01",
            "document_type": "dni",
            "document_number": "29999999",
        },
    )
    assert r.status_code == 403, r.text
    # Ni arma el formato.
    assert delegates[0].call("post", f"{t}/stages", {"name": "Otra"}).status_code == 403

    # --- Fase regular: todos contra todos a una rueda ----------------------------------
    regular = liga.ok("post", f"{t}/stages", {"name": "Fase regular"})
    fase_regular = liga.ok(
        "post",
        f"{t}/stages/{regular['id']}/groups",
        {
            "name": "Fase regular",
            "format": "round_robin",
            "legs": 1,
            "slots": {"registration_ids": [r["id"] for r in registrations]},
        },
    )
    assert labels(fase_regular["slots"]) == names
    assert [s["seed"] for s in fase_regular["slots"]] == list(range(1, 8))
    fixture_regular = liga.ok(
        "post", f"{t}/groups/{fase_regular['id']}/fixture/round-robin"
    )
    rounds = fixture_regular["rounds"]
    check_round_robin(rounds, names)
    assert sum(len(r["games"]) for r in rounds) == 21
    assert all(len(r["games"]) == 3 for r in rounds)

    # --- Fase final: Copa de Oro y Copa de Plata en paralelo ---------------------------
    final = liga.ok("post", f"{t}/stages", {"name": "Fase final"})
    oro = liga.ok(
        "post",
        f"{t}/stages/{final['id']}/groups",
        {
            "name": "Copa de Oro",
            "format": "knockout",
            "third_place": True,
            "slots": {
                "source_group_id": fase_regular["id"],
                "from_position": 1,
                "to_position": 4,
            },
        },
    )
    assert labels(oro["slots"]) == [f"{i}° de Fase regular" for i in range(1, 5)]
    # Un equipo juega un solo cuadro por fase: el 4° ya va a la Copa de Oro.
    plata_body: dict[str, Any] = {
        "name": "Copa de Plata",
        "format": "round_robin",
        "slots": {
            "source_group_id": fase_regular["id"],
            "from_position": 4,
            "to_position": 7,
        },
    }
    r = liga.admin.call("post", f"{t}/stages/{final['id']}/groups", plata_body)
    assert r.status_code == 409, r.text
    plata_body["slots"]["from_position"] = 5
    plata = liga.ok("post", f"{t}/stages/{final['id']}/groups", plata_body)
    assert labels(plata["slots"]) == [f"{i}° de Fase regular" for i in range(5, 8)]

    stages = liga.ok("get", f"{t}/stages")["data"]
    assert [(s["name"], s["order"]) for s in stages] == [
        ("Fase regular", 1),
        ("Fase final", 2),
    ]
    assert [(g["name"], g["format"]) for g in stages[1]["groups"]] == [
        ("Copa de Oro", "knockout"),
        ("Copa de Plata", "round_robin"),
    ]

    # Llave de la Copa de Oro: semis 1-4 y 2-3, final y tercer puesto.
    llave = liga.ok("post", f"{t}/groups/{oro['id']}/fixture/knockout")["rounds"]
    assert bracket(llave) == [
        (
            "Semifinal",
            [
                ("1° de Fase regular", "4° de Fase regular"),
                ("2° de Fase regular", "3° de Fase regular"),
            ],
        ),
        ("Final", [("Ganador del cruce 1", "Ganador del cruce 2")]),
        ("Tercer puesto", [("Perdedor del cruce 1", "Perdedor del cruce 2")]),
    ]
    semis = llave[0]["matchups"]
    [final_cruce] = llave[1]["matchups"]
    [tercer] = llave[2]["matchups"]
    for cruce, result in ((final_cruce, "winner"), (tercer, "loser")):
        assert [cruce["home"]["from_matchup_id"], cruce["away"]["from_matchup_id"]] == [
            semis[0]["id"],
            semis[1]["id"],
        ]
        assert cruce["home"]["from_result"] == cruce["away"]["from_result"] == result
    assert sum(len(r["games"]) for r in llave) == 4

    # Copa de Plata: triangular, una fecha libre por equipo.
    triangular = liga.ok("post", f"{t}/groups/{plata['id']}/fixture/round-robin")[
        "rounds"
    ]
    check_round_robin(triangular, [f"{i}° de Fase regular" for i in range(5, 8)])

    # Los cuadros con fixture ya no cambian su estructura.
    for group in (fase_regular, oro, plata):
        assert liga.ok("get", f"{t}/groups/{group['id']}")["has_fixture"] is True
    # 21 + 4 + 3 partidos, ninguno programado todavía.
    games = liga.ok("get", f"{t}/games")
    assert games["count"] == 28
    assert all(g["scheduled_at"] is None for g in games["data"])

    # --- Programación de la Fecha 1 en SSD, con árbitro y planillero -------------------
    scorekeeper, scorekeeper_id = liga.invite("scorekeeper", "Planillero de la Liga")
    referee_person = liga.ok(
        "post",
        "people",
        {
            "first_name": "Juan",
            "last_name": "Silbato",
            "birth_date": "1985-03-01",
            "document_type": "dni",
            "document_number": "25123456",
            "roles": ["referee"],
        },
    )
    referee_email = liga.email("arbitro")
    liga.ok(
        "post",
        f"people/{referee_person['person_id']}/claim-invitation",
        {"email": referee_email},
    )
    referee = liga.accept(referee_email, "Juan Silbato")
    assert referee.ok("get", "/users/me/person")["id"] == referee_person["person_id"]

    fecha_1 = rounds[0]
    schedule = f"{t}/groups/{fase_regular['id']}/rounds/{fecha_1['id']}/schedule"
    # Cada hora no alcanza: con cuartos de 8 minutos un partido dura 4 × 8 + 45 = 77.
    shown = liga.ok(
        "post",
        schedule,
        {
            "day": FECHA_1,
            "start_time": "19:00",
            "interval_minutes": 60,
            "venue_id": venue["id"],
        },
    )["rounds"][0]["games"]
    assert [[w["kind"] for w in g["warnings"]] for g in shown] == [
        ["venue_overlap"],
        ["venue_overlap", "venue_overlap"],
        ["venue_overlap"],
    ]
    assert shown[1]["warnings"][0]["message"] == (
        f"{SSD} tiene otro partido a la misma hora: Fecha 1 de Fase regular, a las 19:00"
    )
    # Cada 80 minutos, sin avisos.
    shown = liga.ok(
        "post",
        schedule,
        {"day": FECHA_1, "start_time": "19:00", "interval_minutes": 80},
    )["rounds"][0]["games"]
    assert [g["scheduled_at"][11:16] for g in shown] == ["22:00", "23:20", "00:40"]
    assert all(g["venue_name"] == SSD and g["warnings"] == [] for g in shown)

    # El mismo árbitro y el mismo planillero en los tres partidos: no se pisan.
    for game in fecha_1["games"]:
        data = liga.ok(
            "patch",
            f"{t}/games/{game['id']}",
            {
                "scorekeeper_user_id": scorekeeper_id,
                "referee_ids": [referee_person["person_id"]],
            },
        )
        assert data["scorekeeper_name"] == "Planillero de la Liga"
        assert [r["name"] for r in data["referees"]] == ["Juan Silbato"]
        assert data["warnings"] == []

    # Por día: la Fecha 1, en orden y con sus equipos.
    by_day = liga.ok("get", f"{t}/games?date_from={FECHA_1}&date_to={FECHA_1}")
    assert by_day["count"] == 3
    assert [g["round_name"] for g in by_day["data"]] == ["Fecha 1"] * 3
    assert [(g["home"]["label"], g["away"]["label"]) for g in by_day["data"]] == [
        (g["home"]["label"], g["away"]["label"]) for g in fecha_1["games"]
    ]
    # Una franja que se pasa de la medianoche en UTC sigue siendo el mismo día.
    assert by_day["data"][-1]["scheduled_at"].startswith("2026-03-08T00:40")

    # Inicio del árbitro y del planillero: sus partidos, con su rol.
    for member, role in ((referee, "referee"), (scorekeeper, "scorekeeper")):
        mine = member.ok("get", "games/mine")["data"]
        assert [g["id"] for g in mine] == [g["id"] for g in by_day["data"]]
        assert all(g["my_roles"] == [role] for g in mine)
    # Un delegado no programa partidos.
    r = delegates[0].call(
        "patch", f"{t}/games/{fecha_1['games'][0]['id']}", {"scheduled_at": None}
    )
    assert r.status_code == 403


def test_formato_anterior(client: TestClient, emails: MagicMock) -> None:
    liga = LigaEmpresarial(client, emails)
    tournament = liga.tournament("Liga Empresarial (formato anterior)", {})
    assert tournament["differs_from_fiba"] == []
    t = f"tournaments/{tournament['id']}"

    ocho = [*LIGA_EMPRESARIAL, EQUIPO_DE_EJEMPLO]
    teams = [liga.ok("post", "teams", {"name": n, "short_name": s}) for n, s in ocho]
    names = [team["name"] for team in teams]
    registrations = liga.ok(
        "post", f"{t}/registrations", {"team_ids": [team["id"] for team in teams]}
    )["data"]
    by_team = {r["team"]["id"]: r["id"] for r in registrations}

    regular = liga.ok("post", f"{t}/stages", {"name": "Fase regular"})
    fase_regular = liga.ok(
        "post",
        f"{t}/stages/{regular['id']}/groups",
        {
            "name": "Fase regular",
            "format": "round_robin",
            "slots": {"registration_ids": [by_team[team["id"]] for team in teams]},
        },
    )
    rounds = liga.ok("post", f"{t}/groups/{fase_regular['id']}/fixture/round-robin")[
        "rounds"
    ]
    # 8 equipos: 7 fechas de 4 partidos, sin fecha libre.
    check_round_robin(rounds, names)
    assert all(len(r["games"]) == 4 for r in rounds)

    final = liga.ok("post", f"{t}/stages", {"name": "Fase final"})
    copas = {}
    for name, first in (("Copa de Oro", 1), ("Copa de Plata", 5)):
        group = liga.ok(
            "post",
            f"{t}/stages/{final['id']}/groups",
            {
                "name": name,
                "format": "knockout",
                "third_place": True,
                "slots": {
                    "source_group_id": fase_regular["id"],
                    "from_position": first,
                    "to_position": first + 3,
                },
            },
        )
        copas[name] = liga.ok("post", f"{t}/groups/{group['id']}/fixture/knockout")

    def pos(n: int) -> str:
        return f"{n}° de Fase regular"

    for name, first in (("Copa de Oro", 1), ("Copa de Plata", 5)):
        llave = copas[name]["rounds"]
        assert bracket(llave) == [
            (
                "Semifinal",
                [(pos(first), pos(first + 3)), (pos(first + 1), pos(first + 2))],
            ),
            ("Final", [("Ganador del cruce 1", "Ganador del cruce 2")]),
            ("Tercer puesto", [("Perdedor del cruce 1", "Perdedor del cruce 2")]),
        ]
        semis = [m["id"] for m in llave[0]["matchups"]]
        for later in llave[1:]:
            [cruce] = later["matchups"]
            assert [
                cruce["home"]["from_matchup_id"],
                cruce["away"]["from_matchup_id"],
            ] == semis

    # 28 + 4 + 4 partidos.
    assert liga.ok("get", f"{t}/games")["count"] == 36
    # Las dos copas, en paralelo en la Fase final.
    stages = liga.ok("get", f"{t}/stages")["data"]
    assert [g["name"] for g in stages[1]["groups"]] == ["Copa de Oro", "Copa de Plata"]
