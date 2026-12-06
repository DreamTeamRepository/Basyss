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

La demo de producción es la organización `asociacion-ligas-comerciales` (semilla `app.seed_demo --produccion`, ver
`backend/app/seed_demo.py`). Desde E11.1 la semilla la crea marcada como **organización de demo** (sus páginas públicas
muestran "Datos de ejemplo" y sus partidos no cuentan para la carrera de nadie fuera de ella). La que ya existía se
creó antes de esa marca y la migración la deja como real: después del deploy de E11.1, un administrador de la
plataforma la marca desde **Plataforma → Organizaciones** (columna "Demo"). Las organizaciones reales (como
`liga-empresarial`) no se marcan.

## Reglas

- No tocar nada de los otros servicios que comparten el servidor.
- Las migraciones de Alembic corren solas en cada deploy: nunca editar una que ya corrió en producción.
- Un cambio de esquema que borre datos necesita un backup verificado antes (ver el vault).
