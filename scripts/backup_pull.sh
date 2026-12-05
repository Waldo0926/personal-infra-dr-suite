#!/usr/bin/env bash
# Pull-based off-site 3-2-1 backup script for PostgreSQL dumps and online SQLite WAL snapshots.
set -euo pipefail

VPS_SSH_ALIAS="${VPS_SSH_ALIAS:-prod-vps}"
BACKUP_ROOT="${BACKUP_ROOT:-/opt/personal-dr/backups}"
REMOTE_PG_DIR="${REMOTE_PG_DIR:-/opt/app/backups}"
REMOTE_SQLITE_PATH="${REMOTE_SQLITE_PATH:-/opt/bot/data/kb.sqlite}"
REMOTE_SQLITE_BACKUPS_DIR="${REMOTE_SQLITE_BACKUPS_DIR:-/opt/bot/data/backups}"
KEEP_COPIES="${KEEP_COPIES:-14}"

PG_DIR="$BACKUP_ROOT/postgres"
SQLITE_DIR="$BACKUP_ROOT/sqlite"
mkdir -p "$PG_DIR" "$SQLITE_DIR"

echo "[$(date -Iseconds)] Starting off-site pull backup from $VPS_SSH_ALIAS..."

# 1. Pull latest PostgreSQL gzip dump
LATEST_PG=$(ssh -o ConnectTimeout=15 "$VPS_SSH_ALIAS" "ls -1t ${REMOTE_PG_DIR}/*.sql.gz 2>/dev/null | head -n 1")
if [[ -n "$LATEST_PG" ]]; then
  bn=$(basename "$LATEST_PG")
  if [[ ! -f "$PG_DIR/$bn" ]]; then
    rsync -az --partial "${VPS_SSH_ALIAS}:${LATEST_PG}" "${PG_DIR}/${bn}"
  fi
fi
ls -1t "$PG_DIR"/*.sql.gz 2>/dev/null | tail -n +"$((KEEP_COPIES + 1))" | xargs -r rm -f

# 2. Pull latest rotated SQLite backups + safe online snapshot via SQLite backup API
LATEST_SQLITES=$(ssh -o ConnectTimeout=15 "$VPS_SSH_ALIAS" "ls -1t ${REMOTE_SQLITE_BACKUPS_DIR}/*.sqlite 2>/dev/null | head -n 2")
for f in $LATEST_SQLITES; do
  bn=$(basename "$f")
  if [[ ! -f "$SQLITE_DIR/$bn" ]]; then
    rsync -az --partial "${VPS_SSH_ALIAS}:${f}" "${SQLITE_DIR}/${bn}"
  fi
done
ls -1t "$SQLITE_DIR"/kb-*.sqlite 2>/dev/null | tail -n +"$((KEEP_COPIES + 1))" | xargs -r rm -f

ssh -o ConnectTimeout=15 "$VPS_SSH_ALIAS" "python3 -c 'import sqlite3; s=sqlite3.connect(\"${REMOTE_SQLITE_PATH}\"); d=sqlite3.connect(\"/tmp/kb-online-snapshot.sqlite\"); s.backup(d); d.close(); s.close()'"
rsync -az "${VPS_SSH_ALIAS}:/tmp/kb-online-snapshot.sqlite" "${SQLITE_DIR}/kb-live.sqlite"
ssh -o ConnectTimeout=15 "$VPS_SSH_ALIAS" "rm -f /tmp/kb-online-snapshot.sqlite"

echo "[$(date -Iseconds)] Pull backup completed."
