# Changelog

## 2026-12-26

- Hardened `scripts/fleet_audit.py`: `--dry-run` no longer mutates `state.json` or `events.jsonl`, state writes are now atomic (`.tmp` + `os.replace`), `check_http()` retries transient network/5xx errors, and `evaluate_transitions()` / `audit_once()` debounce flapping alerts via configurable `fail_threshold` (default `2`).
- Fixed `scripts/backup_pull.sh` SQLite pruning so all rotated `*.sqlite` backups are pruned while excluding `kb-live.sqlite`.
- Fixed the `.env.example` relative path comment in `deploy/immich/docker-compose.yml` and organized `TODO*.md`.
- 加固 `scripts/fleet_audit.py`（`--dry-run` 严格只读不改写状态与事件日志、原子写盘、HTTP 瞬断重试与连续失败防抖阈值）、修复 `scripts/backup_pull.sh` 对 `kb-live.sqlite` 的误计与清理范围、修正 Immich `.env` 注释并整理 `TODO*.md`。

## 2026-12-16

- Added declarative Uptime Kuma importer CLI (`scripts/kuma_import.py`) supporting schema/URL validation, Kuma JSON backup export, and idempotent SQLite reconciliation (`--dry-run`, `--prune`) (PR #5).
- Added encrypted 3rd-copy off-site archive export script (`scripts/export_encrypted_offsite.sh`) supporting `age` and `restic` backends with `--dry-run`, `.sha256` checksums, and optional `rclone`/`aws` upload (PR #5).
- Added unit and shell tests (`tests/test_kuma_and_encrypted_export.py`) and updated CI checks, `TODO*.md`, `README*.md`, and `docs/BACKUP_AND_RECOVERY*.md` (PR #5).
- Added `mypy` static type checking (`mypy.ini`) to GitHub Actions CI (PR #4).
- 新增Uptime Kuma声明式监控校验与SQLite幂等导入工具（`scripts/kuma_import.py`）、`age`/`restic`加密第3副本异地归档脚本（`scripts/export_encrypted_offsite.sh`）、对应测试与CI `mypy` 类型检查（PR #4–#5）。

## 2026-12-15

- Added config-driven stateful multi-node infrastructure auditor (`scripts/fleet_audit.py`) with cron-safe D-Bus user-unit checks, transition-only alerting, and unit tests (`tests/test_fleet_audit.py`) (PR #3).
- 新增配置驱动的有状态多节点巡检脚本 `scripts/fleet_audit.py`（支持 cron 环境下的 D-Bus 用户服务检查与仅状态变化告警）及单元测试（PR #3）。

## 2026-12-07

- Added shell syntax/pruning tests (`tests/test_backup_pull_shell.py`), GitHub mirror tests (`tests/test_mirror_github_repos.py`), and PostgreSQL restore drill coverage; simplified bilingual READMEs (PR #2).
- 补充备份脚本、GitHub 镜像与恢复演练测试，并精简中英文 README（PR #2）。

## 2026-12-06

- Hardened GitHub mirror authentication handling, `scripts/backup_pull.sh` cleanup/quoting, and loopback-isolated Immich deployment config (`deploy/immich/docker-compose.yml`) (PR #1).
- 加固 GitHub 镜像鉴权、`scripts/backup_pull.sh` 清理逻辑与纯回环 Immich 编排模板（PR #1）。
