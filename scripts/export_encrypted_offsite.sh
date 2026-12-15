#!/usr/bin/env bash
# Encrypted 3rd-copy off-site archive export via age or restic for cloud object storage.
set -euo pipefail
umask 077

BACKUP_ROOT="${BACKUP_ROOT:-/opt/personal-dr/backups}"
ENCRYPT_BACKEND="${ENCRYPT_BACKEND:-age}"          # age | restic
STAGING_DIR="${STAGING_DIR:-/opt/personal-dr/encrypted-out}"
CLOUD_TARGET="${CLOUD_TARGET:-}"                  # e.g. s3://example-bucket/personal-dr or remote:personal-dr
UPLOAD_TOOL="${UPLOAD_TOOL:-rclone}"              # rclone | aws
AGE_RECIPIENT="${AGE_RECIPIENT:-}"
AGE_RECIPIENTS_FILE="${AGE_RECIPIENTS_FILE:-}"
RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-}"
RESTIC_PASSWORD_FILE="${RESTIC_PASSWORD_FILE:-}"
KEEP_DAILY="${KEEP_DAILY:-14}"

DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      echo "Usage: $0 [--dry-run]"
      echo "Env: BACKUP_ROOT, ENCRYPT_BACKEND=(age|restic), STAGING_DIR, CLOUD_TARGET, UPLOAD_TOOL=(rclone|aws)"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

if [[ ! -d "$BACKUP_ROOT" ]]; then
  echo "Backup root does not exist: $BACKUP_ROOT" >&2
  exit 1
fi

TMP_ARCHIVE=""
cleanup() {
  if [[ -n "$TMP_ARCHIVE" && -f "$TMP_ARCHIVE" ]]; then
    rm -f -- "$TMP_ARCHIVE"
  fi
}
trap cleanup EXIT

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

if [[ "$ENCRYPT_BACKEND" == "age" ]]; then
  if [[ -z "$AGE_RECIPIENT" && -z "$AGE_RECIPIENTS_FILE" ]]; then
    echo "Set AGE_RECIPIENT or AGE_RECIPIENTS_FILE when ENCRYPT_BACKEND=age" >&2
    exit 1
  fi
  mkdir -p "$STAGING_DIR"
  ARCHIVE_NAME="dr-backup-${STAMP}.tar.gz.age"
  ARCHIVE_OUT="${STAGING_DIR}/${ARCHIVE_NAME}"
  SUM_OUT="${ARCHIVE_OUT}.sha256"

  if (( DRY_RUN )); then
    echo "[dry-run] tar -C \"$BACKUP_ROOT\" -czf - . | age ... > \"$ARCHIVE_OUT\""
    echo "[dry-run] sha256sum \"$ARCHIVE_OUT\" > \"$SUM_OUT\""
    if [[ -n "$CLOUD_TARGET" ]]; then
      echo "[dry-run] upload ($UPLOAD_TOOL) \"$ARCHIVE_OUT\" and \"$SUM_OUT\" -> \"$CLOUD_TARGET\""
    fi
    exit 0
  fi

  command -v age >/dev/null 2>&1 || { echo "age binary not found" >&2; exit 1; }
  TMP_ARCHIVE="$(mktemp "${STAGING_DIR}/.staging-${STAMP}.XXXXXX.tar.gz")"
  tar -C "$BACKUP_ROOT" -czf "$TMP_ARCHIVE" .

  if [[ -n "$AGE_RECIPIENTS_FILE" ]]; then
    age -R "$AGE_RECIPIENTS_FILE" -o "$ARCHIVE_OUT" "$TMP_ARCHIVE"
  else
    age -r "$AGE_RECIPIENT" -o "$ARCHIVE_OUT" "$TMP_ARCHIVE"
  fi

  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$ARCHIVE_OUT" > "$SUM_OUT"
  else
    shasum -a 256 "$ARCHIVE_OUT" > "$SUM_OUT"
  fi

  if [[ -n "$CLOUD_TARGET" ]]; then
    if [[ "$UPLOAD_TOOL" == "aws" ]]; then
      aws s3 cp "$ARCHIVE_OUT" "${CLOUD_TARGET%/}/${ARCHIVE_NAME}"
      aws s3 cp "$SUM_OUT" "${CLOUD_TARGET%/}/${ARCHIVE_NAME}.sha256"
    else
      rclone copy "$ARCHIVE_OUT" "$CLOUD_TARGET"
      rclone copy "$SUM_OUT" "$CLOUD_TARGET"
    fi
  fi
  echo "Encrypted age archive ready: $ARCHIVE_OUT"

elif [[ "$ENCRYPT_BACKEND" == "restic" ]]; then
  if [[ -z "$RESTIC_REPOSITORY" || -z "$RESTIC_PASSWORD_FILE" ]]; then
    echo "Set RESTIC_REPOSITORY and RESTIC_PASSWORD_FILE when ENCRYPT_BACKEND=restic" >&2
    exit 1
  fi
  if [[ ! -f "$RESTIC_PASSWORD_FILE" ]]; then
    echo "RESTIC_PASSWORD_FILE not found: $RESTIC_PASSWORD_FILE" >&2
    exit 1
  fi

  export RESTIC_REPOSITORY
  export RESTIC_PASSWORD_FILE

  if (( DRY_RUN )); then
    echo "[dry-run] restic backup \"$BACKUP_ROOT\" --tag personal-dr"
    echo "[dry-run] restic forget --keep-daily \"$KEEP_DAILY\" --prune"
    echo "[dry-run] restic check --read-data-subset=5%"
    exit 0
  fi

  command -v restic >/dev/null 2>&1 || { echo "restic binary not found" >&2; exit 1; }
  restic backup "$BACKUP_ROOT" --tag personal-dr
  restic forget --keep-daily "$KEEP_DAILY" --prune
  restic check --read-data-subset=5%
  echo "Encrypted restic snapshot and check completed for repository: $RESTIC_REPOSITORY"

else
  echo "Unsupported ENCRYPT_BACKEND: $ENCRYPT_BACKEND (use age or restic)" >&2
  exit 1
fi
