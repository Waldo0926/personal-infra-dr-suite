# personal-infra-dr-suite

[![CI](https://github.com/Waldo0926/personal-infra-dr-suite/actions/workflows/ci.yml/badge.svg)](https://github.com/Waldo0926/personal-infra-dr-suite/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![DR](https://img.shields.io/badge/Strategy-3--2--1_Offsite_DR-16a34a)
![Monitoring](https://img.shields.io/badge/Monitoring-Uptime_Kuma_SQLite-0ea5e9)
![License](https://img.shields.io/badge/License-MIT-0ea5e9)

**English** · [简体中文](README.zh-CN.md)

A lightweight, self-hosted **cross-region 3-2-1 disaster recovery, observability-as-code, Git repository mirroring, and private media cloud orchestration suite** designed for personal production services spanning public cloud VPS nodes and a local high-storage Linux workstation.

> **Sanitization notice:** All hostnames, IP addresses (`198.51.100.10`), paths, and sample monitor URLs (`example.com`) are synthetic placeholders.

---

## Key Capabilities

1. **Cross-Region 3-2-1 Automated Pull Backups (`scripts/backup_pull.sh`)**:
   - Pulls compressed PostgreSQL dumps (`*.sql.gz`) and performs **online SQLite backup API snapshots** (`sqlite3.Connection.backup()`) so WAL-mode databases are never copied mid-transaction.
   - Enforces rolling 14-copy retention with `rsync --partial`.
2. **Automated Backup Integrity Verification (`scripts/verify_backup_integrity.py`)**:
   - Verifies gzip CRC integrity on `.sql.gz` archives and executes `PRAGMA integrity_check` on every `.sqlite` backup — turning "I think I have backups" into verifiable recovery readiness.
3. **GitHub Full-Account Mirroring (`scripts/mirror_github_repos.py`)**:
   - Discovers every public (and optionally private via read-only PAT) repository for a GitHub user and maintains bare `git clone --mirror` / `git remote update --prune` archives locally.
4. **Loopback-Isolated Observability & Private Media Templates (`deploy/`)**:
   - SQLite-backed Uptime Kuma Docker Compose + declarative monitor catalog (`deploy/kuma/monitors.example.json`).
   - Isolated Immich private photo cloud Compose template (`deploy/immich/docker-compose.example.yml`).

---

## Quick Start

```bash
# 1. Run unit tests (verifies gzip & SQLite integrity checker on valid and corrupted fixtures)
python3 -m unittest discover -s tests -v

# 2. Verify a backup directory
python3 scripts/verify_backup_integrity.py --dir ./backups

# 3. Mirror all public repositories of a GitHub user
python3 scripts/mirror_github_repos.py --user Waldo0926 --dest ./git-mirrors --dry-run
```

---

## Documentation

| Document | English | 中文 |
|---|---|---|
| Overview | [README.md](README.md) | [README.zh-CN.md](README.zh-CN.md) |
| Project Scope | [docs/PROJECT_SCOPE.md](docs/PROJECT_SCOPE.md) | [docs/PROJECT_SCOPE.zh-CN.md](docs/PROJECT_SCOPE.zh-CN.md) |
| Architecture | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | [docs/ARCHITECTURE.zh-CN.md](docs/ARCHITECTURE.zh-CN.md) |
| Backup & Recovery Runbook | [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md) | [docs/BACKUP_AND_RECOVERY.zh-CN.md](docs/BACKUP_AND_RECOVERY.zh-CN.md) |
| Roadmap & Progress | [TODO.md](TODO.md) | [TODO.zh-CN.md](TODO.zh-CN.md) |
| Security Policy | [SECURITY.md](SECURITY.md) | — |
| AI Agent Rules | [AGENTS.md](AGENTS.md) | — |

## License

MIT — see [LICENSE](LICENSE).
