# Provincias y localidades de Georef

Copia recortada de los listados del Servicio de Normalización de Datos Geográficos de Argentina
([Georef](https://www.argentina.gob.ar/georef)), con los datos de INDEC y BAHRA y licencia
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es). La usa el backend para validar la ciudad y la
provincia de cada organización y para servirlas en `/api/v1/geo/provinces` y `/api/v1/geo/localities` (ADR 0014).

- `provincias.json`: por provincia, `id` y `nombre`.
- `localidades.json`: por localidad, `id`, `nombre`, `provincia_id` y `departamento` (su nombre).

Cada archivo dice de dónde salió (`origen`) y cuándo se copió (`fecha`). No se edita a mano: se regenera desde
`backend/` con

```bash
uv run python scripts/update_georef.py
```

La interfaz muestra la atribución al pie del selector de ciudad: "Localidades: Servicio Georef –
argentina.gob.ar/georef".
