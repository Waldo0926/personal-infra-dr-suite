# TODO

## Completed
- [x] Establish pull-based 3-2-1 off-site backup architecture (`scripts/backup_pull.sh`)
- [x] Implement automated gzip + SQLite integrity verifier (`scripts/verify_backup_integrity.py`) with unit tests
- [x] Implement GitHub full-account bare-mirror cold backup script (`scripts/mirror_github_repos.py`)
- [x] Add loopback-only Uptime Kuma (SQLite) and declarative monitor list templates (`deploy/kuma/`)
- [x] Add isolated Immich private photo cloud Compose template (`deploy/immich/`)
- [x] Document RPO/RTO and restore drill procedures (`docs/BACKUP_AND_RECOVERY.md`)
- [x] Add automated Uptime Kuma IaC importer CLI reading `monitors.example.json` (`scripts/kuma_import.py`)
- [x] Add encrypted restic / age archive export option for cloud object storage (3rd copy) (`scripts/export_encrypted_offsite.sh`)
- [x] Add ephemeral Docker PostgreSQL restore drill script (`scripts/restore_drill_postgres.sh`)
- [x] Add config-driven stateful multi-node infrastructure auditor with cron-safe D-Bus user-unit checks (`scripts/fleet_audit.py`)

## Next
- [ ] Schedule periodic encrypted restore-drill verification alerts against the 3rd-copy off-site archive
