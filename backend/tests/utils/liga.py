"""Una liga de prueba armada por la API: organización, administrador, torneo y equipos
inscriptos, con atajos para armar fases, cuadros y cupos."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import OrgRole
from tests.utils.organization import Member, create_member, create_organization

API = settings.API_V1_STR

LIGA_EMPRESARIAL = [
    ("Maxikiosco Tato", "MKT"),
    ("Tiro y Gimnasia", "TyG"),
    ("Río Uruguay Seguros", "RUS"),
    ("Aberturas Martoglio", "AM"),
    ("MSCar", "MSC"),
    ("Balcap", "BAL"),
    ("RN19", "RN19"),
]


class Liga:
    """Una organización con un torneo, sus equipos inscriptos y un administrador."""

    def __init__(
        self,
        client: TestClient,
        db: Session,
        teams: list[tuple[str, str]] = LIGA_EMPRESARIAL,
    ) -> None:
        self.client = client
        self.organization = create_organization(db)
        self.admin = create_member(db, client, self.organization, OrgRole.ORG_ADMIN)
        self.tournament = self.new_tournament("Apertura 2026")
        team_ids = [
            self.ok("post", "teams", {"name": name, "short_name": short})["id"]
            for name, short in teams
        ]
        registrations = self.ok(
            "post",
            f"tournaments/{self.tournament}/registrations",
            {"team_ids": team_ids},
        )["data"]
        by_team = {r["team"]["id"]: r for r in registrations}
        # En el orden de la lista (así se siembran): MKT es el 1.
        self.registrations = [by_team[team_id] for team_id in team_ids]

    def new_tournament(self, name: str) -> str:
        suffix = uuid.uuid4().hex[:6]
        season = self.ok("post", "seasons", {"name": f"2026 {suffix}"})
        category = self.ok(
            "post", "categories", {"name": f"Primera {suffix}", "gender": "male"}
        )
        tournament: str = self.ok(
            "post",
            "tournaments",
            {"name": name, "season_id": season["id"], "category_id": category["id"]},
        )["id"]
        return tournament

    def url(self, path: str) -> str:
        return f"{API}/orgs/{self.organization.slug}/{path}"

    def t(self, path: str = "") -> str:
        """Una ruta dentro del torneo."""
        return f"tournaments/{self.tournament}/{path}".rstrip("/")

    def call(
        self,
        method: str,
        path: str,
        body: Any = None,
        member: Member | None = None,
    ) -> Any:
        kwargs: dict[str, Any] = {"headers": (member or self.admin).headers}
        if body is not None:
            kwargs["json"] = body
        return getattr(self.client, method)(self.url(path), **kwargs)

    def ok(self, method: str, path: str, body: Any = None) -> Any:
        r = self.call(method, path, body)
        assert r.status_code == 200, r.text
        return r.json()

    def stage(self, name: str) -> dict[str, Any]:
        stage: dict[str, Any] = self.ok("post", self.t("stages"), {"name": name})
        return stage

    def group(self, stage: dict[str, Any], **body: Any) -> dict[str, Any]:
        group: dict[str, Any] = self.ok(
            "post", self.t(f"stages/{stage['id']}/groups"), body
        )
        return group

    def all_registrations(self) -> dict[str, Any]:
        return {"registration_ids": [r["id"] for r in self.registrations]}

    def stages(self) -> list[dict[str, Any]]:
        data: list[dict[str, Any]] = self.ok("get", self.t("stages"))["data"]
        return data


def labels(group: dict[str, Any]) -> list[str]:
    return [slot["label"] for slot in group["slots"]]


def regular_season(liga: Liga) -> tuple[dict[str, Any], dict[str, Any]]:
    stage = liga.stage("Fase regular")
    group = liga.group(
        stage,
        name="Fase regular",
        format="round_robin",
        slots=liga.all_registrations(),
    )
    return stage, group


def positions(group: dict[str, Any], first: int, last: int) -> dict[str, Any]:
    return {
        "source_group_id": group["id"],
        "from_position": first,
        "to_position": last,
    }
