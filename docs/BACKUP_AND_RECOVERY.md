# Backup & Recovery Runbook

## 1. Recovery Objectives

| Dataset | Backup Frequency | Retention | Target RPO | Target RTO |
|---|---|---|---|---|
| PostgreSQL (`*.sql.gz`) | Daily 05:00 | 14 rolling copies | ≤ 24 h | ≤ 15 min |
| SQLite WAL (`kb*.sqlite`) | Daily 05:00 (online backup API) | 14 rolling copies + live snapshot | ≤ 24 h | ≤ 5 min |
| GitHub Repositories | Weekly / Daily mirror | Full Git history (`--mirror`) | ≤ 24 h | ≤ 5 min |

## 2. Automated Verification

Run immediately after every pull:
```bash
python3 scripts/verify_backup_integrity.py --dir /opt/personal-dr/backups
```
A non-zero exit code indicates a truncated archive or corrupted SQLite B-tree page and must trigger an alert.

## 3. Restore Drill Procedures

### PostgreSQL
```bash
gunzip -c /opt/personal-dr/backups/postgres/app-YYYYMMDD.sql.gz | psql "$TARGET_DATABASE_URL"
```

### SQLite
```bash
sqlite3 /opt/personal-dr/backups/sqlite/kb-live.sqlite "PRAGMA integrity_check;"
cp /opt/personal-dr/backups/sqlite/kb-live.sqlite /opt/app/data/kb.sqlite
```

## 4. Encrypted 3rd Copy (Cloud Object Storage)

Run after local verification to push an encrypted copy (`age` or `restic`):

```bash
ENCRYPT_BACKEND=age AGE_RECIPIENTS_FILE=/etc/personal-dr/age-recipients.txt CLOUD_TARGET=remote:personal-dr \
  bash scripts/export_encrypted_offsite.sh
```
