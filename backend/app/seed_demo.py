"""Semilla de desarrollo: la Asociación de Ligas Comerciales con la Liga Empresarial DEMO.

Arma, con los mismos endpoints que usa la pantalla (en el proceso, sin servidor), una
organización lista para probar la app con los datos reales del Clausura 2026 Masters de
la Liga Empresarial que se juega en la Sociedad Sportiva Devoto:

- Los 7 equipos inscriptos. Los planteles son de ejemplo ("MKT 01" a "MKT 12"), salvo el
  de Tiro y Gimnasia, que es el real (15 jugadores, su DT en el cuerpo técnico y su
  delegado).
- Fase regular todos contra todos con los cruces reales de las 7 fechas. Las fechas 1 a 6
  quedan en las semanas anteriores a hoy (martes y jueves) y la 7, con el cronograma real
  (martes 21:45, jueves 22:00 y 23:00), en la semana en curso.
- Fase final: Copa de Oro (1° a 4°: semis, final y tercer puesto, a un partido) y Copa de
  Plata (5° a 7°, triangular), programadas en las dos semanas siguientes.
- Árbitros y planillera en todos los partidos.

Los resultados reales de las fechas 1 a 6 (`RESULTS`) se cargan y quedan cerrados, así la
tabla de posiciones arranca como en la liga. Cada uno lleva la alineación y la planilla de
los dos equipos, al azar pero con los puntos del resultado (E6.7), así hay estadísticas,
valoración, MVP y líderes para mirar. La fecha 7 y la fase final quedan abiertas para
probar la carga de resultados, la tabla y las copas que se completan solas.

Usuarios (contraseña `basquet2026`, salvo el administrador de la plataforma):

- `FIRST_SUPERUSER` (admin@example.com): administrador de la organización.
- `delegado.mkt@example.com`: Marcos Delegado, delegado de MKT.
- `delegado.tyg@example.com`: Guido Mainardi, delegado de TyG y su jugador 12.
- `arbitro@example.com`: Juan Silbato, árbitro.
- `planillero@example.com`: Ana Planillera, planillera.

La organización queda marcada como organización de demo (E11.1): sus páginas públicas
muestran "Datos de ejemplo" y sus partidos no cuentan para la carrera de nadie fuera de
ella.

En producción, como una organización aparte de la liga real, con alias propios y sin
los usuarios que no hacen falta (la contraseña sale de `SEED_PASSWORD`):

    SEED_PASSWORD=... python -m app.seed_demo --produccion \
        --usuario delegado.mkt=nombre+delegado@gmail.com --sin delegado.tyg --sin arbitro

Uso (desde `backend/`, con la base de desarrollo):

    uv run python -m app.seed_demo            # la crea si no existe
    uv run python -m app.seed_demo --reset    # la borra y la vuelve a crear

Solo corre con `FASTAPI_ENV=development` (nunca en producción).
"""

import argparse
import logging
import os
import random
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, col, select

from app.core.config import settings
from app.core.db import engine
from app.core.security import create_access_token, get_password_hash
from app.domain.scheduling import local_day
from app.models import (
    Game,
    GroupSlot,
    Membership,
    Organization,
    OrgPerson,
    OrgRole,
    Person,
    Round,
    Tournament,
    User,
    get_datetime_utc,
)

logger = logging.getLogger(__name__)

SLUG = "asociacion-ligas-comerciales"
ORGANIZATION = "Asociación de Ligas Comerciales"
TOURNAMENT = "Liga Empresarial DEMO"
PASSWORD = "basquet2026"
# Los usuarios de la demo: clave → (email, nombre). En producción se cambian los emails
# por alias propios (`--usuario clave=email`) y se omiten los que no hacen falta
# (`--sin clave`); la contraseña sale de `SEED_PASSWORD`.
DEMO_USERS: dict[str, tuple[str, str]] = {
    "delegado.mkt": ("delegado.mkt@example.com", "Marcos Delegado"),
    "delegado.tyg": ("delegado.tyg@example.com", "Guido Mainardi"),
    "arbitro": ("arbitro@example.com", "Juan Silbato"),
    "planillero": ("planillero@example.com", "Ana Planillera"),
}
VENUE = {
    "name": "Sociedad Sportiva Devoto (SSD)",
    "address": "Bv. Sarmiento 50",
    "city": "Devoto",
    "province": "Córdoba",
}

# (nombre, sigla). La sigla da el nombre de los jugadores de ejemplo: "MKT 01".
TEAMS = [
    ("Maxikiosco Tato", "MKT"),
    ("Tiro y Gimnasia", "TyG"),
    ("Río Uruguay Seguros", "RUS"),
    ("Aberturas Martoglio", "AM"),
    ("MSCar", "MSC"),
    ("Balcap", "BAL"),
    ("RN19", "RN19"),
]
EXAMPLE_PLAYERS = 12

# El plantel real de Tiro y Gimnasia: (número, nombre, apellido).
TYG_PLAYERS = [
    (18, "Emma", "Roveres"),
    (15, "Federico", "Curto"),
    (33, "Francisco", "Aiassa"),
    (22, "Gastón", "Panero"),
    (17, "Matias", "Pellarolo"),
    (48, "Sebastian", "Cravanzola"),
    (9, "Hernán", "Manzotti"),
    (13, "Alejandro", "Martinez"),
    (5, "Bruno", "Caffarena"),
    (8, "Santiago", "Pellarolo"),
    (6, "Sebastian", "Vega"),
    (12, "Guido", "Mainardi"),
    (47, "Román", "Brambilla"),
    (4, "Lisandro", "Bonino"),
    (99, "Mariano", "Camoletto"),
]
TYG_COACH = ('Julieta "Pochi"', "Novaretto")
TYG_DELEGATE = ("Guido", "Mainardi")


@dataclass(frozen=True)
class Result:
    home: str
    away: str
    home_points: int
    away_points: int
    # El marcador al final del tiempo regular, si hubo suplementario.
    regulation: tuple[int, int] | None = None


# Los cruces reales de la Fase regular, fecha por fecha (local primero). En la fecha 7
# va el cronograma: (local, visitante, día de la semana, hora); 1 es martes y 3 jueves.
RESULTS: list[list[Result]] = [
    [
        Result("RUS", "AM", 37, 39, regulation=(32, 32)),
        Result("MSC", "RN19", 47, 27),
        Result("BAL", "MKT", 27, 65),
    ],
    [
        Result("AM", "RN19", 46, 41),
        Result("RUS", "TyG", 56, 63),
        Result("MSC", "MKT", 58, 68),
    ],
    [
        Result("MKT", "RN19", 61, 24),
        Result("MSC", "RUS", 35, 44),
        Result("BAL", "TyG", 32, 41),
    ],
    [
        Result("MKT", "RUS", 63, 41),
        Result("TyG", "AM", 52, 30),
        Result("BAL", "RN19", 70, 65),
    ],
    [
        Result("MSC", "BAL", 44, 39),
        Result("AM", "MKT", 34, 56),
        Result("RN19", "TyG", 22, 65),
    ],
    [
        Result("TyG", "MSC", 44, 28),
        Result("AM", "BAL", 46, 40),
        Result("RN19", "RUS", 34, 62),
    ],
]
FECHA_7 = [
    ("TyG", "MKT", 1, "21:45"),
    ("RUS", "BAL", 3, "22:00"),
    ("MSC", "AM", 3, "23:00"),
]
# Las fechas 1 a 6 no tienen el horario real: se usa el de la fecha 7.
TIMES = [(1, "21:45"), (3, "22:00"), (3, "23:00")]

REFEREES = [("Juan", "Silbato", "25123456"), ("Laura", "Pito", "27654321")]


MAX_LINEUP = 12


def box_score_lines(
    rng: random.Random, players: list[str], points: int
) -> list[dict[str, Any]]:
    """Totales al azar para una alineación, con los puntos que suman `points`.

    Los titulares (los 5 primeros) juegan más: se llevan más puntos y más rebotes.
    """
    weights = [
        rng.uniform(2, 5) if i < 5 else rng.uniform(0, 2) for i in range(len(players))
    ]
    shares = [int(points * w / sum(weights)) for w in weights]
    shares[0] += points - sum(shares)
    lines = []
    for index, (entry, share) in enumerate(zip(players, shares, strict=True)):
        three = rng.randint(0, share // 6)
        free = (share - 3 * three) % 2 + 2 * rng.randint(0, (share - 3 * three) // 8)
        two = (share - 3 * three - free) // 2
        starter = index < 5
        lines.append(
            {
                "roster_entry_id": entry,
                "two_made": two,
                "two_attempted": two + rng.randint(0, two + 2),
                "three_made": three,
                "three_attempted": three + rng.randint(0, three + 2),
                "free_made": free,
                "free_attempted": free + rng.randint(0, 2),
                "offensive_rebounds": rng.randint(0, 3 if starter else 1),
                "defensive_rebounds": rng.randint(0, 6 if starter else 2),
                "assists": rng.randint(0, 4 if starter else 1),
                "steals": rng.randint(0, 2),
                "turnovers": rng.randint(0, 3),
                "blocks": rng.randint(0, 1),
                "fouls": rng.randint(0, 4),
                "fouls_drawn": rng.randint(0, 3),
            }
        )
    return lines


def fecha_7_tuesday(today: date) -> date:
    """El martes de la fecha 7: la semana del último jueves anterior a hoy, más una.

    Así las fechas 1 a 6 ya se jugaron y la 7 está en curso o por jugarse: un jueves,
    la fecha 7 es hoy y la semana siguiente.
    """
    days_since_thursday = (today.weekday() - 3) % 7 or 7
    last_thursday = today - timedelta(days=days_since_thursday)
    return last_thursday - timedelta(days=2) + timedelta(weeks=1)


def check_environment(production: bool = False) -> None:
    if settings.FASTAPI_ENV != "development" and not production:
        raise SystemExit(
            "La semilla de demo solo corre en desarrollo (FASTAPI_ENV=development). "
            "En producción, con --produccion."
        )


class Api:
    """Llamadas a la API en el proceso, con la sesión de un usuario (sin pedirle la
    contraseña: corre en el servidor, con la clave de los tokens)."""

    def __init__(self, client: Any, user: User, slug: str = SLUG) -> None:
        self.client = client
        self.slug = slug
        token = create_access_token(user.id, timedelta(hours=1))
        self.headers = {"Authorization": f"Bearer {token}"}

    def __call__(self, method: str, path: str, body: Any = None) -> Any:
        url = path if path.startswith("/") else f"/orgs/{self.slug}/{path}"
        kwargs: dict[str, Any] = {"headers": self.headers}
        if body is not None:
            kwargs["json"] = body
        r = getattr(self.client, method)(f"{settings.API_V1_STR}{url}", **kwargs)
        if r.status_code >= 400:
            raise RuntimeError(f"{method.upper()} {url} -> {r.status_code}: {r.text}")
        return r.json()


def remove(session: Session) -> bool:
    """Borra la organización de la demo y las personas que cargó (si no están en otra)."""
    organization = session.exec(
        select(Organization).where(Organization.slug == SLUG)
    ).first()
    if not organization:
        return False
    person_ids = session.exec(
        select(OrgPerson.person_id).where(OrgPerson.organization_id == organization.id)
    ).all()
    # Los planteles frenan el borrado de las personas de la organización: primero los
    # torneos (y con ellos, inscripciones, planteles, cuadros y partidos).
    for tournament in session.exec(
        select(Tournament).where(Tournament.organization_id == organization.id)
    ):
        session.delete(tournament)
    session.flush()
    session.delete(organization)
    session.commit()
    elsewhere = set(
        session.exec(
            select(OrgPerson.person_id).where(col(OrgPerson.person_id).in_(person_ids))
        ).all()
    )
    orphans = [pid for pid in person_ids if pid not in elsewhere]
    for person in session.exec(select(Person).where(col(Person.id).in_(orphans))):
        session.delete(person)
    session.commit()
    return True


def ensure_user(
    session: Session, email: str, full_name: str, password: str = PASSWORD
) -> User:
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None:
        user = User(
            email=email,
            full_name=full_name,
            hashed_password=get_password_hash(password),
            is_active=True,
        )
    else:
        user.full_name = user.full_name or full_name
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def add_member(
    session: Session, organization_id: uuid.UUID, user: User, role: OrgRole
) -> None:
    session.add(Membership(user_id=user.id, organization_id=organization_id, role=role))
    session.commit()


def claim(session: Session, person_id: str, user: User) -> None:
    """La persona queda reclamada por el usuario (como si hubiera aceptado la invitación).

    Es una base de desarrollo: si la persona (que es de toda la plataforma) o el usuario
    ya estaban reclamados por otra corrida, se reasignan.
    """
    person = session.get(Person, uuid.UUID(person_id))
    assert person is not None
    if person.user_id == user.id:
        return
    previous = session.exec(select(Person).where(Person.user_id == user.id)).first()
    if previous:
        previous.user_id = None
        session.add(previous)
        session.flush()
    person.user_id = user.id
    session.add(person)
    session.commit()


def at(day: date, hour: str) -> str:
    return f"{day.isoformat()}T{hour}:00"


def seed(
    session: Session,
    client: Any,
    today: date,
    *,
    demo: bool = True,
    slug: str = SLUG,
    name: str = ORGANIZATION,
    tournament_name: str = TOURNAMENT,
    users: dict[str, tuple[str, str]] | None = None,
    password: str = PASSWORD,
) -> Organization:
    """Arma la organización. `users` elige los usuarios de la demo (por defecto,
    `DEMO_USERS`) y `password` su contraseña. Con `demo=True` queda marcada como
    organización de demo (E11.1). Con `demo=False` (la liga piloto en producción, E5.7) carga
    solo lo real: equipos, sede, cruces, días, resultados y la fase final; sin usuarios,
    planteles, árbitros ni planillas inventados."""
    superuser = session.exec(
        select(User).where(User.email == settings.FIRST_SUPERUSER)
    ).one()
    if not superuser.full_name:
        superuser.full_name = "Administración"
        session.add(superuser)
        session.commit()
    platform = Api(client, superuser, slug)
    # La demo queda marcada como organización de demo (E11.1); la liga piloto, no.
    platform("post", "/organizations/", {"name": name, "slug": slug, "is_demo": demo})
    organization = session.exec(
        select(Organization).where(Organization.slug == slug)
    ).one()
    add_member(session, organization.id, superuser, OrgRole.ORG_ADMIN)
    api = platform

    # --- Calendario --------------------------------------------------------------------
    tuesday_7 = fecha_7_tuesday(today)
    tuesdays = [tuesday_7 - timedelta(weeks=6 - i) for i in range(7)]
    joined_on = tuesdays[0] - timedelta(weeks=2)

    # --- Usuarios ----------------------------------------------------------------------
    chosen = DEMO_USERS if users is None else users
    accounts: dict[str, User] = {}
    if demo:
        roles = {
            "delegado.mkt": OrgRole.DELEGATE,
            "delegado.tyg": OrgRole.DELEGATE,
            "arbitro": OrgRole.REFEREE,
            "planillero": OrgRole.SCOREKEEPER,
        }
        for key, (email, full_name) in chosen.items():
            accounts[key] = ensure_user(session, email, full_name, password)
            add_member(session, organization.id, accounts[key], roles[key])
    delegate_mkt = accounts.get("delegado.mkt")
    delegate_tyg = accounts.get("delegado.tyg")
    referee_user = accounts.get("arbitro")
    scorekeeper = accounts.get("planillero")

    # --- Temporada, categoría, sede y torneo -------------------------------------------
    season = api(
        "post",
        "seasons",
        {
            "name": "Clausura 2026",
            "starts_on": joined_on.isoformat(),
            "ends_on": (tuesday_7 + timedelta(weeks=5)).isoformat(),
        },
    )
    category = api("post", "categories", {"name": "Masters", "gender": "male"})
    venue = api("post", "venues", VENUE)
    tournament = api(
        "post",
        "tournaments",
        {
            "name": tournament_name,
            "season_id": season["id"],
            "category_id": category["id"],
            # Cuartos de 8 minutos y un partido por hora en la misma cancha.
            "ruleset": {"period_minutes": 8, "schedule_margin_minutes": 25},
        },
    )
    t = f"tournaments/{tournament['id']}"

    # --- Equipos, delegados e inscripción ----------------------------------------------
    teams = {
        short: api("post", "teams", {"name": name, "short_name": short})
        for name, short in TEAMS
    }
    registrations = api(
        "post",
        f"{t}/registrations",
        {"team_ids": [team["id"] for team in teams.values()]},
    )["data"]
    registration = {r["team"]["short_name"]: r for r in registrations}
    # Planteles, delegados y árbitros de ejemplo: solo en la demo.
    roster: dict[str, list[str]] = {short: [] for _, short in TEAMS}
    referee_ids: list[str] = []
    if demo:
        for short, delegate in (("MKT", delegate_mkt), ("TyG", delegate_tyg)):
            if delegate:
                api(
                    "post",
                    f"teams/{teams[short]['id']}/delegates",
                    {"user_id": str(delegate.id)},
                )

        # --- Planteles ---------------------------------------------------------------------
        for t_index, (_, short) in enumerate(TEAMS, start=1):
            if short == "TyG":
                players = [(n, first, last) for n, first, last in TYG_PLAYERS]
            else:
                players = [
                    (n, short, f"{n:02d}") for n in range(1, EXAMPLE_PLAYERS + 1)
                ]
            for p_index, (number, first, last) in enumerate(players, start=1):
                entry = api(
                    "post",
                    f"{t}/registrations/{registration[short]['id']}/roster/new-player",
                    {
                        "first_name": first,
                        "last_name": last,
                        # Inventados: edad de Masters (35 a 50) y documentos ficticios.
                        "birth_date": f"{1976 + (t_index * 3 + p_index) % 15}-"
                        f"{p_index % 12 + 1:02d}-{(t_index + p_index) % 27 + 1:02d}",
                        "document_type": "dni",
                        "document_number": str(90_000_000 + t_index * 100 + p_index),
                        "jersey_number": number,
                        "joined_on": joined_on.isoformat(),
                    },
                )
                roster[short].append(entry["id"])
                if (first, last) == TYG_DELEGATE and delegate_tyg:
                    claim(session, entry["person_id"], delegate_tyg)
        # La DT de Tiro y Gimnasia, en el cuerpo técnico de su plantel (suma el rol
        # entrenador en la organización).
        first, last = TYG_COACH
        api(
            "post",
            f"{t}/registrations/{registration['TyG']['id']}/roster/new-player",
            {
                "role": "head_coach",
                "first_name": first,
                "last_name": last,
                "birth_date": "1985-06-14",
                "document_type": "dni",
                "document_number": "90000999",
                "joined_on": joined_on.isoformat(),
            },
        )

        # --- Árbitros ----------------------------------------------------------------------
        for first, last, dni in REFEREES:
            person = api(
                "post",
                "people",
                {
                    "first_name": first,
                    "last_name": last,
                    "birth_date": "1985-03-01",
                    "document_type": "dni",
                    "document_number": dni,
                    "roles": ["referee"],
                },
            )
            referee_ids.append(person["person_id"])
        if referee_user:
            claim(session, referee_ids[0], referee_user)

    # --- Fase regular con los cruces reales --------------------------------------------
    regular = api("post", f"{t}/stages", {"name": "Fase regular"})
    group = api(
        "post",
        f"{t}/stages/{regular['id']}/groups",
        {
            "name": "Fase regular",
            "format": "round_robin",
            "slots": {"registration_ids": [registration[s]["id"] for _, s in TEAMS]},
        },
    )
    api("post", f"{t}/groups/{group['id']}/fixture/round-robin")
    slot_of = {
        slot.registration_id: slot.id
        for slot in session.exec(
            select(GroupSlot).where(GroupSlot.group_id == uuid.UUID(group["id"]))
        ).all()
    }

    def slot(short: str) -> uuid.UUID:
        return slot_of[uuid.UUID(registration[short]["id"])]

    rounds = session.exec(
        select(Round)
        .where(Round.group_id == uuid.UUID(group["id"]))
        .order_by(col(Round.number))
    ).all()
    pairings = [[(r.home, r.away) for r in fecha] for fecha in RESULTS] + [
        [(home, away) for home, away, _, _ in FECHA_7]
    ]
    times = [TIMES] * 6 + [[(weekday, hour) for _, _, weekday, hour in FECHA_7]]
    game_ids: list[uuid.UUID] = []
    for round_, fecha, fecha_times, tuesday in zip(
        rounds, pairings, times, tuesdays, strict=True
    ):
        games = session.exec(
            select(Game)
            .where(Game.round_id == round_.id)
            .order_by(col(Game.created_at), col(Game.game_number))
        ).all()
        # El generador arma sus propios cruces: se reemplazan por los reales, en el orden
        # en que se muestran (el del cronograma: martes primero).
        for game, (home, away) in zip(games, fecha, strict=True):
            game.home_slot_id, game.away_slot_id = slot(home), slot(away)
            session.add(game)
            game_ids.append(game.id)
        session.commit()
        for game_id, (weekday, hour) in zip(game_ids[-3:], fecha_times, strict=True):
            day = tuesday + timedelta(days=weekday - 1)
            api(
                "patch",
                f"{t}/games/{game_id}",
                {
                    "scheduled_at": at(day, hour),
                    "venue_id": venue["id"],
                    **(
                        {
                            "referee_ids": referee_ids,
                            "scorekeeper_user_id": (
                                str(scorekeeper.id) if scorekeeper else None
                            ),
                        }
                        if demo
                        else {}
                    ),
                },
            )

    # Los resultados reales de las fechas 1 a 6 (E4.2), cerrados como los cerraría el
    # administrador: la tabla queda con los puestos reales y la fecha 7, abierta.
    played = [result for fecha in RESULTS for result in fecha]
    for game_id, result in zip(game_ids[: len(played)], played, strict=True):
        api(
            "put",
            f"{t}/games/{game_id}/result",
            {"home_score": result.home_points, "away_score": result.away_points},
        )
        # E6.7: alineación y planilla de cada equipo, coherentes con el resultado (solo
        # en la demo: en la liga real no se inventan planillas).
        rng = random.Random(str(game_id))
        for short, points in (
            (
                (result.home, result.home_points),
                (result.away, result.away_points),
            )
            if demo
            else ()
        ):
            reg = registration[short]["id"]
            lineup = rng.sample(roster[short], min(MAX_LINEUP, len(roster[short])))
            api(
                "put",
                f"{t}/games/{game_id}/lineups/{reg}",
                {
                    "players": [
                        {"roster_entry_id": e, "starter": i < 5, "captain": i == 0}
                        for i, e in enumerate(lineup)
                    ]
                },
            )
            api(
                "put",
                f"{t}/games/{game_id}/box-score/{reg}",
                {"lines": box_score_lines(rng, lineup, points)},
            )
        api("post", f"{t}/games/{game_id}/status", {"status": "closed"})

    # --- Fase final: Copa de Oro y Copa de Plata ---------------------------------------
    final = api("post", f"{t}/stages", {"name": "Fase final"})
    oro = api(
        "post",
        f"{t}/stages/{final['id']}/groups",
        {
            "name": "Copa de Oro",
            "format": "knockout",
            "third_place": True,
            "slots": {
                "source_group_id": group["id"],
                "from_position": 1,
                "to_position": 4,
            },
        },
    )
    plata = api(
        "post",
        f"{t}/stages/{final['id']}/groups",
        {
            "name": "Copa de Plata",
            "format": "round_robin",
            "slots": {
                "source_group_id": group["id"],
                "from_position": 5,
                "to_position": 7,
            },
        },
    )
    oro_rounds = api("post", f"{t}/groups/{oro['id']}/fixture/knockout")["rounds"]
    plata_rounds = api("post", f"{t}/groups/{plata['id']}/fixture/round-robin")[
        "rounds"
    ]
    week_8, week_9, week_10 = (tuesday_7 + timedelta(weeks=n) for n in (1, 2, 3))
    by_name = {r["name"]: r for r in oro_rounds}
    plan = [
        (oro, by_name["Semifinal"], week_8, "22:00"),
        (plata, plata_rounds[0], week_8 + timedelta(days=2), "22:00"),
        (plata, plata_rounds[1], week_9, "22:00"),
        (oro, by_name["Tercer puesto"], week_9 + timedelta(days=2), "22:00"),
        (oro, by_name["Final"], week_9 + timedelta(days=2), "23:00"),
        (plata, plata_rounds[2], week_10, "22:00"),
    ]
    for cuadro, round_, day, hour in plan:
        api(
            "post",
            f"{t}/groups/{cuadro['id']}/rounds/{round_['id']}/schedule",
            {
                "day": day.isoformat(),
                "start_time": hour,
                "interval_minutes": 60,
                "venue_id": venue["id"],
            },
        )
    return organization


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--reset", action="store_true", help="Borra la organización y la vuelve a crear"
    )
    parser.add_argument(
        "--produccion",
        action="store_true",
        help="Permite correrla fuera de desarrollo (una demo aparte de la liga real)",
    )
    parser.add_argument(
        "--usuario",
        action="append",
        default=[],
        metavar="CLAVE=EMAIL",
        help=f"Cambia el email de un usuario ({', '.join(DEMO_USERS)})",
    )
    parser.add_argument(
        "--sin",
        action="append",
        default=[],
        choices=list(DEMO_USERS),
        help="No crea ese usuario",
    )
    args = parser.parse_args(argv)
    check_environment(args.produccion)
    users = dict(DEMO_USERS)
    for item in args.usuario:
        key, _, email = item.partition("=")
        if key not in users or not email:
            parser.error(f"--usuario {item}: usá una de {', '.join(DEMO_USERS)}=email")
        users[key] = (email, users[key][1])
    for key in args.sin:
        users.pop(key, None)
    password = os.environ.get("SEED_PASSWORD") or PASSWORD
    from fastapi.testclient import TestClient

    from app.main import app

    with Session(engine) as session:
        exists = session.exec(
            select(Organization).where(Organization.slug == SLUG)
        ).first()
        if exists and not args.reset:
            logger.info(
                "Ya existe %s (/%s). Para recrearla: --reset", ORGANIZATION, SLUG
            )
            return
        if args.reset:
            remove(session)
        with TestClient(app) as client:
            seed(
                session,
                client,
                local_day(get_datetime_utc()),
                users=users,
                password=password,
            )
    logger.info("Listo: %s en /%s, con el torneo %s", ORGANIZATION, SLUG, TOURNAMENT)
    logger.info(
        "Usuarios: %s; y %s como administrador",
        ", ".join(email for email, _ in users.values()) or "ninguno",
        settings.FIRST_SUPERUSER,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
