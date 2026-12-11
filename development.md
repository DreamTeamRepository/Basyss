# Basyss · Desarrollo

## Windows sin Docker (el camino actual)

Mientras la notebook no tenga la virtualización activada, Postgres y Mailpit corren instalados en Windows.

Requisitos, todos instalables con `winget`:
- PostgreSQL 18 (`PostgreSQL.PostgreSQL.18`), corriendo como servicio en el puerto 5432, usuario `postgres` y la
  contraseña de `POSTGRES_PASSWORD` en `.env`.
- Mailpit (`axllent.mailpit`).
- uv (`astral-sh.uv`), que trae Python 3.14.
- pnpm 10.28.1 (`pnpm.pnpm`) y Node 26.

Primera vez, desde la raíz del repo:

```bash
psql -U postgres -h localhost -c "CREATE DATABASE app;"
pnpm install
cd backend && uv sync && uv run bash scripts/prestart.sh
```

Cada día, en terminales separadas:

```bash
mailpit                              # emails en http://localhost:8025
cd backend && uv run fastapi dev     # API en http://localhost:8000
pnpm dev                             # frontend en http://localhost:5173
```

Para los tests del backend: `cd backend && uv run bash scripts/test.sh`.

Datos para probar: `cd backend && uv run python -m app.seed_demo` crea tres organizaciones de demo de la zona de Villa
María, todas marcadas como organización de demo (las páginas públicas muestran "Datos de ejemplo"):

- "Asociación de Ligas Comerciales" (`/asociacion-ligas-comerciales`) con la Liga Empresarial DEMO: los 7 equipos, sus
  planteles, la Fase regular con los cruces reales (fechas 1 a 6 ya jugadas y la 7 en la semana en curso) y la Fase
  final programada.
- "Maxi Básquet Villa María" (`/maxi-basquet-villa-maria`) con el Maxi +35: 8 equipos, todos contra todos, 4 fechas
  jugadas (sábados) y 3 programadas.
- "Liga de Verano Villa María" (`/liga-de-verano-villa-maria`) con el Torneo de Verano 5×5: 6 equipos, 3 fechas jugadas
  (viernes) y 2 programadas.

Todos los equipos tienen colores y escudo, cada torneo tiene sponsor con logo, todos los partidos jugados tienen planilla
y en el Maxi y el Verano hay dos partidos cargados jugada a jugada. Una de cada cinco personas del Maxi y del Verano es
la misma persona que juega en otra de las organizaciones (22 en total, cuatro en las tres): su perfil de carrera
(`/api/v1/public/people/{id}/career`) suma varias organizaciones. Los nombres, documentos, escudos y sponsors son
inventados (`backend/app/demo/`). Entran `admin@example.com` (administrador de las tres) y, con la contraseña
`basquet2026`, `delegado.mkt@`, `delegado.tyg@`, `arbitro@` y `planillero@example.com` (en la Liga Empresarial). Crea
las que no existen; `--reset` borra las tres y las vuelve a crear (tarda unos minutos). Necesita
`FASTAPI_ENV=development` (está en el `.env`) salvo con `--produccion` (ver `deployment.md`). Detalle en
`backend/app/seed_demo.py`.

Si algo no cierra en una tabla de posiciones, en las estadísticas o en los premios (MVP del partido, MVP y equipo
ideal de la fecha): `uv run python -m app.rebuild_standings` los reconstruye desde cero (ADR 0013). Los demás logros
(récord personal, primer doble-doble…) no se guardan: se calculan desde las planillas y los premios guardados en cada
lectura (`backend/app/services/achievements.py`), así que se rehacen solos cuando cambia una planilla.

Los links propios del perfil de carrera (`/j/<nombre-apellido>`) se asignan solos con cada planilla; a quien le falte
(un menor que cumplió 18, una organización que dejó de ser demo, una base anterior a E13.2) se los asigna
`uv run python -m app.assign_profile_links` (idempotente; `rebuild_standings` también lo hace).

Las tres organizaciones de demo están en Villa María, Córdoba, y sus categorías tienen categoría de ranking (Masters y
Libre en Libre masculino, Maxi +35 en Maxi +35 masculino). Las provincias y localidades salen de una copia de Georef en
`backend/app/data/georef/` (ADR 0014); para actualizarla, `uv run python scripts/update_georef.py` desde `backend/`.
Para poner la ciudad de una organización que ya existe sin entrar a la pantalla:
`uv run python -m app.set_organization_city <identificador> <provincia> <localidad>` (códigos de Georef; por ejemplo
`14 14042170` es Villa María, Córdoba).

Para medir las páginas de logros con historia: `uv run python scripts/perf_logros.py --temporadas 4` (desde
`backend/`; borra y vuelve a crear la demo con cuatro temporadas).

En Windows:
- Los scripts `.sh` se corren con Git Bash; en PowerShell, `bash` abre el de WSL.
- Si `pnpm` responde "pnpm is not installed for this Node.js version", está agarrando el shim de nvm: poné primero en
  el PATH la carpeta del pnpm de winget.
- Si `uv run fastapi dev` se cae con `UnicodeEncodeError`, la consola no está en UTF-8: definí `PYTHONUTF8=1` y
  `PYTHONIOENCODING=utf-8` antes de levantarlo.

Los tests del backend usan su propia base (`app_test`), que borran y vuelven a crear en cada corrida: no tocan los
datos de desarrollo.

## Local Development

For local development, run PostgreSQL and Mailpit with Docker Compose, and run the FastAPI and Vite development servers locally.

Start the supporting services:

```bash
docker compose up -d db mailpit
```

Then, from the `backend` directory, install the dependencies and prepare the database:

```bash
uv sync
uv run bash scripts/prestart.sh
```

Start the FastAPI development server:

```bash
uv run fastapi dev
```

In another terminal, from the project root, install the frontend dependencies and start the Vite development server:

```bash
pnpm install
pnpm dev
```

Now you can open these URLs:

Frontend development server: <http://localhost:5173>

Backend API: <http://localhost:8000>

Automatic interactive API documentation with Swagger UI: <http://localhost:8000/docs>

Mailpit: <http://localhost:8025>

The frontend development server uses the backend at `http://localhost:8000`, as configured in `frontend/.env`.

### Frontend Served by FastAPI

Build the frontend from the `frontend` directory:

```bash
pnpm build
```

The build is written to `backend/app/frontend` and served by FastAPI at <http://localhost:8000>. Rebuild the frontend after making frontend changes.

## Full Stack with Docker Compose

To run the backend and built frontend in Docker Compose:

```bash
docker compose run --rm backend bash scripts/prestart.sh
docker compose watch
```

Now you can open these URLs:

Application, with the frontend and API served by FastAPI: <http://localhost:8000>

Automatic interactive API documentation with Swagger UI: <http://localhost:8000/docs>

Adminer, database web administration: <http://localhost:8080>

Traefik UI, to see how the routes are being handled by the proxy: <http://localhost:8090>

Mailpit: <http://localhost:8025>

Stop a locally running FastAPI server before starting the Compose backend because both use port `8000`.

**Note**: The first time you start the stack, it might take a minute for all the services to be ready. To monitor it, use `docker compose logs`, or `docker compose logs backend` for the backend service.

## Mailpit

[Mailpit](https://mailpit.axllent.org) captures emails sent during local development instead of delivering them. The local backend connects to it at `localhost:1025`, and the Compose backend connects to the `mailpit` service. Captured emails are available at <http://localhost:8025>.

## Docker Compose Files and Environment Variables

The main `compose.yml` file contains the configuration shared by the whole stack. Docker Compose loads it automatically.

The `compose.override.yml` file adds local development settings, such as mounting the source code as a volume. Docker Compose also loads it automatically and applies it on top of `compose.yml`.

Producción no usa estos archivos: tiene su propio `deploy/compose.prod.yml`, detrás del Nginx del servidor (ver [deployment.md](./deployment.md)).

The backend reads local settings from the `.env` file. Docker Compose also uses it for variable interpolation and passes the settings each container needs.

After changing variables, make sure you restart the stack:

```bash
docker compose watch
```

## The `.env` File

The tracked `.env` file contains local development defaults, passwords, and other configuration. Its hostnames use `localhost` for processes running on your machine. Docker Compose overrides hostnames such as the database and SMTP server with their Compose service names.

Los secretos de producción no van en `.env`: viven en Infisical y en el servidor. Ver [deployment.md](./deployment.md).

## Pre-commit Hooks and Code Linting

The project uses [prek](https://prek.j178.dev/), a modern alternative to [pre-commit](https://pre-commit.com/), for code linting and formatting.

You can find a file `.pre-commit-config.yaml` with configurations at the root of the project.

### Install `prek` to Run Automatically

`prek` is already part of the dependencies of the project.

From the project root, install the Git hook so that `prek` runs automatically before each commit:

```bash
uv run prek install -f
```

The `-f` flag forces the installation, in case there was already a `pre-commit` hook previously installed.

Now whenever you try to commit, for example with:

```bash
git commit
```

`prek` will check and format the code you are about to commit. If it modifies any files, add those files to Git again before committing.

### Run `prek` Manually

You can also run `prek` manually on all files from the project root:

```bash
uv run prek run --all-files
```
