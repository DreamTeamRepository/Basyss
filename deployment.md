# Basyss · Deploy

Producción: `https://basyss.phyros.net`.

> El repo es público desde el 2026-12-02. El detalle de la infraestructura (servidor, accesos, secretos, backups,
> restauración y convivencia con otros servicios del mismo servidor) no está acá: vive en el vault de Phyros, en
> `PhyrosDocs/Proyectos/Basyss/Deploy y operacion.md`. Si el repo vuelve a ser privado, ver
> `PhyrosDocs/Proyectos/Basyss/Volver a privado.md`.

## Cómo se deploya

Cada push a `main` dispara **Deploy** (`.github/workflows/deploy.yml`), que también se puede correr a mano desde
Actions. GitHub no protege `main` en todos los planes, así que el propio Deploy corre primero los tests y no construye
nada si fallan (ADR 0011).

| Job | Qué hace |
|---|---|
| `test-backend`, `test-playwright` | Llaman a `test-backend.yml` y `playwright.yml`. Si alguno falla, no hay deploy. |
| `build` | Construye la imagen de `backend/Dockerfile` (frontend + backend) y la publica en GHCR con el tag `sha-<commit>`. |
| `deploy` | Copia `deploy/` al servidor por SSH y corre `deploy/scripts/deploy.sh sha-...`, que baja la imagen, aplica las migraciones y reinicia. |

Lo que necesita el servidor está en `deploy/`: el Compose de producción (`deploy/compose.prod.yml`), los scripts y
`deploy/.env.prod.example` con las variables (sin valores). Los secretos de producción no van en el repo: están en
Infisical y en el servidor. Los secrets del workflow (`DEPLOY_*`) están en GitHub.

## Volver atrás

Correr Deploy a mano sobre un commit anterior, o el script de rollback del servidor (ver el vault).

## Demo en producción

La demo de producción son tres **organizaciones de demo** de la zona de Villa María, que arma la semilla
`app.seed_demo` (ver `backend/app/seed_demo.py` y `development.md`):

| Organización | Slug | Torneo |
| --- | --- | --- |
| Asociación de Ligas Comerciales | `asociacion-ligas-comerciales` | Liga Empresarial DEMO |
| Maxi Básquet Villa María | `maxi-basquet-villa-maria` | Maxi +35 |
| Liga de Verano Villa María | `liga-de-verano-villa-maria` | Torneo de Verano 5×5 |

Las tres tienen equipos con colores y escudo, un sponsor por torneo, planillas en todos los partidos jugados, algunos
partidos jugada a jugada y 22 personas que juegan en más de una (para mostrar el perfil de carrera entre
organizaciones). Todo es inventado. Sus páginas públicas muestran "Datos de ejemplo" y sus partidos no cuentan para la
carrera de nadie fuera de la demo. Los escudos y los logos van al almacenamiento de siempre (Spaces en producción) y
`--reset` los borra con las organizaciones.

Cómo correrla en el servidor, dentro del contenedor del backend (la contraseña de los usuarios de la demo sale de
`SEED_PASSWORD`; los emails, de alias propios):

```bash
~/basyss/scripts/compose.sh exec -e SEED_PASSWORD='...' backend python -m app.seed_demo --produccion \
    --usuario delegado.mkt=nombre+delegado@gmail.com --usuario planillero=nombre+planillero@gmail.com \
    --sin delegado.tyg --sin arbitro
```

- Sin `--reset` crea solo las organizaciones que faltan y no toca las que ya existen.
- Con `--reset` borra las tres (con sus personas, salvo las que estén en otra organización, y sus archivos) y las vuelve
  a crear. Hace falta para pasar a la demo de E11.4 si la Asociación de Ligas Comerciales es la de antes: sus planteles
  de ejemplo se llamaban "MKT 01" y ahora tienen nombres inventados, y son las mismas personas (por documento) que
  juegan en el Maxi y el Verano.
- Tarda unos minutos (los partidos jugada a jugada se cargan jugada por jugada, por la API).

La Asociación de Ligas Comerciales que ya existía se creó antes de la marca de demo (E11.1) y la migración la dejó como
real: si no se recrea con `--reset`, un administrador de la plataforma la marca desde **Plataforma → Organizaciones**
(columna "Demo"). Las organizaciones reales (como `liga-empresarial`) no se marcan.

## Reglas

- No tocar nada de los otros servicios que comparten el servidor.
- Las migraciones de Alembic corren solas en cada deploy: nunca editar una que ya corrió en producción.
- Un cambio de esquema que borre datos necesita un backup verificado antes (ver el vault).
