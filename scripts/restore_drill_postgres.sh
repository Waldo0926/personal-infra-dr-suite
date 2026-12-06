#!/usr/bin/env bash
# Restore drill for a gzipped PostgreSQL dump inside an ephemeral Docker container.
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 /path/to/backup.sql.gz [postgres_image]" >&2
  exit 2
fi

DUMP_FILE="$1"
PG_IMAGE="${2:-postgres:17-alpine}"
PG_USER="${DRILL_PG_USER:-drill}"
PG_DB="${DRILL_PG_DB:-drill}"
PG_PASS="${DRILL_PG_PASSWORD:-drill_ephemeral_pw}"

if [[ ! -f "$DUMP_FILE" ]]; then
  echo "Dump file not found: $DUMP_FILE" >&2
  exit 1
fi

CONTAINER_NAME="pg-restore-drill-$$"
cleanup() {
  docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

START_TS=$(date +%s)
echo "Starting ephemeral container ${CONTAINER_NAME} (${PG_IMAGE})..."
docker run -d --rm \
  --name "$CONTAINER_NAME" \
  -e "POSTGRES_USER=${PG_USER}" \
  -e "POSTGRES_PASSWORD=${PG_PASS}" \
  -e "POSTGRES_DB=${PG_DB}" \
  "$PG_IMAGE" >/dev/null

for _ in $(seq 1 30); do
  if docker exec "$CONTAINER_NAME" pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

if ! docker exec "$CONTAINER_NAME" pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then
  echo "PostgreSQL container did not become ready in time." >&2
  exit 1
fi

echo "Importing ${DUMP_FILE}..."
gzip -dc "$DUMP_FILE" | docker exec -i "$CONTAINER_NAME" psql -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DB" >/dev/null

TABLE_COUNT=$(docker exec "$CONTAINER_NAME" psql -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public';" -U "$PG_USER" -d "$PG_DB")
END_TS=$(date +%s)
ELAPSED=$((END_TS - START_TS))

echo "Restore drill succeeded: ${TABLE_COUNT} public tables restored in ${ELAPSED}s."
