"""Fases de un torneo, sus cuadros y los cupos de cada cuadro."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.errors import NotFoundError
from app.models import Organization, OrgRole
from app.services import stages as service
from tests.utils.liga import (
    LIGA_EMPRESARIAL,
    Liga,
    labels,
    positions,
    regular_season,
)
from tests.utils.organization import create_member, create_organization


@pytest.fixture
def liga(client: TestClient, db: Session) -> Liga:
    return Liga(client, db)


# --- Los formatos de la Liga Empresarial ------------------------------------------------


def test_liga_empresarial_current_format(liga: Liga) -> None:
    """7 equipos: fase regular a una rueda; Copa de Oro (1° a 4°, semis, final y tercer
    puesto) en paralelo con Copa de Plata (5° a 7°, triangular)."""
    assert liga.stages() == []
    regular, fase_regular = regular_season(liga)
    assert regular["order"] == 1
    assert fase_regular["format"] == "round_robin"
    assert fase_regular["legs"] == 1
    assert fase_regular["has_fixture"] is False
    assert [slot["seed"] for slot in fase_regular["slots"]] == list(range(1, 8))
    mkt = fase_regular["slots"][0]
    assert mkt["label"] == "Maxikiosco Tato"
    assert mkt["team"]["short_name"] == "MKT"
    assert mkt["registration_id"] == liga.registrations[0]["id"]
    assert mkt["source_group_id"] is None

    final = liga.stage("Fase final")
    assert final["order"] == 2
    oro = liga.group(
        final,
        name="Copa de Oro",
        format="knockout",
        third_place=True,
        slots=positions(fase_regular, 1, 4),
    )
    plata = liga.group(
        final,
        name="Copa de Plata",
        format="round_robin",
        slots=positions(fase_regular, 5, 7),
    )
    assert labels(oro) == [
        "1° de Fase regular",
        "2° de Fase regular",
        "3° de Fase regular",
        "4° de Fase regular",
    ]
    assert oro["third_place"] is True
    assert oro["best_of"] == 1
    assert oro["reseeding"] == "fixed"
    first = oro["slots"][0]
    assert first["team"] is None
    assert first["registration_id"] is None
    assert first["source_group_id"] == fase_regular["id"]
    assert first["source_position"] == 1
    assert labels(plata) == [
        "5° de Fase regular",
        "6° de Fase regular",
        "7° de Fase regular",
    ]

    stages = liga.stages()
    assert [s["name"] for s in stages] == ["Fase regular", "Fase final"]
    assert [g["name"] for g in stages[1]["groups"]] == ["Copa de Oro", "Copa de Plata"]
    r = liga.call("get", liga.t(f"stages/{final['id']}"))
    assert r.status_code == 200
    assert len(r.json()["groups"]) == 2
    r = liga.call("get", liga.t(f"groups/{oro['id']}"))
    assert r.json() == oro


def test_liga_empresarial_previous_format(client: TestClient, db: Session) -> None:
    """8 equipos, con Copa de Oro y Copa de Plata de 4 cada una, de eliminación."""
    liga = Liga(client, db, [*LIGA_EMPRESARIAL, ("Los Inventados", "INV")])
    _, fase_regular = regular_season(liga)
    assert len(fase_regular["slots"]) == 8
    final = liga.stage("Fase final")
    oro = liga.group(
        final,
        name="Copa de Oro",
        format="knockout",
        third_place=True,
        slots=positions(fase_regular, 1, 4),
    )
    plata = liga.group(
        final,
        name="Copa de Plata",
        format="knockout",
        third_place=True,
        slots=positions(fase_regular, 5, 8),
    )
    assert labels(oro)[0] == "1° de Fase regular"
    assert labels(plata) == [f"{n}° de Fase regular" for n in range(5, 9)]


def test_label_uses_the_group_name_when_the_stage_has_several(liga: Liga) -> None:
    stage = liga.stage("Primera fase")
    zona_a = liga.group(
        stage,
        name="Zona A",
        format="round_robin",
        slots={"registration_ids": [r["id"] for r in liga.registrations[:4]]},
    )
    liga.group(
        stage,
        name="Zona B",
        format="round_robin",
        slots={"registration_ids": [r["id"] for r in liga.registrations[4:]]},
    )
    final = liga.stage("Final four")
    group = liga.group(
        final, name="Final four", format="knockout", slots=positions(zona_a, 1, 2)
    )
    assert labels(group) == ["1° de Zona A", "2° de Zona A"]


# --- Fases --------------------------------------------------------------------------------


def test_stage_crud_and_order(liga: Liga) -> None:
    a = liga.stage("Fase regular")
    b = liga.stage("Play-in")
    c = liga.stage("Fase final")
    assert [a["order"], b["order"], c["order"]] == [1, 2, 3]

    r = liga.call("post", liga.t("stages"), {"name": "  fase   REGULAR "})
    assert r.status_code == 409
    assert r.json()["detail"] == "Ya hay una fase fase REGULAR en el torneo"
    r = liga.call("post", liga.t("stages"), {"name": "   "})
    assert r.status_code == 422

    renamed = liga.ok("patch", liga.t(f"stages/{b['id']}"), {"name": "Reclasificación"})
    assert renamed["name"] == "Reclasificación"
    # Mismo nombre: no cambia nada.
    liga.ok("patch", liga.t(f"stages/{b['id']}"), {"name": "Reclasificación"})
    r = liga.call("patch", liga.t(f"stages/{b['id']}"), {"name": "Fase final"})
    assert r.status_code == 409

    reordered = liga.ok(
        "put", liga.t("stages/order"), {"stage_ids": [c["id"], a["id"], b["id"]]}
    )["data"]
    assert [(s["name"], s["order"]) for s in reordered] == [
        ("Fase final", 1),
        ("Fase regular", 2),
        ("Reclasificación", 3),
    ]
    for stage_ids in ([a["id"], b["id"]], [a["id"], a["id"], b["id"]]):
        r = liga.call("put", liga.t("stages/order"), {"stage_ids": stage_ids})
        assert r.status_code == 422
        assert (
            r.json()["detail"] == "Mandá todas las fases del torneo, cada una una vez"
        )

    r = liga.call("delete", liga.t(f"stages/{c['id']}"))
    assert r.json() == {"message": "Borraste la fase Fase final"}
    assert [(s["name"], s["order"]) for s in liga.stages()] == [
        ("Fase regular", 1),
        ("Reclasificación", 2),
    ]
    r = liga.call("get", liga.t(f"stages/{c['id']}"))
    assert r.status_code == 404
    assert r.json()["detail"] == "Esa fase no está en el torneo"


# --- Cuadros --------------------------------------------------------------------------------


def test_group_options_and_neutral_values(liga: Liga) -> None:
    stage = liga.stage("Fase regular")
    # Todos contra todos: lo de eliminación queda en su valor neutro.
    rr = liga.group(
        stage,
        name="Ida y vuelta",
        format="round_robin",
        legs=2,
        best_of=3,
        reseeding="best_vs_worst",
        third_place=True,
    )
    assert (rr["legs"], rr["best_of"], rr["reseeding"], rr["third_place"]) == (
        2,
        1,
        "fixed",
        False,
    )
    assert rr["slots"] == []

    # Eliminación: siempre a una rueda.
    ko = liga.group(
        stage,
        name="Llave",
        format="knockout",
        legs=2,
        best_of=3,
        reseeding="best_vs_worst",
        slots=liga.all_registrations(),
    )
    assert (ko["legs"], ko["best_of"], ko["reseeding"], ko["third_place"]) == (
        1,
        3,
        "best_vs_worst",
        False,
    )

    url = liga.t(f"stages/{stage['id']}/groups")
    for body in [
        {"name": "X", "format": "knockout", "best_of": 2},
        {"name": "X", "format": "knockout", "best_of": 9},
        {"name": "X", "format": "round_robin", "legs": 3},
        {"name": "X", "format": "swiss"},
        {"name": " ", "format": "round_robin"},
    ]:
        r = liga.call("post", url, body)
        assert r.status_code == 422, body
    r = liga.call("post", url, {"name": "X", "format": "knockout", "best_of": 4})
    assert r.status_code == 422
    assert r.json()["detail"][0]["msg"] == (
        "Value error, Los cruces se juegan a 1 partido o al mejor de 3, 5 o 7"
    )

    # El tercer puesto necesita al menos 4 cupos.
    r = liga.call("post", url, {"name": "X", "format": "knockout", "third_place": True})
    assert r.status_code == 422
    assert r.json()["detail"] == (
        "El partido por el tercer puesto necesita al menos 4 cupos: X tiene 0"
    )
    other = liga.stage("Otra fase")
    r = liga.call(
        "post",
        liga.t(f"stages/{other['id']}/groups"),
        {
            "name": "X",
            "format": "knockout",
            "third_place": True,
            "slots": {"registration_ids": [r["id"] for r in liga.registrations[:3]]},
        },
    )
    assert r.status_code == 422
    assert r.json()["detail"].endswith("X tiene 3")
    # Todo o nada: ni el cuadro ni sus cupos.
    assert liga.stages()[1]["groups"] == []
    assert liga.stages()[0]["groups"] == [rr, ko]

    r = liga.call("post", url, {"name": "LLAVE", "format": "round_robin"})
    assert r.status_code == 409
    assert r.json()["detail"] == "Ya hay un cuadro LLAVE en Fase regular"


def test_update_group(liga: Liga) -> None:
    stage, group = regular_season(liga)
    url = liga.t(f"groups/{group['id']}")
    updated = liga.ok("patch", url, {"name": "Zona única", "legs": 2})
    assert (updated["name"], updated["legs"]) == ("Zona única", 2)

    # Pasar a eliminación deja las ruedas en 1; volver, lo de eliminación en neutro.
    updated = liga.ok(
        "patch", url, {"format": "knockout", "best_of": 3, "third_place": True}
    )
    assert (updated["format"], updated["legs"], updated["best_of"]) == (
        "knockout",
        1,
        3,
    )
    assert updated["third_place"] is True
    updated = liga.ok("patch", url, {"format": "round_robin"})
    assert (updated["best_of"], updated["third_place"]) == (1, False)

    for best_of in (2, 9):
        r = liga.call("patch", url, {"best_of": best_of})
        assert r.status_code == 422
    assert liga.ok("patch", url, {"format": "knockout", "best_of": 7})["best_of"] == 7
    liga.ok("patch", url, {"format": "round_robin"})

    other = liga.group(stage, name="Otra", format="knockout")
    r = liga.call("patch", liga.t(f"groups/{other['id']}"), {"third_place": True})
    assert r.status_code == 422
    r = liga.call("patch", liga.t(f"groups/{other['id']}"), {"name": "zona única"})
    assert r.status_code == 409


def test_delete_group(liga: Liga) -> None:
    _, fase_regular = regular_season(liga)
    final = liga.stage("Fase final")
    oro = liga.group(
        final,
        name="Copa de Oro",
        format="knockout",
        slots=positions(fase_regular, 1, 4),
    )
    # Fase regular alimenta a Copa de Oro: no se borra ni el cuadro ni su fase.
    r = liga.call("delete", liga.t(f"groups/{fase_regular['id']}"))
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Copa de Oro toma posiciones de Fase regular. Sacá esos cupos antes de borrar "
        "el cuadro"
    )
    r = liga.call("delete", liga.t(f"stages/{fase_regular['stage_id']}"))
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Copa de Oro toma posiciones de Fase regular. Sacá esos cupos antes de borrar "
        "la fase"
    )

    r = liga.call("delete", liga.t(f"groups/{oro['id']}"))
    assert r.json() == {"message": "Borraste el cuadro Copa de Oro"}
    r = liga.call("get", liga.t(f"groups/{oro['id']}"))
    assert r.status_code == 404
    assert r.json()["detail"] == "Ese cuadro no está en el torneo"
    # Ahora sí, y con él sus cupos (y las inscripciones quedan libres).
    liga.ok("delete", liga.t(f"stages/{fase_regular['stage_id']}"))
    liga.ok("delete", liga.t(f"registrations/{liga.registrations[0]['id']}"))
    assert [s["order"] for s in liga.stages()] == [1]


# --- Cupos directos -----------------------------------------------------------------------


def test_direct_slots(liga: Liga) -> None:
    stage = liga.stage("Fase regular")
    regs = liga.registrations
    # En el orden que manda el cliente; un repetido en el pedido cuenta una vez.
    group = liga.group(
        stage,
        name="Fase regular",
        format="round_robin",
        slots={"registration_ids": [regs[2]["id"], regs[0]["id"], regs[2]["id"]]},
    )
    assert labels(group) == ["Río Uruguay Seguros", "Maxikiosco Tato"]

    url = liga.t(f"groups/{group['id']}/slots")
    group = liga.ok("post", url, {"registration_ids": [regs[1]["id"]]})
    assert [(s["seed"], s["team"]["short_name"]) for s in group["slots"]] == [
        (1, "RUS"),
        (2, "MKT"),
        (3, "TyG"),
    ]

    r = liga.call("post", url, {"registration_ids": [regs[3]["id"], regs[0]["id"]]})
    assert r.status_code == 409
    assert r.json()["detail"] == "Maxikiosco Tato ya tiene un cupo en Fase regular"
    assert len(liga.ok("get", liga.t(f"groups/{group['id']}"))["slots"]) == 3

    # Un cuadro en paralelo no repite equipos de la misma fase.
    paralelo = liga.group(stage, name="Paralelo", format="round_robin")
    r = liga.call(
        "post",
        liga.t(f"groups/{paralelo['id']}/slots"),
        {"registration_ids": [regs[0]["id"]]},
    )
    assert r.status_code == 409
    assert (
        r.json()["detail"] == "Maxikiosco Tato ya juega Fase regular, en la misma fase"
    )
    # En otra fase, sí.
    otra = liga.stage("Fase final")
    liga.group(
        otra,
        name="Final",
        format="knockout",
        slots={"registration_ids": [regs[0]["id"]]},
    )

    # Una inscripción de otro torneo de la organización no existe para este.
    clausura = liga.new_tournament("Clausura 2026")
    team = liga.ok("post", "teams", {"name": "Otro equipo", "short_name": "OTR"})
    other_reg = liga.ok(
        "post",
        f"tournaments/{clausura}/registrations",
        {"team_ids": [team["id"]]},
    )["data"][0]
    r = liga.call("post", url, {"registration_ids": [other_reg["id"]]})
    assert r.status_code == 404
    assert r.json()["detail"] == "Esa inscripción no está en el torneo"


def test_slots_body_validations(liga: Liga) -> None:
    _, group = regular_season(liga)
    url = liga.t(f"groups/{group['id']}/slots")
    for body in [
        {},
        {"registration_ids": []},
        {"source_group_id": group["id"], "from_position": 1},
        {
            "registration_ids": [liga.registrations[0]["id"]],
            "source_group_id": group["id"],
            "from_position": 1,
            "to_position": 1,
        },
        {"source_group_id": group["id"], "from_position": 3, "to_position": 2},
        {"source_group_id": group["id"], "from_position": 0, "to_position": 2},
    ]:
        r = liga.call("post", url, body)
        assert r.status_code == 422, body


def test_a_registration_in_a_slot_cannot_be_dropped(liga: Liga) -> None:
    _, group = regular_season(liga)
    tato = liga.registrations[0]
    url = liga.t(f"registrations/{tato['id']}")
    r = liga.call("delete", url)
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Maxikiosco Tato tiene un cupo en Fase regular. Sacalo del cuadro antes de "
        "darlo de baja"
    )
    liga.ok("delete", liga.t(f"groups/{group['id']}/slots/{group['slots'][0]['id']}"))
    liga.ok("delete", url)


# --- Cupos "posición N del cuadro X" -------------------------------------------------------


def test_position_slots_validations(liga: Liga) -> None:
    regular, fase_regular = regular_season(liga)
    final = liga.stage("Fase final")
    oro = liga.group(
        final,
        name="Copa de Oro",
        format="knockout",
        slots=positions(fase_regular, 1, 4),
    )
    url = liga.t(f"groups/{oro['id']}/slots")

    # No hay posición 8 en un cuadro de 7.
    r = liga.call("post", url, positions(fase_regular, 8, 8))
    assert r.status_code == 422
    assert r.json()["detail"] == "Fase regular tiene 7 cupos: no hay posición 8"
    # La misma posición no alimenta dos cupos (ni del mismo cuadro ni de otro).
    r = liga.call("post", url, positions(fase_regular, 4, 5))
    assert r.status_code == 409
    assert (
        r.json()["detail"]
        == "La posición 4 de Fase regular ya es un cupo de Copa de Oro"
    )
    plata = liga.group(final, name="Copa de Plata", format="round_robin")
    r = liga.call(
        "post", liga.t(f"groups/{plata['id']}/slots"), positions(fase_regular, 1, 1)
    )
    assert r.status_code == 409
    # Solo de un cuadro de una fase anterior: no de la misma ni de una posterior.
    r = liga.call("post", url, positions(plata, 1, 1))
    assert r.status_code == 422
    assert r.json()["detail"] == (
        "Un cupo solo puede tomar posiciones de un cuadro de una fase anterior"
    )
    r = liga.call(
        "post", liga.t(f"groups/{fase_regular['id']}/slots"), positions(oro, 1, 1)
    )
    assert r.status_code == 422
    # Un cuadro de otro torneo no existe.
    r = liga.call("post", url, positions({"id": str(uuid.uuid4())}, 1, 1))
    assert r.status_code == 404
    assert r.json()["detail"] == "Ese cuadro no está en el torneo"
    # Un cuadro de un solo cupo.
    single = liga.stage("Fase extra")
    one = liga.group(
        single,
        name="Uno",
        format="round_robin",
        slots={"registration_ids": [liga.registrations[0]["id"]]},
    )
    last = liga.stage("Última")
    r = liga.call(
        "post",
        liga.t(f"stages/{last['id']}/groups"),
        {"name": "X", "format": "round_robin", "slots": positions(one, 1, 2)},
    )
    assert r.json()["detail"] == "Fase extra tiene 1 cupo: no hay posición 2"

    # Las fases no se reordenan si un cuadro quedaría antes que el que lo alimenta.
    r = liga.call(
        "put",
        liga.t("stages/order"),
        {"stage_ids": [final["id"], regular["id"], single["id"], last["id"]]},
    )
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Copa de Oro toma posiciones de Fase regular: Fase regular tiene que jugarse "
        "antes que Fase final"
    )

    # El cuadro de origen no se achica por debajo de lo que alimenta.
    plata = liga.ok(
        "post", liga.t(f"groups/{plata['id']}/slots"), positions(fase_regular, 5, 7)
    )
    r = liga.call(
        "delete",
        liga.t(f"groups/{fase_regular['id']}/slots/{fase_regular['slots'][0]['id']}"),
    )
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Copa de Plata toma la posición 7 de Fase regular: con un cupo menos, no la "
        "tendría"
    )
    # Sin la posición 7, sí.
    liga.ok("delete", liga.t(f"groups/{plata['id']}/slots/{plata['slots'][2]['id']}"))
    fase_regular = liga.ok(
        "delete",
        liga.t(f"groups/{fase_regular['id']}/slots/{fase_regular['slots'][0]['id']}"),
    )
    assert len(fase_regular["slots"]) == 6
    assert fase_regular["slots"][0]["label"] == "Tiro y Gimnasia"


# --- Orden y baja de cupos ---------------------------------------------------------------


def test_reorder_and_delete_slots(liga: Liga) -> None:
    _, group = regular_season(liga)
    slots = group["slots"]
    url = liga.t(f"groups/{group['id']}/slots")
    new_order = [s["id"] for s in reversed(slots)]
    group = liga.ok("put", f"{url}/order", {"slot_ids": new_order})
    assert [s["id"] for s in group["slots"]] == new_order
    assert [s["seed"] for s in group["slots"]] == list(range(1, 8))
    assert group["slots"][0]["label"] == "RN19"

    for slot_ids in (new_order[:-1], [*new_order[:-1], new_order[0]]):
        r = liga.call("put", f"{url}/order", {"slot_ids": slot_ids})
        assert r.status_code == 422
        assert (
            r.json()["detail"] == "Mandá todos los cupos del cuadro, cada uno una vez"
        )

    group = liga.ok("delete", f"{url}/{new_order[0]}")
    assert [s["seed"] for s in group["slots"]] == list(range(1, 7))
    assert group["slots"][0]["label"] == "Balcap"
    r = liga.call("delete", f"{url}/{new_order[0]}")
    assert r.status_code == 404
    assert r.json()["detail"] == "Ese cupo no está en el cuadro"


def test_third_place_keeps_four_slots(liga: Liga) -> None:
    stage = liga.stage("Final four")
    group = liga.group(
        stage,
        name="Final four",
        format="knockout",
        third_place=True,
        slots={"registration_ids": [r["id"] for r in liga.registrations[:4]]},
    )
    r = liga.call(
        "delete", liga.t(f"groups/{group['id']}/slots/{group['slots'][0]['id']}")
    )
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Final four juega el partido por el tercer puesto, que necesita al menos 4 "
        "cupos. Sacalo antes de dejarlo con 3"
    )


# --- Permisos y acceso cruzado -------------------------------------------------------------


def test_members_read_but_only_the_admin_writes(
    client: TestClient, db: Session, liga: Liga
) -> None:
    stage, group = regular_season(liga)
    scorekeeper = create_member(db, client, liga.organization, OrgRole.SCOREKEEPER)
    for path in [
        liga.t("stages"),
        liga.t(f"stages/{stage['id']}"),
        liga.t(f"groups/{group['id']}"),
        liga.t(f"groups/{group['id']}/fixture"),
    ]:
        r = liga.call("get", path, member=scorekeeper)
        assert r.status_code == 200, path

    slot_id = group["slots"][0]["id"]
    for method, path, body in [
        ("post", liga.t("stages"), {"name": "Otra"}),
        ("put", liga.t("stages/order"), {"stage_ids": [stage["id"]]}),
        ("patch", liga.t(f"stages/{stage['id']}"), {"name": "Otra"}),
        ("delete", liga.t(f"stages/{stage['id']}"), None),
        (
            "post",
            liga.t(f"stages/{stage['id']}/groups"),
            {"name": "X", "format": "round_robin"},
        ),
        ("patch", liga.t(f"groups/{group['id']}"), {"name": "X"}),
        ("delete", liga.t(f"groups/{group['id']}"), None),
        (
            "post",
            liga.t(f"groups/{group['id']}/slots"),
            {"registration_ids": [liga.registrations[0]["id"]]},
        ),
        ("put", liga.t(f"groups/{group['id']}/slots/order"), {"slot_ids": [slot_id]}),
        (
            "put",
            liga.t(f"stages/{stage['id']}/groups/order"),
            {"group_ids": [group["id"]]},
        ),
        ("delete", liga.t(f"groups/{group['id']}/slots/{slot_id}"), None),
        ("delete", liga.t(f"groups/{group['id']}/fixture"), None),
    ]:
        r = liga.call(method, path, body, member=scorekeeper)
        assert r.status_code == 403, (method, path)


def test_platform_admin_manages_any_organization(
    client: TestClient, liga: Liga, superuser_token_headers: dict[str, str]
) -> None:
    r = client.post(
        liga.url(liga.t("stages")),
        headers=superuser_token_headers,
        json={"name": "Fase regular"},
    )
    assert r.status_code == 200


def test_cross_organization_stages(client: TestClient, db: Session) -> None:
    a = Liga(client, db, LIGA_EMPRESARIAL[:2])
    b = Liga(client, db, LIGA_EMPRESARIAL[:2])
    stage_b, group_b = regular_season(b)
    slot_b = group_b["slots"][0]["id"]

    # Con ids de B por las rutas de A (con el torneo de A): no existen.
    for method, path, body in [
        ("get", a.t(f"stages/{stage_b['id']}"), None),
        ("patch", a.t(f"stages/{stage_b['id']}"), {"name": "Robada"}),
        ("delete", a.t(f"stages/{stage_b['id']}"), None),
        (
            "post",
            a.t(f"stages/{stage_b['id']}/groups"),
            {"name": "X", "format": "round_robin"},
        ),
        ("get", a.t(f"groups/{group_b['id']}"), None),
        ("patch", a.t(f"groups/{group_b['id']}"), {"name": "Robado"}),
        ("delete", a.t(f"groups/{group_b['id']}"), None),
        ("get", a.t(f"groups/{group_b['id']}/fixture"), None),
        ("delete", a.t(f"groups/{group_b['id']}/fixture"), None),
        (
            "post",
            a.t(f"groups/{group_b['id']}/slots"),
            {"registration_ids": [a.registrations[0]["id"]]},
        ),
        ("delete", a.t(f"groups/{group_b['id']}/slots/{slot_b}"), None),
        ("put", a.t(f"groups/{group_b['id']}/slots/order"), {"slot_ids": [slot_b]}),
        (
            "put",
            a.t(f"stages/{stage_b['id']}/groups/order"),
            {"group_ids": [group_b["id"]]},
        ),
    ]:
        r = a.call(method, path, body)
        assert r.status_code == 404, (method, path)
    # Ni con una fase de A y un cuadro de B se reordena.
    own = a.stage("Propia")
    r = a.call(
        "put", a.t(f"stages/{own['id']}/groups/order"), {"group_ids": [group_b["id"]]}
    )
    assert r.status_code == 422

    # Con el torneo de B por la organización de A: el torneo no existe.
    r = a.call("get", f"tournaments/{b.tournament}/stages")
    assert r.status_code == 404
    r = a.call("post", f"tournaments/{b.tournament}/stages", {"name": "X"})
    assert r.status_code == 404

    # En A, cupos con una inscripción o un cuadro de B: no existen.
    stage_a, group_a = regular_season(a)
    r = a.call(
        "post",
        a.t(f"groups/{group_a['id']}/slots"),
        {"registration_ids": [b.registrations[0]["id"]]},
    )
    assert r.status_code == 404
    final_a = a.stage("Fase final")
    r = a.call(
        "post",
        a.t(f"stages/{final_a['id']}/groups"),
        {"name": "X", "format": "knockout", "slots": positions(group_b, 1, 1)},
    )
    assert r.status_code == 404

    # Un cupo de otro cuadro del mismo torneo tampoco es de este.
    other = a.group(stage_a, name="Otro", format="round_robin")
    r = a.call("delete", a.t(f"groups/{other['id']}/slots/{group_a['slots'][0]['id']}"))
    assert r.status_code == 404

    # Por la ruta de B, sin ser miembro: la organización no existe.
    r = a.call("get", b.t("stages"))
    assert r.status_code == 404
    assert [s["name"] for s in b.stages()] == ["Fase regular"]


def test_get_stage_and_group_services(db: Session, liga: Liga) -> None:
    stage, group = regular_season(liga)
    tournament_id = uuid.UUID(liga.tournament)
    found = service.get_stage(
        db, liga.organization, tournament_id, uuid.UUID(stage["id"])
    )
    assert found.name == "Fase regular"
    found_group = service.get_group(
        db, liga.organization, tournament_id, uuid.UUID(group["id"])
    )
    assert found_group.name == "Fase regular"
    other: Organization = create_organization(db)
    with pytest.raises(NotFoundError):
        service.get_stage(db, other, tournament_id, uuid.UUID(stage["id"]))
    with pytest.raises(NotFoundError):
        service.get_group(db, liga.organization, tournament_id, uuid.uuid4())


# --- Orden de los cuadros -----------------------------------------------------------------


def test_reorder_groups(liga: Liga) -> None:
    stage = liga.stage("Fase regular")
    a = liga.group(stage, name="Zona A", format="round_robin")
    b = liga.group(stage, name="Zona B", format="round_robin")
    c = liga.group(stage, name="Zona C", format="knockout")
    assert [a["order"], b["order"], c["order"]] == [1, 2, 3]

    url = liga.t(f"stages/{stage['id']}/groups/order")
    reordered = liga.ok("put", url, {"group_ids": [c["id"], a["id"], b["id"]]})
    assert [(g["name"], g["order"]) for g in reordered["groups"]] == [
        ("Zona C", 1),
        ("Zona A", 2),
        ("Zona B", 3),
    ]
    assert [g["name"] for g in liga.stages()[0]["groups"]] == [
        "Zona C",
        "Zona A",
        "Zona B",
    ]
    for group_ids in ([a["id"], b["id"]], [a["id"], a["id"], b["id"]]):
        r = liga.call("put", url, {"group_ids": group_ids})
        assert r.status_code == 422
        assert r.json()["detail"] == (
            "Mandá todos los cuadros de la fase, cada uno una vez"
        )
    # Un cuadro de otra fase no es de esta.
    other = liga.stage("Otra")
    d = liga.group(other, name="Zona D", format="round_robin")
    r = liga.call("put", url, {"group_ids": [c["id"], a["id"], d["id"]]})
    assert r.status_code == 422

    # Uno nuevo va al final; al borrar, los demás se renumeran.
    e = liga.group(stage, name="Zona E", format="round_robin")
    assert e["order"] == 4
    liga.ok("delete", liga.t(f"groups/{a['id']}"))
    assert [(g["name"], g["order"]) for g in liga.stages()[0]["groups"]] == [
        ("Zona C", 1),
        ("Zona B", 2),
        ("Zona E", 3),
    ]
    assert liga.stages()[1]["groups"][0]["order"] == 1

    # El orden es solo cómo se muestran: se reordenan aunque tengan fixture.
    liga.ok("post", liga.t(f"groups/{b['id']}/slots"), liga.all_registrations())
    liga.ok("post", liga.t(f"groups/{b['id']}/fixture/round-robin"))
    liga.ok("put", url, {"group_ids": [b["id"], c["id"], e["id"]]})

    r = liga.call(
        "put", liga.t(f"stages/{uuid.uuid4()}/groups/order"), {"group_ids": [b["id"]]}
    )
    assert r.status_code == 404
