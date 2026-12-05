# Project Scope & Requirements

## 1. Objectives
1. Eliminate single-VPS data-loss risk by automating nightly off-site pulls of PostgreSQL and SQLite databases with verifiable integrity checks.
2. Provide independent, loopback-isolated service availability monitoring (Uptime Kuma with SQLite) outside the monitored VPS.
3. Preserve all personal GitHub repositories via automated bare-mirror cold backups.
4. Provide a clean, isolated deployment blueprint for self-hosted private media management (Immich).

## 2. In Scope
- Pull-based backup script (`scripts/backup_pull.sh`) avoiding push credentials on internet-facing VPS hosts.
- Backup integrity verifier (`scripts/verify_backup_integrity.py`) checking `.sql.gz` CRC and SQLite `PRAGMA integrity_check`.
- GitHub repository mirror automation (`scripts/mirror_github_repos.py`).
- Loopback-bound Uptime Kuma and Immich Docker Compose templates (`deploy/`).
- RPO/RTO recovery runbook (`docs/BACKUP_AND_RECOVERY.md`) and unit tests (`tests/`).

## 3. Out of Scope
- Exposing monitoring dashboards or media servers directly to the public internet without VPN/tunnel authentication.
- Committing real SSH keys, database dumps, or personal media files.
