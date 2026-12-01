#!/usr/bin/env bash
# =============================================================================
# Backup de la base de Basyss (mismo esquema que CharyssBackend/scripts/backup.sh)
# =============================================================================
#
# pg_dump del contenedor db, comprimido y verificado, con retención GFS:
#   - Diarios:   los últimos 7 días            ~/basyss/backups/
#   - Semanales: los últimos 4 domingos         ~/basyss/backups/weekly/
#   - Mensuales: los últimos 6 primeros de mes  ~/basyss/backups/monthly/
# y copia offsite en s3://$SPACES_BUCKET/$BACKUP_SPACES_PREFIX/{daily,weekly,monthly}/
# con s3cmd -c ~/.s3cfg-basyss (el ~/.s3cfg del droplet es de Charyss).
#
# Uso manual:  ~/basyss/scripts/backup.sh
# Cron (03:30 UTC, después del de Charyss a las 03:00):
#   30 3 * * * /home/deploy/basyss/scripts/backup.sh >> /home/deploy/basyss/backups/backup.log 2>&1
#
# Restaurar: deployment.md, "Restaurar un backup".
# =============================================================================

set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
COMPOSE="$DIR/scripts/compose.sh"
BACKUP_DIR="$DIR/backups"
S3CFG="$HOME/.s3cfg-basyss"
LOG_FILE="$BACKUP_DIR/backup.log"
LOG_MAX_BYTES=1048576

DAILY_RETENTION_DAYS=7
WEEKLY_RETENTION_DAYS=28
MONTHLY_RETENTION_DAYS=180

# El export de Infisical escribe KEY='valor': se sacan las comillas
env_value() { grep "^$1=" "$DIR/.env.prod" | cut -d= -f2- | sed -E "s/^'(.*)'$/\1/; s/^\"(.*)\"$/\1/" || true; }
BUCKET="$(env_value SPACES_BUCKET)"
PREFIX="$(env_value BACKUP_SPACES_PREFIX)"
PREFIX="${PREFIX:-backups}"

TIMESTAMP="$(date -u +%Y-%m-%d_%H%M%S)"
DAY_OF_WEEK="$(date -u +%u)"
DAY_OF_MONTH="$(date -u +%d)"
BACKUP_FILE="$BACKUP_DIR/basyss_$TIMESTAMP.sql.gz"

on_error() {
    echo "ERROR: el backup falló. Revisá los mensajes de arriba."
    [ -f "$BACKUP_FILE" ] && rm -f "$BACKUP_FILE" && echo "       Se borró el archivo parcial."
}
trap on_error ERR

echo "=========================================="
echo "  Backup de Basyss · $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "=========================================="

mkdir -p "$BACKUP_DIR/weekly" "$BACKUP_DIR/monthly"
if [ -f "$LOG_FILE" ] && [ "$(stat -c%s "$LOG_FILE")" -gt "$LOG_MAX_BYTES" ]; then
    tail -200 "$LOG_FILE" > "$LOG_FILE.tmp" && mv "$LOG_FILE.tmp" "$LOG_FILE"
fi

echo "[1/5] pg_dump..."
"$COMPOSE" exec -T db pg_dump -U postgres -d app --clean --if-exists --no-owner --no-acl | gzip > "$BACKUP_FILE"
if [ ! -s "$BACKUP_FILE" ]; then
    echo "ERROR: el backup quedó vacío."
    rm -f "$BACKUP_FILE"
    exit 1
fi
echo "       $BACKUP_FILE ($(du -h "$BACKUP_FILE" | cut -f1))"

echo "[2/5] Integridad..."
gunzip -t "$BACKUP_FILE"

echo "[3/5] Copias semanal y mensual..."
WEEKLY_FILE=""
MONTHLY_FILE=""
if [ "$DAY_OF_WEEK" = "7" ]; then
    WEEKLY_FILE="$BACKUP_DIR/weekly/basyss_$(date -u +%Y-%m-%d).sql.gz"
    cp "$BACKUP_FILE" "$WEEKLY_FILE"
fi
if [ "$DAY_OF_MONTH" = "01" ]; then
    MONTHLY_FILE="$BACKUP_DIR/monthly/basyss_$(date -u +%Y-%m-%d).sql.gz"
    cp "$BACKUP_FILE" "$MONTHLY_FILE"
fi

echo "[4/5] Retención local..."
find "$BACKUP_DIR" -maxdepth 1 -name 'basyss_*.sql.gz' -mtime +"$DAILY_RETENTION_DAYS" -delete
find "$BACKUP_DIR/weekly" -name 'basyss_*.sql.gz' -mtime +"$WEEKLY_RETENTION_DAYS" -delete
find "$BACKUP_DIR/monthly" -name 'basyss_*.sql.gz' -mtime +"$MONTHLY_RETENTION_DAYS" -delete

echo "[5/5] Offsite..."
# Best effort, como en Charyss: si Spaces falla, el backup local ya está.
if [ -z "$BUCKET" ] || [ ! -f "$S3CFG" ] || ! command -v s3cmd > /dev/null; then
    echo "       WARN: offsite deshabilitado (falta SPACES_BUCKET, $S3CFG o s3cmd)."
else
    OFFSITE_OK=true
    upload() { s3cmd -c "$S3CFG" put "$1" "s3://$BUCKET/$PREFIX/$2/" --quiet || { echo "       WARN: no se pudo subir $1"; OFFSITE_OK=false; }; }
    prune() {
        local cutoff
        cutoff="$(date -u -d "-$2 days" +%Y-%m-%d)"
        s3cmd -c "$S3CFG" ls "s3://$BUCKET/$PREFIX/$1/" 2>/dev/null | while read -r day _ _ path; do
            if [ -n "$path" ] && [[ "$day" < "$cutoff" ]]; then s3cmd -c "$S3CFG" del "$path" --quiet || true; fi
        done || true
    }
    upload "$BACKUP_FILE" daily
    [ -n "$WEEKLY_FILE" ] && upload "$WEEKLY_FILE" weekly
    [ -n "$MONTHLY_FILE" ] && upload "$MONTHLY_FILE" monthly
    prune daily "$DAILY_RETENTION_DAYS"
    prune weekly "$WEEKLY_RETENTION_DAYS"
    prune monthly "$MONTHLY_RETENTION_DAYS"
    if [ "$OFFSITE_OK" = true ]; then
        echo "       Subido a s3://$BUCKET/$PREFIX/"
    fi
fi

echo ""
echo "  Diarios: $(find "$BACKUP_DIR" -maxdepth 1 -name 'basyss_*.sql.gz' | wc -l)" \
     "· Semanales: $(find "$BACKUP_DIR/weekly" -name 'basyss_*.sql.gz' | wc -l)" \
     "· Mensuales: $(find "$BACKUP_DIR/monthly" -name 'basyss_*.sql.gz' | wc -l)"
echo "  Backup completo."
echo "=========================================="
