#!/usr/bin/env bash
# =============================================================================
# Deploy de Basyss en el droplet (lo corre .github/workflows/deploy.yml por SSH)
# =============================================================================
#
# Uso:
#   ~/basyss/scripts/deploy.sh sha-1a2b3c4     # deploya esa imagen de GHCR
#   ~/basyss/scripts/deploy.sh "$(cat ~/basyss/.env.image.prev | cut -d= -f2)"   # vuelve a la anterior
#
# Qué hace:
#   1. Pull de la imagen (el workflow ya hizo docker login con el GITHUB_TOKEN del job)
#   2. Backup de la base, si ya existe (scripts/backup.sh)
#   3. Migraciones de Alembic y datos iniciales (scripts/prestart.sh de la imagen nueva)
#   4. Levanta la versión nueva y espera el health check
#   5. Borra imágenes viejas (deja la actual y la anterior, para volver atrás)
#
# Si algo falla antes del paso 4, la versión anterior sigue andando y .env.image vuelve a apuntarle.
# Requisitos en el droplet: Docker, ~/basyss/.env.prod (ver deployment.md).
# =============================================================================

set -euo pipefail

TAG="${1:?Uso: deploy.sh <tag de la imagen, ej. sha-1a2b3c4>}"
DIR="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE="ghcr.io/dreamteamrepository/basyss"
HEALTH_URL="http://127.0.0.1:8001/api/v1/utils/health-check/"
COMPOSE="$DIR/scripts/compose.sh"

cd "$DIR"

echo "=========================================="
echo "  Deploy de Basyss: $TAG"
echo "  $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "=========================================="

if [ ! -f .env.prod ]; then
    echo "ERROR: falta $DIR/.env.prod (se arma desde Infisical, ver deployment.md)."
    exit 1
fi
chmod 600 .env.prod

PREV_TAG=""
if [ -f .env.image ]; then
    PREV_TAG="$(cut -d= -f2 .env.image)"
    cp .env.image .env.image.prev
fi
echo "IMAGE_TAG=$TAG" > .env.image

STARTED=false
on_error() {
    echo ""
    echo "ERROR: el deploy de $TAG falló."
    if [ "$STARTED" = false ] && [ -n "$PREV_TAG" ]; then
        echo "IMAGE_TAG=$PREV_TAG" > .env.image
        echo "       Sigue andando $PREV_TAG (no se tocó el contenedor)."
    elif [ -n "$PREV_TAG" ]; then
        echo "       Para volver atrás: $DIR/scripts/deploy.sh $PREV_TAG"
    fi
    echo "       Logs: $COMPOSE logs --tail 100 backend"
}
trap on_error ERR

echo "[1/5] Bajando la imagen..."
"$COMPOSE" pull --quiet

echo "[2/5] Backup de la base..."
if "$COMPOSE" ps --status running --services | grep -qx db && [ -x scripts/backup.sh ]; then
    scripts/backup.sh
else
    echo "       No hay base andando todavía (primer deploy) o falta backup.sh: se saltea."
fi

echo "[3/5] Migraciones..."
"$COMPOSE" up -d --wait db
"$COMPOSE" run --rm --no-deps backend bash scripts/prestart.sh

echo "[4/5] Levantando $TAG..."
STARTED=true
"$COMPOSE" up -d --wait --wait-timeout 120 backend
curl -sf "$HEALTH_URL" > /dev/null
echo "       Responde OK."

echo "[5/5] Limpieza..."
docker images "$IMAGE" --format '{{.Tag}}' \
    | grep -vx -e "$TAG" -e "${PREV_TAG:-none}" \
    | xargs -r -I{} docker rmi "$IMAGE:{}" > /dev/null || true
docker image prune -f > /dev/null

echo ""
echo "  Deploy completo: $TAG (anterior: ${PREV_TAG:-ninguna})"
echo "=========================================="
"$COMPOSE" ps
