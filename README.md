# personal-infra-dr-suite

[![CI](https://github.com/Waldo0926/personal-infra-dr-suite/actions/workflows/ci.yml/badge.svg)](https://github.com/Waldo0926/personal-infra-dr-suite/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-0ea5e9)

**English** · [简体中文](README.zh-CN.md)

Sanitized backup scripts, archive integrity checks, a GitHub mirror script, and loopback-only Docker Compose templates used to back up personal services from a small cloud VPS onto a local Linux workstation.

> **Sanitization notice:** Hostnames, IP addresses (`198.51.100.10`), paths, and sample monitor URLs (`example.com`) are synthetic placeholders.

## Why these scripts exist

Previously, PostgreSQL dumps and SQLite bot databases only sat on the same cloud VPS disk as the live services. This repository collects the scripts and Compose files written to pull copies off the VPS automatically, verify the pulled files are readable, mirror public GitHub repositories locally, and keep Uptime Kuma and Immich bound to `127.0.0.1` only.

## What is in this repo

1. **Pull-based off-site backup (`scripts/backup_pull.sh`)**:
   - Connects from the local workstation to the VPS (so the VPS holds no credentials back to the workstation), pulls the latest `*.sql.gz` PostgreSQL dump via `rsync --partial`, and creates a consistent SQLite snapshot using `sqlite3.Connection.backup()` instead of copying a live WAL file directly.
   - Keeps the latest 14 copies per target.
2. **Archive integrity check (`scripts/verify_backup_integrity.py`)**:
   - Decompresses every `.sql.gz` file to verify gzip CRC and non-empty output, runs `PRAGMA integrity_check` on every `.sqlite` or `.db` file, and exits non-zero if any file fails or if the backup directory is empty.
3. **Ephemeral PostgreSQL restore drill (`scripts/restore_drill_postgres.sh`)**:
   - Starts a temporary `postgres:17-alpine` Docker container, imports a `.sql.gz` dump with `ON_ERROR_STOP=1`, counts restored tables, and cleans up the container on exit.
4. **GitHub repository mirror (`scripts/mirror_github_repos.py`)**:
   - Lists repositories for a GitHub user via the GitHub API and runs `git clone --mirror` / `git remote update --prune`. Uses a temporary `GIT_ASKPASS` helper when `GITHUB_TOKEN` is set so tokens stay out of URLs, `.git/config`, and process arguments.
5. **Stateful infrastructure auditor (`scripts/fleet_audit.py`)**:
   - Checks local disk, memory, HTTP endpoints (`example.com`), Docker containers, cron-safe systemd user units (injecting `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS`), and optional SSH targets (`198.51.100.10`), persisting `state.json` + `events.jsonl` and dispatching notifications only on state transitions (`OK -> FAIL` or `FAIL -> OK`).
6. **Declarative Uptime Kuma importer (`scripts/kuma_import.py`)**:
   - Validates `deploy/kuma/monitors.example.json`, exports Uptime Kuma JSON backup files (`--export-backup`), and idempotently reconciles `monitor` rows in Uptime Kuma SQLite (`--sqlite-db`, supporting `--dry-run` and `--prune`).
7. **Encrypted 3rd-copy off-site archive export (`scripts/export_encrypted_offsite.sh`)**:
   - Creates `age`-encrypted `.tar.gz.age` bundles (with `.sha256` manifest) or `restic` snapshots (`RESTIC_PASSWORD_FILE`, `--dry-run`, `restic check --read-data-subset=5%`) for cloud object storage (`rclone` / `aws` / S3).
8. **Loopback Compose templates (`deploy/`)**:
   - `deploy/kuma/docker-compose.yml` + `deploy/kuma/monitors.example.json`: SQLite-backed Uptime Kuma template bound to `127.0.0.1:3011`.
   - `deploy/immich/docker-compose.yml`: Isolated Immich Compose template bound to `127.0.0.1:2283`.

In personal use, the first full pull verified a 113 MB PostgreSQL `.sql.gz` dump (~608 MB uncompressed) plus three SQLite snapshots, and mirrored 37 public GitHub repos into 84 MB of bare git archives.

## Quick start

```bash
# 1. Run unit and shell tests
python3 -m unittest discover -s tests -v

# 2. Verify a backup directory
python3 scripts/verify_backup_integrity.py --dir ./backups

# 3. Test restoring a PostgreSQL dump in a temporary Docker container
bash scripts/restore_drill_postgres.sh ./backups/postgres/latest.sql.gz

# 4. Dry-run GitHub repository mirroring
python3 scripts/mirror_github_repos.py --user Waldo0926 --dest ./git-mirrors --dry-run

# 5. Dry-run stateful infrastructure audit
python3 scripts/fleet_audit.py --state-dir ./fleet-ops --dry-run

# 6. Validate and export declarative Uptime Kuma monitors
python3 scripts/kuma_import.py --config deploy/kuma/monitors.example.json --export-backup ./kuma-backup.json --format text

# 7. Dry-run encrypted 3rd-copy off-site export
ENCRYPT_BACKEND=age AGE_RECIPIENT=age1exampleplaceholder BACKUP_ROOT=./backups bash scripts/export_encrypted_offsite.sh --dry-run
```

## Documentation

| Document | English | 中文 |
| --- | --- | --- |
| Overview | [README.md](README.md) | [README.zh-CN.md](README.zh-CN.md) |
| Scope | [docs/PROJECT_SCOPE.md](docs/PROJECT_SCOPE.md) | [docs/PROJECT_SCOPE.zh-CN.md](docs/PROJECT_SCOPE.zh-CN.md) |
| Architecture | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | [docs/ARCHITECTURE.zh-CN.md](docs/ARCHITECTURE.zh-CN.md) |
| Backup & Recovery Notes | [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md) | [docs/BACKUP_AND_RECOVERY.zh-CN.md](docs/BACKUP_AND_RECOVERY.zh-CN.md) |
| Progress & TODO | [TODO.md](TODO.md) | [TODO.zh-CN.md](TODO.zh-CN.md) |
| Security Notes | [SECURITY.md](SECURITY.md) | N/A |

## License

MIT. See [LICENSE](LICENSE).
