#!/usr/bin/env bash
# docker compose de Basyss en producción, con el proyecto y los .env de ~/basyss.
#
# Uso (desde cualquier carpeta):
#   ~/basyss/scripts/compose.sh ps
#   ~/basyss/scripts/compose.sh logs -f --tail 100 backend
#   ~/basyss/scripts/compose.sh exec db psql -U postgres -d app
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"

exec docker compose \
    --project-name basyss \
    --project-directory "$DIR" \
    --file "$DIR/compose.prod.yml" \
    --env-file "$DIR/.env.prod" \
    --env-file "$DIR/.env.image" \
    "$@"
