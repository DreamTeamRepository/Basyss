"""Actualiza la copia de provincias y localidades de Georef (ADR 0014).

Baja los listados completos del Servicio de Normalización de Datos Geográficos
(Georef) y guarda una copia recortada en `app/data/georef/`: por provincia, su código y
su nombre; por localidad, su código, su nombre, el código de su provincia y el nombre de
su departamento. La copia es determinística (ordenada por código, una fila por línea),
así que un cambio en Georef se ve como un diff chico.

Uso (desde `backend/`):

    uv run python scripts/update_georef.py
    uv run python scripts/update_georef.py --desde ../carpeta   # con los JSON ya bajados

Los datos son de Georef (INDEC y BAHRA), con licencia CC BY 4.0: la atribución va en la
interfaz ("Localidades: Servicio Georef – argentina.gob.ar/georef") y en la copia. Un
código que desaparece del listado no rompe las organizaciones que ya lo tienen: el
nombre de la ciudad queda guardado en la organización.
"""

import argparse
import json
import logging
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

SOURCE = "https://infra.datos.gob.ar/georef"
FILES = ("provincias.json", "localidades.json")
TARGET = Path(__file__).resolve().parent.parent / "app" / "data" / "georef"
ATTRIBUTION = "Servicio Georef – argentina.gob.ar/georef (INDEC y BAHRA)"
LICENSE = "CC BY 4.0"

logger = logging.getLogger(__name__)


def _load(name: str, source_dir: Path | None) -> dict[str, Any]:
    if source_dir:
        return json.loads((source_dir / name).read_text(encoding="utf-8"))
    # Sin un User-Agent de navegador, el servidor responde 403.
    request = urllib.request.Request(
        f"{SOURCE}/{name}", headers={"User-Agent": "Mozilla/5.0 (Basyss)"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        data: dict[str, Any] = json.load(response)
        return data


def _header(name: str, today: date, fields: list[str]) -> str:
    meta = {
        "fuente": ATTRIBUTION,
        "licencia": LICENSE,
        "origen": f"{SOURCE}/{name}",
        "fecha": today.isoformat(),
        "campos": fields,
    }
    return ",\n".join(
        f"  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}"
        for key, value in meta.items()
    )


def _write(name: str, key: str, rows: list[list[str]], fields: list[str]) -> None:
    body = ",\n".join(f"    {json.dumps(row, ensure_ascii=False)}" for row in rows)
    text = (
        f'{{\n{_header(name, date.today(), fields)},\n  "{key}": [\n{body}\n  ]\n}}\n'
    )
    (TARGET / name).write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--desde",
        type=Path,
        help="Carpeta con provincias.json y localidades.json ya bajados",
    )
    args = parser.parse_args(argv)

    provinces = _load("provincias.json", args.desde)["provincias"]
    localities = _load("localidades.json", args.desde)["localidades"]

    province_rows = sorted([p["id"], p["nombre"]] for p in provinces)
    known = {row[0] for row in province_rows}
    locality_rows = sorted(
        [
            loc["id"],
            loc["nombre"],
            loc["provincia"]["id"],
            (loc.get("departamento") or {}).get("nombre") or "",
        ]
        for loc in localities
        if loc["provincia"]["id"] in known
    )

    TARGET.mkdir(parents=True, exist_ok=True)
    _write("provincias.json", "provincias", province_rows, ["id", "nombre"])
    _write(
        "localidades.json",
        "localidades",
        locality_rows,
        ["id", "nombre", "provincia_id", "departamento"],
    )
    logger.info(
        "%s provincias y %s localidades", len(province_rows), len(locality_rows)
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
