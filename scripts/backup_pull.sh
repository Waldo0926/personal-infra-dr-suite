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

REMOTE_SNAPSHOT=""
cleanup() {
  if [[ -n "$REMOTE_SNAPSHOT" ]]; then
    ssh -o ConnectTimeout=15 "$VPS_SSH_ALIAS" "rm -f -- \"$REMOTE_SNAPSHOT\"" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

prune_old_files() {
  local dir="$1"
  local pattern="$2"
  local keep="$3"
  local exclude="${4:-}"
  local -a files=()
  local f

  while IFS= read -r f; do
    [[ -n "$f" ]] || continue
    if [[ -n "$exclude" && "$(basename "$f")" == "$exclude" ]]; then
      continue
    fi
    files+=("$f")
  done < <({ ls -1t "$dir"/$pattern 2>/dev/null || true; })

  if (( ${#files[@]} > keep )); then
    rm -f -- "${files[@]:keep}"
  fi
}

echo "[$(date -Iseconds)] Starting off-site pull backup from $VPS_SSH_ALIAS..."

# 1. Pull latest PostgreSQL gzip dump
LATEST_PG=$(ssh -o ConnectTimeout=15 "$VPS_SSH_ALIAS" "{ ls -1t \"${REMOTE_PG_DIR}\"/*.sql.gz 2>/dev/null || true; } | head -n 1")
if [[ -n "$LATEST_PG" ]]; then
  bn=$(basename "$LATEST_PG")
  if [[ ! -f "$PG_DIR/$bn" ]]; then
    rsync -az --partial "${VPS_SSH_ALIAS}:${LATEST_PG}" "${PG_DIR}/${bn}"
  fi
fi
prune_old_files "$PG_DIR" "*.sql.gz" "$KEEP_COPIES"

# 2. Pull latest rotated SQLite backups + safe online snapshot via SQLite backup API
LATEST_SQLITES=$(ssh -o ConnectTimeout=15 "$VPS_SSH_ALIAS" "{ ls -1t \"${REMOTE_SQLITE_BACKUPS_DIR}\"/*.sqlite 2>/dev/null || true; } | head -n 2")
while IFS= read -r f; do
  [[ -n "$f" ]] || continue
  bn=$(basename "$f")
  if [[ ! -f "$SQLITE_DIR/$bn" ]]; then
    rsync -az --partial "${VPS_SSH_ALIAS}:${f}" "${SQLITE_DIR}/${bn}"
  fi
done <<< "$LATEST_SQLITES"
prune_old_files "$SQLITE_DIR" "*.sqlite" "$KEEP_COPIES" "kb-live.sqlite"

REMOTE_SNAPSHOT=$(ssh -o ConnectTimeout=15 "$VPS_SSH_ALIAS" "mktemp /tmp/kb-online-snapshot.XXXXXX.sqlite")
ssh -o ConnectTimeout=15 "$VPS_SSH_ALIAS" python3 - "$REMOTE_SQLITE_PATH" "$REMOTE_SNAPSHOT" <<'PY'
import sqlite3
import sys

src_path, dst_path = sys.argv[1], sys.argv[2]
src = sqlite3.connect(src_path)
dst = sqlite3.connect(dst_path)
try:
    src.backup(dst)
finally:
    dst.close()
    src.close()
PY
rsync -az "${VPS_SSH_ALIAS}:${REMOTE_SNAPSHOT}" "${SQLITE_DIR}/kb-live.sqlite"

echo "[$(date -Iseconds)] Pull backup completed."
